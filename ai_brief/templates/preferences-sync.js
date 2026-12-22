// Off until the reader explicitly opts in on this browser. Sync individual choices,
// not the entire preferences object, the reading library or a browser storage dump.
(() => {
  const account=window.briefAccount,home=document.querySelector('.brand')?.href;
  if (!account || !home) return;
  const root=document.getElementById('preferences-sync'),find=s=>root?.querySelector(s);
  const prefix=account.prefix+home+'.preferences.',stateKey=prefix+'state';
  const prefs=home+'#interests',log=home+'#desk-picks-v1';
  const fields={view:home+'#home-view',mode:home+'#reader-mode',size:home+'#reading-size'};
  const personalDisplay=home+'#device-layout';
  const independent=()=>{try{return localStorage.getItem(personalDisplay)==='1';}catch{return false;}};
  const keys=[prefs,log,...Object.values(fields)];
  const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const read=key=>JSON.parse(localStorage.getItem(key)||'{}');
  const state=()=>{try{return read(stateKey);}catch{return {};}};
  const item=/^(?:issues\/\d{4}-\d\d-\d\d\/#item-[a-f0-9]{16}|developers\/#saved:\d{1,20}|references\/[a-f0-9]{18})$/;
  const date=d=>typeof d==='string' && /^\d{4}-\d\d-\d\d$/.test(d) && Number.isFinite(Date.parse(d));
  const id=key=>key.startsWith('repo-')?key.split('@',1)[0]:key;
  const unique=arr=>[...new Set(arr)];
  function snapshot() {
    const o=read(prefs), values={};
    for (const [name,key] of Object.entries(fields)) {
      const value=localStorage.getItem(key);
      if (value) values[name]=value;
    }
    if (o.job) values.job=o.job;
    if (typeof o.learn==='boolean') values.learn=o.learn;
    for (const [key,v] of Object.entries(o.topics||{}))
      if (v?.mode) values['topic:'+key]=[v.mode,v.until||''];
    const words=(o.words||[]).map(name=>({kind:'关键词',name}));
    for (const t of [...words,...o.targets||[]]) {
      if (!['关键词','GitHub 仓库','公司','模型'].includes(t.kind) || typeof t.name!=='string') continue;
      const name=t.name.trim();
      if (name && name.length<=180 && !/[\x00-\x1f<>]|:\/\//u.test(name))
        values['follow:'+t.kind+':'+name]=t.kind==='GitHub 仓库' && t.id?String(t.id):true;
    }
    for (const key of o.hidden||[]) if (item.test(key))
      values['hidden:'+key]=date(o.dismissed?.[key])?o.dismissed[key]:true;
    for (const type of ['helpful','trial']) {
      for (const [key,day] of Object.entries(o[type]||{})) if (item.test(key) && date(day)) values[type+':'+key]=day;
    }
    const history=read(log);
    for (const day of Object.keys(history).filter(date).sort().slice(-7)) {
      if (!Array.isArray(history[day])) continue;
      const ids=history[day].filter(k=>typeof k==='string').map(id).filter(k=>/^repo-\d{1,20}$/.test(k)||item.test(k));
      if (ids.length) values['shown:'+day]=unique(ids).slice(-48);
    }
    return values;
  }
  // Store the baseline with the outbox. A closed tab can resume an interrupted
  // request without turning remote values into new local edits.
  function capture(first=false) {
    const s=first?{on:crypto.randomUUID(),local:{},pending:{},clock:0}:state();
    if (!s.on) return s;
    const current=snapshot();
    const time=first?0:Math.max(Date.now(),s.clock+1);
    let changed=first;
    for (const k of unique([...Object.keys(current),...Object.keys(s.local)])) {
      if (Object.hasOwn(fields,k) && independent()) {
        if (s.pending[k]) {delete s.pending[k];changed=true;}
        continue;
      }
      if (same(current[k],s.local[k])) continue;
      s.pending[k]=[k,current[k]??null,time];
      s.clock=time;
      changed=true;
    }
    if (changed) {
      s.local=current;
      localStorage.setItem(stateKey,JSON.stringify(s));
    }
    return s;
  }
  function apply(s,remote,sent) {
    const o=read(prefs),history=read(log), changed=new Set();
    const write=(key,v)=>{
      if (localStorage.getItem(key)===v) return;
      if (v===null) localStorage.removeItem(key);
      else localStorage.setItem(key,v);
      changed.add(key);
    };
    let modified=false,logged=false;
    for (const row of sent) if (same(s.pending[row[0]],row)) delete s.pending[row[0]];
    for (const [k,value,at] of remote) {
      s.clock=Math.max(s.clock,at);
      if (s.pending[k] || same(s.local[k]??null,value)) continue;
      if (Object.hasOwn(fields,k)) {if (!independent()) write(fields[k],value);continue;}
      const type=k.split(':',1)[0], name=k.slice(type.length+1);
      if (type==='shown') {
        const full=new Map((history[name]||[]).map(key=>[id(key),key]));
        if (value) history[name]=value.map(key=>full.get(key)||key);
        else delete history[name];
        logged=true;
        continue;
      }
      if (type==='follow') {
        const kind=name.split(':',1)[0],term=name.slice(kind.length+1);
        if (kind==='关键词') {
          o.words=(o.words||[]).filter(w=>w!==term);
          if (value) o.words.push(term);
        } else {
          o.targets=(o.targets||[]).filter(t=>t.kind!==kind || t.name!==term);
          if (value) o.targets.push({kind,name:term,...(value===true?{}:{id:value})});
        }
      } else if (type==='topic') {
        o.topics||={};
        if (value) o.topics[name]={mode:value[0],until:value[1]};
        else delete o.topics[name];
      } else if (type==='hidden') {
        o.hidden=(o.hidden||[]).filter(k=>k!==name);
        if (value) o.hidden.push(name);
        o.dismissed||={};
        if (date(value)) o.dismissed[name]=value;
        else delete o.dismissed[name];
      } else if (type==='helpful' || type==='trial') {
        o[type]||={};
        if (value) o[type][name]=value;
        else delete o[type][name];
      } else if (k==='learn'||k==='job') {
        if (value===null) delete o[k];
        else o[k]=value;
      } else continue;
      modified=true;
    }
    if (modified) write(prefs,JSON.stringify(o));
    if (logged) write(log,JSON.stringify(history));
    s.local=snapshot();
    s.last=Date.now();
    localStorage.setItem(stateKey,JSON.stringify(s));
    for (const key of changed) window.dispatchEvent(new StorageEvent('storage',{key,newValue:localStorage.getItem(key)}));
    return Object.keys(s.pending).length;
  }
  let timer,running=false,again=false,failures=0;
  function status(text,warning=false) {
    window.briefSyncStatus?.('preferences',!!state().on,text,warning);
    if (!root) return;
    root.dataset.warning=String(warning);
    root.dataset.synced=String(text.startsWith('已同步'));
    find('[role=status]').textContent=text;
  }
  function controls() {
    const on=!!state().on;
    window.briefSyncStatus?.('preferences',on,!account.active?'请重新连接 GitHub':!navigator.onLine?'离线':'',!account.active);
    if (!root) return;
    root.hidden=false;
    find('a').hidden=account.active;
    find('[data-start-prefs]').hidden=on||!account.active;
    find('[data-sync-prefs]').hidden=!on||!account.active;
    find('[data-sync-prefs]').disabled=running||!navigator.onLine;
    find('[data-stop-prefs]').hidden=!on;
    if (!on) status('未开启 · 默认仅保存在本机。');
    else if (!account.active) status('重新连接 GitHub 后继续同步偏好。',true);
    else if (!navigator.onLine) status('已保存在本机，联网后自动同步。');
  }
  function schedule(ms,force=false) {
    clearTimeout(timer);
    if (state().on && account.active && navigator.onLine) timer=setTimeout(()=>sync(force),ms);
  }
  function record() {
    try {
      const s=capture();
      if (s.on && Object.keys(s.pending).length) {
        status(navigator.onLine?'等待同步…':'已保存在本机，联网后自动同步。');
        schedule(1200);
      }
    }
    catch {status('无法保存同步队列，请检查本机存储。',true);}
  }
  async function sync(force=false) {
    const token=state().on;
    if (!token || !account.active || !navigator.onLine) return;
    if (running) {again=true;return;}
    running=true;
    controls();
    let retry=0;
    const done=at=>status('已同步 · '+new Date(at).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'}));
    const send=async()=>{
      const s=capture();
      if (s.on!==token || !account.active) return;
      // Keep the encoded payload under the Worker's 32 KiB limit, even with multibyte terms.
      const sent=Object.values(s.pending).slice(0,100);
      while (sent.length>1 && new TextEncoder().encode(JSON.stringify({changes:sent})).length>32768)
        sent.length=Math.ceil(sent.length/2);
      if (!force && !sent.length && Date.now()-s.last<4000) {done(s.last);return;}
      status('正在同步偏好…');
      const result=await account.request('/preferences',sent.length?{changes:sent}:undefined);
      if (state().on!==token || !account.active) return;
      const next=capture();
      const remaining=apply(next,result.entries,sent);
      failures=0;
      if (remaining) again=true;
      else done(next.last);
    };
    try {
      if (navigator.locks) await navigator.locks.request(prefix+'sync',send);
      else await send();
    } catch (error) {
      if (state().on===token) {
        const messages={damaged:'云端偏好文件格式异常，未覆盖原文件。',full:'云端偏好文件已满。',
          invalid:'请检查设备时间和偏好格式。',repository:'请检查 GitHub 私有仓库权限。'};
        status(messages[error.message]||'本机偏好已保留，稍后重试。',true);
        retry=Math.min(180000,10000*2**Math.min(5,failures++));
      }
    } finally {
      running=false;
      controls();
      if (again || !document.hidden) schedule(retry||(again?350:60000));
      again=false;
    }
  }
  function stop() {
    clearTimeout(timer);
    if (!state().on) return;
    localStorage.removeItem(stateKey);
    controls();
    status('已停止偏好同步。保留本机和云端副本。');
  }
  function start() {controls();if (state().on && !document.hidden) schedule(160);}
  if (root) {
    const custom=find('[data-local-display]');
    custom.checked=independent();
    custom.onchange=()=>{
      localStorage.setItem(personalDisplay,custom.checked?'1':'0');
      const s=state();
      if (!s.on) return;
      const now=snapshot();
      for (const k of Object.keys(fields)) {
        delete s.pending[k];
        if (now[k]) s.local[k]=now[k]; else delete s.local[k];
      }
      localStorage.setItem(stateKey,JSON.stringify(s));
      schedule(0,true);
    };
    find('[data-start-prefs]').onclick=()=>{
      if (state().on || !account.active) return;
      try {capture(true);controls();schedule(0,true);}
      catch {status('浏览器无法保存同步设置。',true);}
    };
    find('[data-sync-prefs]').onclick=()=>schedule(0,true);
    find('[data-stop-prefs]').onclick=stop;
  }
  window.addEventListener('brief:account',start);
  window.addEventListener('brief:disconnect',stop);
  window.addEventListener('brief:preferences-edit',record);
  window.addEventListener('storage',event=>{
    if (!event.key || event.key===stateKey) controls();
    else if (keys.includes(event.key) && event.isTrusted) record();
  });
  window.addEventListener('online',start);
  window.addEventListener('offline',controls);
  window.addEventListener('focus',start);
  window.addEventListener('pageshow',start);
  window.addEventListener('pagehide',()=>clearTimeout(timer));
  document.addEventListener('visibilitychange',()=>{
    if (!document.hidden) start();
    else {
      clearTimeout(timer);
      try {if (Object.keys(capture().pending||{}).length) sync();} catch {}
    }
  });
  start();
})();
