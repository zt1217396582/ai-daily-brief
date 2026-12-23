(() => {
  const form = document.querySelector('#dev-filter');
  const toolbar = document.querySelector('#dev-issue-toolbar');
  const issueCardsContainer = document.querySelector('#dev-issue-cards');
  const issueEmpty = document.querySelector('#dev-issue-empty');
  const buttons = [...document.querySelectorAll('.dev-bookmark')];
  const key = document.querySelector('.brand').href + 'developers/#saved:';
  let available = true;
  try { localStorage.getItem(key); } catch { available = false; }

  function saved(id) {
    try { return localStorage.getItem(key + id) === '1'; } catch { return false; }
  }

  let issueTopic = '';
  let issueSavedOnly = false;
  let issueSort = 'editorial';

  function syncIssueCards() {
    if (!issueCardsContainer) return;
    const cards = [...issueCardsContainer.querySelectorAll('.dev-card')];
    const sorter = {
      editorial: (a, b) => Number(a.dataset.rank) - Number(b.dataset.rank),
      stars: (a, b) => Number(b.dataset.stars) - Number(a.dataset.stars) || Number(a.dataset.rank) - Number(b.dataset.rank),
      gain: (a, b) => Number(b.dataset.gain) - Number(a.dataset.gain) || Number(b.dataset.stars) - Number(a.dataset.stars),
    }[issueSort] || ((a, b) => Number(a.dataset.rank) - Number(b.dataset.rank));

    cards.sort(sorter);
    cards.forEach((card,i) => {
      if (issueCardsContainer.children[i] !== card) issueCardsContainer.insertBefore(card, issueCardsContainer.children[i]);
    });

    let visibleCount = 0;
    for (const card of cards) {
      const okTopic = !issueTopic || card.dataset.topic === issueTopic;
      const okSaved = !issueSavedOnly || saved(card.dataset.repoId);
      const visible = okTopic && okSaved;
      card.hidden = !visible;
      if (visible) visibleCount++;
    }

    const isFilteredOrSorted = Boolean(issueTopic || issueSavedOnly || issueSort !== 'editorial');
    if (isFilteredOrSorted) issueCardsContainer.dataset.filtered = 'true';
    else delete issueCardsContainer.dataset.filtered;

    if (issueEmpty) issueEmpty.hidden = visibleCount > 0;
  }

  function show() {
    for (const button of buttons) {
      const active = saved(button.dataset.repo);
      button.hidden = !available;
      button.setAttribute('aria-pressed', String(active));
      button.querySelector('span').textContent = active ? '已收藏' : '收藏';
      button.title = (active ? '取消收藏' : '收藏')+' · '+button.dataset.projectName;
      button.setAttribute('aria-label',button.title);
    }

    syncIssueCards();

    if (!form) return;
    const query = form.elements.q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const langVal = form.elements.lang ? form.elements.lang.value : '';
    const sortVal = form.elements.sort ? form.elements.sort.value : '';
    let count = 0;

    for (const section of document.querySelectorAll('.dev-list')) {
      const grid = section.querySelector('.dev-catalog-grid') || section;
      const articles = [...section.querySelectorAll('[data-project]')];
      articles.sort((a, b) => {
        if (sortVal === 'stars') return Number(b.dataset.stars) - Number(a.dataset.stars);
        if (sortVal === 'picks') return Number(b.dataset.picks) - Number(a.dataset.picks) || Number(b.dataset.stars) - Number(a.dataset.stars);
        return (b.dataset.day || '').localeCompare(a.dataset.day || '') || Number(b.dataset.stars) - Number(a.dataset.stars);
      });
      articles.forEach((art,i) => {
        if (grid.children[i] !== art) grid.insertBefore(art,grid.children[i]);
      });

      let matches = 0;
      for (const article of articles) {
        const text = [article.dataset.tags,article.querySelector('h3')?.textContent,
          article.querySelector('.dev-purpose')?.textContent,article.querySelector('.dev-card-meta')?.textContent].join(' ').toLowerCase();
        const visible = (!form.elements.topic.value || section.dataset.topic === form.elements.topic.value)
          && (!langVal || article.dataset.lang === langVal)
          && (!form.elements.saved.checked || saved(article.dataset.project))
          && (!form.elements.stage.value || (saved(article.dataset.project) &&
              window.briefStore?.metadata('developers/#saved:'+article.dataset.project).stage === form.elements.stage.value))
          && query.every(term => text.includes(term));
        article.hidden = !visible;
        if (visible) matches++;
      }
      section.hidden = matches === 0;
      count += matches;
    }
    const status = document.querySelector('#dev-count');
    status.hidden = false;
    status.textContent = count ? '找到 ' + count + ' 个项目' : '没有符合条件的项目。';
  }

  for (const button of buttons) {
    button.dataset.projectName=button.closest('article,.project-intro')?.querySelector('.project-name')?.textContent.trim() ||
      document.querySelector('main h1')?.textContent.trim() || button.dataset.repo;
    button.innerHTML='<svg viewBox="0 0 20 20" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" aria-hidden="true"><path d="M5 3h10v14l-5-3.8L5 17Z"/></svg><span></span>';
    button.addEventListener('click', () => {
      try {
        if (saved(button.dataset.repo)) localStorage.removeItem(key + button.dataset.repo);
        else localStorage.setItem(key + button.dataset.repo, '1');
      } catch { available = false; }
      show();
    });
  }

  const bulletin=document.getElementById('hot-projects');
  if (bulletin) {
    const reveal=()=>{ if (location.hash==='#hot-projects') bulletin.open=true; };
    window.addEventListener('hashchange',reveal);
    reveal();
  }

  // Issue jump dropdown on /developers/
  const issueJump = document.querySelector('[data-issue-jump]');
  issueJump?.addEventListener('change', () => {
    if (issueJump.value) location.href = issueJump.value;
  });

  // In-page toolbar on /developers/
  if (toolbar && issueCardsContainer) {
    toolbar.hidden = false;
    const tools = toolbar.closest('.project-options');
    tools.hidden = false;
    toolbar.addEventListener('click', () => {
      const chosen = toolbar.querySelector('[data-filter-topic][aria-pressed=true]');
      const parts = [chosen?.dataset.filterTopic ? chosen.textContent : '', issueSavedOnly ? '已收藏' : ''];
      tools.querySelector('[data-filter-state]').textContent = parts.filter(Boolean).join(' · ');
    });
    const savedPill = toolbar.querySelector('[data-filter-saved]');
    if (savedPill) savedPill.hidden = !available;

    for (const pill of toolbar.querySelectorAll('[data-filter-topic]')) {
      pill.addEventListener('click', () => {
        issueTopic = pill.dataset.filterTopic || '';
        for (const p of toolbar.querySelectorAll('[data-filter-topic]')) {
          p.setAttribute('aria-pressed', String(p === pill));
        }
        syncIssueCards();
      });
    }

    savedPill?.addEventListener('click', () => {
      issueSavedOnly = !issueSavedOnly;
      savedPill.setAttribute('aria-pressed', String(issueSavedOnly));
      syncIssueCards();
    });

    const sortSelect = toolbar.querySelector('[data-dev-sort]');
    sortSelect?.addEventListener('change', () => {
      issueSort = sortSelect.value || 'editorial';
      syncIssueCards();
    });

    const expandBtn = toolbar.querySelector('[data-expand-all]');
    expandBtn?.addEventListener('click', () => {
      const folds = [...issueCardsContainer.querySelectorAll('details.project-fold')];
      const shouldOpen = expandBtn.getAttribute('aria-pressed') !== 'true';
      for (const fold of folds) fold.open = shouldOpen;
      for (const button of issueCardsContainer.querySelectorAll('.more-project')) {
        if (button.getAttribute('aria-expanded')!==String(shouldOpen)) button.click();
      }
      expandBtn.setAttribute('aria-pressed', String(shouldOpen));
      expandBtn.textContent = shouldOpen ? '收起全部详情' : '展开全部详情';
    });
  }

  // Catalog filter form on /developers/projects/
  if (form) {
    function restore() {
      const params = new URLSearchParams(location.search);
      form.elements.q.value = params.get('q') || '';
      form.elements.topic.value = params.get('topic') || '';
      if (form.elements.lang) form.elements.lang.value = params.get('lang') || '';
      if (form.elements.sort) form.elements.sort.value = params.get('sort') || '';
      form.elements.saved.checked = available && params.get('saved') === '1';
      form.elements.stage.value = history.state?.projectStage || '';
      show();
    }
    function apply() {
      const url = new URL(location.href);
      const pairs = [
        ['q', form.elements.q.value.trim()],
        ['topic', form.elements.topic.value],
        ['lang', form.elements.lang ? form.elements.lang.value : ''],
        ['sort', form.elements.sort ? form.elements.sort.value : ''],
        ['saved', form.elements.saved.checked ? '1' : ''],
      ];
      for (const [name, value] of pairs) {
        if (value) url.searchParams.set(name, value); else url.searchParams.delete(name);
      }
      history.replaceState({...history.state,projectStage:form.elements.stage.value}, '', url);
      show();
    }
    form.hidden = false;
    form.elements.stage.closest('label').hidden = !available;
    form.querySelector('.dev-saved-only').hidden = !available;
    restore();
    form.addEventListener('input', e => { if (!e.isComposing) apply(); });
    form.elements.q.addEventListener('compositionend', apply);
    form.addEventListener('reset', () => setTimeout(apply, 0));
    form.addEventListener('submit', e => { e.preventDefault(); apply(); });
    window.addEventListener('popstate', restore);
  }

  window.addEventListener('storage', e => { if (!e.key || e.key.startsWith(key) || form?.elements.stage.value) show(); });
  window.addEventListener('brief:saves', show);
  window.addEventListener('brief:stage', () => { if (form?.elements.stage.value) show(); });
  window.addEventListener('pageshow', show);
  show();
})();

