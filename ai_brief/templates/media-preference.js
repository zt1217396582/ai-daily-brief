// Use the same preference before first paint and after returning to a cached page.
(() => {
  const root = document.documentElement;
  const home = new URL('.', document.currentScript.src).href;
  const photoKey = home + '#source-images';
  window.__briefSourcePhotos = () => {
    const defaultOn = root.hasAttribute('data-home-photos') ||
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
})();
