(() => {
  const form = document.querySelector('#filters');
  const rows = JSON.parse(document.querySelector('#story-index').textContent);
  const matches = document.querySelector('#matches');
  const dates = document.querySelector('#editions');
  const editions = new Map(Array.from(dates.querySelectorAll('a[data-day]'), link => [link.dataset.day, link]));
  const editionLink = document.querySelector('#matching-edition');
  const list = matches.querySelector('ul');
  const count = document.querySelector('#result-count');
  const fields = ['q', 'date', 'topic'];
  const normalize = text => text.normalize('NFKC').toLowerCase().replace(/[‐‑‒–—]/g, '-').trim();
  const domains = row => [row.domain, ...(row.more_domains || [])];
  const corpus = rows.map(row => normalize([row.title, row.summary, ...domains(row), row.source_titles].join(' ')));

  function apply() {
    const url = new URL(location.href);
    for (const name of fields) {
      const value = form.elements[name].value.trim();
      if (value) url.searchParams.set(name, value);
      else url.searchParams.delete(name);
    }
    if (url.href !== location.href) history.replaceState(null, '', url);
    const terms = normalize(form.elements.q.value).split(/\s+/).filter(Boolean);
    const day = form.elements.date.value;
    const topic = form.elements.topic.value;
    const filtering = Boolean(terms.length || day || topic);
    dates.hidden = filtering;
    matches.hidden = !filtering;
    list.replaceChildren();
    if (!filtering) return;
    const result = rows.filter((row, i) => (!day || row.date === day) &&
      (!topic || row.topic === topic) && terms.every(term => corpus[i].includes(term)));
    const edition = editions.get(day);
    const emptyEdition = edition && edition.dataset.count === '0';
    count.textContent = emptyEdition ? '本期无入选资讯' :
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
      meta.textContent = row.date + ' · ' + domains(row).join('、');
      li.append(meta, link);
      list.append(li);
    }
  }
  function restore() {
    const params = new URLSearchParams(location.search);
    for (const name of fields) form.elements[name].value = params.get(name) || '';
    apply();
  }
  form.addEventListener('submit', e => { e.preventDefault(); apply(); });
  form.addEventListener('input', apply);
  form.addEventListener('reset', () => setTimeout(apply, 0));
  window.addEventListener('popstate', restore);
  form.hidden = false;
  restore();
})();
