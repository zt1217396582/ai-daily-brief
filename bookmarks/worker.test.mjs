import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './worker.mjs';

const env = {
  CLIENT_ID:'test-app', CLIENT_SECRET:'fake-test-secret', OWNER_ID:'42',
  SITE_URL:'https://reader.example/ai-daily-brief/', BOOKMARK_REPO:'reader/links'
};
const origin = new URL(env.SITE_URL).origin;
const token = 'test-user-access';
const code = 'one-time-code', verifier = 'x'.repeat(43);
const filePath = '/repos/reader/links/contents/bookmarks.json';
const doc = {id:crypto.randomUUID(), url:'https://docs.example/intro?q=1#API', name:'文档 🧭'};
const other = {id:crypto.randomUUID(), url:'https://blog.example/', name:'工具'};

function fixture(t) {
  const state = {id:42, private:true, rows:[], writes:0, revision:1, branches:['main']};
  t.mock.method(globalThis,'fetch',async (href, init)=>{
    assert.equal(init.redirect,'manual');
    const url = new URL(href);
    const json = (body,status=200)=>Response.json(body,{status});
    if (url.origin === 'https://github.com') {
      assert.equal(url.pathname,'/login/oauth/access_token');
      assert.equal(init.body.get('client_secret'),env.CLIENT_SECRET);
      assert.equal(init.body.get('redirect_uri'),env.SITE_URL+'saved/');
      assert.equal(init.body.get('code_verifier'),verifier);
      return init.body.get('code')===code ? json({access_token:token}) : json({error:'bad_verification_code'});
    }
    assert.equal(url.origin,'https://api.github.com');
    if (url.pathname==='/applications/test-app/token') {
      assert.equal(init.method,'DELETE');
      assert.equal(JSON.parse(init.body).access_token,token);
      state.revoked = true;
      return new Response(null,{status:204});
    }
    assert.equal(init.headers.Authorization,'Bearer '+token);
    if (state.revoked) return json({},401);
    if (url.pathname==='/user') return json({id:state.id});
    if (url.pathname==='/repos/reader/links') return json({
      full_name:'reader/links',private:state.private,owner:{id:42},permissions:{push:true}
    });
    if (url.pathname==='/repos/reader/links/branches') return json(state.branches);
    assert.equal(url.pathname,filePath);
    if (init.method==='PUT') {
      const write = JSON.parse(init.body);
      if (state.conflict) {
        state.conflict();
        state.conflict=null;
        state.revision++;
        return json({},409);
      }
      assert.equal(write.sha, state.missing ? undefined : String(state.revision));
      const file = JSON.parse(Buffer.from(write.content,'base64'));
      assert.equal(file.version,1);
      state.writes++;
      state.revision++;
      state.missing=false;
      state.rows=file.sites;
      return json({},201);
    }
    if (state.missing) return json({},404);
    const content = state.badData ?? JSON.stringify({version:1,sites:state.rows});
    return json({type:'file',sha:String(state.revision),content:Buffer.from(content).toString('base64'),encoding:'base64'});
  });
  return state;
}

async function call(route, data, ticket, from=origin) {
  const req = new Request('https://sync.example/'+route,{
    method:data?'POST':'GET',body:data?JSON.stringify(data):undefined,
    headers:{Origin:from,'Content-Type':'application/json',Authorization:'Bearer '+(ticket || '')}
  });
  const result = await worker.fetch(req, env);
  assert.equal(result.headers.get('Cache-Control'),'no-store');
  if (from===origin) assert.equal(result.headers.get('Access-Control-Allow-Origin'),origin);
  else assert.equal(result.headers.get('Access-Control-Allow-Origin'),null);
  return [result.status, await result.json()];
}
async function login() {
  const [status,body] = await call('session',{code,verifier});
  assert.equal(status,200);
  assert.ok(body.session && !JSON.stringify(body).includes(token));
  return body.session;
}

