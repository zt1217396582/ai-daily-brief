(() => {
  const store=window.briefStore;
  if (!store || window.briefFeedback) return;
  const prefs=store.home+'#interests', load=()=>JSON.parse(localStorage.getItem(prefs)||'{}');
  const recent=(day,days)=>day && day<=store.today() && Date.parse(store.today())-Date.parse(day)<days*86400000;
  function state(key) {
    try {
      const data=load();
      return {learn:data.learn!==false,helpful:!!recent(data.helpful?.[key],14),hidden:data.hidden?.includes(key)};
    } catch {return {learn:false};}
  }
  function dismiss(key) {
    try {
      const data=load();
      if (!key || data.learn===false) return null;
      const keys=new Set(data.hidden||[]);
      data.dismissed||={};
      if (keys.has(key)) {
        keys.delete(key);delete data.dismissed[key];
      } else {
        keys.add(key);data.dismissed[key]=store.today();
        if (data.helpful) delete data.helpful[key];
      }
      data.hidden=[...keys];
      localStorage.setItem(prefs,JSON.stringify(data));
      window.dispatchEvent(new Event('brief:preferences-edit'));
      window.dispatchEvent(new Event('brief:feedback'));
      return keys.has(key);
    } catch {return null;}
  }
  function record(key,type) {
    try {
      const data=load();
      if (!key || data.learn===false || !['helpful','trial'].includes(type)) return null;
      const saved=Object.entries(data[type]||{}).filter(([,d])=>recent(d,type==='helpful'?14:7));
      const active=type==='helpful' && saved.some(([k])=>k===key);
      data[type]=Object.fromEntries(saved.filter(([k])=>k!==key).slice(-99));
      if (!active) data[type][key]=store.today();
      if (type==='helpful' && !active && data.hidden?.includes(key)) {
        data.hidden=data.hidden.filter(k=>k!==key);
        delete data.dismissed?.[key];
      }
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
  window.briefFeedback={state,record,dismiss};
})();
