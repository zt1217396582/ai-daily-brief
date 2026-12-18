(() => {
  const script = document.currentScript;
  const status = document.querySelector('[data-reader-status]');
  const prefs = document.getElementById('preferences');
  const follow = document.querySelector('[data-following]');
  const rec = document.querySelector('[data-recommend]');
  const library = document.getElementById('saved-sections');
  if (!follow && !rec && !library) return;
  const {home, today, saved, metadata, setSaved} = window.briefStore;
  const preferenceKey = home + '#interests';
  const dayMs = 86400000;
  function message(text) { if (status) status.textContent = text; }
  function node(name, text, cls) {
    const el = document.createElement(name);
    el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }
  function link(href, title) {
    const el = node('a', title);
    el.href = new URL(href, home).href;
    return el;
  }
  function button(text, action, label) {
    const el = node('button', text);
    el.type = 'button';
    if (label) el.setAttribute('aria-label', label);
    el.addEventListener('click', action);
    return el;
  }
  function readPrefs() {
    let raw;
    try { raw = JSON.parse(localStorage.getItem(preferenceKey)); } catch {}
    return {topics: {}, words: [], hidden: [], ...raw};
  }
  function setup({rows, interests}) {
    const watch=window.briefWatch;
    const all = Object.entries(rows).map(([key, row]) => ({...row, key,
      text: [row.title,row.summary,row.tags,row.impact].join(' ').normalize('NFKC').toLowerCase()}));
    // Legacy bookmarks have no reliable creation date. Start tracking from
    // the first local visit, without counting them as additions this week.
    for (const row of all) {
      if (saved(row.key) && !metadata(row.key).seen) {
        try { window.briefStore.saveMeta(row.key, {seen:today()}); }
        catch { message('存储空间不足，暂时无法记录收藏进展。'); }
      }
    }
    let options = readPrefs();
    const newest = all.reduce((day, r) => day > r.day ? day : r.day, '1970-01-01');
    const cutoff = Date.parse(newest) - 13 * dayMs;
    function current(key) {
      const setting = options.topics[key];
      return setting?.until && setting.until <= today() ? '' : setting?.mode || '';
    }
    function persist(text) {
      try { localStorage.setItem(preferenceKey, JSON.stringify(options)); }
      catch { options = readPrefs(); text = '当前浏览器无法保存偏好。'; }
      message(text);
      refresh();
    }
    function preferences() {
      if (!prefs) return;
      prefs.hidden = false;
      prefs.querySelector('summary span').textContent = ' · ' + Object.keys(interests).filter(key => current(key) === 'follow').length + ' 个方向';
      for (const s of prefs.querySelectorAll('select')) {
        s.value = current(s.dataset.interest);
        s.parentElement.dataset.mode = s.value;
      }
      document.querySelector('[data-restore]').hidden = !options.hidden.length;
    }
    if (prefs) {
      prefs.open = location.hash === '#preferences';
      window.addEventListener('hashchange',()=>{ if (location.hash==='#preferences') prefs.open=true; });
      prefs.addEventListener('change', e => {
        const key = e.target.dataset.interest;
        if (!key) return;
        const mode = e.target.value;
        const until = mode === 'mute' ? today(Date.now() + 14 * dayMs) : '';
        options.topics[key] = {mode, until};
        persist(interests[key] + (until ? ' 将在 ' + until + ' 恢复推荐' : ' 偏好已保存'));
      });
      prefs.querySelector('#reset-interest').addEventListener('click', () => {
        options = {...options,topics:{},hidden:[]};
        persist('已恢复默认推荐，关注、收藏和笔记已保留');
      });
      document.querySelector('[data-restore]').addEventListener('click', () => {
        options.hidden = [];
        persist('已恢复隐藏的条目');
      });
    }
    const tracker=watch.mount({all,button,link,node,message,options:()=>options,save:persist,refresh});
    const week=window.briefWeekly?.({all,newest,interests,node,link,button,message});
    function list(section, matches, empty) {
      if (!section) return;
      section.hidden = false;
      const ul = section.querySelector('.reader-list');
      ul.replaceChildren();
      if (!matches.length) ul.append(node('li', empty, 'minor'));
      for (const row of matches.slice(0, Number(ul.dataset.limit))) {
        const item = node('li', '');
        const content = node('div', '');
        content.append(node('span', row.day.slice(5) + ' · ' + row.kind + ' · ' + row.reason, 'reader-reason'),
          link(row.url, row.title + (row.kind === '材料' ? ' ↗' : '')));
        if (section===follow) {
          if (!row.viewed) item.dataset.fresh='';
          content.querySelector('a').addEventListener('click',()=>{
            if (watch.mark([row])) {
              delete item.dataset.fresh;
              setTimeout(refresh,0);
            }
          });
          if (tracker && row.update && row.summary && row.tracks) content.append(node('p',row.summary));
        }
        if (section === rec) content.append(node('p', row.summary));
        if (section === rec && row.thumb?.startsWith('media/')) {
          const art=document.createElement('img');
          art.alt=''; art.className='reader-art'; art.loading='lazy'; art.decoding='async';
          art.width=74; art.height=52; art.src=new URL(row.thumb,home);
          item.append(art);
        }
        item.append(content);
        const actions = node('div', '', 'reader-actions');
        function restoreFocus() {
          const i = Number(item.dataset.position);
          const target = ul.children[Math.min(i, ul.childElementCount - 1)]?.querySelector('a')
            || section.querySelector('.shelf-heading a, .shelf-heading button:not([hidden])');
          target?.focus({preventScroll:true});
        }
        item.dataset.position = ul.childElementCount;
        if (row.kind !== '材料' && !row.update) {
          const active = saved(row.key);
          actions.append(button(active ? '已收藏' : '收藏', () => {
            try { setSaved(row.key, !active); message(active ? '已移除收藏' : '已加入我的收藏'); restoreFocus(); }
            catch { message('无法更改本机收藏'); }
          }, (active ? '取消收藏 ' : '收藏 ') + row.title));
        }
        if (section === rec) actions.append(button('不感兴趣', () => {
          options.hidden.push(row.key);
          persist('已隐藏此条，可在「我的关注」恢复');
          restoreFocus();
        }, '不感兴趣 ' + row.title));
        if (actions.childElementCount) item.append(actions);
        ul.append(item);
      }
    }
    function refresh() {
      options = readPrefs();
      preferences();
      const targets=watch.targets(options);
      tracker?.controls(targets);
      const pins = all.filter(r => saved(r.key));
      const signals = {};
      const updates = [];
      for (const r of pins) {
        const meta = metadata(r.key);
        if (meta.stage === window.projectLibrary.ignored) continue;
        for (const key of r.topics) signals[key] = Math.min((signals[key] || 0) + 1, 4);
        const event = window.projectLibrary.updates(r,meta).sort((a,b) => b[0].localeCompare(a[0]))[0];
        const waiting = meta.stage === window.projectLibrary.waiting;
        if (event) updates.push({...r, update:true, waiting, day:event[0],
          reason:waiting ? '等待条件有进展 · 请核对' : '收藏有新进展', title:r.title + ' · ' + event[1], url:event[2]});
      }
      const candidates = [];
      for (const r of all) {
        if (r.proof === 0 || saved(r.key) || options.hidden.includes(r.key) || Date.parse(r.day) < cutoff) continue;
        if (r.topics.some(t => current(t) === 'mute')) continue;
        const target=targets.find(t=>watch.matches(t,r));
        const word=target?.name;
        const followed = r.topics.find(t => current(t) === 'follow');
        const related = r.topics.find(t => signals[t]);
        const less = r.topics.some(t => current(t) === 'less');
        const reason = word ? target.kind+' · ' + word : followed ? '关注 · ' + interests[followed] :
          related ? '收藏相关 · ' + interests[related] : interests[r.topics[0]] || '近期收录';
        const weights = {coding:90,tools:88,game:79,graphics:79,ml:68,infra:55};
        const defaults = Math.max(15, ...r.topics.map(t => weights[t] || 0));
        const preference = word ? 100 : followed ? 95 : related ? 73 + signals[related] * 4 :
          (targets.length || Object.keys(interests).some(k => current(k) === 'follow')) ? defaults * .42 : defaults;
        const interest = less ? Math.min(10,preference) : preference;
        const score = .8 * (r.industry ?? 50) + .2 * interest;
        candidates.push({...r, focus:!!followed && !word, reason, score});
      }
      candidates.sort((a,b) => b.score - a.score || b.day.localeCompare(a.day));
      const watched=watch.activeRows(all,targets,cutoff,current,options.hidden);
      const viewState=watch.seen(), shown=new Map();
      for (const r of [...watched,...updates,...candidates.filter(r=>r.focus)]) {
        const key=new URL(r.url,home).href;
        if (!shown.has(key)) shown.set(key,{...r,viewed:viewState.has(watch.idFor(r))});
      }
      const ranked=[...shown.values()].sort((a,b)=>Number(a.viewed)-Number(b.viewed) ||
        b.day.localeCompare(a.day) || Number(!!b.tracks)-Number(!!a.tracks));
      const focus=tracker ? tracker.feed(ranked,viewState) : ranked;
      list(follow,focus,tracker?.empty() || '选择方向或关注技术后，这里会展示近两周收录和收藏进展。');
      week?.update({targets,options,current,pins});
      const used = new Set(focus.slice(0, Number(follow?.querySelector('ul').dataset.limit || 0)).map(r => r.key));
      const existing = new Set([...document.querySelectorAll('.daily-stream .must-read .headline-link, .dev-picks h3 a, .game-brief a')].map(a => a.href));
      const seen = new Set();
      const picks = candidates.filter(r => {
        const url = new URL(r.url, home).href;
        if (used.has(r.key) || existing.has(url) || seen.has(url)) return false;
        seen.add(url);
        return true;
      });
      list(rec, picks, '当前偏好下暂无更多内容，可调整关注设置。');
      if (library) rec.hidden = !pins.length;
    }
    window.addEventListener('storage',e=>{
      if (!e.key || e.key.startsWith(home)) refresh();
    });
    window.addEventListener('brief:tracks',refresh);
    window.addEventListener('brief:layout',refresh);
    window.addEventListener('brief:saves', refresh);
    window.addEventListener('brief:stage', refresh);
    window.addEventListener('pageshow', e => { if (e.persisted) refresh(); });
    if (library) window.startLibrary(rows, {node, button, link, interests});
    refresh();
    if (prefs && ['#my-week','#my-tracks','#preferences'].includes(location.hash)) {
      const target=document.getElementById(location.hash.slice(1));
      if (target && !target.hidden && scrollY<30) target.scrollIntoView();
    }
  }
  try { localStorage.getItem(preferenceKey); }
  catch { message('当前浏览器禁用了本地存储，无法读取收藏与偏好。'); return; }
  // The recommendations are inserted above projects after the static index arrives.
  // Restore this history entry after layout, without overriding a new scroll gesture.
  let restore = null;
  if (rec && document.querySelector('.daily-stream')) {
    const previous = history.state?.briefViewport;
    if (performance.getEntriesByType('navigation')[0]?.type === 'back_forward'
        && previous?.url === location.href && previous.width === innerWidth) restore = previous;
    const cancel = () => { restore = null; };
    for (const event of ['pointerdown','touchstart','keydown','wheel','hashchange'])
      window.addEventListener(event, cancel, {once:true,passive:true});
    document.addEventListener('click', e => {
      if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey ||
          !e.target.closest('a, .story, .dev-picks li, .reader-list li')) return;
      try {
        history.replaceState({...history.state,briefViewport:{url:location.href,width:innerWidth,y:scrollY}},'');
      } catch {}
    },true);
  }
  const index = window.briefIndex ? window.briefIndex() : fetch(script.dataset.reader).then(res => {
    if (!res.ok) throw Error('index unavailable');
    return res.json();
  });
  index.then(data => {
    setup(data);
    if (!restore) return;
    const resume = () => requestAnimationFrame(() => {
      if (restore && restore.url === location.href) window.scrollTo({top:restore.y,behavior:'instant'});
      restore = null;
    });
    if (document.readyState === 'complete') resume();
    else window.addEventListener('pageshow', resume, {once:true});
  }).catch(() => message('阅读索引暂时无法打开，请刷新重试。本机收藏未更改。'));
})();
