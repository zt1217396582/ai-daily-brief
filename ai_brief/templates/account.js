// Optional GitHub connection. Only the Worker sees GitHub tokens. Durable grants
// are encrypted again with a non-exportable key stored in this browser's IndexedDB.
(() => {
  'use strict';
  const service = document.currentScript.dataset.endpoint;
  if (!service || window.briefAccount) return;
  const prefix = 'brief.web.' + service + '.';
  const login = prefix+'login', key = prefix+'session', device = prefix+'device', logout = prefix+'logout';
  const fail = code => { throw new Error(code); };
  const signal = (name,detail) => window.dispatchEvent(new CustomEvent('brief:'+name,{detail}));
  let ticket, persistent=false, timer, authError='', epoch=0, sites=null, reading;
  const local = name => { try { return localStorage.getItem(name); } catch { return null; } };
  const encoded = bytes => btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
  const nonce = () => encoded(crypto.getRandomValues(new Uint8Array(32)));
  const lock = fn => navigator.locks ? navigator.locks.request(prefix+'auth',fn) : fn();
  const canRemember = () => {
    try { return !!(window.indexedDB && navigator.locks && crypto.subtle && window.localStorage); }
    catch { return false; }
  };
  function database(mode,op) {
    return new Promise((resolve,reject)=>{
      const request = indexedDB.open(prefix+'vault',1);
      request.onupgradeneeded = () => request.result.createObjectStore('login');
      request.onerror = request.onblocked = () => reject(new Error('storage'));
      request.onsuccess = () => {
        const db=request.result;
        try {
          const tx=db.transaction('login',mode);
          const cmd=op(tx.objectStore('login'));
          tx.oncomplete=()=>resolve(cmd.result);
          tx.onabort=()=>reject(new Error('storage'));
        } catch (error) { reject(error); }
        finally { db.close(); }
      };
    });
  }
  async function saveDevice(grant) {
    const secret=await crypto.subtle.generateKey({name:'AES-GCM',length:256},false,['encrypt','decrypt']);
    const iv=crypto.getRandomValues(new Uint8Array(12));
    const raw=new TextEncoder().encode(JSON.stringify(grant));
    const bytes=await crypto.subtle.encrypt({name:'AES-GCM',iv},secret,raw);
    const generation=crypto.randomUUID();
    await database('readwrite',store=>store.put({secret,iv,bytes,generation},'current'));
    localStorage.setItem(device,generation);
    sessionStorage.removeItem(key);
    persistent=true;
  }
  async function readDevice() {
    if (!local(device) || !canRemember()) return;
    const value=await database('readonly',store=>store.get('current'));
    if (!value || value.generation!==local(device)) return;
    const raw=await crypto.subtle.decrypt({name:'AES-GCM',iv:value.iv},value.secret,value.bytes);
    return JSON.parse(new TextDecoder().decode(raw));
  }
  async function clearDevice() {
    if (!local(device)) return;
    try { localStorage.removeItem(device); } catch {}
    await database('readwrite',store=>store.clear()).catch(()=>{});
  }
  async function http(route,data,credential) {
    const headers={Accept:'application/vnd.ai-brief.v2+json'};
    if (credential) headers.Authorization='Bearer '+credential;
    if (data) headers['Content-Type']='application/json';
    const response=await fetch(service+route,{
      method:data ? 'POST' : 'GET', body:data ? JSON.stringify(data) : undefined, headers,
      credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',
      keepalive:['/progress','/preferences','/resume'].includes(route) && !!data,
      signal:AbortSignal.timeout(30000)
    });
    const result=await response.json();
    if (!response.ok) fail(result.error || 'unavailable');
    return result;
  }
  function forget(reason='') {
    epoch++;
    clearTimeout(timer);
    ticket=sites=reading=null;
    persistent=false;
    authError=reason;
    try { sessionStorage.removeItem(key); sessionStorage.removeItem(login); } catch {}
    signal('account');
    signal('sites',null);
  }
  async function accept(grant,remember) {
    if (!grant?.session || !Number.isFinite(grant.expires) || grant.expires<=Date.now()) fail('session');
    if (remember && grant.renewal && grant.until>Date.now() && canRemember()) {
      try { await saveDevice(grant); return grant; } catch { /* Fall back to tab-only. */ }
    }
    await clearDevice();
    persistent=false;
    const short={session:grant.session,expires:grant.expires};
    sessionStorage.setItem(key,JSON.stringify(short));
    if (remember) authError='temporary';
    return short;
  }
  function watch() {
    clearTimeout(timer);
    if (!ticket) return;
    timer=setTimeout(()=>{
      if (!persistent || Date.now()>=ticket.until) {
        forget('session');
        if (local(device)) lock(async()=>{
          if ((await readDevice())?.until<=Date.now()) await clearDevice();
        }).catch(()=>{});
      } else {
        // Don't keep a connection alive for a hidden tab.
        sites=null;
        signal('sites',null);
        if (!document.hidden) restore();
      }
    },Math.max(20,ticket.expires-Date.now()+10));
  }
  async function current() {
    if (persistent) ticket=await readDevice();
    if (!ticket?.session || !Number.isFinite(ticket.expires)) fail('session');
    if (ticket.expires<=Date.now()+30000 && persistent && ticket.until>Date.now()+30000) {
      const result=await http('/refresh',{},ticket.renewal);
      ticket=await accept(result,true);
    }
    if (ticket.expires<=Date.now()) fail('session');
    watch();
    return ticket.session;
  }
  async function rejected(error,used) {
    const code=error.message;
    if (!['session','owner','repository'].includes(code)) throw error;
    await lock(async()=>{
      if (persistent && used && local(device)) {
        const latest=await readDevice();
        if (latest && latest.session!==used) return;
      }
      if (persistent) await clearDevice();
      forget(code);
    });
    throw error;
  }
  async function request(route,data) {
    const checkpoint=epoch;
    let credential;
    try {
      credential=await lock(current);
      if (checkpoint!==epoch) fail('cancelled');
      const result=await http(route,data,credential);
      if (checkpoint!==epoch) fail('cancelled');
      return result;
    } catch (error) {
      if (checkpoint!==epoch) fail('cancelled');
      return rejected(error,credential);
    }
  }
  function websites(force=false) {
    if (sites && !force) return Promise.resolve(sites);
    if (!reading) {
      const pending=request('/bookmarks').then(result=>{
        if (reading===pending) setSites(result.sites);
        return sites;
      }).finally(()=>{ if (pending===reading) reading=null; });
      reading=pending;
    }
    return reading;
  }
  function setSites(value) {
    reading=null;
    sites=value;
    signal('sites',sites);
  }
  async function connect(remember) {
    const state=nonce(),verifier=nonce();
    const challenge=encoded(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(verifier))));
    sessionStorage.setItem(login,JSON.stringify({state,verifier,remember,until:Date.now()+600000,logout:local(logout)}));
    location.assign(service+'/connect?'+new URLSearchParams({state,challenge,remember:remember?'1':'0'}));
  }
  async function disconnect() {
    const saved=ticket;
    signal('disconnect');
    forget();
    try { localStorage.setItem(logout,crypto.randomUUID()); } catch {}
    const grant=await lock(async()=>{
      const latest=await readDevice().catch(()=>null);
      await clearDevice();
      return latest || saved;
    });
    if (grant?.session && grant.expires>Date.now()) await http('/disconnect',{},grant.session);
  }
  async function restore() {
    const checkpoint=epoch;
    authError='';
    try {
      await lock(async()=>{
        if (checkpoint!==epoch) return;
        const params=new URL(location.href).searchParams;
        if (document.getElementById('websites') && (params.has('code') || params.has('error'))) {
          history.replaceState(history.state,'',location.pathname+'#websites');
          const pending=JSON.parse(sessionStorage.getItem(login));
          sessionStorage.removeItem(login);
          if (!pending || !params.get('code') || params.get('state')!==pending.state ||
              pending.until<Date.now() || pending.logout!==local(logout)) fail('authorization');
          const grant=await http('/session',{code:params.get('code'),verifier:pending.verifier,remember:pending.remember});
          if (checkpoint!==epoch || pending.logout!==local(logout)) return;
          ticket=await accept(grant,pending.remember);
        } else {
          persistent=!!local(device) && canRemember();
          ticket=persistent ? await readDevice() : JSON.parse(sessionStorage.getItem(key));
        }
        if (ticket) await current();
        else if (persistent) { await clearDevice(); persistent=false; }
      });
      if (checkpoint===epoch) signal('account');
    } catch (error) {
      if (checkpoint!==epoch) return;
      if (['session','owner','repository'].includes(error.message) && persistent) {
        await lock(clearDevice);
      }
      forget(error.name==='SecurityError' ? 'storage' : error.message || 'unavailable');
    }
  }
  window.briefAccount={
    prefix,connect,disconnect,request,websites,setSites,canRemember,
    get active(){return !!ticket;},get remembered(){return persistent;},get error(){return authError;},
    get until(){return ticket?.until;},get sites(){return sites;},retry:restore
  };
  window.addEventListener('storage',event=>{
    if (event.key===logout || event.key===null) forget();
    else if (event.key===device) {
      if (!event.newValue) { if (persistent) forget(); }
      else restore();
    } else if (event.key===prefix+'updated' && ticket && sites) {
      websites(true).catch(()=>{});
    }
  });
  window.addEventListener('pagehide',()=>{ sites=reading=null; epoch++; clearTimeout(timer); signal('sites',null); });
  window.addEventListener('pageshow',event=>{ if (event.persisted) restore(); });
  document.addEventListener('visibilitychange',()=>{
    if (!document.hidden && ticket && ticket.expires<=Date.now()) restore();
  });
  window.briefAccount.ready=restore();
})();

