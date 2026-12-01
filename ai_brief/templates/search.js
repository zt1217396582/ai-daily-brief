(() => {
  const form = document.querySelector('#filters');
  let rows, corpus, loading;
  const retry = document.querySelector('#retry-search');
  const matches = document.querySelector('#matches');
  const dates = document.querySelector('#editions');
  const editions = new Map(Array.from(dates.querySelectorAll('a[data-day]'), link => [link.dataset.day, link]));
  const editionLink = document.querySelector('#matching-edition');
  const list = matches.querySelector('ul');
  const count = document.querySelector('#result-count');
  const fields = ['q', 'date', 'topic'];
  const savedField = form.querySelector('.saved-field');
  const saved = new Set();
  const scope = new URL('./', location.href).href;
  function readSaved() {
    if (!savedField) return;
    saved.clear();
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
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
  const normalize = text => text.normalize('NFKC').toLowerCase().replace(/[‐‑‒–—]/g, '-').trim();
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
      corpus = data.map(row => searchable([row.title, row.summary, row.impact, ...domains(row),
        row.source_titles, row.note && '刊后核对', row.note, row.note_sources, row.event_date].join('\n')));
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
  const excerptLabels = {note: '刊后核对 · ', note_sources: '刊后核对 · ', impact: '影响 · '};

  function contains(text, term) {
    return text.plain.includes(term.plain) || (term.compact && text.compact.includes(term.compact));
  }

  function matchExcerpt(row, terms) {
    if (row.note && terms.some(term => term.plain === '刊后核对')) return row.note;
    const visible = searchable([row.title, ...domains(row)].join('\n'));
    const hidden = terms.filter(term => !contains(visible, term));
    if (!hidden.length) return '';
    for (const field of ['note', 'summary', 'impact', 'source_titles', 'note_sources']) {
      const value = row[field];
      if (!value) continue;
      const text = searchable(value);
      const hit = hidden.find(term => contains(text, term));
      if (!hit) continue;
      const start = Math.max(0, text.plain.indexOf(hit.plain) - 22);
      const end = start + 110;
      const prefix = excerptLabels[field] || '';
      return prefix + (start ? '…' : '') + value.slice(start, end) + (end < value.length ? '…' : '');
    }
    return '';
  }

  function apply() {
    const url = new URL(location.href);
    for (const name of fields) {
      const value = form.elements[name].value.trim();
      if (value) url.searchParams.set(name, value);
      else url.searchParams.delete(name);
    }
    const savedOnly = savedField && !savedField.hidden && form.elements.saved.checked;
    if (savedOnly) url.searchParams.set('saved', '1');
    else url.searchParams.delete('saved');
    const trackedOnly = form.elements.tracked.checked;
    if (trackedOnly) url.searchParams.set('tracked', '1');
    else url.searchParams.delete('tracked');
    if (url.href !== location.href) history.replaceState(null, '', url);
    const terms = normalize(form.elements.q.value).split(/\s+/).filter(Boolean).map(plain => ({
      plain, compact: /^[a-z\d.-]+$/.test(plain) && /[a-z]/.test(plain) && /\d/.test(plain) ? plain.replace(/-/g, '') : ''
    }));
    const day = form.elements.date.value;
    const topic = form.elements.topic.value;
    const filtering = Boolean(terms.length || day || topic || savedOnly || trackedOnly);
    dates.hidden = filtering;
    matches.hidden = !filtering;
    list.replaceChildren();
    editionLink.hidden = true;
    if (retry) retry.hidden = true;
    if (!filtering) return;
    if (!rows) {
      count.textContent = '正在加载搜索资料…';
      dates.hidden = false;
      if (!loading) loadIndex();
      return;
    }
    const result = rows.filter((row, i) => (!day || row.date === day || row.event_date === day) && (!savedOnly || saved.has(row.href)) &&
      (!trackedOnly || row.tracked) && (!topic || row.topic === topic) && terms.every(term => contains(corpus[i], term)));
    const edition = editions.get(day);
    const emptyEdition = edition && edition.dataset.count === '0';
    count.textContent = savedOnly && !saved.size ? '此浏览器还没有收藏的新闻' : emptyEdition && !result.length ? '本期无入选资讯' :
      result.length ? '找到 ' + result.length + ' 条新闻' : '没有符合条件的新闻';
    editionLink.hidden = !edition;
    if (edition) {
      editionLink.href = edition.href;
      editionLink.textContent = '阅读 ' + day + ' 早报 →';
    }
    for (const row of result) {
      const li = document.createElement('li');
      const link = document.createElement('a');
      link.href = row.href;
      link.textContent = row.title;
      const meta = document.createElement('small');
      const datesLabel = row.event_date ? '事件 ' + row.event_date + ' · 收录 ' + row.date : row.date;
      meta.textContent = datesLabel + ' · ' + domains(row).join('、') + (row.note ? ' · 附刊后核对' : '');
      li.append(meta, link);
      const excerpt = matchExcerpt(row, terms);
      if (excerpt) {
        const paragraph = document.createElement('p');
        paragraph.className = 'search-excerpt';
        paragraph.textContent = excerpt;
        li.append(paragraph);
      }
      list.append(li);
    }
  }
  function restore() {
    const params = new URLSearchParams(location.search);
    for (const name of fields) form.elements[name].value = params.get(name) || '';
    if (savedField) form.elements.saved.checked = params.get('saved') === '1';
    form.elements.tracked.checked = params.get('tracked') === '1';
    apply();
  }
  form.addEventListener('submit', e => { e.preventDefault(); apply(); });
  form.addEventListener('input', apply);
  retry?.addEventListener('click', apply);
  form.addEventListener('reset', () => setTimeout(apply, 0));
  window.addEventListener('popstate', restore);
  window.addEventListener('storage', () => { readSaved(); apply(); });
  window.addEventListener('pageshow', e => { if (e.persisted) { readSaved(); restore(); } });
  readSaved();
  form.hidden = false;
  restore();
})();
