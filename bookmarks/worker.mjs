// GitHub App user authorization, scoped to one owner and one private JSON file.
// A short-lived sealed session avoids third-party cookies on GitHub Pages.
const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', {fatal: true});
const maxBytes = 512 * 1024;
const api = 'https://api.github.com';
const path = '/contents/bookmarks.json';

class Failure extends Error {
  constructor(status, code) { super(code); this.status = status; }
}

function required(ok, status = 400, code = 'invalid') {
  if (!ok) throw new Failure(status, code);
}

function encode(bytes) {
  let text = '';
  for (let offset = 0; offset < bytes.length; offset += 8192)
    text += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  return btoa(text);
}
function decode(text) {
  return Uint8Array.from(atob(text), char => char.charCodeAt(0));
}

function config(env) {
  const {SITE_URL: site, BOOKMARK_REPO: repo, OWNER_ID: owner, CLIENT_ID: client, CLIENT_SECRET: secret} = env;
  required(site && repo && owner && client && secret && /^[\w-]+\/[\w.-]+$/.test(repo)
    && !['.', '..'].includes(repo.split('/')[1]) && /^\d+$/.test(owner), 503, 'configuration');
  const root = new URL(site);
  required((root.protocol === 'https:' || (root.protocol === 'http:' && ['localhost','127.0.0.1'].includes(root.hostname)))
    && root.pathname.endsWith('/') && !root.search && !root.hash && !root.username && !root.password, 503, 'configuration');
  return {origin:root.origin, callback:new URL('saved/',root).href, repo, owner, client, secret};
}

async function sessionKey(cfg) {
  const material = await crypto.subtle.importKey('raw', encoder.encode(cfg.secret), 'HKDF', false, ['deriveKey']);
  const salt = encoder.encode([cfg.callback,cfg.client,cfg.owner,cfg.repo].join('|'));
  return crypto.subtle.deriveKey({name:'HKDF', hash:'SHA-256', salt, info:encoder.encode('brief-bookmarks/v1')},
    material, {name:'AES-GCM',length:256}, false, ['encrypt','decrypt']);
}

async function seal(cfg, token, expires) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const bytes = encoder.encode(JSON.stringify({token,expires}));
  const encrypted = await crypto.subtle.encrypt({name:'AES-GCM',iv}, await sessionKey(cfg), bytes);
  return encode(iv) + '.' + encode(new Uint8Array(encrypted));
}

async function unseal(cfg, request) {
  try {
    const header = request.headers.get('Authorization') || '';
    const parts = /^Bearer ([\w+/=]+)\.([\w+/=]+)$/.exec(header);
    if (!parts || header.length > 4096) throw new Error();
    const bytes = await crypto.subtle.decrypt({name:'AES-GCM',iv:decode(parts[1])}, await sessionKey(cfg), decode(parts[2]));
    const data = JSON.parse(decoder.decode(bytes));
    if (data.expires > Date.now() && data.token) return data.token;
  } catch { /* Invalid credentials never reach GitHub. */ }
  throw new Failure(401, 'session');
}

function github(url, options) {
  // Never forward credentials to a redirect target. check() rejects all 3xx responses.
  return fetch(url, {...options, redirect:'manual', signal:AbortSignal.timeout(10000), headers:{
    'User-Agent':'ai-daily-brief-bookmarks', 'Accept':'application/json',
    ...options.headers
  }});
}

function check(response) {
  if (response.ok) return;
  if (response.status === 401) throw new Failure(401,'session');
  if (response.status === 429 || response.headers.get('x-ratelimit-remaining') === '0')
    throw new Failure(429,'limit');
  if ([403,404].includes(response.status)) throw new Failure(403,'repository');
  throw new Failure(502,'github');
}

