(() => {
  if (!window.isSecureContext || !navigator.clipboard?.writeText) return;
  for (const link of document.querySelectorAll('a.item-link')) {
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'copy-link';
    copy.textContent = '复制单条链接';
    const status = document.createElement('span');
    status.className = 'copy-status';
    status.setAttribute('role', 'status');
    link.after(copy, status);
    link.hidden = true;
    copy.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(link.href);
        status.textContent = '已复制';
      } catch {
        link.hidden = false;
        status.textContent = '可从单条链接手动复制';
        link.focus();
      }
    });
  }
})();
