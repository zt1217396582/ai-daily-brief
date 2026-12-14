(() => {
  if (window.__aiBriefUI) return;
  window.__aiBriefUI = 1;

  const brand = document.querySelector('.brand');
  if (!brand) return;
  const home = brand.href;
  const themeKey = home + '#theme';
  const root = document.documentElement;
  const media = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

  function systemDark() {
    return Boolean(media && media.matches);
  }

  function currentStoredTheme() {
    try {
      const v = localStorage.getItem(themeKey);
      return v === 'light' || v === 'dark' ? v : '';
    } catch {
      return '';
    }
  }

  function effectiveTheme(stored) {
    return stored || (systemDark() ? 'dark' : 'light');
  }

  function applyTheme(stored) {
    if (stored === 'light' || stored === 'dark') {
      root.dataset.theme = stored;
    } else {
      delete root.dataset.theme;
    }
    const active = effectiveTheme(stored);
    for (const btn of document.querySelectorAll('.theme-toggle')) {
      btn.hidden = false;
      btn.dataset.activeTheme = active;
      const nextLabel = active === 'dark' ? '切换为浅色模式' : '切换为深色模式';
      btn.setAttribute('aria-label', nextLabel);
      btn.setAttribute('title', nextLabel);
    }
  }

  applyTheme(currentStoredTheme());

  for (const btn of document.querySelectorAll('.theme-toggle')) {
    btn.addEventListener('click', () => {
      const active = effectiveTheme(currentStoredTheme());
      const next = active === 'dark' ? 'light' : 'dark';
      try {
        if ((next === 'dark') === systemDark()) localStorage.removeItem(themeKey);
        else localStorage.setItem(themeKey, next);
      } catch {}
      applyTheme(currentStoredTheme() || next);
    });
  }

  media?.addEventListener?.('change', () => {
    if (!currentStoredTheme()) applyTheme('');
  });

  function updateSavedBadge() {
    const badges = document.querySelectorAll('.saved-count-badge');
    if (!badges.length) return;
    let total = 0;
    try {
      const devPrefix = home + 'developers/#saved:';
      const issuePrefix = home + 'issues/';
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (!k) continue;
        if (k.startsWith(devPrefix) && localStorage.getItem(k) === '1') total++;
        else if (k.startsWith(issuePrefix) && k.includes('#item-') && localStorage.getItem(k) === 'saved') total++;
      }
    } catch {
      total = 0;
    }
    for (const badge of badges) {
      badge.textContent = total > 99 ? '99+' : String(total);
      badge.hidden = total === 0;
    }
  }

  // The original bookmark keys also power archive filters and existing exports.
  const today = (ms = Date.now()) => new Date(ms + 8 * 3600000).toISOString().slice(0, 10);
  const memory = key => home + '#reading:' + key;
  function metadata(key) {
    try { return JSON.parse(localStorage.getItem(memory(key))) || {}; }
    catch { return {}; }
  }
  function saveMeta(key, changes) {
    localStorage.setItem(memory(key), JSON.stringify({...metadata(key), ...changes}));
  }
  function value(key) { return key.startsWith('issues/') ? 'saved' : '1'; }
  function saved(key) { return localStorage.getItem(home + key) === value(key); }
  function announce(key) { window.dispatchEvent(new CustomEvent('brief:saves', {detail:key})); }
  function setSaved(key, active, undo=false) {
    if (active) {
      if (!undo) saveMeta(key, {added:today(), seen:today(), time:Date.now()});
      localStorage.setItem(home + key, value(key));
    } else localStorage.removeItem(home + key);
    announce(key);
  }
  window.briefStore = {home, today, metadata, saveMeta, saved, setSaved};
  window.addEventListener('brief:saves', updateSavedBadge);
  document.addEventListener('click', event => {
    const target = event.target.closest('.save-story, .dev-bookmark');
    if (!target) return;
    const link = target.closest('article')?.querySelector('.item-link');
    const key = target.dataset.repo ? 'developers/#saved:' + target.dataset.repo :
      new URL(link.dataset.editionLink || link.href, location.href).href.slice(home.length);
    try {
      if (saved(key)) saveMeta(key, {added:today(), seen:today(), time:Date.now()});
      announce(key);
    } catch { /* The original save control reports blocked storage. */ }
  });
  updateSavedBadge();
  window.addEventListener('click', e => {
    if (e.target.closest('.dev-bookmark, .save-story, .saved-group button, #collection-import button')) {
      setTimeout(updateSavedBadge, 0);
    }
  });
  window.addEventListener('storage', e => {
    if (!e.key || e.key === themeKey) applyTheme(currentStoredTheme());
    updateSavedBadge();
  });
  window.addEventListener('pageshow', () => {
    applyTheme(currentStoredTheme());
    updateSavedBadge();
  });
})();
