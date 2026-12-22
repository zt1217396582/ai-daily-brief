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
      if (init.body.has('refresh_token')) {
        assert.equal(init.body.get('grant_type'),'refresh_token');
        if (init.body.get('refresh_token')!==state.renew) return json({error:'expired'});
        state.renew = crypto.randomUUID();
        return json({access_token:token,expires_in:28800,refresh_token:state.renew,refresh_token_expires_in:15811200});
      }
      assert.equal(init.body.get('redirect_uri'),env.SITE_URL+'saved/');
      assert.equal(init.body.get('code_verifier'),verifier);
      return init.body.get('code')===code ? json({access_token:token,
        refresh_token:state.renew,refresh_token_expires_in:15811200}) : json({error:'bad_verification_code'});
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
    if (url.pathname==='/repos/reader/links/contents/reader-resume.json') {
      if (init.method==='PUT') {
        state.resume=JSON.parse(Buffer.from(JSON.parse(init.body).content,'base64'));
        return json({});
      }
      return state.resume ? json({type:'file',sha:'resume',encoding:'base64',
        content:Buffer.from(JSON.stringify(state.resume)).toString('base64')}) : json({},404);
    }
    if (url.pathname==='/repos/reader/links/contents/reader-preferences.json') {
      if (init.method==='PUT') {
        const write=JSON.parse(init.body);
        if (state.prefConflict) {
          state.prefConflict();
          state.prefConflict=null;
          state.revision++;
          return json({},409);
        }
        assert.equal(write.sha,state.preferences ? String(state.revision) : undefined);
        state.preferences=JSON.parse(Buffer.from(write.content,'base64'));
        state.prefWrites=(state.prefWrites||0)+1;
        state.revision++;
        return json({},201);
      }
      if (!state.preferences) return json({},404);
      return json({type:'file',sha:String(state.revision),encoding:'base64',
        content:Buffer.from(JSON.stringify(state.preferences)).toString('base64')});
    }
    if (url.pathname==='/repos/reader/links/contents/reading-progress.json') {
      if (init.method==='PUT') {
        const write=JSON.parse(init.body);
        if (state.progressConflict) {
          state.progressConflict();
          state.progressConflict=null;
          state.revision++;
          return json({},409);
        }
        assert.equal(write.sha,state.progress ? String(state.revision) : undefined);
        state.progress=JSON.parse(Buffer.from(write.content,'base64'));
        state.progressWrites=(state.progressWrites||0)+1;
        state.revision++;
        return json({},201);
      }
      if (!state.progress) return json({},404);
      return json({type:'file',sha:String(state.revision),encoding:'base64',
        content:Buffer.from(JSON.stringify(state.progress)).toString('base64')});
    }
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
      state.library=file.library;
      return json({},201);
    }
    if (state.missing) return json({},404);
    const content = state.badData ?? JSON.stringify({version:1,sites:state.rows,library:state.library});
    return json({type:'file',sha:String(state.revision),content:Buffer.from(content).toString('base64'),encoding:'base64'});
  });
  return state;
}

