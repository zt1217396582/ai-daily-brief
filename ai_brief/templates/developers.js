(() => {
  const form = document.querySelector('#dev-filter');
  const buttons = [...document.querySelectorAll('.dev-bookmark')];
  const key = document.querySelector('.brand').href + 'developers/#saved:';
  let available = true;
  try { localStorage.getItem(key); } catch { available = false; }
  function saved(id) {
    try { return localStorage.getItem(key + id) === '1'; } catch { return false; }
  }
  function show() {
    for (const button of buttons) {
      const active = saved(button.dataset.repo);
      button.hidden = !available;
      button.setAttribute('aria-pressed', String(active));
      button.textContent = active ? '已收藏' : '收藏';
    }
    if (!form) return;
    const query = form.elements.q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    let count = 0;
    for (const section of document.querySelectorAll('.dev-list')) {
      let matches = 0;
      for (const article of section.querySelectorAll('[data-project]')) {
        const text = (article.textContent + ' ' + article.dataset.tags).toLowerCase();
        const visible = (!form.elements.topic.value || section.dataset.topic === form.elements.topic.value)
          && (!form.elements.saved.checked || saved(article.dataset.project)) && query.every(term => text.includes(term));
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
  for (const button of buttons) button.addEventListener('click', () => {
    try {
      if (saved(button.dataset.repo)) localStorage.removeItem(key + button.dataset.repo);
      else localStorage.setItem(key + button.dataset.repo, '1');
    } catch { available = false; }
    show();
  });
  if (form) {
    function restore() {
      const params = new URLSearchParams(location.search);
      form.elements.q.value = params.get('q') || '';
      form.elements.topic.value = params.get('topic') || '';
      form.elements.saved.checked = available && params.get('saved') === '1';
      show();
    }
    function apply() {
      const url = new URL(location.href);
      for (const [name,value] of [['q',form.elements.q.value.trim()],['topic',form.elements.topic.value],['saved',form.elements.saved.checked ? '1' : '']]) {
        if (value) url.searchParams.set(name,value); else url.searchParams.delete(name);
      }
      history.replaceState(null,'',url);
      show();
    }
    form.hidden = false;
    form.querySelector('.dev-saved-only').hidden = !available;
    restore();
    form.addEventListener('input', e => { if (!e.isComposing) apply(); });
    form.elements.q.addEventListener('compositionend', apply);
    form.addEventListener('reset', () => setTimeout(apply,0));
    form.addEventListener('submit', e => { e.preventDefault(); apply(); });
    window.addEventListener('popstate', restore);
  }
  window.addEventListener('storage', e => { if (!e.key || e.key.startsWith(key)) show(); });
  window.addEventListener('pageshow',show);
  show();
})();
