(() => {
  const printIssue = document.querySelector('.print-issue');
  if (printIssue) {
    printIssue.addEventListener('click', () => window.print());
    printIssue.hidden = false;
  }
  const readerSwitch = document.querySelector('.reader-switch');
  if (readerSwitch) {
    const modeKey = document.querySelector('.brand').href + '#reader-mode';
    const quickTools = Array.from(document.querySelectorAll('.quick-tools'));
    function expand(tools, open) {
      const button = tools.querySelector('button');
      const story = tools.closest('article');
      story.classList.toggle('condensed', !open);
      story.querySelector('.story-details').hidden = !open;
      button.setAttribute('aria-expanded', String(open));
      button.textContent = open ? '收起详情' : button.dataset.closedLabel;
    }
    function setMode(quick) {
      document.body.classList.toggle('quick-reading', quick);
      for (const button of readerSwitch.querySelectorAll('button')) {
        button.setAttribute('aria-pressed', String((button.dataset.mode === 'quick') === quick));
      }
      const target = document.getElementById(location.hash.slice(1));
      for (const tools of quickTools) {
        tools.hidden = !quick;
        expand(tools, !quick || tools.closest('article').contains(target));
      }
    }
    function restoreMode() {
      let quick = false;
      try { quick = localStorage.getItem(modeKey) === 'quick'; } catch {}
      setMode(quick);
    }
    for (const tools of quickTools) {
      const button = tools.querySelector('button');
      button.addEventListener('click', () => expand(tools, button.getAttribute('aria-expanded') !== 'true'));
    }
    readerSwitch.addEventListener('click', event => {
      const mode = event.target.closest('button')?.dataset.mode;
      if (!mode) return;
      setMode(mode === 'quick');
      try { localStorage.setItem(modeKey, mode); } catch {}
    });
    window.addEventListener('storage', e => { if (e.key === null || e.key === modeKey) restoreMode(); });
    window.addEventListener('pageshow', e => { if (e.persisted) restoreMode(); });
    restoreMode();
    readerSwitch.hidden = false;
  }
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