function requestGitHub(token, endpoint, body) {
  const options = {headers:{Authorization:'Bearer ' + token}};
  if (body) {
    options.method = 'PUT';
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  return github(api + endpoint, options);
}

async function authorize(cfg, {code,verifier}) {
  required(typeof code === 'string' && /^[\w-]{1,256}$/.test(code)
    && typeof verifier === 'string' && /^[\w-]{43}$/.test(verifier));
  const response = await github('https://github.com/login/oauth/access_token', {
    method:'POST', body:new URLSearchParams({client_id:cfg.client,client_secret:cfg.secret,
      redirect_uri:cfg.callback,code,code_verifier:verifier})
  });
  check(response);
  const {access_token:token,expires_in:seconds} = await response.json();
  required(typeof token === 'string' && token,401,'authorization');
  const identity = await requestGitHub(token,'/user');
  check(identity);
  required(String((await identity.json()).id) === cfg.owner,403,'owner');
  const expires = Date.now() + 1000 * Math.min(Number(seconds) || 28800,28800);
  return {session:await seal(cfg,token,expires),expires};
}

function validId(value) {
  return typeof value === 'string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(value);
}

function validSite(site) {
  if (!site || typeof site.url !== 'string' || site.url.length > 4096
    || typeof site.name !== 'string' || !site.name.trim() || site.name.length > 120
    || !validId(site.id) || /[\u0000-\u001f\u007f]/.test(site.name+site.url)) return false;
  try {
    const url = new URL(site.url);
    return ['https:','http:'].includes(url.protocol) && !url.username && !url.password && url.href === site.url;
  } catch { return false; }
}

async function readFile(token, repo) {
  const response = await requestGitHub(token,repo+path);
  if (response.status === 404) {
    // Only an explicitly empty private repo may start without a file.
    const branches = await requestGitHub(token,repo+'/branches?per_page=1');
    check(branches);
    const list = await branches.json();
    required(Array.isArray(list) && !list.length,409,'missing');
    return {sites:[]};
  }
  check(response);
  try {
    const file = await response.json();
    if (file.type !== 'file' || !file.sha || file.encoding !== 'base64' || file.size > maxBytes) throw new Error();
    const data = JSON.parse(decoder.decode(decode(file.content)));
    const {version,sites} = data;
    if (version !== 1 || Object.keys(data).length !== 2 || !Array.isArray(sites)
      || !sites.every(site=>validSite(site) && Object.keys(site).length === 3)
      || new Set(sites.map(s=>s.id)).size !== sites.length
      || new Set(sites.map(s=>s.url)).size !== sites.length) throw new Error();
    return {sites,sha:file.sha};
  } catch { throw new Failure(409,'damaged'); }
}

async function bookmarks(cfg, token, action) {
  const repo = '/repos/' + cfg.repo;
  const response = await requestGitHub(token,repo);
  check(response);
  const metadata = await response.json();
  required(metadata.private === true && String(metadata.owner?.id) === cfg.owner
    && metadata.full_name?.toLowerCase() === cfg.repo.toLowerCase()
    && !metadata.archived && metadata.permissions?.push !== false,403,'repository');
  // Replay one operation against the current revision. Never accept a client snapshot.
  for (let attempt=0; attempt<3; attempt++) {
    const {sites,sha} = await readFile(token,repo);
    if (!action) return {sites};
    if (action.op === 'add') {
      const {id,url,name} = action;
      if (sites.some(s=>s.url===url)) return {sites,unchanged:true};
      required(!sites.some(s=>s.id===id),409,'conflict');
      sites.unshift({id,url,name});
    } else {
      const index = sites.findIndex(s=>s.id===action.id);
      if (index<0) return {sites,unchanged:true};
      sites.splice(index,1);
    }
    const bytes = encoder.encode(JSON.stringify({version:1,sites},null,2)+'\n');
    required(bytes.length<=maxBytes,413,'full');
    const written = await requestGitHub(token,repo+path,{
      message:action.op==='add' ? '添加常用网站' : '移除常用网站', sha, content:encode(bytes)
    });
    if (written.status===409 || (!sha && written.status===422)) continue;
    check(written);
    return {sites};
  }
  throw new Failure(409,'conflict');
}

async function payload(request) {
  required(request.headers.get('Content-Type')?.split(';')[0] === 'application/json');
  required(Number(request.headers.get('Content-Length')) <= 16384);
  const body = await request.text();
  required(body.length <= 16384);
  try {
    const data = JSON.parse(body);
    if (data && typeof data === 'object' && !Array.isArray(data)) return data;
  } catch { /* malformed request */ }
  throw new Failure(400,'invalid');
}

export default {
  async fetch(request,env) {
    const headers = new Headers({'Cache-Control':'no-store','Referrer-Policy':'no-referrer',
      'Vary':'Origin','X-Content-Type-Options':'nosniff'});
    const json = (data,status=200) => Response.json(data,{status,headers});
    try {
      const cfg = config(env);
      const {pathname,searchParams} = new URL(request.url);
      const method = request.method;
      if (method==='GET' && pathname==='/connect') {
        const state=searchParams.get('state'), challenge=searchParams.get('challenge');
        required([state,challenge].every(s=>s && /^[\w-]{43}$/.test(s)));
        const params = new URLSearchParams({client_id:cfg.client,redirect_uri:cfg.callback,
          state,code_challenge:challenge,code_challenge_method:'S256',allow_signup:'false'});
        headers.set('Location','https://github.com/login/oauth/authorize?'+params);
        return new Response(null,{status:302,headers});
      }
      required(request.headers.get('Origin')===cfg.origin,403,'origin');
      headers.set('Access-Control-Allow-Origin',cfg.origin);
      if (method==='OPTIONS') {
        headers.set('Access-Control-Allow-Methods','GET, POST');
        headers.set('Access-Control-Allow-Headers','Authorization, Content-Type');
        return new Response(null,{status:204,headers});
      }
      if (method==='POST' && pathname==='/session') return json(await authorize(cfg,await payload(request)));
      const token = await unseal(cfg,request);
      if (method==='POST' && pathname==='/disconnect') {
        const result = await github(api+'/applications/'+encodeURIComponent(cfg.client)+'/token',{
          method:'DELETE',headers:{Authorization:'Basic '+btoa(cfg.client+':'+cfg.secret),'Content-Type':'application/json'},
          body:JSON.stringify({access_token:token})
        });
        check(result);
        return json({ok:true});
      }
      required(pathname==='/bookmarks' && (method==='GET' || method==='POST'),404,'route');
      let action;
      if (method==='POST') {
        action = await payload(request);
        required(action.op==='add' ? validSite(action) :
          action.op==='remove' && validId(action.id));
      }
      return json(await bookmarks(cfg,token,action));
    } catch (error) {
      return error instanceof Failure ? json({error:error.message},error.status) : json({error:'unavailable'},502);
    }
  }
};
