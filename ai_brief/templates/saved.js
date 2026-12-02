(() => {
  const container = document.querySelector('#saved-sections');
  const status = document.querySelector('#saved-status');
  function update() {
    let count = 0;
    try {
      for (const group of container.querySelectorAll('.saved-group')) {
        let visible = 0;
        for (const row of group.querySelectorAll('li')) {
          row.hidden = localStorage.getItem(new URL(row.dataset.key, location.href).href) !== row.dataset.value;
          if (!row.hidden) visible++;
        }
        group.hidden = !visible;
        count += visible;
      }
      status.textContent = count ? '共收藏 ' + count + ' 条' : '还没有收藏。在报道或项目上点「收藏」，下次就能在这里找到。';
    } catch {
      status.textContent = '此浏览器当前无法读取本机收藏。';
    }
  }
  container.addEventListener('click', event => {
    const row = event.target.closest('button')?.closest('li');
    if (!row) return;
    const visible = [...container.querySelectorAll('li:not([hidden])')];
    const i = visible.indexOf(row);
    const next = (visible[i+1] || visible[i-1])?.querySelector('button');
    try {
      localStorage.removeItem(new URL(row.dataset.key, location.href).href);
      update();
      (next || document.querySelector('.saved-browse a')).focus();
    } catch {
      status.textContent = '此浏览器当前无法更改收藏。';
    }
  });
  addEventListener('storage', update);
  addEventListener('pageshow', update);
  update();
})();
