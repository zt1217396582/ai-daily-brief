(() => {
  const notice = document.querySelector('.delivery-note');
  if (notice) {
    const parts = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Hong_Kong', year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', hourCycle: 'h23'
    }).formatToParts(new Date());
    const hk = Object.fromEntries(parts.map(part => [part.type, part.value]));
    const daysBack = Number(hk.hour) < 8 ? 2 : 1;
    const expected = new Date(Date.UTC(Number(hk.year), Number(hk.month) - 1, Number(hk.day) - daysBack))
      .toISOString().slice(0, 10);
    if (notice.dataset.latest < expected) {
      const date = notice.querySelector('time');
      date.dateTime = expected;
      date.textContent = expected;
      notice.hidden = false;
    }
  }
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
