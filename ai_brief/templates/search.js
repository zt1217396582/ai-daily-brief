(() => {
  const form = document.querySelector('#filters');
  let rows, corpus, loading;
  let composing = false;
  const retry = document.querySelector('#retry-search');
  const matches = document.querySelector('#matches');
  const dates = document.querySelector('#editions');
  const editions = new Map(Array.from(dates.querySelectorAll('a[data-day]'), link => [link.dataset.day, link]));
  const editionLink = document.querySelector('#matching-edition');
  const matchingFeed = document.querySelector('#matching-feed');
  const recovery = document.querySelector('#broaden-search');
  const orderControl = document.querySelector('#result-order');
  const orderSelect = orderControl?.querySelector('select');
  function reviewStamp(row) {
    const value = row.note_checked;
    return value ? Date.parse(value.length === 10 ? value + 'T00:00:00+08:00' : value) || 0 : 0;
  }
  orderSelect?.addEventListener('change', apply);
  const list = matches.querySelector('ul');
  let renderedQuery;
  let returningResult = performance.getEntriesByType('navigation')[0]?.type === 'back_forward' ? history.state?.briefResult : null;
  function resultPosition(link) {
    const item = link?.closest('li');
    if (!item || item.parentElement !== list) return null;
    if (link.matches('summary')) return {story: item.dataset.story, disclosure: true};
    return link.matches('a[href]') ? {story: item.dataset.story, href: link.getAttribute('href')} : null;
  }
  function forgetReturn() {
    returningResult = null;
    if (history.state?.briefResult) {
      const state = {...history.state};
      delete state.briefResult;
      history.replaceState(state, '');
    }
  }
  list.addEventListener('click', e => {
    if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    const link = e.target.closest('a[href]');
    const position = resultPosition(link);
    if (position && (!link.target || link.target === '_self')) {
      history.replaceState({...history.state, briefResult: position}, '');
    }
  });
  for (const type of ['pointerdown', 'keydown']) {
    document.addEventListener(type, () => { if (returningResult) forgetReturn(); }, {capture:true});
  }
  const count = document.querySelector('#result-count');
  const fields = ['q', 'field', 'date', 'week', 'start', 'end', 'topic', 'source', 'language', 'after'].filter(name => form.elements[name]);
  const sourceFields = ['credited_publishers', 'reviewed_publishers', 'source_titles', 'note_sources'];
  const catchupScope = form.querySelector('.catchup-scope');
  const savedField = form.querySelector('.saved-field');
  const savedShortcut = document.querySelector('#return-saved');
  const importer = document.querySelector('#collection-import');
  const savedExport = document.querySelector('.saved-export');
  const exportToggle = document.querySelector('#export-toggle');
  let exportsOpen = false;
  exportToggle?.addEventListener('click', () => {
    exportsOpen = !exportsOpen;
    exportToggle.setAttribute('aria-expanded', String(exportsOpen));
    savedExport.hidden = !exportsOpen;
  });
  const filterToggle = form.querySelector('.filter-toggle');
  const filterOptions = form.querySelector('.filter-options');
  const compactFilters = matchMedia('(max-width:899px)');
  let optionsOpen = false;
  function filterLabel(el) {
    if (el.matches('select')) return el.selectedOptions[0].textContent;
    if (el.type === 'checkbox') return el.name === 'saved' ? '本机收藏' : '有前情或后续';
    const value = el.value.trim();
    if (el.name === 'start') return '自 ' + value;
    if (el.name === 'end') return '至 ' + value;
    return el.name === 'after' ? value + ' 之后收录' : value;
  }
  function displayFilters() {
    if (!filterToggle) return;
    const compact = compactFilters.matches;
    filterToggle.hidden = !compact;
    filterOptions.hidden = compact && !optionsOpen;
    filterToggle.setAttribute('aria-expanded', String(!filterOptions.hidden));
    const active = Array.from(filterOptions.querySelectorAll('input,select'))
      .filter(el => el.type === 'checkbox' ? el.checked && !el.closest('label').hidden : el.value);
    const labels = active.map(filterLabel);
    filterToggle.textContent = (optionsOpen ? '收起筛选' : '筛选条件') + (labels.length ? ' · ' + labels.join('、') : '');
  }
  filterToggle?.addEventListener('click', () => {
    optionsOpen = !optionsOpen;
    displayFilters();
  });
  compactFilters.addEventListener('change', () => {
    if (compactFilters.matches && filterOptions?.contains(document.activeElement)) optionsOpen = true;
    displayFilters();
  });
  const saved = new Set();
  const updates = document.querySelector('#saved-updates');
  const scope = new URL('./', location.href).href;
  const density = document.querySelector('#compact-results');
  const compact = density?.querySelector('input');
  const densityKey = scope + '#compact-results';
  function restoreDensity() {
    try { if (compact) compact.checked = localStorage.getItem(densityKey) === '1'; } catch {}
  }
  restoreDensity();
  compact?.addEventListener('change', () => {
    try {
      if (compact.checked) localStorage.setItem(densityKey, '1');
      else localStorage.removeItem(densityKey);
    } catch {}
    apply();
  });
  const pinPrefix = scope + '#query:';
  const pins = new Map();
  const frequent = document.querySelector('#frequent-searches');
  const actions = document.querySelector('.query-actions');
  const pinButton = document.querySelector('#pin-query');
  const readButton = document.querySelector('#read-query');
  const latestDay = editions.keys().next().value;
  const lastReview = Number(form.dataset.lastReview) || 0;
  let activeQuery = '';
  function readSaved() {
    if (!savedField) return;
    saved.clear();
    pins.clear();
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
        if (key?.startsWith(pinPrefix)) {
          try {
            const pin = JSON.parse(localStorage.getItem(key));
            if (typeof pin?.label === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(pin.through)) {
              pins.set(key.slice(pinPrefix.length), pin);
            }
          } catch {}
          continue;
        }
        if (!key?.startsWith(scope + 'issues/')) continue;
        const href = key.slice(scope.length);
        if (/^issues\/\d{4}-\d{2}-\d{2}\/#item-[a-f0-9]{16}$/.test(href) && localStorage.getItem(key) === 'saved') saved.add(href);
      }
      savedField.hidden = false;
      document.querySelector('#saved-count').textContent = '(' + saved.size + ')';
    } catch {
      savedField.hidden = true;
    }
  }
  function setupCollectionImport() {
    if (!importer) return;
    const text = importer.querySelector('textarea');
    const file = importer.querySelector('input[type=file]');
    const button = importer.querySelector('button');
    const status = importer.querySelector('[role=status]');
    const roots = [new URL(scope), new URL(importer.dataset.publicRoot)];
    let fileLinks = [], reading = false, fileError = '', known;
    function select() {
      const matched = new Set(), skipped = new Set();
      const pasted = (text.value.match(/https?:\/\/[^\s<>"'\[\]（）【】]+/gi) || []).map(link => link.replace(/[)；，。！？、》.,;!?]+$/u, ''));
      known ??= new Set(rows.map(row => row.href));
      for (const value of [...pasted, ...fileLinks]) {
        let url;
        try { url = new URL(value); } catch { skipped.add(value); continue; }
        const root = roots.find(base => url.origin === base.origin && url.pathname.startsWith(base.pathname));
        const path = root && !url.username && !url.password ? url.pathname.slice(root.pathname.length) : '';
        const story = /^issues\/(\d{4}-\d{2}-\d{2})\/(item-[a-f0-9]{16})(?:\/(?:index\.html)?)?$/.exec(path);
        const issue = /^issues\/(\d{4}-\d{2}-\d{2})(?:\/(?:index\.html)?)?$/.exec(path);
        const key = story ? 'issues/' + story[1] + '/#' + story[2] : issue ? 'issues/' + issue[1] + '/' + url.hash : '';
        if (known.has(key)) matched.add(key);
        else skipped.add(value);
      }
      return {matched, skipped};
    }
    function preview() {
      if (!rows || !importer.open) return;
      const {matched, skipped} = select();
      const existing = [...matched].filter(key => saved.has(key)).length;
      button.disabled = reading || existing === matched.size;
      const details = matched.size ? '识别到 ' + matched.size + ' 篇，其中 ' + existing + ' 篇已收藏。' :
        (text.value.trim() || (file.files.length && !fileError) ? '没有识别到本站已归档的报道链接。' : '');
      status.textContent = reading ? '正在读取所选文件…' : [fileError, details,
        skipped.size ? '另有 ' + skipped.size + ' 个链接未匹配。' : ''].filter(Boolean).join(' ');
    }
    text.addEventListener('input', preview);
    importer.addEventListener('toggle', preview);
    file.addEventListener('change', async () => {
      const selected = file.files[0];
      fileLinks = [];
      fileError = '';
      reading = Boolean(selected);
      preview();
      if (!selected) return;
      try {
        const html = await selected.text();
        if (file.files[0] !== selected) return;
        // A detached template keeps the imported document and all of its resources inert.
        const fragment = document.createElement('template');
        fragment.innerHTML = html;
        fileLinks = [...fragment.content.querySelectorAll('main article h2 a[href]')].map(link => link.getAttribute('href'));
        if (!fileLinks.length) fileError = '文件中没有找到早报选读的标题链接。';
      } catch {
        if (file.files[0] !== selected) return;
        fileError = '所选文件未能读取。';
      }
      reading = false;
      preview();
    });
    button.addEventListener('click', () => {
      if (reading || !rows) return;
      let added = 0, existing = 0, failed = false;
      for (const key of select().matched) {
        const address = new URL(key, scope).href;
        try {
          if (localStorage.getItem(address) === 'saved') { existing++; continue; }
          localStorage.setItem(address, 'saved');
          added++;
        } catch { failed = true; break; }
      }
      if (added) window.dispatchEvent(new Event('brief:saves'));
      readSaved();
      apply();
      preview();
      status.textContent = '已加入 ' + added + ' 篇，' + existing + ' 篇原已收藏。' +
        (failed ? '部分收藏未能保存，可重试。' : '');
    });
    window.addEventListener('storage', () => { if (!importer.hidden) preview(); });
  }
  function queryLabel() {
    const labels = [];
    for (const name of fields) {
      const el = form.elements[name];
      if (el.value.trim()) labels.push(filterLabel(el));
    }
    if (form.elements.tracked.checked) labels.push('有前情或后续');
    return labels.join(' · ');
  }
  function showPins(filtering) {
    if (!frequent) return;
    frequent.hidden = filtering || savedField.hidden || !pins.size;
    if (frequent.hidden) return;
    const items = frequent.querySelector('ul');
    items.replaceChildren();
    for (const [query, pin] of pins) {
      const row = document.createElement('li');
      const link = document.createElement('a');
      const params = new URLSearchParams(query);
      if (pin.order) params.set('order', pin.order);
      link.href = '?' + params;
      link.textContent = pin.label;
      const day = document.createElement('small');
      day.textContent = '已查看至 ' + pin.through + ' 刊';
      row.append(link, day);
      items.append(row);
    }
  }
  function changePin(remove, message) {
    if (!activeQuery) return;
    try {
      if (remove) localStorage.removeItem(pinPrefix + activeQuery);
      else {
        readSaved();
        const previous = pins.get(activeQuery);
        const through = previous?.through > latestDay ? previous.through : latestDay;
        const reviewedThrough = Math.max(lastReview, previous?.reviewedThrough || 0);
        localStorage.setItem(pinPrefix + activeQuery, JSON.stringify({label: queryLabel(), through, reviewedThrough, order: orderSelect?.value || ''}));
      }
      readSaved();
      apply();
      actions.querySelector('[role=status]').textContent = message;
      if (document.activeElement === document.body || (document.activeElement === readButton && readButton.hidden)) pinButton.focus();
    } catch { actions.querySelector('[role=status]').textContent = '此浏览器无法保存检索'; }
  }
  pinButton?.addEventListener('click', () => {
    const remove = pins.has(activeQuery);
    changePin(remove, remove ? '已从常用检索移除' : '已存到本机的常用检索');
  });
  readButton?.addEventListener('click', () => changePin(false, '已记到 ' + latestDay + ' 刊'));
  // Adapted single-character search mappings from OpenCC (Apache-2.0, see opencc-license.txt).
  const pairs = Array.from(/* build:han-pairs */ '');
  const simplified = new Map(), spellings = new Map();
  for (let i = 0; i < pairs.length; i += 2) {
    const from = pairs[i], to = pairs[i + 1];
    simplified.set(from, to);
    spellings.set(to, (spellings.get(to) || to) + from);
  }
  const normalize = text => text.normalize('NFKC').toLowerCase().replace(/[‐‑‒–—]/g, '-')
    .replace(/\p{Script=Han}/gu, ch => simplified.get(ch) || ch).trim();
  const names = [
    ['微软', '微軟', 'microsoft'], ['谷歌', 'google'], ['商汤', '商湯', 'sensetime'],
    ['英伟达', '英偉達', '輝達', 'nvidia'], ['腾讯', '騰訊', 'tencent'],
    ['黄仁勋', '黃仁勳', 'jensen huang'],
    ['奔驰', '奔馳', '梅赛德斯-奔驰', '平治', 'mercedes-benz', 'mercedes benz'],
    ['ai2', '艾伦人工智能研究所', '艾倫人工智慧研究所', 'allen institute for ai', 'allen institute for artificial intelligence'],
    ['腾讯云', '騰訊雲', 'tencent cloud'], ['蚂蚁集团', '螞蟻集團', 'ant group'],
    ['千问', '千問', 'qwen'], ['香港生产力局', '香港生產力局', '生产力局', '生產力局', 'hkpc', 'hong kong productivity council']
  ];
  const aliases = new Map(names.flatMap(group => {
    const variants = [...new Set(group.map(normalize))];
    return variants.map(name => [name, variants]);
  }));
  const phrases = [...aliases.keys()].filter(name => name.includes(' '));
  const tokens = new RegExp('(?:' + phrases.join('|') + ')(?=\\s|$)|\\S+', 'g');
  function queryTerms(value) {
    const query = normalize(value).replace(/\S+/g, word => {
      if (!/[a-z]/.test(word) || !/\p{Script=Han}/u.test(word)) return word;
      return word.replace(/(\p{Script=Han})(?=[a-z\d])|([a-z\d])(?=\p{Script=Han})/gu, '$1$2 ');
    });
    return (query.match(tokens) || []).map(plain => ({
      variants: aliases.get(plain) || [plain], plain,
      compact: /^[a-z\d.-]+$/.test(plain) && /[a-z]/.test(plain) && /\d/.test(plain) ? plain.replace(/-/g, '') : ''
    }));
  }
  const domains = row => [row.domain, ...(row.more_domains || [])];
  function searchable(text) {
    const plain = normalize(text);
    return {plain, compact: plain.replace(/[ \t-]+/g, '')};
  }
  async function loadIndex() {
    loading = true;
    try {
      const inline = document.querySelector('#story-index');
      let data;
      if (inline) data = JSON.parse(inline.textContent);
      else {
        const response = await fetch(form.dataset.index);
        if (!response.ok) throw Error('Search index unavailable');
        data = await response.json();
      }
      corpus = data.map(row => {
        const materials = readingMaterials(row).map(material => ({...material,
          text: searchable(material.ref.label + ' ' + new URL(material.ref.href).hostname)}));
        const sourceText = [...domains(row), ...sourceFields.map(key => row[key]), ...materials.map(m => m.text.plain)].join('\n');
        const all = searchable([row.title, row.original_title, row.summary, row.impact, row.reviewed_impact, sourceText,
          ...(row.related_dates || []).map(event => event.label + ' ' + event.date),
          row.note && '刊后核对', row.note, row.event_date].join('\n'));
        return {title: searchable(row.title), impact: searchable(row.reviewed_impact || row.impact || ''),
          sources: searchable(sourceText), all, materials};
      });
      rows = data;
      apply();
    } catch {
      if (!matches.hidden) {
        count.textContent = '搜索资料暂时无法载入，可以按刊期浏览。';
        if (retry) retry.hidden = false;
        dates.hidden = false;
      }
    } finally {
      loading = false;
    }
  }
  const excerptLabels = {note: '刊后核对 · ', note_sources: '刊后核对 · ', original_title: '原刊标题 · ', impact: '影响 · ', credited_publishers: '原站标注来源 · ', reviewed_publishers: '核实出处 · '};

  function contains(text, term) {
    return term.variants.some(word => text.plain.includes(word)) || (term.compact && text.compact.includes(term.compact));
  }

  function highlightPattern(terms) {
    const escape = text => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const patterns = new Set();
    for (const term of terms) {
      for (const word of term.variants) {
        patterns.add(Array.from(word, ch => spellings.has(ch) ? '[' + spellings.get(ch) + ']' : escape(ch)).join(''));
      }
      if (term.compact) {
        const chunks = term.compact.match(/[a-z]+|[\d.]+/g);
        patterns.add(chunks.map(escape).join('[\\s‐‑‒–—-]*'));
      }
    }
    return patterns.size ? new RegExp([...patterns].sort((a,b) => b.length - a.length).join('|'), 'giu') : null;
  }

  function showMatches(element, value, pattern) {
    if (!pattern) { element.textContent = value; return; }
    let start = 0;
    for (const match of value.matchAll(pattern)) {
      const mark = document.createElement('mark');
      mark.textContent = match[0];
      element.append(value.slice(start, match.index), mark);
      start = match.index + match[0].length;
    }
    element.append(value.slice(start));
  }

  function matchExcerpt(row, terms, field) {
    if (field === 'title' || !terms.length) return '';
    if (field === 'impact') {
      const label = row.reviewed_impact ? '核对后的影响' : row.clarified ? '原刊影响' : '影响';
      return label + ' · ' + (row.reviewed_impact || row.impact);
    }
    if (field !== 'sources' && row.note && terms.some(term => term.plain === '刊后核对')) return row.note;
    const visible = searchable([field === 'sources' ? '' : row.title, ...domains(row)].join('\n'));
    const phrase = terms.map(term => term.plain).join(' ');
    if (phrase && row.reviewed_publishers && normalize(row.reviewed_publishers).includes(phrase) && !visible.plain.includes(phrase)) {
      return excerptLabels.reviewed_publishers + row.reviewed_publishers;
    }
    const hidden = terms.filter(term => !contains(visible, term));
    if (!hidden.length) return '';
    if (field !== 'sources' && row.related_dates) {
      const labels = row.related_dates.map(event => event.label + ' ' + event.date).join(' · ');
      if (hidden.some(term => contains(searchable(labels), term))) return '已核对日期 · ' + labels;
    }
    const excerptFields = field === 'sources' ? sourceFields : ['note', 'reviewed_impact', 'original_title', 'summary', 'impact', ...sourceFields];
    for (const field of excerptFields) {
      const value = row[field];
      if (!value) continue;
      const text = searchable(value);
      const hit = hidden.find(term => contains(text, term));
      if (!hit) continue;
      const positions = hit.variants.map(word => text.plain.indexOf(word)).filter(i => i >= 0);
      const start = Math.max(0, (positions.length ? Math.min(...positions) : 0) - 22);
      const end = start + 110;
      const labels = row.clarified ? {...excerptLabels, summary: '原刊摘要 · ', impact: '原刊影响 · ', reviewed_impact: '核对后的影响 · '} : excerptLabels;
      const prefix = labels[field] || '';
      return prefix + (start ? '…' : '') + value.slice(start, end) + (end < value.length ? '…' : '');
    }
    return '';
  }

  function showSavedUpdates() {
    if (!updates) return 0;
    const list = updates.querySelector('ul');
    list.replaceChildren();
    // Work from the oldest issue. Along each verified path, retain its nearest saved report.
    const origins = new Map();
    for (let i = rows.length - 1; i >= 0; i--) {
      const row = rows[i];
      if (saved.has(row.href)) {
        origins.set(row.href, new Set([row]));
        continue;
      }
      const parents = new Set();
      for (const href of row.previous_hrefs || []) {
        for (const origin of origins.get(href) || []) parents.add(origin);
      }
      if (parents.size) origins.set(row.href, parents);
    }
    for (const row of rows) {
      const parents = origins.get(row.href);
      if (!parents || saved.has(row.href)) continue;
      const li = document.createElement('li');
      const date = document.createElement('time');
      date.dateTime = row.date;
      date.textContent = row.date;
      const story = document.createElement('a');
      story.href = row.story_href || row.href;
      story.textContent = row.title;
      li.append(date, story);
      for (const parent of parents) {
        const earlier = document.createElement('small');
        const link = document.createElement('a');
        link.href = parent.story_href || parent.href;
        link.textContent = parent.title;
        const label = row.previous_hrefs.includes(parent.href) ? '已收藏' : '追溯到收藏';
        earlier.append(label + ' · ' + parent.date + ' · ', link);
        li.append(earlier);
      }
      list.append(li);
    }
    updates.hidden = !list.childElementCount;
    return list.childElementCount;
  }

  function readingMaterials(row) {
    const materials = Object.entries(row.materials || {}).flatMap(([kind, first]) =>
      [first, ...(first.more || [])].flatMap((ref, index) => {
        const original = {kind, ref, preferred: index === 0};
        if (!ref.chinese_href) return [original];
        return [original, {kind, preferred: false,
          ref: {href: ref.chinese_href, label: ref.label, language: 'zh', translation: true, added: ref.added}}];
      }));
    for (const ref of row.project_links || []) materials.push({kind: 'project', ref, preferred: true});
    for (const ref of row.other_review_links || []) materials.push({kind: ref.kind, ref, preferred: false});
    if (row.paper) materials.push({kind: 'paper', ref: row.paper, preferred: true});
    return materials;
  }

  function materialLabel(kind, material) {
    if (kind === 'project') return material.label;
    if (kind === 'status') return '原链接状态 · ' + material.label;
    if (kind === 'unknown') return '刊后补充出处（采写类型待核实） · ' + material.label;
    if (material.translation) return (material.added ? '刊后补充材料的发布方中文版' : '同一材料的发布方中文版') + ' · ' + material.label;
    const label = {primary: '原始材料', independent: '独立报道', syndicated: '转载或综述', paper: '报道所引论文'}[kind];
    return (material.added ? '刊后补充' : '') + label + ' · ' + material.label;
  }

  function downloadReadingList(stories, queryUrl) {
    const kind = queryUrl ? '检索选读' : '收藏选读';
    const doc = document.implementation.createHTMLDocument('AI 早报 · ' + kind);
    doc.documentElement.lang = 'zh-Hans';
    function add(parent, tag, value) {
      const el = doc.createElement(tag);
      if (value) el.textContent = value;
      parent.append(el);
      return el;
    }
    function link(parent, label, address) {
      const a = add(parent, 'a', label);
      a.href = new URL(address, scope).href;
      return a;
    }
    const charset = doc.createElement('meta');
    charset.setAttribute('charset', 'utf-8');
    doc.head.prepend(charset);
    const viewport = add(doc.head, 'meta');
    viewport.name = 'viewport';
    viewport.content = 'width=device-width,initial-scale=1';
    add(doc.head, 'style', 'html{color-scheme:light dark}body{max-width:44rem;margin:auto;padding:1rem 5%;font:1.1rem/1.8 system-ui,sans-serif;overflow-wrap:anywhere}h1,h2{font-family:serif;line-height:1.5}article{border-top:1px solid;padding:1rem 0}article p{margin:.6em 0}small{font-size:.9em}a{color:inherit;text-underline-offset:.2em}a:focus-visible{outline:3px solid} @media print{article{break-inside:avoid}}');
    const main = add(doc.body, 'main');
    add(main, 'h1', 'AI 早报 · ' + kind);
    if (queryUrl) {
      add(main, 'p', queryLabel());
      link(add(main, 'p'), '在线重开这次检索', queryUrl);
    }
    add(main, 'p', stories.length + ' 条 · 导出时最新刊期 ' + latestDay);
    for (const row of stories) {
      const story = add(main, 'article');
      add(story, 'small', '新闻日期 ' + row.date);
      link(add(story, 'h2'), row.title, row.story_href || row.href);
      add(story, 'p', row.clarified ? '刊后核对 · ' + row.note : row.summary);
      const impact = row.clarified ? row.reviewed_impact : row.impact;
      if (impact) add(story, 'p', '影响 · ' + impact);
      if (!row.clarified && row.note) add(story, 'p', '刊后补充 · ' + row.note);
      if (row.updated_after_issue) add(story, 'p', '代表原文跨日更新于 ' +
        row.updated_after_issue.slice(0,16).replace('T', ' ') + '（香港时间）');
      const refs = add(story, 'ul');
      const materials = readingMaterials(row);
      if (row.original && !materials.some(({ref}) => ref.href === row.original)) {
        const a = link(add(refs, 'li'), '代表原文 · ' + row.domain, row.original);
        if (row.language) a.hreflang = row.language;
      }
      for (const {kind, ref} of materials) {
        const prefix = ref.href === row.original ? '代表原文 · ' : '';
        const lang = ref.language || (ref.href === row.original && row.language);
        const label = lang ? (lang === 'zh' ? '中文 · ' : '英文 · ') : '';
        const a = link(add(refs, 'li'), prefix + label + materialLabel(kind, ref), ref.href);
        if (lang) a.hreflang = lang;
      }
      if (row.paper?.date_href) link(add(refs, 'li'), row.paper.date_label + ' · ' + (row.paper.date || row.paper.period), row.paper.date_href);
      if (row.note_href) {
        const target = row.note_version ? row.story_href + '#' + row.note_version : row.note_href;
        link(add(refs, 'li'), '核对记录与依据 · ' + row.note_checked.slice(0, 10), target);
      }
    }
    const blob = new Blob(['<!doctype html>\n', doc.documentElement.outerHTML], {type:'text/html;charset=utf-8'});
    downloadFile(blob, 'AI早报-' + kind + '-' + latestDay + '.html');
  }

  function downloadSubscriptions(stories, title) {
    const doc = document.implementation.createDocument(null, 'opml');
    const root = doc.documentElement;
    root.setAttribute('version', '2.0');
    const head = root.appendChild(doc.createElement('head'));
    head.appendChild(doc.createElement('title')).textContent = title;
    const body = root.appendChild(doc.createElement('body'));
    const folder = body.appendChild(doc.createElement('outline'));
    folder.setAttribute('text', title);
    for (const row of stories) {
      const home = new URL(row.story_href, form.dataset.publicRoot);
      const entry = folder.appendChild(doc.createElement('outline'));
      entry.setAttribute('type', 'rss');
      entry.setAttribute('text', row.title);
      entry.setAttribute('title', row.title);
      entry.setAttribute('htmlUrl', home.href);
      entry.setAttribute('xmlUrl', new URL('feed.xml', home).href);
    }
    const xml = new XMLSerializer().serializeToString(doc);
    downloadFile(new Blob([xml], {type:'text/x-opml;charset=utf-8'}), title + '-' + latestDay + '.opml');
  }

  function downloadFile(blob, name) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = name;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  async function copySelection(text, label, success, manual, message) {
    try {
      await navigator.clipboard.writeText(text);
      message.textContent = success;
    } catch {
      const caption = manual.querySelector('span');
      if (caption) caption.textContent = label;
      manual.hidden = false;
      const field = manual.querySelector('textarea');
      field.value = text;
      field.focus();
      field.select();
    }
  }
  function prepareShare(stories, share, manual, message) {
    const native = typeof navigator.share === 'function' && (!navigator.canShare || navigator.canShare({text: 'AI 早报'}));
    const copy = Boolean(navigator.clipboard?.writeText);
    share.textContent = native ? '分享这 ' + stories.length + ' 条选读' : copy ? '复制选读标题与链接' : '查看可复制的选读';
    share.onclick = async () => {
      message.textContent = '';
      manual.hidden = true;
      const title = 'AI 早报选读 · ' + stories.length + ' 条';
      const text = [title, ...stories.map(row => row.date + '　' + row.title + '\n' +
        new URL(row.story_href || row.href, scope).href)].join('\n\n');
      try {
        if (native && (!navigator.canShare || navigator.canShare({text}))) { await navigator.share({text}); return; }
      } catch (error) { if (error.name === 'AbortError') return; }
      await copySelection(text, '选读标题与链接', '已复制 ' + stories.length + ' 条报道的标题与链接', manual, message);
    };
  }
  function prepareSelection(stories, queryUrl) {
    const message = savedExport.querySelector('[role=status]');
    const manual = savedExport.querySelector('.share-text');
    const share = savedExport.querySelector('.share-selection');
    if (share && manual) {
      share.hidden = !stories.length;
      if (stories.length) prepareShare(stories, share, manual, message);
    }
    const queryButton = savedExport.querySelector('.copy-query');
    if (queryButton) {
      queryButton.hidden = !queryUrl;
      queryButton.onclick = () => {
        message.textContent = '';
        manual.hidden = true;
        copySelection(queryUrl, '本次检索链接', '已复制检索链接，打开后会按相同条件查询', manual, message);
      };
    }
    const download = savedExport.querySelector('.download-selection') || savedExport.querySelector('button');
    download.hidden = !stories.length || typeof URL.createObjectURL !== 'function';
    download.textContent = '下载这 ' + stories.length + (queryUrl ? ' 条结果' : ' 条收藏') + '（离线网页）';
    download.onclick = () => {
      try {
        downloadReadingList(stories, queryUrl);
        message.textContent = '已准备好离线网页';
      } catch { message.textContent = '此浏览器无法生成下载文件'; }
    };
    const subscriptions = savedExport.querySelector('.download-subscriptions');
    if (subscriptions) {
      const feeds = stories.filter(row => row.story_href);
      subscriptions.hidden = !feeds.length || download.hidden;
      subscriptions.textContent = '订阅这 ' + feeds.length + ' 篇的后续（OPML）';
      subscriptions.onclick = () => {
        try {
          downloadSubscriptions(feeds, 'AI早报-' + (queryUrl ? '检索选读' : '收藏') + '后续');
          message.textContent = '已生成订阅文件，可导入 RSS 阅读器';
        } catch { message.textContent = '此浏览器无法生成订阅文件'; }
      };
    }
    if (queryUrl) {
      exportToggle.hidden = false;
      exportToggle.setAttribute('aria-expanded', String(exportsOpen));
    }
    savedExport.hidden = Boolean(queryUrl) && !exportsOpen;
  }

  function showRecovery(counts) {
    if (!recovery) return;
    const buttons = recovery.querySelector('div');
    buttons.replaceChildren();
    for (const [name, total] of [...counts].sort((a, b) => b[1] - a[1]).slice(0, 3)) {
      const control = form.elements[name];
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.filter = name;
      const label = name === 'field' ? '搜全部内容' : '移除「' + filterLabel(control) + '」';
      button.textContent = label + ' · ' + total + ' 条';
      button.addEventListener('click', () => {
        if (control.type === 'checkbox') control.checked = false;
        else control.value = '';
        apply();
        count.focus();
      });
      buttons.append(button);
    }
    recovery.hidden = !buttons.childElementCount;
  }
  const breakdown = document.querySelector('#result-breakdown');
  function showBreakdown(results) {
    if (!breakdown || results.length < 2) return;
    const days = new Set(results.map(({row}) => row.date));
    const byMonth = days.size > 31;
    const periods = new Map(), topics = new Map();
    for (const {row} of results) {
      const period = byMonth ? row.date.slice(0, 7) : row.date;
      periods.set(period, (periods.get(period) || 0) + 1);
      topics.set(row.topic, (topics.get(row.topic) || 0) + 1);
    }
    if (periods.size < 2 && topics.size < 2) return;
    const [periodLinks, topicLinks] = breakdown.querySelectorAll('div');
    const titleByTopic = new Map(Array.from(form.elements.topic.options, o => [o.value,o.textContent]));
    function links(container, heading, entries, target) {
      container.replaceChildren();
      if (entries.length < 2) return;
      const title = document.createElement('strong');
      title.textContent = heading;
      container.append(title);
      for (const [key, total] of entries) {
        const url = new URL(location.href);
        const name = target(url.searchParams, key);
        url.hash = 'result-count';
        const link = document.createElement('a');
        link.href = url.href;
        link.textContent = name + ' · ' + total + ' 条';
        container.append(link);
      }
    }
    links(periodLinks, byMonth ? '收录月份' : '收录刊期', [...periods].sort(([a],[b]) => b.localeCompare(a)), (params, key) => {
      const end = byMonth ? new Date(Date.UTC(Number(key.slice(0,4)), Number(key.slice(5)), 0)).toISOString().slice(0,10) : key;
      const start = byMonth ? key + '-01' : key;
      params.set('start', params.get('start') > start ? params.get('start') : start);
      params.set('end', params.get('end') && params.get('end') < end ? params.get('end') : end);
      return key;
    });
    links(topicLinks, '主题', [...topics].sort((a,b) => b[1] - a[1]), (params, key) => {
      params.set('topic', key);
      return titleByTopic.get(key);
    });
    breakdown.querySelector('summary').textContent = '在 ' + days.size + ' 期、' + topics.size + ' 个主题中细分';
    breakdown.hidden = false;
  }
  breakdown?.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link || event.ctrlKey || event.shiftKey || event.metaKey || event.altKey) return;
    event.preventDefault();
    history.pushState(null, '', link.href);
    breakdown.open = false;
    restore();
    count.focus();
  });
  function apply() {
    if (composing) return;
    if (density) density.hidden = true;
    if (breakdown) breakdown.hidden = true;
    const url = new URL(location.href);
    for (const name of fields) {
      const value = form.elements[name].value.trim();
      if (value) url.searchParams.set(name, value);
      else url.searchParams.delete(name);
    }
    const savedOnly = savedField && !savedField.hidden && form.elements.saved.checked;
    if (savedShortcut) {
      savedShortcut.hidden = !saved.size || savedOnly || savedField.hidden;
      savedShortcut.textContent = '本机收藏（' + saved.size + '） →';
    }
    if (savedOnly) url.searchParams.set('saved', '1');
    else url.searchParams.delete('saved');
    const trackedOnly = form.elements.tracked.checked;
    const directory = document.querySelector('#tracking-directory');
    if (directory) directory.hidden = !trackedOnly;
    if (trackedOnly) url.searchParams.set('tracked', '1');
    else url.searchParams.delete('tracked');
    const terms = queryTerms(form.elements.q.value);
    const field = form.elements.field?.value || 'all';
    form.elements.q.placeholder = {title: '搜索当前标题', impact: '搜索受影响的人或事', sources: '媒体、作者、原文标题或域名',
      all: '标题、摘要、影响或来源'}[field];
    const day = form.elements.date.value;
    const start = form.elements.start?.value || '';
    const end = form.elements.end?.value || '';
    const reversed = start && end && start > end;
    const after = form.elements.after?.value || '';
    if (catchupScope) {
      catchupScope.hidden = !after;
      const lower = catchupScope.querySelector('time');
      lower.dateTime = lower.textContent = after;
    }
    const week = form.elements.week?.selectedOptions[0]?.dataset;
    const inIssueRange = value => (!start || value >= start) && (!end || value <= end) &&
      (!after || value > after) && (!week?.start || (value >= week.start && value <= week.end));
    const topic = form.elements.topic.value;
    const source = form.elements.source?.value || '';
    const language = form.elements.language?.value || '';
    const anyMaterial = language.startsWith('any-');
    const lang = anyMaterial ? language.slice(4) : language;
    const requiredMaterials = source === 'paired' ? ['primary', 'independent'] : source ? [source] : [];
    const narrowed = Boolean(terms.length || day || start || end || after || week?.start || topic || source || language || trackedOnly);
    const filtering = savedOnly || narrowed;
    if (!filtering && orderSelect) orderSelect.value = '';
    const order = orderSelect?.value || '';
    if (order) url.searchParams.set('order', order);
    else url.searchParams.delete('order');
    if (url.href !== location.href) history.replaceState(null, '', url);
    if (orderControl) orderControl.hidden = true;
    if (importer) importer.hidden = !savedOnly || narrowed || !rows;
    const query = new URLSearchParams();
    for (const name of [...fields, 'tracked']) {
      if (url.searchParams.has(name)) query.set(name, url.searchParams.get(name));
    }
    activeQuery = filtering && !savedOnly && !reversed ? query.toString() : '';
    if (matchingFeed) {
      const filters = Array.from(query.keys());
      const control = !savedOnly && filters.length === 1 && form.elements[filters[0]];
      const selected = control?.selectedOptions?.[0] || control;
      const feed = selected?.dataset?.feed;
      matchingFeed.hidden = !feed;
      if (feed) {
        matchingFeed.href = feed;
        matchingFeed.textContent = selected.dataset.feedLabel + '（RSS）';
      }
    }
    const pinned = pins.get(activeQuery);
    showPins(filtering);
    if (actions) {
      actions.hidden = !activeQuery || savedField.hidden;
      pinButton.textContent = pinned ? '移出常用检索' : '存为常用检索';
      actions.querySelector('a').hidden = !pins.size;
      readButton.hidden = true;
      actions.querySelector('[role=status]').textContent = '';
    }
    if (filterToggle) form.querySelector('button[type=reset]').hidden = !filtering && field === 'all';
    displayFilters();
    dates.hidden = filtering;
    matches.hidden = !filtering;
    if (updates) updates.hidden = true;
    if (exportToggle) exportToggle.hidden = true;
    if (savedExport) {
      savedExport.hidden = true;
      const manual = savedExport.querySelector('.share-text');
      if (manual) manual.hidden = true;
      savedExport.querySelector('[role=status]').textContent = '';
    }
    const priorFocus = resultPosition(document.activeElement);
    const queryKey = String(Boolean(savedOnly)) + '?' + query.toString();
    const expanded = new Set(renderedQuery === queryKey
      ? Array.from(list.querySelectorAll('details[open]'), item => item.closest('li').dataset.story) : []);
    renderedQuery = queryKey;
    list.replaceChildren();
    if (recovery) recovery.hidden = true;
    editionLink.hidden = true;
    if (retry) retry.hidden = true;
    if (!filtering) return;
    if (reversed) {
      count.textContent = '起始刊期晚于截止刊期，请调整日期';
      return;
    }
    if (!rows) {
      count.textContent = '正在加载搜索资料…';
      dates.hidden = false;
      if (!loading) loadIndex();
      return;
    }
    const result = [];
    const alternatives = new Map();
    const constraints = [
      ['start', start, row => row.date >= start], ['end', end, row => row.date <= end],
      ['after', after, row => row.date > after],
      ['week', week?.start, row => row.date >= week.start && row.date <= week.end],
      ['date', day, row => row.date === day || row.event_date === day || row.related_dates?.some(e => e.date === day)],
      ['topic', topic, row => row.topic === topic], ['tracked', trackedOnly, row => row.tracked],
      ['source', source, row => requiredMaterials.every(kind => row.materials?.[kind])],
      ['language', lang, (row, i) => row.language === lang || (anyMaterial && corpus[i].materials.some(m => m.kind !== 'status' && m.ref.language === lang))],
      ['q', terms.length, (_, i) => terms.every(term => contains(corpus[i][field], term))]
    ].filter(([, active]) => active);
    for (const [i, row] of rows.entries()) {
      if (savedOnly && !saved.has(row.href)) continue;
      const missed = constraints.filter(([, , matchesRow]) => !matchesRow(row, i));
      if (missed.length) {
        if (missed.length === 1) {
          let name = missed[0][0];
          if (name === 'q' && field !== 'all' && terms.every(term => contains(corpus[i].all, term))) name = 'field';
          if (name === 'field' || (name !== 'q' && (constraints.length > 1 || savedOnly))) {
            alternatives.set(name, (alternatives.get(name) || 0) + 1);
          }
        }
        continue;
      }
      const milestone = day && row.related_dates?.find(event => event.date === day);
      const materials = corpus[i].materials;
      const withLanguage = anyMaterial ? materials.filter(m => m.kind !== 'status' && m.ref.language === lang) : [];
      let revised = false;
      if (pinned && row.date <= pinned.through && row.note_checked) {
        revised = reviewStamp(row) / 1000 > pinned.reviewedThrough;
      }
      const outsideTitle = terms.filter(term => !contains(corpus[i].title, term));
      const sourceTerms = field === 'sources' ? terms : field === 'all' ? outsideTitle : [];
      const matched = materials.filter(m => sourceTerms.some(term => contains(m.text, term)));
      const selected = materials.filter(m => withLanguage.includes(m) || matched.includes(m) || (m.preferred && requiredMaterials.includes(m.kind)
        && !matched.some(hit => hit.kind === m.kind)));
      result.push({row, milestone, revised, selected, titleHits: terms.length - outsideTitle.length});
    }
    if (!result.length && alternatives.size) showRecovery(alternatives);
    showBreakdown(result);
    list.classList.toggle('compact', result.length > 1 && Boolean(compact?.checked));
    if (density) density.hidden = result.length < 2;
    const relevance = terms.length && field === 'all';
    if (order === 'oldest') result.sort((a,b) => a.row.date.localeCompare(b.row.date));
    else if (order === 'reviewed') result.sort((a,b) => reviewStamp(b.row) - reviewStamp(a.row));
    else if (!order && relevance) result.sort((a,b) => b.titleHits - a.titleHits);
    if (orderControl && result.length > 1) {
      orderSelect.options[0].textContent = relevance ? '相关优先' : '刊期由新到旧';
      orderSelect.querySelector('[value="newest"]').hidden = !relevance && order !== 'newest';
      orderControl.hidden = false;
    }
    if (savedExport && ((savedOnly && result.length) || (exportToggle && activeQuery))) {
      const queryUrl = new URL('archive.html?' + activeQuery, scope);
      if (order) queryUrl.searchParams.set('order', order);
      prepareSelection(result.map(hit => hit.row), savedOnly ? '' : queryUrl.href);
    }
    const pattern = result.length ? highlightPattern(terms) : null;
    const editionDay = day || (start === end ? start : '');
    const edition = editionDay && inIssueRange(editionDay) ? editions.get(editionDay) : null;
    const emptyEdition = edition && edition.dataset.count === '0';
    count.textContent = savedOnly && !saved.size ? '此浏览器还没有收藏的新闻' : emptyEdition && !result.length ? '本期无入选资讯' :
      result.length ? '找到 ' + result.length + ' 条新闻' : '没有符合条件的新闻';
    if (pinned && readButton) {
      const fresh = result.filter(({row}) => row.date > pinned.through).length;
      const revised = result.filter(hit => hit.revised).length;
      if (fresh) count.textContent += ' · 上次查看后新收录 ' + fresh + ' 条';
      if (revised) count.textContent += ' · 已收录报道有新核对 ' + revised + ' 条';
      readButton.hidden = !fresh && !revised;
      readButton.textContent = revised ? '将本次更新记为已查看' : '将新收录记为已查看';
    }
    if (savedOnly && saved.size && !narrowed) {
      const followups = showSavedUpdates();
      if (followups) count.textContent = '本机收藏 ' + result.length + ' 条 · 另有 ' + followups + ' 条后续';
    }
    editionLink.hidden = !edition;
    if (edition) {
      editionLink.href = edition.href;
      editionLink.textContent = '阅读 ' + editionDay + ' 早报 →';
    }
    for (const {row, milestone, revised, selected} of result) {
      const li = document.createElement('li');
      li.dataset.story = row.href;
      const link = document.createElement('a');
      link.href = row.story_href || row.href;
      showMatches(link, row.title, pattern);
      const meta = document.createElement('small');
      const event = milestone || (row.event_date && {label: '事件', date: row.event_date});
      const datesLabel = event ? event.label + ' ' + event.date + (event.date === row.date ? ' · 当日收录' : ' · 收录 ' + row.date) : row.date;
      const freshLabel = revised ? '新核对 · ' : pinned && row.date > pinned.through ? '新收录 · ' : '';
      showMatches(meta, freshLabel + datesLabel + ' · ' + domains(row).join('、') + (row.note && !savedOnly ? ' · 附刊后核对' : ''), pattern);
      if (order === 'reviewed' && row.note_checked) meta.append(' · 核对 ' + row.note_checked.slice(0, 10));
      li.append(meta, link);
      if (milestone && row.story_href) {
        const dateLink = document.createElement('a');
        dateLink.className = 'material-link';
        dateLink.href = row.story_href + '#event-' + milestone.date;
        dateLink.textContent = '核对 ' + milestone.date + ' 的依据 →';
        li.append(dateLink);
      }
      if (lang && row.language === lang && row.original && !selected.some(({ref}) => ref.href === row.original)) {
        const original = document.createElement('a');
        original.className = 'material-link';
        original.href = row.original;
        original.hreflang = lang;
        original.textContent = (lang === 'zh' ? '中文原文' : '英文原文') + ' · ' + row.domain + ' ↗';
        li.append(original);
      }
      if (trackedOnly && row.timeline_href) {
        const timeline = document.createElement('a');
        timeline.className = 'material-link';
        timeline.href = row.timeline_href;
        timeline.textContent = '进展时间线 · ' + row.timeline_size + ' 篇 →';
        li.append(timeline);
      }
      const sourceShown = field === 'sources' && terms.length && terms.every(term => selected.some(m => contains(m.text, term)));
      const excerpt = (sourceShown ? '' : matchExcerpt(row, terms, field)) ||
        (savedOnly || (milestone && milestone.date !== row.date) ? row.note : '');
      if (excerpt) {
        const paragraph = document.createElement('p');
        paragraph.className = 'search-excerpt';
        showMatches(paragraph, excerpt, pattern);
        li.append(paragraph);
      }
      const historicalMatch = row.clarified && /^原刊(?:标题|摘要|影响) · /.test(excerpt);
      if ((savedOnly || historicalMatch || revised) && row.note_href) {
        const checked = document.createElement('a');
        checked.className = 'material-link';
        checked.href = row.note_href;
        checked.textContent = historicalMatch && row.reviewed_impact ? '核对后的影响 · ' + row.reviewed_impact + ' →' :
          (row.clarified ? '事实澄清' : '补充材料') + ' · ' + row.note_checked.slice(0, 10) + ' →';
        li.append(checked);
      }
      for (const {kind, ref: material} of selected) {
        const original = document.createElement('a');
        original.className = 'material-link';
        original.href = material.href;
        const sourceLanguage = material.language || (material.href === row.original && row.language);
        if (sourceLanguage) original.hreflang = sourceLanguage;
        const langLabel = anyMaterial && sourceLanguage ? (sourceLanguage === 'zh' ? '中文 · ' : '英文 · ') : '';
        showMatches(original, langLabel + materialLabel(kind, material) + ' ↗', pattern);
        li.append(original);
      }
      if (compact?.checked && result.length > 1 && li.children.length > 2) {
        const extra = Array.from(li.children).slice(2);
        const details = document.createElement('details'), heading = document.createElement('summary');
        heading.textContent = '匹配内容与链接';
        heading.setAttribute('aria-label', heading.textContent + ' · ' + row.title);
        details.open = expanded.has(row.href);
        details.append(heading, ...extra);
        li.append(details);
      }
      list.append(li);
    }
    const position = priorFocus || returningResult;
    if (position && (priorFocus || document.activeElement === document.body)) {
      const item = Array.from(list.children).find(li => li.dataset.story === position.story);
      const link = item && Array.from(item.querySelectorAll('a[href]')).find(a => a.getAttribute('href') === position.href);
      const details = link?.closest('details');
      if (details) details.open = true;
      const heading = position.disclosure && item?.querySelector('summary');
      (heading || link || item?.querySelector('a') || count).focus();
    }
    if (returningResult) forgetReturn();
  }
  function restore() {
    const params = new URLSearchParams(location.search);
    if (orderSelect) orderSelect.value = params.get('order') || '';
    for (const name of fields) form.elements[name].value = params.get(name) || '';
    const range = form.querySelector('.date-range');
    if (range && (form.elements.start.value || form.elements.end.value)) range.open = true;
    if (form.elements.after && !/^\d{4}-\d{2}-\d{2}$/.test(form.elements.after.value)) form.elements.after.value = '';
    if (savedField) form.elements.saved.checked = params.get('saved') === '1';
    form.elements.tracked.checked = params.get('tracked') === '1';
    apply();
    const pin = pins.get(activeQuery);
    if (pin && !Number.isFinite(pin.reviewedThrough)) {
      pin.reviewedThrough = lastReview;
      try { localStorage.setItem(pinPrefix + activeQuery, JSON.stringify(pin)); } catch {}
    }
  }
  form.addEventListener('submit', e => {
    e.preventDefault();
    if (composing) return;
    apply();
    if (!matches.hidden) count.focus();
  });
  form.elements.q.addEventListener('compositionstart', () => { composing = true; });
  form.elements.q.addEventListener('compositionend', () => {
    composing = false;
    apply();
  });
  form.addEventListener('input', e => { if (!e.isComposing) apply(); });
  catchupScope?.querySelector('button').addEventListener('click', () => {
    form.elements.after.value = '';
    apply();
    form.elements.q.focus();
  });
  retry?.addEventListener('click', apply);
  form.addEventListener('reset', () => setTimeout(() => {
    if (orderSelect) orderSelect.value = '';
    apply();
    form.elements.q.focus();
  }, 0));
  window.addEventListener('popstate', restore);
  window.addEventListener('storage', e => {
    if (e.key !== null && e.key !== densityKey && !e.key.startsWith(pinPrefix) && !e.key.startsWith(scope + 'issues/')) return;
    if (e.key === null || e.key === densityKey) restoreDensity();
    readSaved(); apply();
  });
  window.addEventListener('pageshow', e => {
    if (e.persisted) {
      restoreDensity();
      returningResult = history.state?.briefResult;
      readSaved();
      restore();
    }
  });
  setupCollectionImport();
  readSaved();
  form.hidden = false;
  restore();
})();
