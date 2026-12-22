(() => {
  const typeControl = document.querySelector('.type-control');
  if (typeControl) {
    const select = typeControl.querySelector('select');
    const key = document.querySelector('.brand').href + '#reading-size';
    function apply(value) {
      select.value = value === 'large' || value === 'larger' ? value : '';
      if (select.value) document.body.dataset.readingSize = select.value;
      else delete document.body.dataset.readingSize;
    }
    function restore() {
      try { apply(localStorage.getItem(key)); } catch {}
    }
    select.addEventListener('change', () => {
      apply(select.value);
      try {
        if (select.value) localStorage.setItem(key, select.value);
        else localStorage.removeItem(key);
        window.dispatchEvent(new Event('brief:preferences-edit'));
      } catch {}
    });
    window.addEventListener('storage', e => { if (!e.key || e.key === key) restore(); });
    window.addEventListener('pageshow', e => { if (e.persisted) restore(); });
    restore();
    typeControl.hidden = false;
  }
  const printIssue = document.querySelector('.print-issue');
  if (printIssue) {
    printIssue.addEventListener('click', () => window.print());
    printIssue.hidden = false;
  }
  const guideJump = document.querySelector('.guide-jump');
  const contents = document.querySelector('.front .contents');
  if (guideJump && contents) {
    const front = contents.parentElement;
    const label = guideJump.parentElement;
    const compact = matchMedia(document.querySelector('.home-columns') ? 'all' : '(max-width:740px)');
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'guide-jump';
    contents.id = 'issue-contents';
    toggle.setAttribute('aria-controls', contents.id);
    const title = guideJump.textContent.replace(/\s*↓$/, '');
    function openGuide(open) {
      contents.hidden = !open;
      toggle.setAttribute('aria-expanded', String(open));
      toggle.textContent = open ? '收起导读 ↑' : title + ' ↓';
    }
    function placeGuide() {
      const active = document.activeElement;
      if (compact.matches) {
        guideJump.replaceWith(toggle);
        label.after(contents);
        openGuide(location.hash === '#contents-title' || contents.contains(active));
      } else {
        toggle.replaceWith(guideJump);
        front.append(contents);
        contents.hidden = false;
      }
      if (contents.contains(active)) active.focus({preventScroll:true});
      else if (active === toggle && !compact.matches) contents.querySelector('h2').focus({preventScroll:true});
    }
    toggle.addEventListener('click', () => openGuide(contents.hidden));
    contents.addEventListener('click', e => {
      const link = e.target.closest('a[href^="#story-"]');
      if (!compact.matches || !link || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      const article = document.getElementById(link.hash.slice(1));
      if (!article) return;
      openGuide(false);
      article.tabIndex = -1;
      article.focus({preventScroll:true});
    });
    compact.addEventListener('change', placeGuide);
    window.addEventListener('hashchange', () => {
      if (compact.matches && location.hash === '#contents-title') {
        openGuide(true);
        const heading = contents.querySelector('h2');
        heading.focus({preventScroll:true});
        heading.scrollIntoView();
      }
    });
    placeGuide();
  }
  const readerSwitch = document.querySelector('.reader-switch');
  if (readerSwitch) {
    const modeKey = document.querySelector('.brand').href + '#reader-mode';
    const quickTools = Array.from(document.querySelectorAll('.quick-tools'));
    const past = document.querySelectorAll('.past-story .past-more');
    let mode = 'full';
    function expand(tools, open) {
      const button = tools.querySelector('button');
      const story = tools.closest('article');
      story.classList.toggle('condensed', !open);
      const details = story.querySelector('.story-details');
      details.hidden = !open;
      // Keep source and save within reach in quick mode. In full mode the disclosure
      // stays above its content, so the reader can collapse a long source trail.
      if (story.closest('.daily-stream')) {
        const focused = tools.contains(document.activeElement) && document.activeElement;
        if (open) details.before(tools);
        else story.querySelector('.story-actions-bar').prepend(tools);
        if (focused) focused.focus({preventScroll:true});
      }
      story.querySelector('.impact-glance').hidden = open || mode !== 'impact';
      button.setAttribute('aria-expanded', String(open));
      button.textContent = open ? '收起详情' : mode === 'impact' ? '展开事实与来源' : button.dataset.closedLabel;
    }
    function expandPast(button, open) {
      button.closest('.past-story').toggleAttribute('data-past-open',open);
      button.setAttribute('aria-expanded',String(open));
      const read=button.closest('.past-story').dataset.read==='true';
      button.textContent=open?'收起':read?'展开阅读':mode==='impact'?'看摘要':'看影响';
    }
    function setMode(value, preserveTarget=true) {
      mode = ['quick', 'impact'].includes(value) ? value : 'full';
      const compact = mode !== 'full';
      document.body.classList.toggle('quick-reading', compact);
      document.body.classList.toggle('impact-reading', mode === 'impact');
      for (const button of readerSwitch.querySelectorAll('button')) {
        button.setAttribute('aria-pressed', String(button.dataset.mode === mode));
      }
      const target = preserveTarget ? document.getElementById(location.hash.slice(1)) : null;
      for (const button of past) {
        button.hidden=!compact;
        expandPast(button, false);
      }
      for (const tools of quickTools) {
        tools.closest('article').removeAttribute('data-transition');
        tools.hidden = !compact;
        expand(tools, !compact || tools.closest('article').contains(target));
      }
    }
    function restoreMode() {
      let saved;
      try { saved = localStorage.getItem(modeKey); } catch {}
      const initial = document.querySelector('.daily-stream') ? 'quick' : 'full';
      setMode(location.hash === '#contents-title' ? 'full' : saved || initial);
    }
    for (const button of past) {
      const story=button.closest('.past-story');
      story.querySelector('.past-source').after(button);
      button.addEventListener('click', () => expandPast(button, button.getAttribute('aria-expanded') !== 'true'));
    }
    for (const tools of quickTools) {
      const button = tools.querySelector('button');
      button.addEventListener('click', () => {
        const story = tools.closest('article');
        story.dataset.transition='';
        expand(tools, button.getAttribute('aria-expanded') !== 'true');
      });
      const noteLink = tools.closest('article').querySelector('.impact-glance a[href^="#"]');
      noteLink?.addEventListener('click', event => {
        if (location.hash !== noteLink.hash || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        expand(tools, true);
        document.getElementById(noteLink.hash.slice(1))?.focus({preventScroll:true});
      });
    }
    readerSwitch.addEventListener('click', event => {
      const mode = event.target.closest('button')?.dataset.mode;
      if (!mode) return;
      const current = document.querySelector('.story[data-reading-current]');
      const prior = current?.getBoundingClientRect();
      setMode(mode, false);
      if (prior?.top < innerHeight && prior.bottom > 110) {
        // Changing density should not drop the reader several articles ahead.
        const top=current.getBoundingClientRect().top;
        const bar=document.querySelector('.lead-heading');
        const wanted=Math.max(prior.top,bar?.getBoundingClientRect().bottom || 0);
        window.scrollBy({top:top-wanted,behavior:'instant'});
      }
      try { localStorage.setItem(modeKey, mode); window.dispatchEvent(new Event('brief:preferences-edit')); } catch {}
    });
    window.addEventListener('storage', e => { if (e.key === null || e.key === modeKey) restoreMode(); });
    window.addEventListener('pageshow', e => { if (e.persisted) restoreMode(); });
    window.addEventListener('hashchange', () => {
      if (location.hash === '#contents-title') {
        setMode('full');
        document.getElementById('contents-title')?.scrollIntoView();
        return;
      }
      const target = document.getElementById(location.hash.slice(1));
      const story = target?.closest('article.condensed');
      if (story && target.closest('.story-details, .original-summary, .correction')) {
        expand(story.querySelector('.quick-tools'), true);
        target.scrollIntoView();
      }
    });
    restoreMode();
    readerSwitch.hidden = false;
  }
  const notice = document.querySelector('.delivery-note');
  if (notice) {
    const arrival = document.querySelector('.edition-arrival');
    const button = notice.querySelector('button');
    const message = notice.querySelector('[role=status]');
    const format = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Hong_Kong', year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', hourCycle: 'h23'
    });
    const cover = document.querySelector('.daily-cover');
    const header = document.querySelector('.top');
    if (header && window.ResizeObserver) {
      new ResizeObserver(() => {
        document.documentElement.style.setProperty('--site-bar', header.offsetHeight + 'px');
      }).observe(header);
    }
    let lastCheck = 0, pending = false, newestSeen = notice.dataset.latest;
    async function checkEdition(manual = false) {
      const now = new Date();
      const hk = Object.fromEntries(format.formatToParts(now).map(part => [part.type, part.value]));
      const preceding = days => new Date(Date.UTC(+hk.year, +hk.month - 1, +hk.day - days)).toISOString().slice(0, 10);
      if (cover) {
        const today = cover.dataset.updateDay === preceding(0);
        cover.querySelector('.latest-badge').textContent = today ? '今日更新' : '最新一期';
      }
      const expected = preceding(+hk.hour < 8 ? 2 : 1);
      const latestPossible = preceding(1);
      const date = notice.querySelector('time');
      date.dateTime = expected;
      date.textContent = expected;
      notice.hidden = !arrival.hidden || notice.dataset.latest >= expected;
      if (pending || newestSeen >= latestPossible || (!manual && now - lastCheck < 60000)) return;
      pending = true;
      lastCheck = now.getTime();
      button.disabled = true;
      try {
        const response = await fetch('latest.json', {cache: 'no-cache'});
        if (!response.ok) throw Error('Edition unavailable');
        const fresh = (await response.json()).date;
        if (typeof fresh !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(fresh)) throw Error('Invalid edition');
        if (fresh > newestSeen && fresh <= latestPossible) {
          newestSeen = fresh;
          const link = arrival.querySelector('a');
          link.href = 'issues/' + fresh + '/';
          link.textContent = '阅读 ' + fresh + ' 刊 →';
          notice.hidden = true;
          arrival.hidden = false;
          if (manual) link.focus();
        } else if (manual) message.textContent = '暂未发现更新的刊期。';
      } catch {
        if (manual) message.textContent = '未能读取最新刊期，可以稍后再试。';
      } finally { pending = false; button.disabled = false; }
    }
    button.addEventListener('click', () => checkEdition(true));
    window.addEventListener('pageshow', e => { if (e.persisted) checkEdition(); });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) checkEdition(); });
    checkEdition();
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
        collection.hidden = !saved;
      } catch {
        button.hidden = true;
        collection.hidden = true;
      }
    }
    button.addEventListener('click', () => {
      try {
        if (localStorage.getItem(key) === 'saved') {
          localStorage.removeItem(key);
          status.textContent = '已移出本机收藏';
        } else {
          localStorage.setItem(key, 'saved');
          status.textContent = '已保存到此浏览器';
        }
        refresh();
      } catch {
        status.textContent = '当前浏览器无法保存收藏';
      }
    });
    window.addEventListener('brief:saves', refresh);
    window.addEventListener('storage', e => { if (e.key === null || e.key === key) refresh(); });
    window.addEventListener('pageshow', e => { if (e.persisted) refresh(); });
    refresh();
  }
  if (!window.isSecureContext) return;
  for (const link of document.querySelectorAll('a.item-link, .issue-links .permalink')) {
    const issue = link.classList.contains('permalink');
    const label = link.dataset.shareLabel || '本期';
    const payload = {
      title: document.querySelector('meta[property="og:title"]')?.content || document.title,
      text: document.querySelector('meta[name="description"]')?.content || '',
      url: link.href
    };
    const native = (issue || link.closest('.single-story')) && typeof navigator.share === 'function'
      && (!navigator.canShare || navigator.canShare(payload));
    const status = document.createElement('span');
    status.className = 'copy-status';
    status.setAttribute('role', 'status');
    function manual() {
      link.hidden = false;
      status.textContent = '可从' + link.textContent.trim() + '手动复制';
      link.focus();
    }
    function control(label, className, action) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = className;
      button.title = label;
      button.textContent = label;
      button.addEventListener('click', action);
      link.before(button);
    }
    if (!native && !navigator.clipboard?.writeText) continue;
    if (native) {
      control(issue ? '分享' + label : '分享这条报道', 'share-link', async () => {
        status.textContent = '';
        try { await navigator.share(payload); }
        catch (error) { if (error.name !== 'AbortError') manual(); }
      });
    }
    if ((!issue || !native) && navigator.clipboard?.writeText) {
      control(issue ? '复制' + label + '链接' : '复制单条链接', 'copy-link', async () => {
        try {
          await navigator.clipboard.writeText(link.href);
          status.textContent = '已复制';
        } catch { manual(); }
      });
    }
    link.after(status);
    link.hidden = true;
  }
})();
