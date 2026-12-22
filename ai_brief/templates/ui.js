(() => {
  if (window.__aiBriefUI) return;
  window.__aiBriefUI = 1;
  function hideBroken(img) {
    if (img?.classList?.contains('project-motion')) return;
    if (img?.matches?.('.brief-visual img,.theme-stamp,.mast-art,.reader-art,.dev-illustration')) {
      const figure = img.closest('.brief-visual');
      if (figure?.dataset.kind === 'source') {
        // Preserve the reserved area if a publisher revokes or moves an image.
        const link = figure.querySelector('a.inspect-visual');
        if (!link) return;
        if (link.dataset.backup) {
          link.dataset.photo = link.dataset.original = link.dataset.backup;
          delete link.dataset.backup;
          img.remove();
          mountPhoto(link);
          return;
        }
        figure.classList.add('press-unavailable');
        link.classList.remove('inspect-visual');
        link.classList.add('press-missing');
        link.removeAttribute('aria-label');
        if (figure.closest('.daily-stream .story')) {
          link.textContent = '原图未载入';
          const action = document.createElement('span');
          action.textContent = '查看原文 ↗';
          link.append(action);
        } else {
          link.textContent = figure.closest('.project-pair,.project-intro') ? '到项目页看图 ↗' : '图片未载入，前往原文 ↗';
        }
        return;
      }
      if (figure?.dataset.kind === 'chart' && figure.querySelector('.figure-data')) {
        img.closest('.inspect-visual').hidden = true;
      } else {
        (figure || img).hidden = true;
      }
    }
  }
  document.addEventListener('error',e=>hideBroken(e.target),true);
  document.querySelectorAll('.brief-visual img,.theme-stamp,.mast-art,.dev-illustration').forEach(img=>{
    if (img.complete && !img.naturalWidth) hideBroken(img);
  });

  const brand = document.querySelector('.brand');
  if (!brand) return;
  const home = brand.href;
  const themeKey = home + '#theme';
  const root = document.documentElement;
  const media = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

  // Only the surface under a fine pointer receives a highlight. The coordinates
  // are transient, stay in this document and never enter the reading history.
  const motion = window.matchMedia?.('(prefers-reduced-motion: no-preference) and (hover: hover) and (pointer: fine)');
  if (motion) {
    const surfaces = '.project-mast,.must-read.lead,.single-story';
    let frame = 0, current = null, x = 0, y = 0;
    function clearLight() {
      cancelAnimationFrame(frame);
      frame = 0;
      current?.removeAttribute('data-lit');
      current = null;
    }
    function paintLight() {
      frame = 0;
      if (!current?.isConnected) return clearLight();
      const rect = current.getBoundingClientRect();
      current.style.setProperty('--light-x', Math.round(x - rect.left) + 'px');
      current.style.setProperty('--light-y', Math.round(y - rect.top) + 'px');
      if (!current.hasAttribute('data-lit')) current.setAttribute('data-lit', '');
    }
    function point(event) {
      const next = event.pointerType === 'touch' ? null : event.target.closest(surfaces);
      if (current !== next) clearLight();
      if (!next) return;
      current = next;
      x = event.clientX;
      y = event.clientY;
      if (!frame) frame = requestAnimationFrame(paintLight);
    }
    function watchLights() {
      if (motion.matches && !root.classList.contains('text-only')) {
        document.addEventListener('pointermove', point, {passive:true});
      } else {
        document.removeEventListener('pointermove', point);
        clearLight();
      }
    }
    document.addEventListener('pointerleave', clearLight);
    window.addEventListener('blur', clearLight);
    window.addEventListener('scroll', clearLight, {passive:true});
    window.addEventListener('brief:photos', watchLights);
    motion.addEventListener?.('change', watchLights);
    watchLights();
  }

  const topLink = document.querySelector('.to-start');
  if (topLink) {
    function reflectScroll() {
      const atStart = window.scrollY < window.innerHeight;
      if (topLink.hidden !== atStart) topLink.hidden = atStart;
    }
    window.addEventListener('scroll', reflectScroll, {passive:true});
    window.addEventListener('resize', reflectScroll);
    window.addEventListener('pageshow', reflectScroll);
    reflectScroll();
  }

  const photoKey = home + '#source-images';
  const photoSwitches = document.querySelectorAll('.photo-control');
  const sources = () => document.querySelectorAll('a[data-photo]');
  const localProject = document.querySelector('.project-pair .visual-project,.project-intro .visual-single');
  const viaLink = new URLSearchParams(location.search).get('images') === 'source';
  let active = root.classList.contains('source-images');
  if (viaLink && active) {
    try { sessionStorage.setItem(photoKey, '1'); } catch {}
  }

  function mountPhoto(link) {
    if (!link.isConnected || link.querySelector('img') || !link.matches('.inspect-visual,.press-focus') ||
        !active || root.classList.contains('text-only')) return;
    const img = new Image();
    img.referrerPolicy = 'no-referrer';
    if (!observer) img.loading = 'lazy';
    img.decoding = 'async';
    img.alt = link.dataset.description;
    if (link.classList.contains('press-focus')) {
      img.fetchPriority = 'high';
      img.addEventListener('error', () => { img.hidden = true; });
    }
    img.addEventListener('load', async () => {
      if (img.naturalWidth < 220 || img.naturalHeight < 105) {
        if (link.classList.contains('press-focus')) img.hidden = true;
        else hideBroken(img);
        return;
      }
      if (link.closest('.project-pair,.project-intro,.game-project,.pair-shot')) {
        link.closest('figure').style.setProperty('--preview-ratio', (img.naturalWidth / img.naturalHeight).toFixed(3));
      }
      if (img.decode && link.closest('.project-pair,.project-intro')) {
        // The network may finish well before the first frame of a large demo paints.
        try { await img.decode(); } catch { return hideBroken(img); }
      }
      link.classList.add('ready');
    }, {once:true});
    link.prepend(img);
    img.src = link.dataset.photo;
  }

  const observer = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
    for (const row of entries) if (row.isIntersecting) {
      observer.unobserve(row.target);
      mountPhoto(row.target);
    }
  }, {rootMargin:document.querySelector('.dev-subbar') ? '280px' : '30px'}) : null;
  function drawPhotos() {
    const enabled = active && !root.classList.contains('text-only');
    root.classList.toggle('source-images', active);
    window.dispatchEvent(new CustomEvent('brief:photos',{detail:enabled}));
    for (const button of photoSwitches) {
      button.hidden = !sources().length && !localProject;
      button.setAttribute('aria-pressed', String(enabled));
      button.title = enabled ? '关闭原站图片预览' : '开启后浏览器会从原网站加载配图';
    }
    observer?.disconnect();
    if (!enabled) return;
    for (const link of sources()) {
      if (observer) observer.observe(link);
      else mountPhoto(link);
    }
  }
  for (const button of photoSwitches) button.addEventListener('click', () => {
    active = !active || root.classList.contains('text-only');
    try { sessionStorage.removeItem(photoKey); } catch {}
    try {
      // Absence means use the page default. An explicit opt-out must survive reloads.
      localStorage.setItem(photoKey, active ? '1' : '0');
      if (active) localStorage.removeItem(artKey);
    } catch {}
    if (viaLink) {
      const current = new URL(location.href);
      current.searchParams.delete('images');
      history.replaceState(history.state, '', current);
    }
    if (active) setReadingMode(false);
    else drawPhotos();
  });

  const artKey = home + '#text-only';
  const artToggle = document.querySelector('.art-toggle');
  const display = artToggle?.closest('.display-tools');
  if (display) {
    display.hidden = false;
    document.addEventListener('click', e => {
      if (display.open && !display.contains(e.target)) display.open=false;
    });
    display.addEventListener('keydown', e => {
      if (e.key==='Escape') { display.open=false; display.querySelector('summary').focus(); }
    });
    display.addEventListener('focusout', e => {
      if (e.relatedTarget && !display.contains(e.relatedTarget)) display.open=false;
    });
  }
  window.addEventListener('brief:pick-photos',drawPhotos);
  function setReadingMode(textOnly) {
    root.classList.toggle('text-only', textOnly);
    drawPhotos();
    if (!artToggle) return;
    artToggle.hidden = false;
    artToggle.textContent = textOnly ? '看配图' : '纯文字';
    artToggle.title = textOnly ? '恢复图片和图表' : '隐藏配图，保留正文与数据表';
  }
  function readDisplay() {
    active = window.__briefSourcePhotos?.() ?? active;
    try { setReadingMode(localStorage.getItem(artKey) === '1'); }
    catch { setReadingMode(root.classList.contains('text-only')); }
  }
  readDisplay();
  artToggle?.addEventListener('click', () => {
    const next = !root.classList.contains('text-only');
    try {
      if (next) localStorage.setItem(artKey, '1');
      else localStorage.removeItem(artKey);
    } catch {}
    setReadingMode(next);
  });
  window.addEventListener('pageshow', readDisplay);
  window.addEventListener('storage', e => {
    if (!e.key || e.key === artKey || e.key === photoKey) readDisplay();
  });

  // Ordinary links still open the full asset with JS turned off or in a new tab.
  if (window.HTMLDialogElement?.prototype.showModal) {
    const viewer = document.createElement('dialog');
    viewer.className = 'visual-viewer';
    viewer.setAttribute('aria-label', '查看大图');
    viewer.innerHTML =
      '<div class="viewer-controls">' +
        '<div class="viewer-nav">' +
          '<button type="button" aria-label="上一张" aria-keyshortcuts="ArrowLeft" title="上一张（←）" class="viewer-prev"></button>' +
          '<span class="viewer-count"></span>' +
          '<button type="button" aria-label="下一张" aria-keyshortcuts="ArrowRight" title="下一张（→）" class="viewer-next"></button>' +
        '</div>' +
        '<button type="button" class="viewer-locate"></button>' +
        '<button type="button" class="viewer-size">放大</button>' +
        '<button type="button" class="viewer-close" aria-label="关闭大图" title="关闭（Esc）" autofocus>×</button>' +
      '</div>' +
      '<div class="viewer-pane" role="region" aria-label="大图，放大后可用方向键滚动" tabindex="0">' +
        '<img referrerpolicy="no-referrer" alt=""><p role="status" hidden>大图暂时无法加载，请通过下方来源查看。</p>' +
      '</div>' +
      '<div class="viewer-caption" aria-live="polite" aria-atomic="true"><strong></strong><p></p><div></div></div>';
    const pane = viewer.querySelector('.viewer-pane');
    const full = pane.querySelector('img');
    const failure = pane.querySelector('p');
    const caption = viewer.querySelector('.viewer-caption');
    const zoom = viewer.querySelector('.viewer-size');
    const locate = viewer.querySelector('.viewer-locate');
    const nav = viewer.querySelector('.viewer-nav');
    const counter = viewer.querySelector('.viewer-count');
    let items = [], position = 0, opener, touch;
    function resize(expanded) {
      viewer.classList.toggle('enlarged', expanded);
      zoom.textContent = expanded ? '适应窗口' : '放大';
      pane.scrollTop = pane.scrollLeft = 0;
      if (expanded) pane.focus({preventScroll:true});
    }
    function showImage(index) {
      position = (index + items.length) % items.length;
      const link = items[position];
      const card = link.closest('.view-card,.story');
      const title = card?.querySelector('.project-name,.headline-link,h1,h2,h3')?.textContent.trim();
      counter.textContent = (position+1)+' / '+items.length;
      nav.hidden = locate.hidden = items.length<2;
      locate.textContent = card?.matches('.view-card') ? '定位项目' : '定位报道';
      caption.querySelector('strong').textContent = title || '';
      caption.querySelector('p').textContent = card?.querySelector('.dev-purpose')?.textContent.trim() || '';
      const credit = link.closest('figure').querySelector('figcaption').cloneNode(true);
      credit.querySelector('details')?.remove();
      caption.querySelector('div').replaceChildren(...credit.childNodes);
      resize(false);
      viewer.scrollTop = 0;
      full.hidden = zoom.hidden = false;
      failure.hidden = true;
      full.alt = link.querySelector('img:not(.project-motion)')?.alt || link.dataset.description || '';
      pane.setAttribute('aria-busy','true');
      // Only request the current image, even when a long list uses lazy previews.
      full.src = link.dataset.original || link.dataset.photo || link.href;
    }
    full.addEventListener('load', () => pane.removeAttribute('aria-busy'));
    full.addEventListener('error', () => {
      if (!viewer.open) return;
      const preview = items[position].dataset.photo;
      if (preview && full.src !== new URL(preview, location.href).href) {
        full.src = preview;
        return;
      }
      pane.removeAttribute('aria-busy');
      full.hidden = zoom.hidden = true;
      failure.hidden = false;
    });
    zoom.addEventListener('click', () => resize(!viewer.classList.contains('enlarged')));
    full.addEventListener('click', () => zoom.click());
    nav.querySelector('.viewer-prev').addEventListener('click', () => showImage(position-1));
    nav.querySelector('.viewer-next').addEventListener('click', () => showImage(position+1));
    viewer.addEventListener('keydown', e => {
      if (nav.hidden || viewer.classList.contains('enlarged') || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
      if (e.key==='ArrowLeft' || e.key==='ArrowRight') {
        e.preventDefault();
        showImage(position+(e.key==='ArrowLeft' ? -1 : 1));
      }
    });
    pane.addEventListener('touchstart', e => {
      touch = e.touches.length===1 && !nav.hidden && !viewer.classList.contains('enlarged') ? e.touches[0] : null;
    }, {passive:true});
    pane.addEventListener('touchend', e => {
      if (!touch) return;
      const dx=e.changedTouches[0].clientX-touch.clientX, dy=e.changedTouches[0].clientY-touch.clientY;
      touch=null;
      if (Math.abs(dx)>52 && Math.abs(dx)>Math.abs(dy)*1.6) showImage(position+(dx<0 ? 1 : -1));
    }, {passive:true});
    locate.addEventListener('click', () => viewer.close('locate'));
    viewer.addEventListener('click', e => {
      if (e.target === viewer || e.target.closest('.viewer-close')) viewer.close();
    });
    viewer.addEventListener('close', () => {
      if (viewer.open) return;
      full.removeAttribute('src');
      if (viewer.returnValue==='locate') {
        const card = items[position].closest('.view-card,.story');
        (card.querySelector('.project-name a,.headline-link') || items[position]).focus({preventScroll:true});
        card.scrollIntoView({block:'start'});
      } else opener.focus({preventScroll:true});
      items = [];
    });
    function eligible(link) {
      return link.origin===location.origin || !!link.dataset.photo;
    }
    document.addEventListener('click', e => {
      const link = e.target.closest('a.inspect-visual');
      if (!link || !eligible(link) || e.defaultPrevented || e.button !== 0 ||
          e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      opener = link;
      const group = link.closest('.view-card') ? '.view-card' : link.closest('.story') ? '.story' : '';
      items = group ? [...document.querySelectorAll(group+' a.inspect-visual')].filter(item=>
        eligible(item) && item.getClientRects().length) : [link];
      if (!items.includes(link)) items=[link];
      if (!viewer.isConnected) document.body.append(viewer);
      viewer.returnValue='';
      showImage(items.indexOf(link));
      viewer.showModal();
    });
  }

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
    for (const bar of document.querySelectorAll('meta[name="theme-color"]')) {
      bar.content = active === 'dark' ? '#0b111d' : '#ffffff';
    }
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
      const change = () => applyTheme(currentStoredTheme() || next);
      if (document.startViewTransition && !root.classList.contains('text-only')
          && matchMedia('(prefers-reduced-motion: no-preference)').matches) {
        document.startViewTransition(change);
      } else change();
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
        if ((k.startsWith(devPrefix) || k.startsWith(home+'references/')) && localStorage.getItem(k) === '1') total++;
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
    window.dispatchEvent(new CustomEvent('brief:annotation',{detail:key}));
  }
  function value(key) { return key.startsWith('issues/') ? 'saved' : '1'; }
  function saved(key) { return localStorage.getItem(home + key) === value(key); }
  function announce(key) { window.dispatchEvent(new CustomEvent('brief:saves', {detail:key})); }
  function setSaved(key, active, undo=false) {
    if (active) {
      if (!undo) saveMeta(key, {added:today(), seen:today(), seenAt:Date.now(), time:Date.now()});
      localStorage.setItem(home + key, value(key));
    } else localStorage.removeItem(home + key);
    announce(key);
  }
  window.briefStore = {home, today, metadata, saveMeta, saved, setSaved};
  if (document.querySelector('#hot-projects,#late-releases,#official,.practice-more')) {
    const jump=()=>{
      if (!/^#(?:hot-projects|hot-\d+|notice-[\w-]+|practice-[\w-]+|late-releases|official)$/.test(location.hash)) return;
      const target=document.getElementById(location.hash.slice(1));
      const panel=target?.closest('details');
      if (!panel || panel.open) return;
      panel.open=true;
      requestAnimationFrame(()=>target.scrollIntoView({block:'start'}));
    };
    jump();
    window.addEventListener('hashchange',jump);
  }
  const tracks = [...document.querySelectorAll('[data-track]')];
  if (tracks.length) {
    const interestKey = home + '#interests';
    function interests() {
      const data = JSON.parse(localStorage.getItem(interestKey)) || {};
      return {...data, words:Array.isArray(data.words) ? data.words : []};
    }
    const matches = (a,b) => a.toLowerCase() === b.toLowerCase();
    function sync() {
      try {
        const {words} = interests();
        for (const button of tracks) {
          const active = words.some(w => matches(w,button.dataset.track));
          button.hidden = false;
          button.setAttribute('aria-pressed',String(active));
          button.textContent = active ? '已追踪 ✓' : '＋ 追踪';
          button.setAttribute('aria-label',(active ? '取消追踪 ' : '追踪 ') + button.dataset.track);
        }
      } catch { tracks.forEach(b => b.hidden=true); }
    }
    for (const button of tracks) button.addEventListener('click', () => {
      try {
        const options = interests(), term = button.dataset.track;
        options.words = options.words.some(w => matches(w,term)) ?
          options.words.filter(w => !matches(w,term)) : [...options.words,term];
        localStorage.setItem(interestKey, JSON.stringify(options));
        window.dispatchEvent(new Event('brief:preferences-edit'));
        sync();
      } catch { button.textContent = '本机保存失败'; }
    });
    sync();
    window.addEventListener('storage', e => { if (!e.key || e.key === interestKey) sync(); });
    window.addEventListener('pageshow', sync);
    try {
      const state = JSON.parse(localStorage.getItem(home+'#read-items-v1')) || {};
      const through = localStorage.getItem(home+'#reading-progress') || '';
      for (const line of document.querySelectorAll('.product-history')) {
        const rows = [...line.querySelectorAll('[data-report]')];
        const seen = rows.findIndex(({dataset:d}) => state.items?.[d.report] ??
          (d.reportDay <= through && (!state.throughAt || Date.parse(d.arrival)<=state.throughAt)));
        if (seen < 0) continue;
        for (const row of rows.slice(0,seen)) {
          const d = row.dataset;
          if (d.reportDay <= rows[seen].dataset.reportDay) continue;
          row.dataset.new = '';
          row.querySelector('span').append(' · 上次读到后新增');
        }
        rows[seen].querySelector('span').append(' · 已读至此');
      }
    } catch {}
  }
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
        e.target.closest('a,button,input,select,textarea,figure,details,label,summary,[role=button],.desk-toolbar') ||
        window.getSelection()?.toString()) return;
    const card = e.target.closest('.story, .dev-picks li, .dev-card-primary, .dev-catalog-grid article, .reader-list li, .signal-grid .signal');
    // Keep headlines as permalinks. The surrounding article opens in place.
    const toggle = card?.querySelector('.quick-tools:not([hidden]) button,.past-more:not([hidden])');
    if (toggle && !e.target.closest('.story-actions-bar,.story-details')) {
      toggle.click();
      return;
    }
    const more = card?.querySelector('.pick-toggle');
    if (more && !e.target.closest('.reader-actions')) { more.click(); return; }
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
      if (saved(key)) saveMeta(key, {added:today(), seen:today(), seenAt:Date.now(), time:Date.now()});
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
