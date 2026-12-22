(() => {
  const action = document.querySelector('.progress-action');
  const resume = document.querySelector('.continue-reading');
  const reviewScope = document.querySelector('.review-scope');
  if (!action && !resume && !reviewScope) return;
  const home = document.querySelector('.brand').href;
  const key = home + '#reading-progress';
  const reviewKey = home + '#review-progress';
  if (reviewScope) {
    const query = new URLSearchParams(location.search);
    const through = query.get('through'), since = query.get('since');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(through || '') || !/^\d{1,12}$/.test(since || '')) return;
    const entries = document.querySelectorAll('.updates-list > li');
    let count = 0, newest = Number(since);
    for (const entry of entries) {
      const value = entry.querySelector('.update-meta time').dateTime;
      const stamp = Date.parse(value.length === 10 ? value + 'T00:00:00+08:00' : value) / 1000;
      entry.hidden = !(entry.dataset.issue <= through && stamp > Number(since));
      if (!entry.hidden) {
        count++;
        newest = Math.max(newest, stamp);
      }
    }
    reviewScope.hidden = false;
    document.querySelector('.mast h1').textContent = '已读刊期的新核对';
    document.querySelector('.mast .edition-meta b').textContent = count + ' 条报道';
    document.title = '已读刊期的新核对 · AI 早报';
    const message = reviewScope.querySelector('p'), mark = reviewScope.querySelector('button');
    message.textContent = '截至 ' + through + ' 刊，上次记录后有 ' + count + ' 条报道新增核对。';
    function canMark() {
      try { return count > 0 && localStorage.getItem(key) === through && localStorage.getItem(reviewKey) === since; }
      catch { return false; }
    }
    function refreshMark() { mark.hidden = !canMark(); }
    mark.addEventListener('click', () => {
      if (!canMark()) return refreshMark();
      try {
        localStorage.setItem(reviewKey, String(newest));
        message.textContent = '已在本机将这 ' + count + ' 条报道的新核对记为已查看。';
        refreshMark();
        reviewScope.querySelector('a').focus();
      } catch { message.textContent = '此浏览器无法保存核对进度'; }
    });
    window.addEventListener('storage', refreshMark);
    window.addEventListener('brief:progress',refreshMark);
    window.addEventListener('pageshow', refreshMark);
    refreshMark();
    return;
  }
  const button = action?.querySelector('button');
  const message = action?.querySelector('[role="status"]');
  const day = action?.dataset.issue;
  const dates = resume?.dataset.days?.split(',') ||
    Array.from(document.querySelectorAll('#editions [data-day]'), link => link.dataset.day);
  const empty = new Set(resume?.dataset.empty?.split(',') ||
    Array.from(document.querySelectorAll('#editions [data-count="0"]'), link => link.dataset.day));
  const reviewDays = JSON.parse(resume?.dataset.reviews || '{}');
  const lastReview = Number(action?.dataset.lastReview) || Math.max(0, ...Object.values(reviewDays));
  const position = document.querySelector('.reading-position');
  const positionKey = home + '#reading-position';
  const stories = Array.from(document.querySelectorAll('article.story[id^="story-"], article.past-story'));
  const latestTotal = stories.filter(story => !story.dataset.day).length;
  let lastGesture = 0;

  function storedPosition() {
    try { return JSON.parse(localStorage.getItem(positionKey)); }
    catch { return null; }
  }

  function showPosition(through) {
    if (!position) return;
    const mark = storedPosition();
    const knownDay = position.dataset.onlyDay ? mark?.day === day : dates.includes(mark?.day);
    const valid = knownDay && /^item-[0-9a-f]{16}$/.test(mark.anchor) &&
      typeof mark.title === 'string' && Number.isInteger(mark.number) && Number.isInteger(mark.total) &&
      mark.number >= (mark.fromFeed ? 1 : 2) && mark.number <= mark.total && (!through || mark.day > through);
    position.hidden = !valid;
    if (valid) {
      const cover=document.getElementById('latest');
      if (cover && cover.nextElementSibling!==position) cover.after(position);
      const link = position.querySelector('a');
      const past = document.getElementById('past-' + mark.day + '-' + mark.anchor);
      const current = mark.day === day && document.getElementById(mark.anchor)?.closest('article.story');
      link.href = past ? '#' + past.id : current ? '#' + mark.anchor : new URL('issues/' + mark.day + '/#' + mark.anchor, home);
      const number = Number(current?.id?.replace('story-','')) || mark.number;
      link.textContent = mark.day + ' · 第 ' + number + '/' + mark.total + ' 条 · ' + mark.title;
    }
  }

  if (position) {
    position.querySelector('button').addEventListener('click', () => {
      try { localStorage.removeItem(positionKey); } catch {}
      lastGesture = 0;
      position.hidden = true;
      document.getElementById('main')?.focus({preventScroll:true});
    });
  }
  if (day && (stories.length > 1 || stories[0]?.dataset.day)) {
    const moved = () => { lastGesture = Date.now(); };
    window.addEventListener('wheel', moved, {passive:true});
    window.addEventListener('touchmove', moved, {passive:true});
    document.addEventListener('click', event => {
      if (event.target.closest('a[href^="#story-"], a[href^="#past-"], a[href^="#day-"], a[href="#earlier"]')) moved();
    });
    window.addEventListener('keydown', event => {
      if (!event.target.closest('input,select,textarea') && ['PageDown','PageUp','ArrowDown','ArrowUp','Home','End',' '].includes(event.key)) moved();
    });
    function rememberPosition() {
      if (!lastGesture) return;
      const at = lastGesture;
      lastGesture = 0;
      const line = Math.min(240, innerHeight / 3);
      const current = document.querySelector('.story[data-reading-current]');
      const bounds = current?.getBoundingClientRect();
      const index = bounds && bounds.bottom > line && bounds.top < innerHeight
        ? stories.indexOf(current)
        : stories.findIndex(story => {
            const rect = story.getBoundingClientRect();
            return rect.top <= line && rect.bottom > line;
          });
      const story = stories[index];
      if (!story || (!index && !story.dataset.day) || storedPosition()?.at > at) return;
      const title = story.querySelector('h2,h3');
      const storyDay = story.dataset.day || day;
      try {
        if (localStorage.getItem(key) >= storyDay) return;
        localStorage.setItem(positionKey, JSON.stringify({day:storyDay, anchor:story.dataset.anchor || title.id,
          title:title.textContent.trim(), number:Number(story.dataset.number) || index + 1,
          total:Number(story.dataset.total) || latestTotal, fromFeed:!!story.dataset.day, at}));
      } catch {}
    }
    let idle;
    window.addEventListener('scroll', () => {
      if (!lastGesture) return;
      clearTimeout(idle);
      idle = setTimeout(rememberPosition, 340);
    }, {passive:true});
    document.addEventListener('visibilitychange', () => { if (document.hidden) rememberPosition(); });
    window.addEventListener('pagehide', rememberPosition);
  }

  function refresh() {
    let saved, checked;
    try {
      saved = localStorage.getItem(key);
      checked = localStorage.getItem(reviewKey);
    } catch {
      if (action) action.hidden = true;
      if (resume) resume.hidden = true;
      return;
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(saved || '')) saved = null;
    showPosition(saved);
    if (saved && !/^\d{1,12}$/.test(checked || '')) {
      // Older reading marks contained only a date. Keep that date even in read-only storage.
      checked = String(lastReview);
      try { localStorage.setItem(reviewKey, checked); } catch {}
    }
    if (action) {
      action.hidden = false;
      button.textContent = saved === day ? '清除本期阅读进度' : saved ? '将阅读进度改到这期' : '阅读进度记到这期';
    }
    if (!resume) return;
    const remaining = saved ? dates.filter(date => date > saved) : [];
    const changedDays = saved && checked !== null ? Object.entries(reviewDays).filter(([date, stamp]) =>
      date <= saved && stamp > Number(checked)).length : 0;
    const changes = resume.querySelector('.changed-issues');
    changes.hidden = !changedDays;
    if (changedDays) {
      const target = new URL('updates/', home);
      target.search = new URLSearchParams({through: saved, since: checked}).toString();
      changes.href = target;
      changes.textContent = '已读范围内有 ' + changedDays + ' 期新增核对 →';
    }
    resume.hidden = !remaining.length && !changedDays;
    resume.querySelector('a').hidden = !remaining.length;
    if (!remaining.length) {
      resume.querySelector('span').textContent = saved ? '上次读到 ' + saved : '';
      resume.querySelector('.catch-up-link').hidden = true;
    }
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
        localStorage.removeItem(reviewKey);
        message.textContent = '已清除本机阅读进度';
      } else {
        if (localStorage.getItem(reviewKey) === null) localStorage.setItem(reviewKey, String(lastReview));
        localStorage.setItem(key, day);
        if (storedPosition()?.day <= day) localStorage.removeItem(positionKey);
        message.textContent = '本机已记到 ' + day;
      }
      refresh();
    } catch { message.textContent = '此浏览器无法保存阅读进度'; }
  });
  window.addEventListener('storage', e => {
    if (e.key === null || e.key === key || e.key === reviewKey || e.key === positionKey) {
      if (message) message.textContent = '';
      refresh();
    }
  });
  window.addEventListener('pageshow', e => { if (e.persisted) refresh(); });
  window.addEventListener('brief:progress',refresh);
  refresh();
})();
