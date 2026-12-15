// Read only the display preferences before the first paint.
(() => {
  try {
    const root = document.documentElement;
    const home = new URL('.', document.currentScript.src).href;
    root.classList.toggle('text-only', localStorage.getItem(home + '#text-only') === '1');
    const original = new URLSearchParams(location.search).get('images') === 'source';
    const usePhotos = original || localStorage.getItem(home + '#source-images') === '1' ||
      sessionStorage.getItem(home + '#source-images') === '1';
    root.classList.toggle('source-images', usePhotos);
    const theme = localStorage.getItem(home + '#theme');
    if (theme === 'dark' || theme === 'light') root.dataset.theme = theme;
  } catch { /* Storage is optional. */ }
})();
