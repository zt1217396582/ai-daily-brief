(() => {
  const action = document.querySelector('.progress-action');
  const resume = document.querySelector('.continue-reading');
  if (!action && !resume) return;
  const home = document.querySelector('.brand').href;
  const key = home + '#reading-progress';
  const button = action?.querySelector('button');
  const message = action?.querySelector('[role="status"]');
  const day = action?.dataset.issue;
  const dates = resume?.dataset.days?.split(',') ||
    Array.from(document.querySelectorAll('#editions [data-day]'), link => link.dataset.day);
  const empty = new Set(resume?.dataset.empty?.split(',') ||
    Array.from(document.querySelectorAll('#editions [data-count="0"]'), link => link.dataset.day));

  function refresh() {
    let saved;
    try { saved = localStorage.getItem(key); } catch {
      if (action) action.hidden = true;
      if (resume) resume.hidden = true;
      return;
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(saved || '')) saved = null;
    if (action) {
      action.hidden = false;
      button.textContent = saved === day ? '清除本期阅读进度' : saved ? '将阅读进度改到这期' : '阅读进度记到这期';
    }
    if (!resume) return;
    const remaining = saved ? dates.filter(date => date > saved) : [];
    resume.hidden = remaining.length === 0;
    if (remaining.length) {
      const readable = remaining.filter(date => !empty.has(date));
      const next = readable.length ? readable[readable.length - 1] : remaining[0];
      const skipped = remaining.length - readable.length;
      resume.querySelector('span').textContent = '上次读到 ' + saved + ' · 此后已出 ' + remaining.length + ' 期' +
        (skipped ? '（含 ' + skipped + ' 期空刊）' : '');
      const link = resume.querySelector('a');
      link.href = new URL('issues/' + next + '/', home);
      link.textContent = readable.length ? '接着读 ' + next + ' 刊 →' : '查看 ' + next + ' 空刊说明 →';
      const catchUp = resume.querySelector('.catch-up-link');
      if (catchUp) {
        const archive = new URL('archive.html', home);
        archive.searchParams.set('after', saved);
        catchUp.href = archive;
        catchUp.textContent = '浏览这 ' + readable.length + ' 期的全部标题 →';
        catchUp.hidden = readable.length < 2;
      }
    }
  }
  button?.addEventListener('click', () => {
    try {
      if (localStorage.getItem(key) === day) {
        localStorage.removeItem(key);
        message.textContent = '已清除本机阅读进度';
      } else {
        localStorage.setItem(key, day);
        message.textContent = '本机已记到 ' + day;
      }
      refresh();
    } catch { message.textContent = '此浏览器无法保存阅读进度'; }
  });
  window.addEventListener('storage', e => {
    if (e.key === null || e.key === key) {
      if (message) message.textContent = '';
      refresh();
    }
  });
  window.addEventListener('pageshow', e => { if (e.persisted) refresh(); });
  refresh();
})();
