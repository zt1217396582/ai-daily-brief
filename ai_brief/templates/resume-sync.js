// An independent, opt-in bookmark for the compact reader. Only deliberate opens
// and changes of section are checkpoints. Merely visiting never moves the marker.
(() => {
  const account=window.briefAccount, home=document.querySelector('.brand')?.href;
  if (!account || !home) return;
  const root=document.querySelector('#resume-sync');
  const prefix=account.prefix+home+'.resume.', key=prefix+'enabled', queue=prefix+'pending', last=prefix+'remote';
  const get=k=>{try{return localStorage.getItem(k);}catch{return null;}};
  function read(k) {try{return JSON.parse(get(k));}catch{return null;}}
  const on=()=>get(key);
  const emit=()=>window.dispatchEvent(new Event('brief:resume'));
  let timer, busy=false, again=false, failures=0, pulled=0;
  function status(label,warning=false) {
    const enabled=!!on();
    window.briefSyncStatus?.('resume',enabled,label,warning);
    if (!root) return;
    root.hidden=false;
    root.dataset.warning=String(warning);
    root.querySelector('a').hidden=account.active;
    root.querySelector('[data-start-resume]').hidden=enabled || !account.active;
    root.querySelector('[data-stop-resume]').hidden=!enabled;
    root.querySelector('[data-sync-resume]').hidden=!enabled || !account.active;
    root.querySelector('[role=status]').textContent=enabled ? label : '未开启 · 在每台常用设备上分别开启。';
  }
  function schedule(ms=250) {
    clearTimeout(timer);
    if (account.active && on() && navigator.onLine) timer=setTimeout(sync,ms);
  }
  function start() {
    if (!on()) return status('');
    if (!account.active) return status('连接 GitHub 后继续同步。',true);
    if (!navigator.onLine) return status('离线 · 联网后自动同步。');
    if (read(queue) || Date.now()-pulled>8000) {
      status('正在检查续读位置…');
      schedule();
    }
  }
  async function sync() {
    const token=on();
    if (!token || !account.active || !navigator.onLine) return;
    if (busy) {again=true;return;}
    busy=true;
    try {
      const sent=read(queue);
      const {entries}=await account.request('/resume',sent?{changes:[sent]}:undefined);
      if (token!==on() || !account.active) return;
      if (!Array.isArray(entries)) throw new Error('damaged');
      const point=entries[0];
      if (point && point[2]>(read(last)?.[2]||0)) localStorage.setItem(last,JSON.stringify(point));
      if (sent && get(queue)===JSON.stringify(sent)) localStorage.removeItem(queue);
      if (get(queue)) again=true;
      pulled=Date.now();failures=0;
      status('已同步 · '+new Date(pulled).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'}));
      emit();
    } catch {
      if (token===on()) {
        status('续读未同步 · 保留本机位置，可重试。',true);
        if (++failures<=3) schedule(5000*failures);
      }
    } finally {
      busy=false;
      if (again) {again=false;schedule(800);}
    }
  }
  function stop() {
    clearTimeout(timer);
    for (const k of [key,last,queue]) localStorage.removeItem(k);
    pulled=0;failures=0;
    status('');emit();
  }
  window.briefResume={
    latest:()=>on() && account.active ? read(last) : window.briefProgressSync?.latest(),
    save(v) {
      if (!on() || !account.active) return;
      try {
        const at=Math.max(Date.now(),(read(last)?.[2]||0)+1,(read(queue)?.[2]||0)+1);
        const point=['position',v,at];
        if (JSON.stringify(point).length>30000) v.baseline=[];
        localStorage.setItem(queue,JSON.stringify(point));
        localStorage.setItem(home+'#inbox-position-at',String(at));
        status(navigator.onLine?'等待同步续读位置…':'离线 · 已保存在本机。');
        schedule(900);
      } catch {status('无法保存续读位置。',true);}
    }
  };
  if (root) {
    root.querySelector('[data-start-resume]').onclick=()=>{
      if (on() || !account.active) return;
      try {localStorage.setItem(key,crypto.randomUUID());start();}
      catch {status('浏览器未允许保存设置。',true);}
    };
    root.querySelector('[data-sync-resume]').onclick=()=>schedule(0);
    root.querySelector('[data-stop-resume]').onclick=stop;
  }
  for (const name of ['online','offline','brief:account','pageshow','focus'])
    window.addEventListener(name,start);
  window.addEventListener('brief:disconnect',stop);
  window.addEventListener('storage',e=>{
    if (e.key===last || e.key===key) emit();
    if (e.key===key) start();
  });
  document.addEventListener('visibilitychange',()=>{
    if (!document.hidden) start();
    else if (get(queue)) sync();
  });
  account.ready.then(start);
})();
