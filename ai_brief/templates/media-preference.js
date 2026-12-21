// Use the same preference before first paint and after returning to a cached page.
(() => {
  const root = document.documentElement;
  const home = new URL('.', document.currentScript.src).href;
  const photoKey = home + '#source-images';
  window.__briefSourcePhotos = () => {
    const defaultOn = root.hasAttribute('data-news-photos') ||
      new URLSearchParams(location.search).get('images') === 'source';
    try {
      const choice = localStorage.getItem(photoKey);
      if (choice !== null) return choice === '1';
      return defaultOn || sessionStorage.getItem(photoKey) === '1';
    } catch { return defaultOn; }
  };
  root.classList.toggle('source-images', window.__briefSourcePhotos());
  try {
    root.classList.toggle('text-only', localStorage.getItem(home + '#text-only') === '1');
    const theme = localStorage.getItem(home + '#theme');
    if (theme === 'dark' || theme === 'light') root.dataset.theme = theme;
  } catch { /* Storage is optional. */ }
  // Reserve the default summary layout until the story buttons are enhanced.
  // Release it even if the deferred reader fails to load.
  let mode;
  try { mode=localStorage.getItem(home+'#reader-mode'); } catch {}
  if ((!mode || mode==='quick') && !location.hash) {
    root.dataset.readerBoot='';
    document.addEventListener('DOMContentLoaded',()=>delete root.dataset.readerBoot,{once:true});
  }
  if (root.hasAttribute('data-project-list')) {
    const params=new URLSearchParams(location.search);
    window.briefLayout=()=>{
      const query=new URLSearchParams(location.search).get('layout');
      if (['large','compact','gallery'].includes(query)) return query;
      try {
        const value=localStorage.getItem(home+'#project-layout');
        if (['compact','gallery'].includes(value)) return value;
      } catch {}
      return 'large';
    };
    const view=window.briefLayout();
    const images=root.classList.contains('source-images') && !root.classList.contains('text-only');
    root.dataset.projectView=view==='gallery' && !images ? 'compact' : view;
    root.dataset.projectBoot=['q','trial','lane','skill','shelf','topic','saved','lang','sort'].some(k=>params.get(k)) ? 'filter' : 'all';
    document.addEventListener('DOMContentLoaded',()=>{
      delete root.dataset.projectBoot;
      // Keep all server-rendered text and links if the enhanced controls never arrived.
      if (!document.querySelector('.project-views:not([hidden])')) delete root.dataset.projectView;
    },{once:true});
  }
})();
