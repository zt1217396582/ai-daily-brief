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
  for (const button of document.querySelectorAll('.save-story')) {
    const story = button.closest('article');
    const link = story.querySelector('.item-link');
    const key = new URL(link.dataset.editionLink || link.href, location.href).href;
    const status = story.querySelector('.save-status');
    const collection = story.querySelector('.saved-list-link');
    function refresh() {
      try {
        const saved = localStorage.getItem(key) === 'saved';
        button.setAttribute('aria-pressed', String(saved));
        button.textContent = saved ? '已收藏' : '收藏';
        button.hidden = false;
        if (!saved) collection.hidden = true;
      } catch {
        button.hidden = true;
      }
    }
    button.addEventListener('click', () => {
      try {
        if (localStorage.getItem(key) === 'saved') {
          localStorage.removeItem(key);
          status.textContent = '已移出本机收藏';
        } else {
          localStorage.setItem(key, 'saved');
          collection.hidden = false;
          status.textContent = '已保存到此浏览器';
        }
        refresh();
      } catch {
        status.textContent = '当前浏览器无法保存收藏';
      }
    });
    window.addEventListener('storage', e => { if (e.key === null || e.key === key) refresh(); });
    window.addEventListener('pageshow', e => { if (e.persisted) refresh(); });
    refresh();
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
