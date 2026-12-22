(() => {
  const home = document.querySelector('.brand')?.href;
  const queue = document.querySelector('.catch-work');
  const card = document.querySelector('.catch-card');
  const buttons = Array.from(document.querySelectorAll('[data-read-key]'));
  const library = document.querySelector('#saved-sections');
  if (!home || !(buttons.length || card || queue || library)) return;
  // A title seen in this tab is a short-lived ranking hint, never an article read.
  const previewKey=home+'#previewed-headlines';
  const freshWindow=30*60*1000;
  function previews() {
    try {
      const rows=JSON.parse(sessionStorage.getItem(previewKey) || '[]');
      return new Map(rows.filter(([key,at])=>typeof key==='string' && Number.isFinite(at) &&
        Date.now()-at>=0 && Date.now()-at<freshWindow));
    } catch { return new Map(); }
  }
  if (card && window.IntersectionObserver) {
    const pending=new Map();
    const observer=new IntersectionObserver(entries=>{
      for (const {target,intersectionRatio} of entries) {
        clearTimeout(pending.get(target));
        pending.delete(target);
        if (intersectionRatio<.65 || document.hidden) continue;
        pending.set(target,setTimeout(()=>{
          pending.delete(target);
          if (!target.isConnected || document.hidden) return;
          const link=target.hash.startsWith('#story-') ?
            document.getElementById(target.hash.slice(1))?.querySelector('.headline-link') : target;
          if (!link?.href.startsWith(home)) return;
          const path=link.href.slice(home.length);
          if (!/^(issues\/[^/]+\/item-[^/]+|developers\/projects\/\d+)\/$/.test(path)) return;
          const seen=previews();
          seen.delete(path);
          seen.set(path,Date.now());
          try { sessionStorage.setItem(previewKey,JSON.stringify([...seen].slice(-64))); } catch {}
        },500));
      }
    },{threshold:[0,.65]});
    const watch=()=>{
      observer.disconnect();
      pending.forEach(clearTimeout);
      pending.clear();
      if (!document.hidden) document.querySelectorAll('.daily-stream .headline-link,#personal-desk .pick-content>a')
        .forEach(a=>observer.observe(a));
    };
    const picks=document.querySelector('#personal-desk .reader-list');
    if (picks) new MutationObserver(watch).observe(picks,{childList:true});
    document.addEventListener('visibilitychange',watch);
    watch();
  }
  const storageKey = home + '#read-items-v1', legacy = home + '#reading-progress';
  const latest = card?.dataset.through || queue?.dataset.queueDay;
  const ranges = ['3','7','30','since'];
  const params = new URLSearchParams(location.search);
  let mode = ['brief','unread','all'].includes(params.get('mode')) ? params.get('mode') : 'brief';
  let span = ranges.includes(params.get('range')) ? params.get('range') : '7';
  let saved = true, undo = null, state, through;
  const init = () => {
    try {
      through = localStorage.getItem(legacy) || '';
      state = JSON.parse(localStorage.getItem(storageKey) || '{}') || {};
    } catch { state = {}; saved = false; }
    if (typeof state !== 'object' || Array.isArray(state)) state={};
    if (!state.items || typeof state.items !== 'object') state.items = {};
  };
  init();
  function write() {
    try { localStorage.setItem(storageKey, JSON.stringify(state)); }
    catch { saved = false; }
  }
  function touched() {
    const now=Date.now();
    if (now - (state.last || 0) > 1800000 || (latest && state.edition && latest > state.edition)) {
      state.since=state.last || 0;
    }
    state.last=now;
    if (latest && (!state.edition || state.edition<latest)) state.edition=latest;
  }
  const isRead = (key, day, late) => {
    if (Object.hasOwn(state.items,key)) return !!state.items[key];
    if (!through || day>through) {
      const original=key.replace('/item-','/#item-').replace(/\/$/,'');
      return !!window.briefStore?.metadata(original).read;
    }
    return !late || !state.throughAt || Date.parse(late)<=state.throughAt;
  };
  function sessionStart() {
    if (window.projectProgress?.since) return window.projectProgress.since;
    if (!state.last) return 0;
    return (Date.now()-state.last>1800000 || (latest && state.edition && latest>state.edition)) ? state.last : state.since || 0;
  }
  const cut = (day,at) => sessionStart() ? Date.parse(at)>sessionStart() : !!through && day>through;
  const iso = day => Date.parse(day+'T00:00:00+08:00');
  const inRange = (range, end, day, at) => range === 'since' ? cut(day,at) :
    iso(end) - iso(day) < Number(range)*86400000;
  const projects = projectQueue(home, queue, params, inRange);
  function showCard() {
    projects.counter();
    const data=JSON.parse(document.querySelector('#queue-data').textContent);
    const since=sessionStart() || through;
    const rows=data.filter(r=>!isRead(r.key,r.day,r.added && r.at));
    const meter=card.querySelector('.news-progress');
    const total=data.filter(r=>r.day===latest).length;
    const unread=rows.filter(r=>r.day===latest).length;
    const weekly=rows.filter(r=>inRange('7',latest,r.day,r.at)).length;
    meter.hidden=false;
    meter.querySelector('span').textContent=total ? (unread?'本期已读 '+(total-unread)+'/'+total:'本期已读完') : '本期暂无报道';
    const bar=meter.querySelector('progress');
    bar.hidden=!total;
    bar.max=total || 1;
    bar.value=total-unread;
    const link=card.querySelector('[data-week-unread]');
    link.textContent=weekly ? '近七天未读 '+weekly+' 条' : '回顾近七天';
    link.href=new URL('catchup/?range=7&mode='+(weekly?'unread':'all'),home);
    const fresh=rows.filter(r=>cut(r.day,r.at));
    const freshProjects = Number(card.querySelector('[data-project-quick]')?.dataset.fresh || 0);
    const important = document.getElementById('important-updates');
    // Use complete Hong Kong date changes, not rounded elapsed hours.
    const start=sessionStart();
    const dayAt=ms=>Math.floor((ms+8*3600000)/86400000);
    const away=start ? Math.max(0,dayAt(Date.now())-dayAt(start)) : 0;
    const returning=away>=2 && (fresh.length || freshProjects);
    const size = returning ? 'since' : important && !important.hidden ? '7' :
      since && (fresh.length || freshProjects) ? 'since' :
      freshProjects || rows.some(r=>iso(latest)-iso(r.day)<7*86400000) ? '7' : '30';
    const focus = size==='since' ? fresh : rows.filter(r=>iso(latest)-iso(r.day)<Number(size)*86400000);
    const groups=new Set(focus.map(r=>r.chain)).size;
    card.querySelector('h2').textContent = size==='since' ? '自上次访问以来' : '近 '+size+' 天补读';
    const info=card.querySelector('[data-read-info]');
    const scope=size==='since' ? new Set(focus.map(r=>r.day)).size+' 期 · ' : '';
    const groupsText=groups<focus.length ? ' · '+groups+' 组进展' : '';
    info.textContent = (focus.length ? (size==='7' ? groupsText.slice(3) : scope+focus.length+' 条未读'+groupsText) :
      freshProjects ? freshProjects+' 个项目有变化' : '近 30 天已读完，可随时回顾')+(saved ? '' : ' 仅本页有效');
    info.hidden=!info.textContent || (size==='7' && !!focus.length && saved);
    card.querySelector('h2').title=info.hidden?info.textContent:'';
    const quick=card.querySelector('[data-quick-read]'), all=card.querySelector('[data-all-read]');
    quick.hidden=!focus.length && !freshProjects;
    quick.href=new URL('catchup/?view=mix&mode=brief&range='+size,home);
    const shortcut=document.querySelector('.issue-quick');
    if (shortcut) {
      shortcut.href=quick.hidden?new URL('catchup/?view=mix&mode=all&range=7',home):quick.href;
      shortcut.firstChild.textContent=quick.hidden?'回顾本周 ':returning?'开始补读 ':'三分钟补读 ';
      const note=document.querySelector('[data-return-note]');
      if (note) {
        note.hidden=!returning;
        if (returning) {
          const windowName=away>30?'近 30 天':'距上次访问 '+away+' 天';
          note.textContent=windowName+' · '+fresh.length+' 条未读新闻 · '+freshProjects+' 个项目有更新';
          shortcut.setAttribute('aria-describedby',note.id);
        } else shortcut.removeAttribute('aria-describedby');
      }
    }
    all.href=new URL('catchup/?mode='+(rows.length?'unread':'all')+'&range=30',home);
    all.textContent=rows.length?'全部未读 →':'回顾全部 →';
    all.title='近 30 天共 '+rows.length+' 条未读';
  }
  const list=queue?.querySelector('.catch-list');
  const articles=Array.from(list?.children || []);
  let visible = [];
  // A short read has an end. Keep the original order until the reader asks for another set.
  let batch = null;
  const batchNote=queue?.querySelector('[data-batch-note]');
  const progress=queue?.querySelector('.batch-progress');
  const nextBatch=progress?.querySelector('[data-next-batch]');
  const undoButton=queue?.querySelector('[data-undo-read]');
  function drawQueue() {
    const hasSince=!!sessionStart() || !!through;
    if (span==='since'&&!hasSince) span='7';
    queue.querySelector('.catch-controls').hidden=false;
    queue.querySelector('.catch-tally').hidden=false;
    queue.querySelector('[data-span=since]').hidden=!hasSince;
    for (const btn of queue.querySelectorAll('[data-span],[data-mode-read]')) {
      btn.setAttribute('aria-pressed',String(btn.dataset.span===span || btn.dataset.modeRead===mode));
    }
    for (const badge of list.querySelectorAll('.mix-reason')) badge.remove();
    progress.hidden=nextBatch.hidden=true;
    if (!projects.mixed() || mode!=='brief') batch=null;
    batchNote.hidden=true;
    const isProjects=projects.draw(span,mode);
    const selected=Array.from(queue.querySelectorAll('.catch-chips [aria-pressed=true]'),button=>button.textContent);
    queue.querySelector('[data-range-label]').textContent=selected.join(' · ');
    if (isProjects) return;
    const groups=new Map();
    let included=0;
    for (const a of articles) {
      const {date,at,chain}=a.dataset;
      a.hidden=true;
      const inRange=span==='since' ? cut(date,at) : iso(latest)-iso(date)<Number(span)*86400000;
      if (!inRange || (mode!=='all' && a.dataset.read==='true') || (mode==='brief' && a.dataset.proof==='0')) continue;
      included++;
      if (!groups.has(chain)) groups.set(chain,[]);
      groups.get(chain).push(a);
    }
    let chosen=[...groups.values()];
    if (mode==='brief' && !projects.mixed()) {
      const priority=group=>Math.max(...group.map(a=>Number(a.dataset.score))) - (iso(latest)-iso(group[0].dataset.date))/86400000*.7;
      chosen.sort((a,b)=>priority(b)-priority(a));
      chosen=chosen.slice(0,5);
    }
    for (const group of chosen) {
      const a=group[0], box=a.querySelector('.catch-chain'), ul=box.querySelector('ul');
      a.hidden=false;
      box.hidden=group.length<2;
      ul.replaceChildren();
      box.querySelector('summary').textContent='此前 '+(group.length-1)+' 条进展';
      for (const other of group.slice(1)) {
        const li=document.createElement('li'), link=other.querySelector('h2 a').cloneNode(true);
        li.append(other.dataset.date+' · ',link);
        ul.append(li);
      }
      list.append(a);
    }
    visible = chosen.map(g => g[0]);
    let report = included+' 条报道 · '+groups.size+' 组进展'+(mode==='brief'?' · 精选 '+chosen.length+' 组':'');
    if (projects.mixed()) {
      const candidates = projects.candidates();
      let selection;
      if (batch) {
        const remaining=new Set([...visible,...candidates]);
        selection=batch.filter(r=>remaining.has(r.item));
        if (!selection.length) nextBatch.hidden=!mixedBrief(home,visible,candidates,mode,latest,previews()).length;
      } else {
        selection=mixedBrief(home,visible,candidates,mode,latest,previews());
        if (mode==='brief' && selection.length) batch=selection;
      }
      for (const item of visible) item.hidden = true;
      visible = selection.map(r => r.item);
      for (const {item,reason,repo} of selection) {
        item.hidden = false;
        if (mode === 'brief') {
          const badge = document.createElement('span');
          badge.className = 'mix-reason';
          badge.textContent = reason;
          item.querySelector(repo ? '.change-top' : '.catch-meta').prepend(badge);
        }
        list.append(item);
      }
      if (batch) {
        progress.hidden=false;
        batchNote.hidden=!batch.some(row=>row.complement);
        const bar=progress.querySelector('progress');
        bar.max=batch.length;
        bar.value=batch.length-visible.length;
        report='本组已读 '+bar.value+' / '+bar.max+' 项'+(visible.length?' · 剩余 '+visible.length+' 项':' · 本组已读完');
      } else report = included+' 条新闻 · '+candidates.length+' 个项目';
    }
    const empty=queue.querySelector('#news-updates .catch-empty');
    empty.hidden=!!visible.length;
    empty.textContent=projects.mixed() && mode==='brief' ? '没有符合当前偏好的未读重点，可切换到「全部内容」查看。' : '这个时段没有更多报道，可切换时段或查看全部。';
    if (batch && !visible.length) empty.textContent=nextBatch.hidden?'已读完这个时段的重点。':'本组已读完。还有其他进展，想继续时再打开下一组。';
    const markAll=queue.querySelector('[data-mark-all]');
    markAll.textContent=batch?'读完本组':'本页标为已读';
    markAll.disabled=!visible.some(a => a.dataset.read!=='true');
    undoButton.hidden=!undo;
    queue.querySelector('#news-updates [role=status]').textContent=report+
      (saved && window.projectProgress.saved() ? '' : ' · 本机无法保存，标记仅在当前页面有效');
  }
  function update() {
    for (const b of buttons) {
      const read=isRead(b.dataset.readKey,b.dataset.readDay,b.dataset.lateAt);
      b.hidden=false;
      b.setAttribute('aria-pressed',String(read));
      b.textContent=read?'已读 ✓':'标为已读';
      b.title=read?'标为未读':'标为已读';
      const a=b.closest('article');
      if (a && a.dataset.read!==String(read)) {
        a.dataset.read=String(read);
        const more=a.querySelector('.past-more[aria-expanded="false"]');
        if (more) more.textContent=read?'展开阅读':document.body.classList.contains('impact-reading')?'看摘要':'看影响';
      }
    }
    if (card) showCard();
    if (queue) drawQueue();
  }
  // One explicitly opened story owns the timer. A scroll, preselection or a list
  // refresh alone never starts it. Manual changes cancel this opening's timer.
  let reading, timer, observer;
  function stopReading() {
    clearTimeout(timer);
    observer?.disconnect();
    reading=null;
  }
  function scheduleReading() {
    clearTimeout(timer);
    if (!reading?.visible || document.hidden) return;
    const active=reading;
    timer=setTimeout(()=>{
      if (reading!==active || document.hidden || !active.target.getClientRects().length) return;
      stopReading();
      if (saved) init();
      if (state.items[active.key]===active.before) active.finish();
    },3000);
  }
  function watchReading(key,target,finish) {
    stopReading();
    const active=reading={key,target,finish,visible:true,before:state.items[key]};
    if (!window.IntersectionObserver) return scheduleReading();
    observer=new IntersectionObserver(entries=>{
      if (reading!==active) return;
      active.visible=entries.at(-1).isIntersecting;
      scheduleReading();
    });
    observer.observe(target);
  }
  document.addEventListener('visibilitychange',scheduleReading);
  window.addEventListener('pagehide',stopReading);
  if (library || card) window.briefReading={
    read:isRead,
    watch:watchReading,
    stop:stopReading,
    openStory,
    set(key,read) {
      if (reading?.key===key) stopReading();
      if(saved) init();
      state.items[key]=read;
      if(read) touched();
      write();
      if (card) {
        update();
        window.dispatchEvent(new CustomEvent('brief:read',{detail:key}));
      }
      if (!saved) throw new Error('进度未保存');
    }
  };
  function mark(button,read) {
    const key=button.dataset.readKey;
    if (reading?.key===key) stopReading();
    const next=button.closest('article')?.nextElementSibling;
    if (saved) init();
    if (queue) undo={through,state:JSON.stringify(state)};
    state.items[key]=read;
    if (read) touched();
    write();
    update();
    if (card) window.dispatchEvent(new CustomEvent('brief:read',{detail:key}));
    if (queue && button.closest('article').hidden) {
      (next?.querySelector('button') || queue.querySelector('.catch-filters summary'))?.focus({preventScroll:true});
    }
  }
  buttons.forEach(b=>b.addEventListener('click',()=>mark(b,b.getAttribute('aria-pressed')!=='true')));
  function changeView() {
    update();
    history.replaceState(history.state,'','?mode='+mode+'&range='+span+projects.suffix());
  }
  projects.setup(changeView);
  const filters=queue?.querySelector('.catch-filters');
  function closeFilters() {
    filters.open=false;
    filters.querySelector('summary').focus({preventScroll:true});
  }
  filters?.querySelector('[data-close-filters]').addEventListener('click',closeFilters);
  filters?.addEventListener('keydown',e=>{
    if (e.key==='Escape' && filters.open) closeFilters();
  });
  queue?.addEventListener('click',e=>{
    if (e.target.closest('#project-updates')) return;
    const b=e.target.closest('button');
    if (!b) return;
    if (b===nextBatch) {
      batch=null;
      undo=null;
      update();
      const first=visible[0]?.querySelector('h2 a');
      first?.focus({preventScroll:true});
      queue.scrollIntoView({block:'start',behavior:'instant'});
      return;
    } else if (b.dataset.span || b.dataset.modeRead) {
      if ((b.dataset.span && span!==b.dataset.span) || (b.dataset.modeRead && mode!==b.dataset.modeRead)) batch=null;
      span=b.dataset.span || span;
      mode=b.dataset.modeRead || mode;
      changeView();
      return;
    } else if (b.hasAttribute('data-mark-all') || b.hasAttribute('data-seen')) {
      if (saved) init();
      const store = window.projectProgress;
      store.refresh();
      undo={state:JSON.stringify(state),projects:store.snapshot()};
      const single = b.closest('.change-item');
      for (const a of single ? [single] : visible) {
        const d = a.dataset;
        if (d.changeId) store.set(d.changeId,d.seenThrough,!single || d.read!=='true');
        else state.items[d.for]=true;
      }
      touched(); write(); store.save();
    } else if (b===undoButton && undo) {
      state=JSON.parse(undo.state);
      if (undo.projects) window.projectProgress.restore(undo.projects);
      undo=null;
      write();
    } else return;
    update();
    if (b.hidden || b.disabled || b.closest('article[hidden]')) {
      (nextBatch.hidden ? (undoButton.hidden?queue.querySelector('[data-mark-all]'):undoButton) : nextBatch)?.focus({preventScroll:true});
    }
  });
  document.querySelector('.progress-action button')?.addEventListener('click',()=>{
    init();
    if (through) {
      for (const k of Object.keys(state.items)) if (k.slice(7,17)<=through) delete state.items[k];
      state.throughAt=Date.now(); touched();
    }
    write(); update();
  });
  function openStory(article) {
    const button=article?.querySelector('[data-read-key]');
    if (!button || button.getAttribute('aria-pressed')!=='false') return stopReading();
    watchReading(button.dataset.readKey,article,()=>{
      if (button.getAttribute('aria-pressed')==='false') mark(button,true);
    });
  }
  const reload=()=>{
    if (saved) { init(); undo=null; }
    projects.clearUndo(); window.projectProgress.refresh(); update();
  };
  if (card) window.addEventListener('brief:inbox',showCard);
  window.addEventListener('storage',e=>{
    if (!e.key || e.key===home+'#interests' || e.key.startsWith(home+'developers/#saved:') || e.key.startsWith(home+'issues/')) {
      batch=null;
      reload();
    } else if ([storageKey,legacy,home+'#project-read-v1'].includes(e.key)) reload();
  },true);
  window.addEventListener('pageshow',e=>{ if (e.persisted) reload(); });
  update();
  const single=document.querySelector('article.story h1')?.closest('article');
  if (single) openStory(single);
  else if (buttons.length && !queue) {
    document.addEventListener('click',e=>{
      const button=e.target.closest('.quick-tools button,.past-more');
      if (button) openStory(button.getAttribute('aria-expanded')==='true' ? button.closest('article.story') : null);
      else if (e.target.closest('.reader-switch button')) stopReading();
    });
    const linkedStory=()=>{
      if (document.documentElement.hasAttribute('data-dense')) return;
      openStory(document.getElementById(location.hash.slice(1))?.closest('article.story'));
    };
    window.addEventListener('hashchange',linkedStory);
    if (location.hash) linkedStory();
  }
  if (card) window.dispatchEvent(new Event('brief:read'));
})();
