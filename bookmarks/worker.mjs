// GitHub App user authorization, scoped to one owner and fixed private files.
// Access and opt-in renewal grants have different purposes and absolute deadlines.
const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', {fatal: true, ignoreBOM: false});
const maxBytes = 512 * 1024;
const api = 'https://api.github.com';
const path = '/contents/bookmarks.json';
const progressPath = '/contents/reading-progress.json';
const preferencesPath = '/contents/reader-preferences.json';
const resumePath = '/contents/reader-resume.json';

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

const rememberMs = 30 * 86400000;
async function seal(cfg, token, expires, purpose='access') {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const bytes = encoder.encode(JSON.stringify({token,expires,purpose}));
  const encrypted = await crypto.subtle.encrypt({name:'AES-GCM',iv}, await sessionKey(cfg), bytes);
  return encode(iv) + '.' + encode(new Uint8Array(encrypted));
}

async function unseal(cfg, request, purpose='access') {
  try {
    const header = request.headers.get('Authorization') || '';
    const parts = /^Bearer ([\w+/=]+)\.([\w+/=]+)$/.exec(header);
    if (!parts || header.length > 4096) throw new Error();
    const bytes = await crypto.subtle.decrypt({name:'AES-GCM',iv:decode(parts[1])}, await sessionKey(cfg), decode(parts[2]));
    const data = JSON.parse(decoder.decode(bytes));
    // Legacy access tickets did not contain a purpose.
    if ((data.purpose ?? 'access') === purpose && data.expires > Date.now() && data.token) return data;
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

async function exchange(cfg, fields, deadline=0) {
  const response = await github('https://github.com/login/oauth/access_token', {
    method:'POST', body:new URLSearchParams({client_id:cfg.client,client_secret:cfg.secret,...fields})
  });
  check(response);
  const {access_token:token,expires_in:seconds,refresh_token:renew,refresh_token_expires_in:renewSeconds} = await response.json();
  required(typeof token === 'string' && token,401,fields.refresh_token ? 'session' : 'authorization');
  const identity = await requestGitHub(token,'/user');
  check(identity);
  required(String((await identity.json()).id) === cfg.owner,403,'owner');
  const now = Date.now();
  const expires = Math.min(deadline || Infinity, now + 1000 * Math.min(Number(seconds) || 28800,28800));
  required(expires > now,401,'session');
  const result = {session:await seal(cfg,token,expires),expires};
  if (deadline && typeof renew === 'string' && renew && Number(renewSeconds)>0) {
    result.until = Math.min(deadline, now + 1000 * Number(renewSeconds));
    result.renewal = await seal(cfg,renew,result.until,'renew');
  }
  return result;
}

function authorize(cfg, {code,verifier,remember}) {
  required(typeof code === 'string' && /^[\w-]{1,256}$/.test(code)
    && typeof verifier === 'string' && /^[\w-]{43}$/.test(verifier));
  return exchange(cfg,{redirect_uri:cfg.callback,code,code_verifier:verifier},
    remember===true ? Date.now()+rememberMs : 0);
}

function validId(value) {
  return typeof value === 'string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(value);
}

function validSite(site) {
  if (!site || typeof site.url !== 'string' || site.url.length > 4096
    || typeof site.name !== 'string' || !site.name.trim() || site.name.length > 120
    || (site.group !== undefined && (typeof site.group !== 'string' || site.group.length > 32 || site.group.trim() !== site.group))
    || (site.pinned !== undefined && typeof site.pinned !== 'boolean')
    || !validId(site.id) || /[\u0000-\u001f\u007f]/.test(site.name+site.url+(site.group||''))) return false;
  try {
    const url = new URL(site.url);
    return ['https:','http:'].includes(url.protocol) && !url.username && !url.password && url.href === site.url;
  } catch { return false; }
}

function cleanSite({id,url,name,group,pinned}) {
  return {id,url,name,...(group ? {group} : {}),...(pinned ? {pinned:true} : {})};
}

function validAction(action) {
  if (!validId(action.id)) return false;
  switch (action.op) {
    case 'add': return validSite(action);
    case 'edit': return validSite(action) && validSite(action.previous) && action.previous.id === action.id;
    case 'remove': return true;
    case 'pin': return typeof action.pinned === 'boolean';
    case 'move': return action.id !== action.before && (action.before === null || validId(action.before));
    default: return false;
  }
}

function changeSite(sites, action) {
  const index = sites.findIndex(s=>s.id === action.id);
  if (action.op === 'add') {
    if (sites.some(s=>s.url===action.url)) return false;
    required(index<0,409,'conflict');
    sites.unshift(cleanSite(action));
    return true;
  }
  if (action.op === 'remove') {
    if (index<0) return false;
    sites.splice(index,1);
    return true;
  }
  required(index>=0,409,'conflict');
  const original = sites[index];
  if (action.op === 'move') {
    const target = action.before===null ? sites.length : sites.findIndex(s=>s.id===action.before);
    required(target>=0,409,'conflict');
    if (target===index+1) return false;
    sites.splice(index,1);
    sites.splice(target>index ? target-1 : target,0,original);
  } else {
    const next = cleanSite(action.op==='pin' ? {...original,pinned:action.pinned} : action);
    const same = site => JSON.stringify(cleanSite(original)) === JSON.stringify(cleanSite(site));
    if (same(next)) return false;
    if (action.op==='edit') {
      required(same(action.previous),409,'conflict');
      required(!sites.some(s=>s.id!==next.id && s.url===next.url),409,'duplicate');
    }
    sites[index] = next;
  }
  return true;
}

// Only explicit saves and their annotations can be synchronized. No arbitrary
// storage keys, watch history, preferences, cookies or additional paths.
const recordKey = value => typeof value === 'string' &&
  /^(?:issues\/\d{4}-\d\d-\d\d\/#item-[a-f0-9]{16}|developers\/#saved:\d{1,20}|references\/[a-f0-9]{18})$/.test(value);
const stages = ['','稍后阅读','准备尝试','已经验证','想试试','正在体验','已经在用','等待成熟','暂不考虑'];
const keysOnly = (obj,keys) => obj && typeof obj==='object' && !Array.isArray(obj)
  && Object.keys(obj).every(k=>keys.includes(k));

function validMeta(meta) {
  const limits = {note:10000,tags:250,watchFor:100};
  const timestamp = ['time','seenAt','watchFrom'];
  const date = ['seen','added'];
  return keysOnly(meta,[...Object.keys(limits),...timestamp,...date,'stage'])
    && Object.entries(meta).every(([k,v])=>{
      if (timestamp.includes(k)) return Number.isSafeInteger(v) && v>=0 && v<8640000000000000;
      if (typeof v!=='string') return false;
      if (date.includes(k)) return /^\d{4}-\d\d-\d\d$/.test(v);
      if (k==='stage') return stages.includes(v);
      return v.length<=limits[k];
    });
}

function validLibrary(entries) {
  return Array.isArray(entries) && entries.every(entry=>keysOnly(entry,['key','rev','meta']) &&
    recordKey(entry.key) && validId(entry.rev) && (entry.meta===null || validMeta(entry.meta)))
    && new Set(entries.map(entry=>entry.key)).size===entries.length;
}

function validChanges(changes) {
  return Array.isArray(changes) && changes.length>0 && changes.length<=50
    && new Set(changes.map(c=>c?.key)).size===changes.length
    && changes.every(c=>keysOnly(c,['key','previous','meta']) && recordKey(c.key)
      && (c.previous===null || validId(c.previous)) && (c.meta===null ? !!c.previous : validMeta(c.meta)));
}

function changeLibrary(entries,changes) {
  let edited = false;
  for (const {key,previous,meta} of changes) {
    const i = entries.findIndex(row=>row.key===key);
    const current = entries[i];
    if (JSON.stringify(current?.meta ?? null)===JSON.stringify(meta)) continue;
    required((current?.rev ?? null)===previous,409,'conflict');
    // A confirmed deletion must be distinguishable from missing data on a new
    // device or a restored backup. The tombstone contains no annotations.
    entries.splice(i<0 ? entries.length : i, i<0 ? 0 : 1, {key,rev:crypto.randomUUID(),meta});
    edited = true;
  }
  return edited;
}

async function readFile(token, repo) {
  const response = await requestGitHub(token,repo+path);
  if (response.status === 404) {
    // Only an explicitly empty private repo may start without a file.
    const branches = await requestGitHub(token,repo+'/branches?per_page=1');
    check(branches);
    const list = await branches.json();
    required(Array.isArray(list) && !list.length,409,'missing');
    return {sites:[],entries:[]};
  }
  check(response);
  try {
    const file = await response.json();
    if (file.type !== 'file' || !file.sha || file.encoding !== 'base64' || file.size > maxBytes) throw new Error();
    const data = JSON.parse(decoder.decode(decode(file.content)));
    const {version,sites,library:entries=[]} = data;
    if (version !== 1 || !keysOnly(data,['version','sites','library']) || !validLibrary(entries) || !Array.isArray(sites)
      || !sites.every(site=>validSite(site) && keysOnly(site,['id','name','url','group','pinned']))
      || new Set(sites.map(s=>s.id)).size !== sites.length
      || new Set(sites.map(s=>s.url)).size !== sites.length) throw new Error();
    return {sites,entries,sha:file.sha};
  } catch { throw new Failure(409,'damaged'); }
}

async function privateRepo(cfg,token) {
  const repo = '/repos/' + cfg.repo;
  const response = await requestGitHub(token,repo);
  check(response);
  const metadata = await response.json();
  required(metadata.private === true && String(metadata.owner?.id) === cfg.owner
    && metadata.full_name?.toLowerCase() === cfg.repo.toLowerCase()
    && !metadata.archived && metadata.permissions?.push !== false,403,'repository');
  return repo;
}

// A row contains only [item, state, modification time]. A null state restores
// the item's default after an undo. Zero time denotes pre-sync browser data.
const dayPattern = /^\d{4}-\d\d-\d\d$/;
const newsPattern = /^(?:issues\/\d{4}-\d\d-\d\d\/item-[a-f0-9]{16}\/|references\/[a-f0-9]{18})$/;
const stamp = n => Number.isSafeInteger(n) && n>=0 && n<8640000000000000;
function validProgress(rows,latest=Infinity) {
  return Array.isArray(rows) && rows.every(row=>{
    if (!Array.isArray(row) || row.length!==3) return false;
    const [key,value,at]=row;
    if (typeof key!=='string' || !stamp(at) || at>latest) return false;
    if (newsPattern.test(key)) return value===null || typeof value==='boolean';
    if (/^p:\d{1,20}$/.test(key)) return value===null || stamp(value);
    return key==='through' && (value===null || (Array.isArray(value) && value.length===2 &&
      typeof value[0]==='string' && dayPattern.test(value[0]) && stamp(value[1])));
  }) && new Set(rows.map(r=>r[0])).size===rows.length;
}

function mergeProgress(rows,changes) {
  const byKey=new Map(rows.map(row=>[row[0],row]));
  for (const row of changes) {
    const [key,value,at]=row, prior=byKey.get(key);
    if (prior) {
      if (prior[2]>at) continue;
      if (prior[2]===at) {
        // Legacy browsers have no edit clocks. Merge their positive reads.
        // Once synchronized, an exact tie favors an explicit unread.
        if (!at && (key==='through' ? prior[1]?.[0]>=value?.[0] : prior[1]>=value)) continue;
        if (at && (!prior[1] || value)) continue;
      }
      // Reading an older issue must not roll back a later project version.
      if (key.startsWith('p:') && value && prior[1]>value) continue;
    }
    byKey.set(key,row);
  }
  const through=byKey.get('through');
  if (through?.[1] && through[2]) {
    // A whole-edition mark clears older exceptions, including ones this
    // device has never seen. Later unread edits still take precedence.
    for (const [key,value,at] of byKey.values()) {
      if (value!==null && at<=through[2] && key.startsWith('issues/') && key.slice(7,17)<=through[1][0])
        byKey.set(key,[key,null,through[2]]);
    }
  }
  return [...byKey.values()];
}

// These are typed changes to known settings, never a storage dump or a client-selected path.
const interest=/^(desktop|coding|game|models|creative|graphics|ml|tools|infra)$/;
const itemKey=/^(?:issues\/\d{4}-\d\d-\d\d\/#item-[a-f0-9]{16}|developers\/#saved:\d{1,20}|references\/[a-f0-9]{18})$/;
const choices={
  job:['automate','build','research','create','local','connect','compare','engine','infra'],
  view:['classic','dense'], mode:['full','quick','impact'], size:['large','larger'], learn:[true,false]
};
const day=d=>typeof d==='string' && dayPattern.test(d) && Number.isFinite(Date.parse(d)) &&
  new Date(d).toISOString().slice(0,10)===d;
function validPreference(key,value) {
  if (Object.hasOwn(choices,key)) return value===null || choices[key].includes(value);
  const type=key.split(':',1)[0], name=key.slice(type.length+1);
  if (type==='topic') return interest.test(name) && (value===null || (Array.isArray(value) &&
    value.length===2 && ['follow','less','mute'].includes(value[0]) &&
    (value[0]==='mute'?day(value[1]):value[1]==='')));
  if (type==='follow') {
    const [kind,...parts]=name.split(':'), term=parts.join(':');
    return ['关键词','模型','公司','GitHub 仓库'].includes(kind) && term.length>0 && term.length<=180 &&
      term===term.trim() && !/[\x00-\x1f<>]|:\/\//u.test(term) &&
      (kind!=='GitHub 仓库' || /^[a-z\d][a-z\d-]{0,38}\/[\w.-]{1,100}$/i.test(term)) &&
      (value===null || value===true || kind==='GitHub 仓库' && typeof value==='string' && /^\d{1,20}$/.test(value));
  }
  if (type==='shown') return day(name) && (value===null || (Array.isArray(value) && value.length<=48 &&
    value.every(k=>typeof k==='string' && (/^repo-\d{1,20}$/.test(k) || itemKey.test(k)))));
  return ['hidden','helpful','trial'].includes(type) && itemKey.test(name) &&
    (value===null || type==='hidden' && value===true || day(value));
}
function validPreferences(rows,latest=Infinity) {
  return Array.isArray(rows) && rows.length<=4096 && rows.every(row=>Array.isArray(row) && row.length===3 &&
    typeof row[0]==='string' && row[0].length<=220 && validPreference(row[0],row[1]) &&
    stamp(row[2]) && row[2]<=latest) && new Set(rows.map(r=>r[0])).size===rows.length;
}
function mergePreferences(entries,changes) {
  const byKey=new Map(entries.map(row=>[row[0],row]));
  for (const [key,value,at] of changes) {
    const prior=byKey.get(key);
    if (key.startsWith('shown:') && prior?.[1] && value) {
      const ids=[...new Set([...prior[1],...value])].slice(-48);
      byKey.set(key,[key,ids,Math.max(prior[2],at)]);
    } else if (!prior || prior[2]<at || (at && prior[2]===at && value===null)) {
      byKey.set(key,[key,value,at]);
    }
  }
  const history=[...byKey.keys()].filter(k=>k.startsWith('shown:')).sort().slice(0,-7);
  for (const key of history) byKey.delete(key);
  return [...byKey.values()];
}
// Keep the newest landmark for each of three different items, newest first.
function validResume(rows,latest=Infinity) {
  return Array.isArray(rows) && rows.length<=3 && rows.every(row=>validPoint(row,latest));
}
function validPoint(row,latest) {
  if (!Array.isArray(row) || row.length!==3 || row[0]!=='position' ||
      !stamp(row[2]) || !row[2] || row[2]>latest) return false;
  const v=row[1];
  return keysOnly(v,['key','device','panel','range','scope','onlyUnread','baseline','queue']) &&
    recordKey(v.key) && ['phone','desktop'].includes(v.device) &&
    ['start','update','links','impact','media','limits'].includes(v.panel) &&
    ['3','7','since'].includes(v.range) && typeof v.onlyUnread==='boolean' &&
    ['all','news','flash','project','saved'].includes(v.scope) &&
    (!('queue' in v) || (v.scope!=='saved' && Array.isArray(v.queue) && v.queue.length<=480 &&
      v.queue.includes(v.key) && v.queue.every(recordKey) && new Set(v.queue).size===v.queue.length)) &&
    Array.isArray(v.baseline) && v.baseline.length<=480 &&
    v.baseline.every(x=>typeof x==='string' && (recordKey(x) ||
      /^repo-\d{1,20}@\d{4}-\d\d-\d\d(?:T\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d))?$/.test(x)));
}
function mergeResume(prior,changes) {
  const recent=new Map();
  for (const row of [...prior,...changes].sort((a,b)=>b[2]-a[2])) {
    if (!recent.has(row[1].key)) recent.set(row[1].key,row);
    if (recent.size===3) break;
  }
  return [...recent.values()].map((r,i)=>i ? ['position',{...r[1],baseline:[]},r[2]] : r);
}
const files={
  '/progress':[progressPath,validProgress,mergeProgress,'同步新闻和项目阅读进度'],
  '/preferences':[preferencesPath,validPreferences,mergePreferences,'同步关注和阅读偏好'],
  '/resume':[resumePath,validResume,mergeResume,'更新速读位置']
};
async function syncFile(repo,token,changes,[filePath,valid,merge,message]) {
  for (let attempt=0;attempt<3;attempt++) {
    const response=await requestGitHub(token,repo+filePath);
    let sha,entries=[];
    if (response.status!==404) {
      check(response);
      try {
        const file=await response.json();
        if (file.type!=='file' || !file.sha || file.encoding!=='base64' || file.size>maxBytes) throw new Error();
        const bytes=decode(file.content);
        if (bytes.length>maxBytes) throw new Error();
        const data=JSON.parse(decoder.decode(bytes));
        if (!keysOnly(data,['version','entries']) || data.version!==1 || !valid(data.entries)) throw new Error();
        sha=file.sha;
        entries=data.entries;
      } catch { throw new Failure(409,'damaged'); }
    }
    if (!changes) return {entries};
    const next=merge(entries,changes);
    required(valid(next),413,'full');
    if (JSON.stringify(next)===JSON.stringify(entries)) return {entries,unchanged:true};
    const bytes=encoder.encode(JSON.stringify({version:1,entries:next})+'\n');
    required(bytes.length<=maxBytes,413,'full');
    if (!sha) {
      // If sync is the very first write to an empty repository, keep
      // the bookmark service's missing-file protection intact.
      const branches=await requestGitHub(token,repo+'/branches?per_page=1');
      check(branches);
      const list=await branches.json();
      required(Array.isArray(list),502,'github');
      if (!list.length) {
        const init=await requestGitHub(token,repo+path,{message:'初始化常用网站',content:encode(encoder.encode('{"version":1,"sites":[]}\n'))});
        if ([409,422].includes(init.status)) continue;
        check(init);
      }
    }
    const written=await requestGitHub(token,repo+filePath,{
      message,sha,content:encode(bytes)
    });
    if (written.status===409 || (!sha && written.status===422)) continue;
    check(written);
    return {entries:next};
  }
  throw new Failure(409,'conflict');
}

async function bookmarks(repo, token, action, library) {
  // Replay one operation against the current revision. Never accept a client snapshot.
  for (let attempt=0; attempt<3; attempt++) {
    const {sites,entries,sha} = await readFile(token,repo);
    const result = library ? {entries} : {sites};
    if (!action) return result;
    if (!(library ? changeLibrary(entries,action.changes) : changeSite(sites,action)))
      return {...result,unchanged:true};
    const bytes = encoder.encode(JSON.stringify({version:1,sites,...(entries.length ? {library:entries} : {})},null,2)+'\n');
    required(bytes.length<=maxBytes,413,'full');
    const written = await requestGitHub(token,repo+path,{
      message:library ? '同步阅读收藏与笔记' : '更新常用网站', sha, content:encode(bytes)
    });
    if (written.status===409 || (!sha && written.status===422)) continue;
    check(written);
    return result;
  }
  throw new Failure(409,'conflict');
}

async function payload(request,limit=16384) {
  required(request.headers.get('Content-Type')?.split(';')[0] === 'application/json');
  required(Number(request.headers.get('Content-Length')) <= limit);
  const body = await request.text();
  required(encoder.encode(body).length <= limit);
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
    const json = (data,status=200) => {
      // Older open tabs reject unfamiliar entries. Keep them in storage on every write.
      if (data.entries && request.headers.get('Accept')!=='application/vnd.ai-brief.v2+json') {
        data={...data,entries:data.entries.filter(row=>!(row.key ?? row[0]).startsWith('references/'))};
      }
      return Response.json(data,{status,headers});
    };
    try {
      const cfg = config(env);
      const {pathname,searchParams} = new URL(request.url);
      const method = request.method;
      if (method==='GET' && pathname==='/connect') {
        const state=searchParams.get('state'), challenge=searchParams.get('challenge');
        required([state,challenge].every(s=>s && /^[\w-]{43}$/.test(s)));
        const params = new URLSearchParams({client_id:cfg.client,redirect_uri:cfg.callback,
          state,code_challenge:challenge,code_challenge_method:'S256',allow_signup:'false'});
        if (searchParams.get('remember')==='1') params.set('scope','offline_access');
        headers.set('Location','https://github.com/login/oauth/authorize?'+params);
        return new Response(null,{status:302,headers});
      }
      required(request.headers.get('Origin')===cfg.origin,403,'origin');
      headers.set('Access-Control-Allow-Origin',cfg.origin);
      if (pathname==='/resume') headers.set('X-Brief-Resume','3');
      if (method==='OPTIONS') {
        headers.set('Access-Control-Allow-Methods','GET, POST');
        headers.set('Access-Control-Allow-Headers','Authorization, Content-Type');
        return new Response(null,{status:204,headers});
      }
      if (method==='POST' && pathname==='/session') return json(await authorize(cfg,await payload(request)));
      if (method==='POST' && pathname==='/refresh') {
        const grant = await unseal(cfg,request,'renew');
        return json(await exchange(cfg,{grant_type:'refresh_token',refresh_token:grant.token},grant.expires));
      }
      const {token} = await unseal(cfg,request);
      if (method==='POST' && pathname==='/disconnect') {
        const result = await github(api+'/applications/'+encodeURIComponent(cfg.client)+'/token',{
          method:'DELETE',headers:{Authorization:'Basic '+btoa(cfg.client+':'+cfg.secret),'Content-Type':'application/json'},
          body:JSON.stringify({access_token:token})
        });
        check(result);
        return json({ok:true});
      }
      if (Object.hasOwn(files,pathname) && (method==='GET' || method==='POST')) {
        const spec=files[pathname];
        let changes;
        if (method==='POST') {
          const body=await payload(request,32768);
          changes=body.changes;
          required(keysOnly(body,['changes']) && Array.isArray(changes) && changes.length>0 &&
            changes.length<=200 && spec[1](changes,Date.now()+300000));
        }
        return json(await syncFile(await privateRepo(cfg,token),token,changes,spec));
      }
      const library = pathname==='/library';
      required((library || pathname==='/bookmarks') && (method==='GET' || method==='POST'),404,'route');
      let action;
      if (method==='POST') {
        action = await payload(request,library ? 98304 : 24576);
        required(library ? validChanges(action.changes) : validAction(action));
      }
      return json(await bookmarks(await privateRepo(cfg,token),token,action,library));
    } catch (error) {
      return error instanceof Failure ? json({error:error.message},error.status) : json({error:'unavailable'},502);
    }
  }
};
