// Keep reading separate from saved items. A browser only sends changes after
// an explicit opt-in. Local visits, scroll positions and preferences stay here.
document.addEventListener('DOMContentLoaded',()=>{
  'use strict';
  const account=window.briefAccount, home=document.querySelector('.brand')?.href;
  if (!account || !home) return;
  const root=document.getElementById('progress-sync');
  const find=sel=>root?.querySelector(sel);
  const prefix=account.prefix+home+'.progress.';
  const flag=prefix+'on', pending=prefix+'queue', last=prefix+'last', clock=prefix+'clock';
  const newsKey=home+'#read-items-v1', projectKey=home+'#project-read-v1', throughKey=home+'#reading-progress';
  const news=/^(?:issues\/\d{4}-\d\d-\d\d\/item-[a-f0-9]{16}\/|references\/[a-f0-9]{18})$/;
  const project=/^p:\d{1,20}$/;
  const date=/^\d{4}-\d\d-\d\d$/;
  const stamp=n=>Number.isSafeInteger(n) && n>=0 && n<8640000000000000;
  const read=key=>JSON.parse(localStorage.getItem(key) || '{}');
  const enabled=()=>{try {return localStorage.getItem(flag);} catch {return null;}};
  const valid=(key,val)=>news.test(key) ? val===null || typeof val==='boolean' :
    project.test(key) ? val===null || stamp(val) :
    key==='through' && (val===null || (Array.isArray(val) && val.length===2 &&
      typeof val[0]==='string' && date.test(val[0]) && stamp(val[1])));
  let timer,running=false,again=false,failures=0;
  const messages={
    full:'私有仓库的进度文件已满，请先整理。', damaged:'无法读取进度文件，已保留本机记录。',
    session:'请重新连接 GitHub。', repository:'请检查私有仓库权限。', limit:'GitHub 暂时限流，将自动重试。',
    invalid:'请检查设备时间和进度格式。', route:'同步服务尚未更新，请稍后重试。'
  };
  function status(message,warning=false) {
    window.briefSyncStatus?.('progress',!!enabled(),message,warning);
    if (!root) return;
    root.dataset.warning=String(warning);
    root.dataset.synced=String(message.startsWith('已同步'));
    find('[role=status]').textContent=message;
  }
  const confirmedAt=ms=>status('已同步 · '+new Date(ms).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'}));
  function controls() {
    const on=!!enabled();
    window.briefSyncStatus?.('progress',on,!account.active?'请重新连接 GitHub':!navigator.onLine?'离线':'',!account.active);
    if (!root) return;
    root.hidden=false;
    find('[data-start-progress]').hidden=on || !account.active;
    find('[data-sync-progress]').hidden=!on || !account.active;
    find('[data-sync-progress]').disabled=running;
    find('[data-stop-progress]').hidden=!on;
    find('a').hidden=account.active;
    if (!on) status('未开启 · 可单独同步进度，无需同步笔记。');
    else if (!account.active) status('进度保存在本机，重新连接 GitHub 后继续同步。',true);
    else if (!navigator.onLine) status('当前离线，联网后自动同步。');
  }
  function schedule(delay,force=false) {
    clearTimeout(timer);
    if (enabled() && account.active && navigator.onLine)
      timer=setTimeout(()=>sync(force),delay);
  }
  function pendingRows() {
    const rows=JSON.parse(localStorage.getItem(pending) || '[]');
    if (!Array.isArray(rows)) throw new Error('damaged');
    return new Map(rows.map(row=>[row[0],row]));
  }
  function saveQueue(rows) {
    if (rows.size) localStorage.setItem(pending,JSON.stringify([...rows.values()]));
    else localStorage.removeItem(pending);
  }
  // Only enqueue the fields actually edited. Undoing a new mark restores
  // the default (null), distinct from explicitly marking unread (false or 0).
  function collect(rows,kind,previous,current,at,edition) {
    const projects=kind==='projects', old=projects ? previous : previous.items || {};
    const now=projects ? current : current.items || {};
    if (edition) {
      const day=localStorage.getItem(throughKey);
      const val=day ? [day,current.throughAt || 0] : null;
      if ((day || at) && valid('through',val)) rows.set('through',['through',val,at]);
    }
    for (const name of new Set([...Object.keys(old),...Object.keys(now)])) {
      if (old[name]===now[name]) continue;
      const key=projects ? 'p:'+name : name, val=now[name] ?? null;
      if ((projects ? project : news).test(key) && valid(key,val)) rows.set(key,[key,val,at]);
    }
  }
  // Older saves stored a read flag inside annotations. Import only the flag
  // when the dedicated progress store has no newer decision for that item.
  function legacyReads(rows) {
    const prefix=home+'#reading:';
    for (let i=0;i<localStorage.length;i++) {
      const name=localStorage.key(i);
      if (!name?.startsWith(prefix)) continue;
      const old=name.slice(prefix.length);
      const key=old.startsWith('issues/') ? old.replace('/#item-','/item-')+'/' : old.replace('developers/#saved:','p:');
      if (rows.has(key) || (!news.test(key) && !project.test(key))) continue;
      const meta=window.briefStore?.metadata(old);
      if (meta?.read!==true) continue;
      const value=project.test(key) ? (meta.time || Date.now()) : true;
      if (valid(key,value)) rows.set(key,[key,value,0]);
    }
  }
  const lastRead=prefix+'lastRead', recentReads=prefix+'recentReads';
  window.briefProgressSync={latest(){
    if (!enabled() || !account.active) return;
    try {return JSON.parse(localStorage.getItem(lastRead));} catch {}
  },history(){
    if (!enabled() || !account.active) return [];
    try {
      const rows=JSON.parse(localStorage.getItem(recentReads));
      return Array.isArray(rows)?rows.filter(r=>r?.[1]?.key && r[2]>Date.now()-7*86400000):[];
    } catch {return [];}
  },record(kind,before,current,edition=false) {
    if (!enabled()) return;
    try {
      const rows=pendingRows(), at=Math.max(Date.now(),Number(localStorage.getItem(clock))+1);
      collect(rows,kind,JSON.parse(before || '{}') || {},current,at,edition);
      if (!rows.size) return;
      localStorage.setItem(clock,String(at));
      saveQueue(rows);
      status(navigator.onLine && account.active ? '已存到本机，等待同步…' : '已存到本机，恢复连接后自动同步。');
      schedule(2200);
    } catch {status('已保存本机进度，但无法记录待同步的更改。',true);}
  }};

  function receive(entries,sent) {
    if (!Array.isArray(entries)) throw new Error('damaged');
    const rows=pendingRows(), states=read(newsKey), repos=read(projectKey);
    const beforeNews=JSON.stringify(states),beforeProjects=JSON.stringify(repos);
    const previous=localStorage.getItem(throughKey);
    let through=previous, latest=Number(localStorage.getItem(clock));
    const confirmed=new Set();
    for (const row of entries) {
      if (!Array.isArray(row) || row.length!==3 || typeof row[0]!=='string' ||
          !valid(row[0],row[1]) || !stamp(row[2]) || confirmed.has(row[0])) throw new Error('damaged');
      const [key,value,at]=row;
      confirmed.add(key);
      latest=Math.max(latest,at);
      // A newer click while the HTTP request was in flight belongs to the next batch.
      if (rows.has(key) && JSON.stringify(sent.get(key))!==JSON.stringify(rows.get(key))) continue;
      rows.delete(key);
      if (key==='through') {
        through=value?.[0] || null;
        if (value?.[1]) states.throughAt=value[1];
        else delete states.throughAt;
      } else {
        const isRepo=project.test(key), target=isRepo ? repos : (states.items ||= {});
        const name=isRepo ? key.slice(2) : key;
        if (value===null) delete target[name];
        else target[name]=value;
      }
    }
    for (const key of sent.keys()) if (!confirmed.has(key)) throw new Error('damaged');
    const changed=beforeNews!==JSON.stringify(states), updated=beforeProjects!==JSON.stringify(repos);
    if (changed) localStorage.setItem(newsKey,JSON.stringify(states));
    if (updated) localStorage.setItem(projectKey,JSON.stringify(repos));
    if (previous!==through) {
      if (through) localStorage.setItem(throughKey,through);
      else localStorage.removeItem(throughKey);
    }
    // A browser with progress alone can reopen the last explicit read. No extra upload.
    const recent=entries.filter(([k,v,at])=>k!=='through' && v && at>Date.now()-7*86400000 && !rows.has(k))
      .sort((a,b)=>b[2]-a[2]).slice(0,3).map(([k,,at])=>{
      const key=k.startsWith('p:')?'developers/#saved:'+k.slice(2):k.replace(/\/(item-[a-f0-9]+)\/$/,'/#$1');
      return ['position',{key,scope:'all',onlyUnread:false,device:'recent',panel:'start',range:'7',baseline:[]},at,k];
    });
    localStorage.setItem(recentReads,JSON.stringify(recent.map(r=>r.slice(0,3))));
    if (recent.length && !sent.has(recent[0][3])) {
      const [,v,at]=recent[0];
      localStorage.setItem(lastRead,JSON.stringify(['position',{...v,onlyUnread:true},at]));
    } else localStorage.removeItem(lastRead);
    localStorage.setItem(clock,String(latest));
    saveQueue(rows);
    window.dispatchEvent(new Event('brief:resume'));
    if (changed || updated || previous!==through) window.dispatchEvent(new Event('brief:progress'));
    return rows.size;
  }

  async function sync(force=false) {
    const token=enabled();
    if (!token || !account.active || !navigator.onLine) return;
    if (running) {again=true;return;}
    running=true;
    controls();
    let retry=0;
    const work=async()=>{
      if (enabled()!==token || !account.active) return;
      const sent=new Map([...pendingRows()].slice(0,200));
      const prior=Number(localStorage.getItem(last));
      const elapsed=Date.now()-prior;
      if (!sent.size && !force && elapsed>=0 && elapsed<4000) {
        retry=4100-elapsed;
        confirmedAt(prior);
        return;
      }
      status('正在同步阅读进度…');
      const result=await account.request('/progress',sent.size ? {changes:[...sent.values()]} : undefined);
      if (enabled()!==token || !account.active) return;
      const remaining=receive(result.entries,sent);
      failures=0;
      if (remaining) {again=true;return;}
      const now=Date.now();
      localStorage.setItem(last,String(now));
      confirmedAt(now);
    };
    try {
      if (navigator.locks) await navigator.locks.request(prefix+'sync',work);
      else await work();
    } catch (error) {
      if (enabled()===token) {
        status(messages[error.message] || '本机进度已保留，将自动重试。',true);
        retry=Math.min(180000,10000*2**Math.min(failures++,5));
      }
    } finally {
      running=false;
      controls();
      if (again || retry || !document.hidden) schedule(retry || (again ? 350 : 45000));
      again=false;
    }
  }
  function stop() {
    clearTimeout(timer);
    if (!enabled()) return;
    localStorage.removeItem(flag);
    localStorage.removeItem(pending);
    localStorage.removeItem(last);
    localStorage.removeItem(recentReads);
    localStorage.removeItem(lastRead);
    window.dispatchEvent(new Event('brief:resume'));
    controls();
    status('同步已停止，本机和云端的已有进度均保留。');
  }
  function start() {
    controls();
    if (enabled() && !document.hidden) schedule(150);
  }
  if (root) {
    find('[data-start-progress]').onclick=()=>{
      if (!account.active || enabled()) return;
      try {
        // First merge has no trustworthy local edit time. Never let an old
        // browser override a newer, explicit decision from another device.
        const rows=new Map();
        collect(rows,'news',{},read(newsKey),0,true);
        collect(rows,'projects',{},read(projectKey),0);
        legacyReads(rows);
        saveQueue(rows);
        localStorage.setItem(flag,crypto.randomUUID());
        controls();
        schedule(0,true);
      } catch {status('浏览器无法保存同步设置。',true);}
    };
    find('[data-sync-progress]').onclick=()=>schedule(0,true);
    find('[data-stop-progress]').onclick=stop;
  }
  window.addEventListener('brief:account',start);
  window.addEventListener('brief:disconnect',stop);
  window.addEventListener('storage',event=>{
    if (!event.key || event.key===flag) start();
    else if (event.key===pending && event.newValue && !document.hidden) schedule(2400);
    else if (event.key===last && event.newValue && enabled() && account.active) confirmedAt(Number(event.newValue));
  });
  window.addEventListener('offline',controls);
  window.addEventListener('online',start);
  window.addEventListener('pageshow',e=>{if (e.persisted) start();});
  window.addEventListener('focus',start);
  document.addEventListener('visibilitychange',()=>{
    if (!document.hidden) start();
    else {
      clearTimeout(timer);
      if (enabled() && localStorage.getItem(pending)) sync();
    }
  });
  window.addEventListener('pagehide',()=>clearTimeout(timer));
  account.ready.then(start);
});
