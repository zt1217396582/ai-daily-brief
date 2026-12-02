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