// A single status link belongs to the compact reader. Progress and preferences
// remain separately opt-in, including when their GitHub connection expires.
(() => {
  const link=document.querySelector('.dense-sync');
  if (!link || !window.briefAccount) return;
  const services=new Map(), labels={progress:'阅读进度',preferences:'偏好',resume:'续读位置',library:'收藏与待试'};
  window.briefSyncStatus=(name,on,message='',warning=false)=>{
    if (!on) services.delete(name);
    else if (message || !services.has(name)) services.set(name,{message:message||'连接中',warning});
    const entries=[...services.entries()];
    const failed=entries.find(([,s])=>s.warning);
    const waiting=entries.find(([,s])=>!s.message.startsWith('已同步'));
    const state=!entries.length?'local':!navigator.onLine?'offline':failed?'error':waiting?'pending':'ok';
    const text={local:'仅本机',offline:'离线',error:'检查同步',pending:'同步中',
      ok:entries.length>1?'已同步':services.has('progress')?'进度已同步':services.has('resume')?'续读已同步':'偏好已同步'}[state];
    const details=entries.map(([k,s])=>labels[k]+' · '+s.message).join('，');
    link.dataset.state=state;
    link.title=(details?details+'。':'')+'管理进度与偏好同步';
    link.setAttribute('aria-label',link.title);
    link.hash=((failed||waiting||entries[0])?.[0]||'progress')+'-sync';
    link.querySelector('span').textContent=text;
  };
})();
