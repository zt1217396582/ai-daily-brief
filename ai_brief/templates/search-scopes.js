(() => {
  const link = document.querySelector('[data-other-search]');
  if (!link) return;
  const form = link.closest('form');
  const query = form.elements.q;
  const destination = new URL(link.href);
  function sync() {
    const value = query.value.trim();
    if (value) destination.searchParams.set('q', value);
    else destination.searchParams.delete('q');
    link.href = destination.href;
  }
  form.addEventListener('input', sync);
  form.addEventListener('reset', () => setTimeout(sync, 0));
  link.addEventListener('focus', sync);
  link.addEventListener('click', sync);
  window.addEventListener('pageshow', sync);
  window.addEventListener('popstate', sync);
  sync();
})();
