// Share the news range and reading mode, while keeping project progress independent.
function projectQueue(home, queue, params, inRange) {
  const store = window.projectProgress;
  const quick = document.querySelector('[data-project-quick]');
  const root = queue?.querySelector('.project-queue');
  const labels = {new:'首次收录', major:'重要更新', update:'其他更新', heat:'仅热度'};
  const levels = Object.keys(labels);
  const cards = [...(root?.querySelectorAll('.change-item') || [])];
  let view = !root ? 'news' : location.hash === '#project-updates' ? 'projects'
    : ['mix','news','projects'].includes(params.get('view')) ? params.get('view')
    : location.hash === '#news-updates' || ['unread','all'].includes(params.get('mode')) ? 'news' : 'mix';
  const mixed = () => view === 'mix';
  const newsNote = headline => headline.nextElementSibling;
  const introduction = document.querySelector('.catch-header h1 + p');
  const defaultNote = introduction?.firstChild?.textContent;
  const progressLink = introduction?.querySelector('a');
  let level = levels.includes(params.get('change')) ? params.get('change') : '';
  let undo, displayed = [];
  const tabs = queue?.querySelector('.catch-tabs');
  const news = queue?.querySelector('#news-updates');
  const headline = document.querySelector('.mast h1');
  const log = item => [...item.querySelectorAll('[data-log-type]')];
  function counter() {
    if (!quick) return;
    const entries = JSON.parse(document.querySelector('#project-digest').textContent);
    const range = store.since ? 'since' : '7';
    const fresh = new Set(entries.filter(([id, day, at, type]) => type !== 'heat'
      && !store.seen(id, at) && inRange(range, quick.dataset.last, day, at)).map(e => e[0]));
    quick.textContent = fresh.size ? '项目变化 ' + fresh.size : '项目回顾';
    quick.href = new URL('catchup/?view=projects&range=' + (fresh.size ? range : '7')
      + '&mode=' + (fresh.size ? 'unread' : 'all'), home);
    quick.dataset.fresh = fresh.size;
    quick.title = (range === 'since' ? '上次访问后' : '近七天') + '有新项目或版本变化的未读仓库，热度变化单列';
  }
  function draw(span, mode) {
    if (!root) return false;
    const active = view === 'projects';
    for (const item of cards) if (!root.contains(item)) root.querySelector('.project-feed').append(item);
    news.hidden = active;
    root.hidden = !active;
    queue.classList.toggle('project-mode', active);
    queue.classList.toggle('mix-mode', mixed());
    headline.textContent = active ? '项目补读' : mixed() ? '为我补读' : '跨日补读';
    headline.parentElement.querySelector('time').textContent = active ? root.dataset.last : mixed() ?
      [root.dataset.last, queue.dataset.queueDay].sort().pop() : queue.dataset.queueDay;
    const photoTitle = document.querySelector('.mast .photo-control span');
    if (photoTitle && !photoTitle.children.length) photoTitle.textContent = active ? '项目配图' : mixed() ? '配图' : '原文配图';
    const note = newsNote(headline);
    if (note) {
      note.hidden = active && !progressLink;
      note.textContent = active ? '' : mixed() ? '新闻至 '+queue.dataset.queueDay.slice(5)+' · 项目至 '+root.dataset.last.slice(5)+' · 本机个性化' : defaultNote;
      if (progressLink) note.append(' ',progressLink);
    }
    for (const link of tabs.querySelectorAll('a')) {
      link.hidden = false;
      if (link.dataset.feed === view) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
      link.href = '?view=' + link.dataset.feed + '&mode=' + mode + '&range=' + span;
    }
    queue.querySelector('[data-mode-read=all]').textContent = active ? '全部项目' : mixed() ? '全部内容' : '全部报道';
    if (view === 'news') return false;
    root.querySelector('.project-queue-tools').hidden = false;
    const counts = {new:0, major:0, update:0, heat:0};
    const ranked = [];
    for (const item of cards) {
      const id = item.dataset.changeId;
      const entries = log(item).filter(e => inRange(span, root.dataset.last, e.dataset.day, e.dataset.at)
        && (mode === 'all' || !store.seen(id, e.dataset.at)));
      item.hidden = true;
      if (!entries.length) continue;
      const type = levels.find(t => entries.some(e => e.dataset.logType === t));
      counts[type]++;
      if (mixed() ? type === 'heat' : ((level && type !== level) || (!level && type === 'heat' && mode !== 'all'))) continue;
      const focus = entries.find(e => e.dataset.logType === 'major') || entries.find(e => e.querySelector('.change-source p'))
        || entries.find(e => e.dataset.logType !== 'heat') || entries[0];
      const isRead = store.seen(id, entries[0].dataset.at);
      item.dataset.read = String(isRead);
      item.dataset.seenThrough = entries[0].dataset.at;
      item.dataset.kind = type;
      item.querySelector('[data-badge]').textContent = labels[type] + ' · ' +
        entries.find(e => e.dataset.logType === type).dataset.day.slice(5);
      const readButton = item.querySelector('[data-seen]');
      readButton.hidden = false;
      readButton.textContent = isRead ? '已读 ✓' : '标为已读';
      readButton.setAttribute('aria-pressed', String(isRead));
      const highlight = item.querySelector('.change-highlight');
      const source = focus.querySelector('[data-major]') || focus.querySelector('.change-source:has(p)') ||
        focus.querySelector('.change-source,.heat-note');
      highlight.replaceChildren();
      if (source) highlight.append(source.cloneNode(true));
      for (const entry of log(item)) entry.hidden = !entries.includes(entry);
      const single=item.querySelector('[data-single-log]');
      const timeline=item.querySelector('.change-log');
      const direct=entries.length===1 && !focus.querySelector('.change-source,.heat-note') && focus.querySelector('a');
      single.hidden=!direct;
      timeline.hidden=!!direct;
      if (direct) {
        single.href=direct.href;
        single.textContent='查看当期 →';
      } else timeline.querySelector('summary').textContent = entries.length===1 ? '查看当期记录' : '收录时间线 · '+entries.length+' 天';
      const first = entries.find(e => e.dataset.logType === 'new');
      ranked.push({item, priority:levels.indexOf(type), at:Date.parse((first || focus).dataset.at), isRead});
    }
    if (mixed()) {
      displayed = ranked.map(r => r.item);
      return false;
    }
    const total = Object.values(counts).reduce((a,b) => a+b, 0);
    for (const chip of root.querySelectorAll('[data-level]')) {
      const count = chip.dataset.level ? counts[chip.dataset.level] : total - (mode === 'all' ? 0 : counts.heat);
      chip.querySelector('b').textContent = count;
      chip.setAttribute('aria-pressed', String(chip.dataset.level === level));
    }
    ranked.sort((a,b) => a.isRead - b.isRead || a.priority - b.priority || b.at - a.at);
    displayed = ranked.slice(0, mode === 'brief' ? 5 : ranked.length).map(r => r.item);
    displayed.forEach(item => {
      item.hidden = false;
      root.querySelector('.project-feed').append(item);
    });
    root.querySelector('.project-empty').hidden = !!displayed.length;
    root.querySelector('[role=status]').textContent = '显示 ' + displayed.length + ' / ' + ranked.length + ' 个项目'
      + (store.saved() ? '' : ' · 进度仅在本页有效');
    root.querySelector('[data-seen-all]').disabled = !displayed.some(item => item.dataset.read !== 'true');
    root.querySelector('[data-revert]').hidden = !undo;
    return true;
  }
  function setup(redraw) {
    if (!root) return;
    root.addEventListener('click', e => {
      const button = e.target.closest('button');
      if (!button) return;
      if (button.hasAttribute('data-level')) level = button.dataset.level;
      else if (button.hasAttribute('data-revert') && undo) {
        store.restore(undo);
        undo = null;
      } else if (button.matches('[data-seen],[data-seen-all]')) {
        store.refresh();
        undo = store.snapshot();
        const item = button.closest('.change-item');
        for (const r of item ? [item] : displayed) store.set(r.dataset.changeId, r.dataset.seenThrough,
          !item || r.dataset.read !== 'true');
        store.save();
      } else return;
      redraw();
      if (button.closest('[hidden]')) root.querySelector('button[data-level][aria-pressed=true]').focus({preventScroll:true});
    });
    tabs.addEventListener('click', e => {
      const link = e.target.closest('[data-feed]');
      if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      view = link.dataset.feed;
      redraw();
    });
  }
  return {counter, draw, setup, mixed, candidates: () => displayed, clearUndo() { undo = null; }, suffix: () =>
    '&view=' + view + (view === 'projects' && level ? '&change=' + level : '')};
}
