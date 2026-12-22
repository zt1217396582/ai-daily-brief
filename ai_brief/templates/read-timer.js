// Only one deliberately opened item can earn reading time in a tab.
(() => {
  let active, timer, observer;
  function stop(key) {
    if (key!==undefined && active?.key!==key) return;
    clearTimeout(timer);
    observer?.disconnect();
    active=null;
  }
  function schedule() {
    clearTimeout(timer);
    if (!active?.visible || document.hidden) return;
    const reading=active;
    timer=setTimeout(()=>{
      if (active!==reading || document.hidden || !reading.target.getClientRects().length) return;
      stop();
      if (!reading.target.closest('#dense-reader')) window.briefHandoff?.fromPage(reading.key,reading.target);
      reading.finish();
    },3000);
  }
  function watch(key,target,finish) {
    // Moving between sections of the same open project keeps its elapsed time.
    if (active && active.key===key && active.target===target) return;
    stop();
    const reading={key,target,finish,visible:true};
    active=reading;
    if (!window.IntersectionObserver) return schedule();
    observer=new IntersectionObserver(entries=>{
      if (active!==reading) return;
      reading.visible=entries.at(-1).isIntersecting;
      schedule();
    });
    observer.observe(target);
  }
  document.addEventListener('visibilitychange',schedule);
  window.addEventListener('pagehide',()=>stop());
  window.briefReadTimer={watch,stop};
})();