async function call(route, data, ticket, from=origin, accept='application/json') {
  const req = new Request('https://sync.example/'+route,{
    method:data?'POST':'GET',body:data?JSON.stringify(data):undefined,
    headers:{Origin:from,Accept:accept,'Content-Type':'application/json',Authorization:'Bearer '+(ticket || '')}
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

const story='issues/2026-12-18/item-0123456789abcdef/';
test('first preference write on a new private repository keeps bookmark initialization intact',async t=>{
  const db=fixture(t),session=await login();
  db.branches=[];
  db.missing=true;
  assert.equal((await call('preferences',{changes:[['mode','quick',100]]},session))[0],200);
  assert.deepEqual((await call('bookmarks',null,session))[1].sites,[]);
});
test('preferences merge separate edits, preserve deletes and unite daily impressions',async t=>{
  const db=fixture(t),a=await login(),b=await login();
  db.rows=[doc];
  const before=JSON.stringify(db.rows);
  const day='shown:2026-12-22',repo='follow:GitHub 仓库:Org/DeskDive';
  const submit=(ticket,...changes)=>call('preferences',{changes},ticket);
  assert.deepEqual(await call('preferences',null,a),[200,{entries:[]}]);
  assert.equal((await submit(a,[repo,'13242',10],['mode','quick',12],[day,['repo-101'],8]))[0],200);
  db.prefConflict=()=>db.preferences.entries.push(['learn',false,11]);
  const [status,{entries}]=await submit(b,[repo,null,20],['mode','full',0],[day,['repo-102'],9]);
  assert.equal(status,200);
  assert.deepEqual(Object.fromEntries(entries),{[repo]:null,mode:'quick',[day]:['repo-101','repo-102'],learn:false});
  await submit(a,[repo,'13242',17]);
  assert.equal(db.prefWrites,2);
  assert.equal(JSON.stringify(db.rows),before);
  assert.equal(db.progressWrites,undefined);
  const rows=Array.from({length:8},(_,i)=>['shown:2026-12-1'+i,['repo-'+(i+1)],15]);
  const keys=(await submit(a,...rows))[1].entries.filter(r=>r[0].startsWith('shown:')).map(r=>r[0]);
  assert.equal(keys.length,7);
  assert.ok(keys.includes(day) && !keys.includes(rows[0][0]));
});

test('preferences reject unrelated or malformed private data before writes',async t=>{
  const db=fixture(t),s=await login();
  const submit=(...changes)=>call('preferences',{changes},s);
  const key='helpful:references/0123456789abcdef00';
  for(const [name,value] of [['notes','private'],['view','huge'],['follow:关键词:https://example.org',true],
    ['topic:coding',['mute','invalid']],['shown:2026-12-21',['https://example.com']],['learn',1],
    ['trial:developers/#saved:42','2026-02-31'],[key,{private:true}],['__proto__','value']])
    assert.equal((await submit([name,value,100]))[0],400);
  assert.equal((await submit([key,'2026-12-21',Date.now()+600000]))[0],400);
  assert.equal((await submit(['size','large',1],['size','larger',2]))[0],400);
  db.private=false;
  assert.equal((await submit(['mode','impact',100]))[0],403);
  db.private=true;
  db.preferences={version:1,entries:[],secret:'bad'};
  assert.equal((await submit(['mode','impact',100]))[0],409);
  assert.equal(db.prefWrites,undefined);
});
test('flash saves and progress stay independent and survive writes from older clients', async t=>{
  const db=fixture(t), session=await login(), key='references/0123456789abcdef00';
  db.rows=[doc];
  const current=(route,data)=>call(route,data,session,origin,'application/vnd.ai-brief.v2+json');
  const change={key,previous:null,meta:{note:'等稳定版'}};
  assert.equal((await current('library',{changes:[change]}))[1].entries[0].key,key);
  assert.equal((await current('progress',{changes:[[key,true,10]]}))[1].entries[0][0],key);
  assert.deepEqual((await call('library',null,session))[1].entries,[]);
  assert.deepEqual((await call('progress',{changes:[[story,false,11]]},session))[1].entries,[[story,false,11]]);
  await call('library',{changes:[{...change,key:'developers/#saved:77'}]},session);
  assert.equal((await current('library'))[1].entries.length,2);
  assert.equal((await current('progress'))[1].entries.length,2);
  for (const bad of [key+'/extra','references/https://example.com',key.slice(0,-1)]) {
    assert.equal((await current('progress',{changes:[[bad,true,0]]}))[0],400);
    assert.equal((await current('library',{changes:[{...change,key:bad}]}))[0],400);
  }
});
test('continuation is typed, newest wins and it never overwrites reading or saved items', async t=>{
  const db=fixture(t), session=await login();
  const point={key:'developers/#saved:5',device:'phone',panel:'impact',scope:'project',range:'7',
    onlyUnread:true,baseline:['repo-5@2026-12-22T06:00:01+08:00','references/0123456789abcdef00']};
  const send=(v,at)=>call('resume',{changes:[['position',v,at]]},session);
  assert.equal((await send(point,300))[0],200);
  assert.equal((await send({...point,panel:'start'},200))[1].unchanged,true);
  for (const extra of [{url:'https://example.com'},{panel:'bogus'},{baseline:['https://private']},{key:'notes'}])
    assert.equal((await send({...point,...extra},400))[0],400);
  assert.deepEqual((await call('resume',null,session))[1].entries,[['position',point,300]]);
  for(const id of [6,7,8]) await send({...point,key:'developers/#saved:'+id},id*100);
  const other=await send({...point,key:'developers/#saved:6',panel:'limits'},900);
  assert.deepEqual(other[1].entries.map(r=>r[1].key),[6,8,7].map(id=>'developers/#saved:'+id));
  assert.deepEqual(other[1].entries[1][1].baseline,[]);
  assert.deepEqual(other[1].entries[0][1].baseline,point.baseline);
  const trail={...point,range:'since',queue:[point.key,'developers/#saved:19']};
  for (const patch of [{queue:[]},{queue:[point.key,point.key]},{queue:[point.key,'https://private']},
                       {queue:[point.key,'note']},{scope:'saved'},{queue:['developers/#saved:19']},
                       {queue:[point.key,...Array.from({length:480},(_,i)=>'developers/#saved:'+(100+i))]}])
    assert.equal((await send({...trail,...patch},950))[0],400);
  assert.equal((await send(trail,1000))[0],200);
  const retained=await send({...point,key:'developers/#saved:9'},1100);
  assert.deepEqual(retained[1].entries[1][1].queue,trail.queue);
  assert.deepEqual(retained[1].entries[1][1].baseline,[]);
  assert.equal((await call('resume',{changes:Array(4).fill(['position',point,999])},session))[0],400);
  assert.equal(db.writes,0);
  assert.equal(db.progressWrites,undefined);
  db.private=false;
  assert.equal((await send(point,500))[0],403);
});

test('progress is private, independent from saves, and merges changes across stale browsers',async t=>{
  const db=fixture(t),a=await login(),b=await login();
  const submit=(ticket,...changes)=>call('progress',{changes},ticket);
  db.rows=[doc];
  assert.deepEqual(await call('progress',null,a),[200,{entries:[]}]);
  assert.equal(db.progressWrites,undefined);
  const fresh=[story,true,100];
  assert.deepEqual(await submit(a,fresh),[200,{entries:[fresh]}]);
  db.progressConflict=()=>{db.progress.entries.push(['p:77',5000,105]);};
  const unread=[story,false,110];
  assert.deepEqual((await submit(b,unread,['p:88',9000,200]))[1].entries,
    [unread,['p:77',5000,105],['p:88',9000,200]]);
  // Neither a delayed upload, retry, nor importing old history reverts newer state.
  assert.ok((await submit(a,fresh,['p:88',2000,220]))[1].unchanged);
  assert.ok((await submit(a,[story,true,0]))[1].unchanged);
  assert.ok((await submit(b,unread))[1].unchanged);
  assert.equal(db.progressWrites,2);
  assert.equal(db.writes,0);
  assert.deepEqual((await call('bookmarks',null,b))[1],{sites:[doc]});
  assert.deepEqual((await call('library',null,b))[1],{entries:[]});
  await submit(a,['p:88',0,250],[story,null,260]);
  assert.deepEqual((await call('progress',null,b))[1].entries,
    [[story,null,260],['p:77',5000,105],['p:88',0,250]]);
});

test('whole-edition progress supersedes old exceptions but not later manual changes',async t=>{
  fixture(t);
  const session=await login();
  const save=(...changes)=>call('progress',{changes},session);
  await save([story,false,20]);
  const mark=['through',['2026-12-18',35],35];
  assert.deepEqual((await save(mark))[1].entries,[[story,null,35],mark]);
  assert.ok((await save([story,false,25]))[1].unchanged);
  assert.deepEqual((await save([story,false,45]))[1].entries,[[story,false,45],mark]);
  assert.equal((await save(['through',null,50]))[1].entries[1][1],null);
});

test('only typed progress reaches the fixed file and an invalid backup is never overwritten',async t=>{
  const db=fixture(t),session=await login(),row=[story,true,5];
  for (const body of [{changes:[row],note:'private'},{changes:[row,row]},
    {changes:[['url','https://example.org',1]]},{changes:[['p:1','label',3]]},
    {changes:[[story,{},1]]},{changes:[['through',['today',1],1]]},
    {changes:[[story,true,Date.now()+86400000]]},{changes:[]},
    {changes:Array.from({length:201},(_,i)=>['p:'+i,1,2])}]) {
    assert.equal((await call('progress',body,session))[0],400);
  }
  db.private=false;
  assert.equal((await call('progress',{changes:[row]},session))[0],403);
  db.private=true;
  db.progress={version:1,entries:[row],notes:'unrecognized'};
  assert.equal((await call('progress',{changes:[row]},session))[0],409);
  assert.equal(db.progressWrites,undefined);
  assert.equal(db.writes,0);
});

test('first progress write to an empty repo leaves bookmarks usable',async t=>{
  const db=fixture(t),session=await login();
  db.missing=true;db.branches=[];
  assert.equal((await call('progress',null,session))[0],200);
  assert.equal(db.writes,0);
  assert.equal((await call('progress',{changes:[[story,true,0]]},session))[0],200);
  assert.equal(db.writes,1);
  assert.deepEqual((await call('bookmarks',null,session))[1],{sites:[]});
});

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

test('opt-in renewal rotates, rechecks owner, and never extends the device deadline', async t=>{
  const state = fixture(t);
  state.renew = 'private-refresh-token';
  const time = Date.now();
  const day = 86400000;
  let now = time;
  t.mock.method(Date,'now',()=>now);
  assert.equal((await call('session',{code,verifier}))[1].renewal,undefined);
  const [,first] = await call('session',{code,verifier,remember:true});
  assert.equal(first.until,time+30*day);
  assert.ok(!JSON.stringify(first).includes(state.renew));
  assert.equal((await call('bookmarks',null,first.renewal))[0],401);
  assert.equal((await call('refresh',{},first.session))[0],401);
  now+=day;
  const [,second] = await call('refresh',{},first.renewal);
  assert.ok(second.renewal && second.renewal!==first.renewal);
  assert.equal(second.until,first.until);
  assert.equal((await call('refresh',{},first.renewal))[0],401);
  now=first.until-60000;
  const [,last] = await call('refresh',{},second.renewal);
  assert.equal(last.expires,first.until);
  now=first.until;
  assert.equal((await call('refresh',{},last.renewal))[0],401);
  assert.equal((await call('bookmarks',null,last.session))[0],401);
  const [,another] = await call('session',{code,verifier,remember:true});
  state.id=9;
  assert.equal((await call('refresh',{},another.renewal))[0],403);
});

test('edit, pin and move preserve concurrent additions and reject stale edits',async t=>{
  const db = fixture(t), session = await login();
  db.rows=[other,doc];
  const post = action=>call('bookmarks',action,session);
  const grouped = {...doc,group:'开发',name:'API'};
  const edit = {op:'edit',...grouped,previous:doc};
  assert.equal((await post({...edit,group:'X\nY'}))[0],400);
  assert.equal((await post({...edit,url:other.url}))[1].error,'duplicate');
  assert.deepEqual((await post(edit))[1].sites,[other,grouped]);
  assert.equal((await post(edit))[1].unchanged,true);
  const pin = {op:'pin',id:doc.id,pinned:true};
  assert.equal((await post(pin))[1].sites[1].pinned,true);
  assert.equal((await post({...edit,name:'old'}))[0],409);
  const third={...doc,id:crypto.randomUUID(),url:'https://tools.example/'};
  db.conflict=()=>db.rows.unshift(third);
  const move = {op:'move',id:doc.id,before:other.id};
  assert.deepEqual((await post(move))[1].sites,[third,{...grouped,pinned:true},other]);
  assert.ok((await post(move))[1].unchanged);
  assert.equal((await post({...move,before:crypto.randomUUID()}))[0],409);
  assert.equal((await post({...move,before:null}))[1].sites.at(-1).id,doc.id);
});

test('library limits fields, separates responses, and checks each version including removals', async t=>{
  const db=fixture(t), session=await login();
  const sync=(...changes)=>call('library',{changes},session);
  const key='issues/2026-12-16/#item-b56d6877563cbbc3';
  const news={key,previous:null,meta:{added:'2026-12-17',note:'试用\n一',tags:'标签'}};
  const project={key:'developers/#saved:317',previous:null,meta:{stage:'等待成熟',watchFor:'Metal'}};
  db.rows=[doc];
  assert.deepEqual((await call('library',null,session))[1],{entries:[]});
  for (const bad of [{...news,key:'#theme'}, {...news,meta:{unknown:true}}, {...news,meta:{note:'a'.repeat(10001)}},
                     {...news,meta:{stage:'unsafe'}}, {...news,meta:null}, null]) {
    assert.equal((await sync(bad))[0],400);
  }
  assert.equal((await sync(news,news))[0],400);
  assert.equal(db.writes,0);
  const [,first]=await sync(news,project);
  assert.equal(first.entries.length,2);
  assert.ok(!first.sites);
  assert.ok((await sync(news))[1].unchanged);
  const earlier=first.entries[0].rev;
  const updated={...news,previous:earlier,meta:{note:'修改'}};
  const [,second]=await sync(updated);
  assert.notEqual(second.entries[0].rev,earlier);
  assert.equal((await sync({...updated,meta:null}))[0],409);
  assert.equal((await sync({...updated,meta:{note:'另一台'}}))[0],409);
  assert.deepEqual((await call('bookmarks',{op:'add',...other},session))[1],{sites:[other,doc]});
  assert.deepEqual(db.library,second.entries);
  const removed=(await sync({...updated,meta:null,previous:second.entries[0].rev}))[1].entries;
  assert.equal(removed.filter(row=>row.meta).length,1);
  assert.equal(removed[0].meta,null);
  assert.equal((await sync(news))[0],409);
  assert.equal(db.writes,4);
  db.library=[{...first.entries[0],extra:true}];
  assert.equal((await call('bookmarks',{op:'remove',id:doc.id},session))[0],409);
});
