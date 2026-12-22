(() => {
  const store=window.briefStore;
  if (!store || window.briefFeedback) return;
  const prefs=store.home+'#interests', load=()=>JSON.parse(localStorage.getItem(prefs)||'{}');
  const recent=(day,days)=>day && day<=store.today() && Date.parse(store.today())-Date.parse(day)<days*86400000;
  function state(key) {
    try {
      const data=load();
      return {learn:data.learn!==false,helpful:!!recent(data.helpful?.[key],14)};
    } catch {return {learn:false};}
  }
  function record(key,type) {
    try {
      const data=load();
      if (!key || data.learn===false || !['helpful','trial'].includes(type)) return null;
      const saved=Object.entries(data[type]||{}).filter(([,d])=>recent(d,type==='helpful'?14:7));
      const active=type==='helpful' && saved.some(([k])=>k===key);
      data[type]=Object.fromEntries(saved.filter(([k])=>k!==key).slice(-99));
      if (!active) data[type][key]=store.today();
      localStorage.setItem(prefs,JSON.stringify(data));
      window.dispatchEvent(new Event('brief:preferences-edit'));
      window.dispatchEvent(new Event('brief:feedback'));
      return !active;
    } catch {return null;}
  }
  document.addEventListener('click',e=>{
    const key=e.target.closest('a[data-trial-key]')?.dataset.trialKey;
    if (key && e.isTrusted && !e.defaultPrevented) record(key,'trial');
  });
  window.briefFeedback={state,record};
})();