(() => {
  const form = document.getElementById('pick-pair');
  if (!form) return;
  const [a,b] = form.querySelectorAll('select');
  const items = new Map([...document.querySelectorAll('.pair-item')].map(el => [el.dataset.id, el]));
  const status = form.querySelector('[role=status]');
  const differences = document.querySelector('[data-diff-only]');
  for (const select of [a,b]) {
    const options=[...select.options];
    const names=options.map(option=>option.text.split(' · ')[0]);
    options.forEach((option,i)=>{
      if (names.indexOf(names[i])===names.lastIndexOf(names[i])) option.label=names[i];
    });
  }
  const filter = differences.closest('.pair-filter');
  const sections=['purpose','audience','setup','limit','cost','test','version','maintenance','info'];
  function align(left,right) {
    const pair=[left,right];
    const grid=left.parentElement;
    grid.dataset.ready='';
    let identical=0, row=2;
    for (const [side,article] of pair.entries()) {
      article.dataset.side=side?'b':'a';
      article.style.setProperty('--side',side+1);
      const shot=article.querySelector('.pair-shot');
      shot.hidden=!shot.children.length;
    }
    for (const field of sections) {
      const [x,y]=pair.map(el=>el.querySelector('[data-field="'+field+'"]'));
      // Similar wording and release tags are never treated as identical evidence.
      const same=x && y && !x.querySelector('a,button,select') && !y.querySelector('a,button,select')
        && x.textContent.trim()===y.textContent.trim();
      if (same) identical++;
      for (const part of [x,y].filter(Boolean)) {
        part.hidden=Boolean(same && differences.checked);
        part.style.setProperty('--slot',row);
        part.dataset.short=part.closest('article').querySelector('h2 a').textContent;
      }
      if ((x||y) && !(same && differences.checked)) row++;
    }
    for (const article of pair) {
      article.querySelector(':scope>details').dataset.short=article.querySelector('h2 a').textContent;
      article.querySelector(':scope>details').style.setProperty('--slot',row);
    }
    filter.hidden=!identical;
    filter.querySelector('[role=status]').textContent=(differences.checked?'已收起 ':'共有 ')+identical+' 项相同说明';
  }
  differences.addEventListener('change',()=>align(items.get(a.value),items.get(b.value)));
  function select(left, right) {
    const ids = [...items.keys()];
    if (!items.has(left)) left = ids.find(id => id !== right);
    if (!items.has(right) || left === right) {
      const group = items.get(left).dataset.topic;
      right = ids.find(id => id !== left && items.get(id).dataset.topic === group)
        || ids.find(id => id !== left);
    }
    a.value = left;
    b.value = right;
    for (const [id, item] of items) item.hidden = id !== left && id !== right;
    const grid = items.get(left).parentElement;
    grid.prepend(items.get(left), items.get(right));
    align(items.get(left), items.get(right));
    const url = new URL(location.href);
    url.searchParams.set('a', left);
    url.searchParams.set('b', right);
    history.replaceState(history.state, '', url);
    status.textContent = '';
  }
  function restore() {
    const params = new URLSearchParams(location.search);
    select(params.get('a') || a.options[0].value, params.get('b'));
  }
  form.addEventListener('change', event => {
    const params = new URLSearchParams(location.search);
    if (a.value === b.value) {
      if (event.target === a) b.value = params.get('a');
      else a.value = params.get('b');
    }
    select(a.value,b.value);
  });
  form.querySelector('button').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      status.textContent = '链接已复制';
    } catch { status.textContent = '请复制浏览器地址栏中的链接'; }
  });
  form.hidden = false;
  window.addEventListener('pageshow', restore);
  restore();
})();

