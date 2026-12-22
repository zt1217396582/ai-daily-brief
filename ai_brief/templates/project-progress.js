// An arrival is a whole visit, even if the reader switches between news and projects.
(() => {
  const home = document.querySelector('.brand')?.href;
  if (!home) return;
  const visitKey = home + '#visit-v1', key = home + '#project-read-v1';
  let persistent = true, progress = {}, since = 0;
  const read = name => {
    try {
      const data = JSON.parse(localStorage.getItem(name) || '{}');
      return data && typeof data === 'object' && !Array.isArray(data) ? data : {};
    } catch { persistent = false; return {}; }
  };
  const write = (name, data) => {
    try {
      const sync=name===key && window.briefProgressSync;
      const previous=sync && localStorage.getItem(name);
      localStorage.setItem(name, JSON.stringify(data));
      if (sync) sync.record('projects',previous,data);
    }
    catch { persistent = false; }
  };
  const visit = read(visitKey), now = Date.now();
  if (visit.last) since = now - visit.last >= 1800000 ? visit.last : visit.since || 0;
  else {
    const news = read(home + '#read-items-v1');
    since = now - news.last >= 1800000 ? news.last : news.since || 0;
  }
  write(visitKey, {since, last: now});
  const refresh = () => { if (persistent) progress = read(key); };
  refresh();
  function seen(id, at) {
    if (Object.hasOwn(progress,id)) return progress[id] >= Date.parse(at);
    const legacy=window.briefStore?.metadata('developers/#saved:'+id);
    return !!legacy?.read && (!legacy.time || legacy.time>=Date.parse(at));
  }
  const set = (id, at, value) => {
    window.briefReadTimer.stop(id);
    if (value) progress[id] = Math.max(progress[id] || 0, Date.parse(at));
    else progress[id] = 0;
  };
  function watch(id,at,target,finish) {
    refresh();
    if (!id || !Number.isFinite(Date.parse(at))) return window.briefReadTimer.stop();
    if (seen(id,at)) return window.briefReadTimer.watch(id,target,()=>{});
    const before=progress[id];
    window.briefReadTimer.watch(id,target,()=>{
      // Another tab may have restored unread or read a more recent release.
      refresh();
      if (before===progress[id] && !seen(id,at)) finish();
    });
  }
  window.projectProgress = {
    since, seen, set, watch, refresh, save: () => write(key, progress), saved: () => persistent,
    snapshot: () => ({...progress}), restore: data => { progress = data; write(key, data); }
  };
  for (const link of document.querySelectorAll('[data-visit-link]')) {
    if (since) link.href += '&range=since&mode=unread';
  }
})();
