(() => {
  for (const row of document.querySelectorAll('.subscription')) {
    const link = row.querySelector('a');
    const button = row.querySelector('button');
    const status = row.querySelector('[role="status"]');
    button.hidden = false;
    button.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(link.href);
        status.textContent = '已复制';
      } catch {
        let address = row.querySelector('input');
        if (!address) {
          address = document.createElement('input');
          address.readOnly = true;
          address.type = 'url';
          address.setAttribute('aria-label', row.querySelector('h3').textContent + '订阅地址');
          address.value = link.href;
          row.append(address);
        }
        address.focus();
        address.select();
        status.textContent = '地址已选中，可手动复制';
      }
    });
  }
})();