test('fixed redirect, PKCE, owner and origin, no tokens in the redirect',async t=>{
  fixture(t).id = 9;
  const req = new Request('https://sync.example/connect?state='+verifier+'&challenge='+verifier+'&redirect_uri=evil');
  const response = await worker.fetch(req,env);
  const target = new URL(response.headers.get('location'));
  assert.equal(target.origin,'https://github.com');
  assert.equal(target.searchParams.get('redirect_uri'),env.SITE_URL+'saved/');
  assert.equal(target.searchParams.get('code_challenge_method'),'S256');
  assert.equal(target.searchParams.has('client_secret'),false);
  assert.deepEqual(await call('session',{code,verifier}),[403,{error:'owner'}]);
  assert.equal((await call('session',{code:'bad',verifier}))[0],401);
  assert.equal((await call('session',{code,verifier},null,'https://other.example'))[0],403);
  assert.equal((await call('bookmarks'))[0],401);
});

test('new device reads the first add, retried add and remove are idempotent',async t=>{
  const db = fixture(t);
  db.missing = true; db.branches=[];
  const pc = await login(), mobile = await login();
  const add = {op:'add',...doc,foo:'do not store'};
  const remove = {op:'remove',id:doc.id};
  assert.deepEqual(await call('bookmarks',add,pc),[200,{sites:[doc]}]);
  assert.deepEqual(await call('bookmarks',null,mobile),[200,{sites:[doc]}]);
  assert.ok((await call('bookmarks',add,pc))[1].unchanged);
  assert.deepEqual(await call('bookmarks',remove,mobile),[200,{sites:[]}]);
  assert.ok((await call('bookmarks',remove,mobile))[1].unchanged);
  assert.deepEqual(db.rows,[]);
  assert.equal(db.writes,2);
});

test('conflicts reapply the operation to fresh data, deletion uses stable identity',async t=>{
  const db = fixture(t), ticket = await login();
  db.conflict = ()=>db.rows.push(other);
  assert.deepEqual(await call('bookmarks',{op:'add',...doc},ticket),[200,{sites:[doc,other]}]);
  const newer = {...doc,id:crypto.randomUUID()};
  db.conflict = ()=>{db.rows=[newer,other];};
  assert.ok((await call('bookmarks',{op:'remove',id:doc.id},ticket))[1].unchanged);
  assert.deepEqual(db.rows,[newer,other]);
  assert.equal(db.writes,1);
});

test('failure to read, public repo, untrusted changes and malformed backups never write',async t=>{
  const db = fixture(t), ticket = await login(), add = {op:'add',...doc};
  for (const url of ['javascript:alert(1)','data:text/plain,no','https://a:b@evil.example/']) {
    assert.equal((await call('bookmarks',{...add,url},ticket))[0],400);
  }
  assert.equal((await call('bookmarks',{sites:[]},ticket))[0],400);
  assert.equal((await call('bookmarks',{op:'remove',id:[doc.id]},ticket))[0],400);
  for (const file of ['{', '{"version":2,"sites":[]}', '{"version":1,"sites":[{}]}',
                      JSON.stringify({version:1,sites:[{...doc,other:'unknown format'}]})]) {
    db.badData = file;
    assert.deepEqual(await call('bookmarks',add,ticket),[409,{error:'damaged'}]);
  }
  db.missing=true;
  assert.deepEqual(await call('bookmarks',add,ticket),[409,{error:'missing'}]);
  db.private=false;
  assert.equal((await call('bookmarks',add,ticket))[0],403);
  assert.equal(db.writes,0);
});

test('only explicit writes initialize an empty repo and preflights require the site origin', async t=>{
  const db = fixture(t);
  db.missing=true; db.branches=[];
  const ticket = await login();
  assert.deepEqual(await call('bookmarks',null,ticket),[200,{sites:[]}]);
  assert.equal(db.writes,0);
  for (const value of [origin, 'https://other.example']) {
    const response = await worker.fetch(new Request('https://sync.example/bookmarks',{
      method:'OPTIONS',headers:{Origin:value}
    }),env);
    assert.equal(response.status,value===origin ? 204 : 403);
    assert.equal(response.headers.get('access-control-allow-origin'),value===origin ? origin : null);
    assert.equal(response.headers.has('access-control-allow-credentials'),false);
  }
});

test('reject altered, expired or revoked sessions',async t=>{
  fixture(t);
  const ticket = await login();
  assert.equal((await call('bookmarks',null,'x'+ticket))[0],401);
  const now = Date.now();
  const clock = t.mock.method(Date,'now',()=>now+86400000);
  assert.equal((await call('bookmarks',null,ticket))[0],401);
  clock.mock.restore();
  assert.equal((await call('disconnect',{},ticket))[0],200);
  assert.equal((await call('bookmarks',null,ticket))[0],401);
});
