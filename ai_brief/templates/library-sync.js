// Reading sync is a separate decision on every device. Only explicit removals
// create tombstones. Missing browser keys alone can never delete a cloud save.
document.addEventListener('DOMContentLoaded',()=>{
  'use strict';
  const account=window.briefAccount,store=window.briefStore;
  if (!account || !store) return;
  const {home}=store;
  const root=document.getElementById('library-sync'), dialog=document.getElementById('sync-consent');
  const find=selector=>root?.querySelector(selector);
  const preview=find('[data-preview]'), refresh=find('[data-reconcile]'), stop=find('[data-stop]');
  const accept=find('[data-enable]'), conflicts=find('#sync-conflicts');
  const prefix=account.prefix+home+'.reading.';
  const flag=prefix+'on', baseKey=prefix+'base', dirty=prefix+'pending', last=prefix+'last', removal=prefix+'remove:';
  const fields=['added','time','seen','seenAt','note','tags','stage','watchFor','watchFrom'];
  const valid=key=>/^(?:issues\/\d{4}-\d\d-\d\d\/#item-[a-f0-9]{16}|developers\/#saved:\d{1,20}|references\/[a-f0-9]{18})$/.test(key);
  const text=new TextEncoder();
  const canonical=meta=>meta===null ? null : Object.fromEntries(fields.filter(k=>Object.hasOwn(meta,k)).map(k=>[k,meta[k]]));
  const annotation=key=>home+'#reading:'+key;
  function local(key) {
    if (!store.saved(key)) return null;
    const meta=JSON.parse(localStorage.getItem(annotation(key)) || '{}');
    if (!meta || typeof meta!=='object' || Array.isArray(meta)) throw new Error('damaged');
    return canonical(meta);
  }
  function allLocal() {
    const items=new Map();
    for (let i=0;i<localStorage.length;i++) {
      const name=localStorage.key(i);
      if (!name?.startsWith(home)) continue;
      const key=name.slice(home.length);
      if (!valid(key)) continue;
      const meta=local(key);
      if (meta) items.set(key,meta);
    }
    return items;
  }
  const stringify=meta=>JSON.stringify(canonical(meta));
  async function digest(meta) {
    if (!meta) return '';
    const hash=await crypto.subtle.digest('SHA-256',text.encode(stringify(meta)));
    return btoa(String.fromCharCode(...new Uint8Array(hash)));
  }
  function enabled() { try { return localStorage.getItem(flag)==='1'; } catch { return false; } }
  window.briefLibraryEnabled=enabled;
  let running=false, deferred=false, timer, updating=false, sequence=0, titles;
  const badge=document.querySelector('.nav-tools a[aria-label="我的收藏"]');
  const label=document.getElementById('library-location');
  const problems={
    conflict:'另一台设备也在编辑，点击「立即同步」重新核对。',
    full:'私有清单空间不足，请先导出并整理。',
    invalid:'有一条收藏的格式不受支持，未覆盖云端。',
    damaged:'无法解析收藏数据，已停止本次同步。',
    missing:'私有仓库的收藏文件缺失，请先核对历史版本。',
    limit:'GitHub 暂时限流，稍后可点「立即同步」。',
    session:'请先重新连接 GitHub。',
    repository:'请检查私有收藏仓库的访问权限。'
  };
  function info(message,warning=false) {
    window.briefSyncStatus?.('library',enabled(),message,warning);
    if (root) {
      root.dataset.warning=String(warning);
      find('#sync-info').textContent=message;
    }
    if (badge) {
      badge.toggleAttribute('data-sync-alert',warning);
      badge.title=warning ? '阅读收藏 · '+message : '我的收藏';
    }
  }
  function updateControls() {
    if (!root) return;
    const on=enabled();
    root.hidden=!account.active && !on;
    preview.hidden=on || !account.active;
    refresh.hidden=!on || !account.active;
    stop.hidden=!on;
    refresh.disabled=running;
    label.textContent=on ? (account.active?'收藏与笔记保存在本机与 GitHub 私有仓库':'收藏与笔记等待重新连接') : '收藏与笔记仅保存在此浏览器';
    if (!on) info('按需同步新闻和项目收藏、标签、笔记及试用状态。');
    else if (!account.active) info('重新连接 GitHub 后可以继续同步。',true);
  }
  function stopSync() {
    sequence++;
    clearTimeout(timer);
    deferred=false;
    localStorage.removeItem(flag);
    conflicts?.replaceChildren();
    if (dialog?.open) dialog.close();
    info('已停止同步，两端副本均已保留。');
    updateControls();
  }
  function rememberChange(e) {
    if (!enabled() || updating || (e.detail && !valid(e.detail))) return;
    try {
      if (e.detail && e.type==='brief:saves') {
        if (store.saved(e.detail)) localStorage.removeItem(removal+e.detail);
        else localStorage.setItem(removal+e.detail,crypto.randomUUID());
      }
      localStorage.setItem(dirty,crypto.randomUUID());
      info(account.active ? '已存在本机，等待同步…' : '重新连接 GitHub 后继续同步。');
      queue(1600);
    } catch { info('本机空间不足，无法记录待同步的更改。',true); }
  }
  function queue(delay=0,choice) {
    clearTimeout(timer);
    if (!enabled() || !account.active) return;
    timer=setTimeout(()=>sync(choice),delay);
  }
  function receive(key,meta) {
    if (!meta) {
      localStorage.removeItem(home+key);
    } else {
      const old=store.metadata(key);
      for (const field of fields) delete old[field];
      localStorage.setItem(annotation(key),JSON.stringify({...old,...meta}));
      localStorage.setItem(home+key,key.startsWith('issues/') ? 'saved' : '1');
    }
    localStorage.removeItem(removal+key);
  }
  // Compare both sides with the revision and digest previously confirmed by
  // this device. Keep hashes, not a second local copy of private notes.
  async function reconcile(entries,choice,guard) {
    const base=JSON.parse(localStorage.getItem(baseKey) || '{}');
    if (!base || typeof base!=='object' || Array.isArray(base) || !Array.isArray(entries)) throw new Error('damaged');
    const remote=new Map(entries.map(r=>[r.key,r]));
    const localRows=allLocal();
    const keys=new Set([...remote.keys(),...localRows.keys(),...Object.keys(base)]);
    const changes=[],incoming=[],issues=[],confirmed=[];
    let bytes=0;
    for (const key of keys) {
      if (!valid(key)) throw new Error('damaged');
      const row=remote.get(key);
      const prior=base[key];
      const here=localRows.get(key) || null;
      const there=row?.meta ?? null;
      const hash=await digest(here);
      const removed=!here && !!localStorage.getItem(removal+key);
      const same=stringify(here)===stringify(there);
      const take=choice?.key===key && choice.rev===row?.rev && choice.hash===hash ? choice.use : '';
      if (same) { if (row) confirmed.push({key,rev:row.rev,hash}); continue; }
      if (take==='remote' || (!take && ((!here && !removed) ||
          (row && prior && prior.hash===hash && !removed)))) {
        incoming.push({key,here,there,hash:await digest(there),rev:row.rev});
        continue;
      }
      if (take!=='local' && row && row.rev!==prior?.rev) {
        issues.push({key,here,there,hash,rev:row.rev});
        continue;
      }
      if (!here && !row) continue;
      const change={key,previous:row?.rev || null,meta:here};
      const size=text.encode(JSON.stringify(change)).length+1;
      if (size>96000) throw new Error('invalid');
      if (changes.length>=50 || bytes+size>96000) { deferred=true; continue; }
      changes.push(change);
      bytes+=size;
    }
    guard();
    let result=remote;
    if (changes.length) {
      const response=await account.request('/library',{changes});
      result=new Map(response.entries.map(row=>[row.key,row]));
      for (const c of changes) {
        const row=result.get(c.key);
        if (!row || stringify(row.meta)!==stringify(c.meta)) throw new Error('conflict');
        confirmed.push({key:c.key,hash:await digest(c.meta),rev:row.rev});
      }
      // A different device may have edited an unrelated record since our GET.
      const submitted=new Set(changes.map(c=>c.key));
      if ([...result].some(([k,r])=>!submitted.has(k) && r.rev!==remote.get(k)?.rev)) deferred=true;
    }
    guard();
    let changed=false;
    for (const {key,here,there,rev,hash} of incoming) {
      if (result.get(key)?.rev!==rev || stringify(local(key))!==stringify(here)) { deferred=true; continue; }
      receive(key,there);
      confirmed.push({key,rev,hash});
      changed=true;
    }
    for (const {key,rev,hash} of confirmed) {
      base[key]={rev,hash};
      if (!hash && !store.saved(key)) localStorage.removeItem(removal+key);
    }
    localStorage.setItem(baseKey,JSON.stringify(base));
    if (changed) {
      updating=true;
      try { window.dispatchEvent(new Event('brief:saves')); }
      finally { updating=false; }
    }
    return {issues,total:[...result.values()].filter(r=>r.meta).length};
  }
  const node=(tag,text)=>{
    const el=document.createElement(tag);
    el.textContent=text;
    return el;
  };
  async function showIssues(rows,guard) {
    if (!root) return;
    conflicts.replaceChildren();
    if (!rows.length) return;
    if (!titles) {
      try { titles=(await window.briefIndex()).rows; } catch { titles={}; }
    }
    guard();
    for (const issue of rows) {
      const section=node('section','');
      const title=titles[issue.key]?.title || issue.key;
      section.append(node('h3',title));
      for (const [label,use,meta] of [['本机','local',issue.here],['云端','remote',issue.there]]) {
        const col=node('div','');
        const description=meta ? [meta.added,meta.stage,meta.tags,meta.watchFor,meta.note].filter(Boolean).join(' · ') || '已收藏，无笔记' : '已移除';
        col.append(node('strong',label),node('p',description));
        const select=node('button',meta?'保留'+label+'版本':'确认从两端移除');
        select.type='button';
        select.onclick=()=>queue(0,{...issue,use});
        col.append(select);
        section.append(col);
      }
      conflicts.append(section);
    }
  }
  async function sync(choice) {
    if (!enabled() || !account.active) return;
    if (running) { deferred=true; return; }
    const start=sequence;
    function guard() {
      if (!enabled() || !account.active || sequence!==start) throw new Error('cancelled');
    }
    running=true;
    deferred=false;
    updateControls();
    info('正在核对两端的收藏…');
    conflicts?.querySelectorAll('button').forEach(btn=>btn.disabled=true);
    try {
      const work=async()=>{
        guard();
        const stamp=localStorage.getItem(dirty);
        const {entries}=await account.request('/library');
        guard();
        const {issues,total}=await reconcile(entries,choice,guard);
        await showIssues(issues,guard);
        guard();
        if (issues.length) info(issues.length+' 条收藏有不同修改。请在「我的收藏」核对后选择保留的版本。',true);
        else {
          const now=Date.now();
          if (!deferred && stamp===localStorage.getItem(dirty)) localStorage.removeItem(dirty);
          localStorage.setItem(last,String(now));
          info('已同步 '+total+' 条 · '+new Date(now).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'}));
        }
      };
      if (navigator.locks) await navigator.locks.request(prefix+'sync',work);
      else await work();
    } catch (error) {
      if (start===sequence && enabled()) {
        info(problems[error.message] || '未能完成同步。本机更改已保留，联网后可重试。',true);
        if (error.message==='conflict' && !choice) queue(1200,{});
      }
    } finally {
      running=false;
      updateControls();
      conflicts?.querySelectorAll('button').forEach(btn=>btn.disabled=false);
      if (deferred) queue(350);
    }
  }
  if (root) {
    preview.onclick=async()=>{
      accept.disabled=true;
      const totals=find('#sync-totals');
      totals.textContent='正在读取两端的数量…';
      dialog.showModal();
      try {
        const {entries}=await account.request('/library');
        if (!dialog.open || !account.active || !Array.isArray(entries)) return;
        const items=allLocal();
        const notes=[...items.values()].filter(m=>m.note?.trim()).length;
        totals.textContent='本机 '+items.size+' 条收藏，含 '+notes+' 条笔记。云端 '+entries.filter(r=>r.meta).length+' 条收藏。';
        accept.disabled=false;
      } catch {totals.textContent='无法读取清单，未开始同步。';}
    };
    find('[data-cancel]').onclick=()=>dialog.close();
    accept.onclick=()=>{
      if (accept.disabled || !account.active) return;
      try {
        localStorage.setItem(flag,'1');
        dialog.close();
        updateControls();
        queue();
      } catch {find('#sync-totals').textContent='无法保存设置，同步尚未开启。';}
    };
    refresh.onclick=()=>queue();
    stop.onclick=stopSync;
  }
  function start() {
    updateControls();
    if (!enabled() || !account.active) {
      clearTimeout(timer);
      conflicts?.replaceChildren();
      if (dialog?.open) dialog.close();
      return;
    }
    if (root || localStorage.getItem(dirty) || Date.now()-Number(localStorage.getItem(last))>60000) queue(150);
  }
  window.addEventListener('brief:saves',rememberChange);
  window.addEventListener('brief:annotation',rememberChange);
  window.addEventListener('brief:account',start);
  window.addEventListener('brief:disconnect',stopSync);
  window.addEventListener('online',start);
  window.addEventListener('storage',e=>{if (e.key===flag || e.key===null) { sequence++; start(); }});
  window.addEventListener('pageshow',e=>{if (e.persisted) start();});
  window.addEventListener('pagehide',()=>{
    sequence++;
    clearTimeout(timer);
    if (dialog?.open) dialog.close();
    conflicts?.replaceChildren();
  });
  document.addEventListener('visibilitychange',()=>{if (!document.hidden && !running) start();});
  account.ready.then(start);
});