(() => {
  const root = document.querySelector('[data-explore]');
  if (!root) return;
  const toolbar = root.querySelector('.explore-filter');
  const buttons = [...toolbar.querySelectorAll('[data-shelf]')];
  const cards = [...root.querySelectorAll('[data-shelves]')];
  const status = root.querySelector('[role=status]');
  const all = status.textContent;
  function update() {
    const key = new URLSearchParams(location.search).get('shelf');
    const active = buttons.find(b=>b.dataset.shelf===key) || buttons[0];
    const filter = active.dataset.shelf;
    for (const button of buttons) button.setAttribute('aria-pressed', String(active === button));
    let count = 0;
    for (const card of cards) {
      card.hidden = !!filter && !card.dataset.shelves.split(' ').includes(filter);
      if (card.hidden) continue;
      count++;
      const reasons=new Set();
      for (const line of card.querySelectorAll('[data-proof]')) {
        line.hidden = filter ? line.dataset.proof !== filter : reasons.has(line.textContent);
        reasons.add(line.textContent);
      }
    }
    status.textContent = active.dataset.meaning || all;
    root.querySelector('.empty').hidden = !!count;
  }
  toolbar.hidden = false;
  toolbar.addEventListener('click', e => {
    const button = e.target.closest('button');
    if (!button) return;
    const url = new URL(location.href);
    if (button.dataset.shelf) url.searchParams.set('shelf', button.dataset.shelf);
    else url.searchParams.delete('shelf');
    history.replaceState(history.state,'',url);
    update();
  });
  update();
})();

