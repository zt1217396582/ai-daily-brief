(() => {
  if (window.__aiBriefUI) return;
  window.__aiBriefUI = 1;
  function hideBroken(img) {
    if (img?.matches?.('.brief-visual img,.theme-stamp,.mast-art,.reader-art')) {
      const figure = img.closest('.brief-visual');
      figure?.closest('.illustrated-deck')?.classList.add('without-art');
      (figure || img).hidden = true;
    }
  }
  document.addEventListener('error',e=>hideBroken(e.target),true);
  document.querySelectorAll('.brief-visual img,.theme-stamp,.mast-art').forEach(img=>{
    if (img.complete && !img.naturalWidth) hideBroken(img);
  });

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
  for (const button of document.querySelectorAll('.front-bookmark')) {
    const key = 'developers/#saved:' + button.dataset.repo;
    function show() {
      try {
        const active = saved(key);
        button.setAttribute('aria-pressed', String(active));
        button.textContent = active ? '已收藏' : '收藏';
        button.hidden = false;
      } catch { button.hidden = true; }
    }
    button.addEventListener('click', () => {
      try { setSaved(key, !saved(key)); }
      catch { button.textContent = '无法保存'; }
    });
    for (const type of ['brief:saves','storage','pageshow']) window.addEventListener(type, show);
    show();
  }
  for (const button of document.querySelectorAll('[data-copy-project]')) {
    const path = button.dataset.copyProject;
    const address = /^\d+$/.test(path) ? home + 'developers/projects/' + path + '/' : new URL(path,location.href).href;
    if (!navigator.clipboard?.writeText && !navigator.share) continue;
    button.hidden = false;
    if (!navigator.clipboard?.writeText) button.textContent = '分享链接';
    const original = button.textContent;
    button.setAttribute('aria-live','polite');
    button.addEventListener('click', async () => {
      try {
        if (!navigator.clipboard?.writeText) return await navigator.share({url:address});
        await navigator.clipboard.writeText(address);
        button.textContent = '已复制';
      } catch (e) {
        if (e.name !== 'AbortError') window.prompt('复制项目链接',address);
      }
      setTimeout(() => { button.textContent = original; }, 2400);
    });
  }
  // Preserve selection, nested controls, modified clicks and native history restoration.
  document.addEventListener('click', e => {
    if (e.defaultPrevented || e.button !== 0 || e.shiftKey || e.metaKey || e.ctrlKey || e.altKey ||
        e.target.closest('a,button,input,select,textarea,details,label,summary,[role=button]') ||
        window.getSelection()?.toString()) return;
    const card = e.target.closest('.story, .dev-picks li, .dev-card-primary, .dev-catalog-grid article, .reader-list li, .signal-grid .signal');
    const destination = card?.querySelector('a.headline-link, .project-name a, h3 a, h4 a, .reader-reason + a');
    if (destination) location.assign(destination.href);
  });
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