(() => {
  const root = document.querySelector('[data-game-facets]');
  if (!root) return;
  const buttons = [...root.querySelectorAll('button[data-game]')];
  const items = [...document.querySelectorAll('[data-games]')];
  const more = document.querySelector('.game-more');
  const grid = document.querySelector('#examples .explore-grid');
  const extra = [...(more?.querySelectorAll('[data-games]') || [])];
  const savedState = () => new URLSearchParams(location.search).get('skill');
  function update(topic) {
    const active = buttons.find(b=>b.dataset.game === topic) || buttons[0];
    topic = active.dataset.game;
    for (const button of buttons) button.setAttribute('aria-pressed',String(button === active));
    for (const item of items) item.hidden = !!topic && !item.dataset.games.split(' ').includes(topic);
    if (more) {
      more.hidden = !!topic || document.documentElement.dataset.projectView==='gallery';
      const target = more.hidden ? grid : more.querySelector('.explore-grid');
      for (const item of extra) if (target!==item.parentElement) target.append(item);
      if (!topic && extra.some(item=>'#'+item.id===location.hash)) more.open = true;
    }
    document.querySelectorAll('#signals .signal-group').forEach(group=>{
      group.hidden = !group.querySelector('[data-games]:not([hidden])');
    });
    let total = 0;
    for (const link of root.querySelectorAll('.game-jumps a')) {
      const section = document.getElementById(link.hash.slice(1));
      const count = section.querySelectorAll('[data-games]:not([hidden])').length;
      link.querySelector('b').textContent = count;
      section.hidden = link.hidden = !count;
      total += count;
    }
    root.querySelector('[role=status]').textContent = total ? active.textContent+' · '+total+' 项' : '暂无匹配，可切换其他方向';
  }
  root.hidden = false;
  root.addEventListener('click',event=>{
    const button = event.target.closest('button[data-game]');
    if (!button) return;
    const url = new URL(location.href);
    if (button.dataset.game) url.searchParams.set('skill', button.dataset.game);
    else url.searchParams.delete('skill');
    url.hash = '';
    history.replaceState(history.state, '',url);
    update(button.dataset.game);
  });
  window.addEventListener('brief:layout',()=>update(savedState()));
  update(savedState());
})();

(() => {
  const root = document.querySelector('.direction-list');
  if (!root) return;
  function reveal() {
    const current = document.getElementById(location.hash.slice(1));
    if (!current || !root.contains(current) || current.tagName !== 'DETAILS') return;
    current.open = true;
    current.scrollIntoView({block:'start'});
  }
  window.addEventListener('hashchange', reveal);
  reveal();
})();
