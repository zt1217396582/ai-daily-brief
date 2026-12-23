// Keep the original full card usable without scripts. Compact cards reveal that same content in place.
(() => {
  const root = document.documentElement;
  const switcher = document.querySelector('.project-views');
  if (!switcher) return;
  const {home}=window.briefStore;
  const key=home+'#project-layout';
  const buttons=[...switcher.querySelectorAll('[data-layout]')];
  const catalog=[...document.querySelectorAll('.dev-card,.tech-panel,.game-project,.explore-card,.dev-catalog-grid article')];
  const canSeePhotos=()=>root.classList.contains('source-images') && !root.classList.contains('text-only');
  // Keep DOM and tab order. Pair consecutive cards only when their previews match.
  // Search, sorting and failed images can change the pairing after first paint.
  const grids=[...document.querySelectorAll('#dev-issue-cards,.tech-grid')];
  const placeBookmarks=[];
  function pairCards(grid) {
    const cards=[...grid.querySelectorAll(':scope > .view-card:not([hidden])')];
    const pictured=card=>canSeePhotos() && !!card.querySelector('.project-feature>figure:not([hidden],.press-unavailable)');
    for (let i=0;i<cards.length;i++) {
      const current=cards[i], next=cards[i+1], photo=pictured(current);
      if (next && pictured(next)===photo) {
        delete current.dataset.spread;
        delete next.dataset.spread;
        i++;
      } else current.dataset.spread=photo?'photo':'text';
    }
  }
  for (const grid of grids) {
    const observer=new MutationObserver(entries=>{
      if (entries.some(e=>e.target===grid || (e.type==='attributes' &&
          e.target.matches('figure,.view-card')))) pairCards(grid);
    });
    observer.observe(grid,{subtree:true,childList:true,attributeFilter:['class','hidden']});
  }
  const sharedLayout=new URLSearchParams(location.search).get('layout');
  const local=window.briefLayout || (()=>'large');
  let requested=local();
  function layout(){
    const next=requested==='gallery' && !canSeePhotos() ? 'compact' : requested;
    const old=root.dataset.projectView;
    for (const button of buttons) {
      button.setAttribute('aria-pressed',String(button.dataset.layout===next));
      if (button.dataset.layout==='gallery') {
        button.disabled=!canSeePhotos();
        button.title=button.disabled ? '开启项目配图后浏览画廊' : '按图片浏览项目';
      }
    }
    root.dataset.projectView=next;
    for (const place of placeBookmarks) place();
    grids.forEach(pairCards);
    if (next!==old) {
      window.dispatchEvent(new Event('brief:layout'));
    }
  }
  for(const card of catalog) {
    const core = card.querySelector('.project-body') || card;
    const purpose = card.querySelector('.dev-purpose') || card.querySelector(':scope > p:not(.trial)');
    const name = card.querySelector('.project-name')?.textContent.trim();
    if (!purpose || !name) continue;
    const bar=document.createElement('div');
    bar.className='project-shortcuts';
    const toggle=document.createElement('button');
    toggle.type='button';
    toggle.className='more-project';
    // Move the original button with its click and sync handlers. Collapsed
    // cards hide their main actions in both the compact and gallery layouts.
    const save=card.querySelector('.dev-bookmark');
    const origin=save?.parentElement, afterSave=save?.nextSibling;
    function placeBookmark(){
      if (!save) return;
      const collapsed=root.dataset.projectView!=='large' && !card.hasAttribute('data-expanded');
      if (collapsed && save.parentElement!==bar) bar.insertBefore(save,bar.querySelector('.project-read'));
      if (!collapsed && save.parentElement!==origin) origin.insertBefore(save,afterSave);
    }
    if (save) placeBookmarks.push(placeBookmark);
    function expand(open){
      card.toggleAttribute('data-expanded',open);
      toggle.setAttribute('aria-expanded',String(open));
      toggle.textContent=open?'收起 ↑':'详情 ↓';
      toggle.setAttribute('aria-label',(open?'收起':'展开')+'项目详情 · '+name);
      placeBookmark();
    }
    toggle.addEventListener('click',()=>expand(!card.hasAttribute('data-expanded')));
    bar.append(toggle);
    const tryLink=card.querySelector('.dev-try,.tech-actions a,.dev-catalog-foot .mini-btn');
    if (tryLink) {
      const quick=document.createElement('a');
      quick.href=tryLink.href;
      quick.textContent='试用 ↗';
      quick.title=tryLink.textContent.trim();
      quick.setAttribute('aria-label','试用 · '+name+' · '+quick.title);
      bar.append(quick);
    }
    if (core===card && card.querySelector('.project-compact')) card.querySelector('.project-compact').after(bar);
    else if (core.contains(purpose)) purpose.after(bar);
    else core.prepend(bar);
    expand(false);
    card.addEventListener('beforematch',()=>expand(true));
  }
  switcher.hidden=false;
  const options=switcher.closest('.project-options');
  if (options) {
    options.hidden=false;
    const menus=[options,document.querySelector('.section-list')].filter(Boolean);
    for (const menu of menus) {
      menu.addEventListener('keydown',e=>{
        if (e.key!=='Escape' || !menu.open) return;
        menu.open=false;
        menu.querySelector('summary').focus();
      });
      document.addEventListener('click',e=>{
        if (!menu.contains(e.target)) menu.open=false;
      });
    }
  }
  for (const button of buttons) button.addEventListener('click',()=>{
    requested=button.dataset.layout;
    try { localStorage.setItem(key, requested); } catch {}
    if (sharedLayout) {
      const url=new URL(location.href);
      url.searchParams.set('layout',requested);
      history.replaceState(history.state,'',url);
    }
    layout();
  });
  window.addEventListener('brief:photos', layout);
  window.addEventListener('storage',event=>{
    if (!event.key || event.key===key) { requested=local(); layout(); }
  });
  window.addEventListener('pageshow',event=>{ if (event.persisted) { requested=local(); layout(); } });
  layout();
})();

// Project permalinks have no layout switcher or tally. They share progress with each card.
(() => {
  const store=window.projectProgress;
  const timer=window.briefReadTimer;
  const home=window.briefStore.home;
  const tally=document.querySelector('.project-tally');
  const cards=document.querySelectorAll('[data-repo-id][data-project-at]');
  if (!store || !cards.length) return;
  const week = Object.entries(JSON.parse(document.getElementById('week-changes')?.textContent || '{}'));
  const shortcut=tally?.querySelector('.next-project'), weekly=tally?.querySelector('[data-weekly-link]');
  const all=[];
  const intro=document.querySelector('.project-intro[data-project-at]');
  const baseline=store.snapshot();
  function open(card) {
    const {repoId:id,projectAt:at}=card.dataset;
    store.watch(id,at,card===intro ? card.closest('main') : card,()=>{
      store.set(id,at,true);
      store.save();
      showCounts();
    });
  }
  for (const card of cards) {
    const {repoId:id,projectAt:at}=card.dataset;
    if (!id || !at || !Number.isFinite(Date.parse(at))) continue;
    const name=(card.querySelector('.project-name') || document.querySelector('main h1')).textContent.trim();
    const target=card.querySelector('.project-info,.tech-details');
    const versions=card.querySelector('[data-release-log]');
    if (versions) {
      const info=window.briefVersions.delta(JSON.parse(versions.dataset.releaseLog),at,baseline[id]);
      if (info) {
        versions.append(window.briefVersions.panel(info,card===intro));
        const same=versions.parentElement.querySelector('.dev-updates-strip');
        if (same && [...same.querySelectorAll('a')].every(a=>info.entries.some(v=>v.url===a.href))) same.hidden=true;
      }
    }
    let bottom=card.querySelector('.project-intro-title,.dev-catalog-foot');
    if (target) {
      bottom=document.createElement('div');
      bottom.className='project-read-row';
      target.after(bottom);
    }
    const controls=[];
    function change(){
      store.refresh();
      store.set(id,at,!store.seen(id,at));
      store.save();
      showCounts();
    }
    for (const bar of [bottom,card.querySelector('.project-shortcuts')].filter(Boolean)) {
      const button=document.createElement('button');
      button.className='project-read';
      button.type='button';
      button.addEventListener('click',change);
      bar.append(button);
      controls.push(button);
    }
    all.push({card,id,at,name,controls});
    card.addEventListener('click',event=>{
      const control=event.target.closest('.more-project,.project-fold>summary,.tech-details>summary,.version-delta>summary');
      // "Expand all" simulates clicks; it must never mark a screenful of projects.
      if (!control || !event.isTrusted || event.defaultPrevented) return;
      // A native summary toggles after the click. The custom button already toggled on the target.
      const fold=control.matches('summary');
      const opening=fold ? !control.parentElement.open : card.hasAttribute('data-expanded');
      if (opening) open(card);
      else if (!fold || (!card.hasAttribute('data-expanded') && card.querySelectorAll('.project-fold[open]').length<2)) timer.stop(id);
    });
  }
  function showCounts() {
    let left=0;
    for(const {card,id,at,name,controls} of all){
      const read=store.seen(id,at);
      if (!read && !card.hidden) left++;
      card.dataset.projectRead=String(read);
      for (const control of controls) {
        control.textContent=read?'已读 ✓':'标为已读';
        control.setAttribute('aria-pressed',String(read));
        control.setAttribute('aria-label',(read?'标为未读':'标为已读')+' · '+name);
        control.title=store.saved()?'同步到项目补读':'当前浏览器无法保存进度';
      }
    }
    if (shortcut) {
      const total=all.filter(r=>!r.card.hidden).length;
      shortcut.hidden=!total;
      shortcut.textContent=left ? (total===all.length?'本期未读 ':'筛选后未读 ')+left+'/'+total+' ↓' : '已读完 '+total+' 项';
      shortcut.disabled=!left;
    }
    if (weekly) {
      const unseen=week.filter(([id,at])=>!store.seen(id,at)).length;
      weekly.textContent=unseen?'近七天 '+unseen+' 项待补读 →':'近七天已读完 →';
      weekly.href=home+'catchup/?view=projects&range=7&mode='+(unseen?'unread':'all');
    }
    if (tally) tally.hidden=!(weekly || (shortcut && !shortcut.hidden));
  }
  shortcut?.addEventListener('click',()=>{
    const pending=[...document.querySelectorAll('.dev-card[data-project-read=false]:not([hidden])')];
    const next=pending.find(el=>el.getBoundingClientRect().top>75) || pending[0];
    if(next){ next.focus({preventScroll:true}); next.scrollIntoView({block:'start'}); open(next); }
  });
  if (shortcut) {
    const observer=new MutationObserver(showCounts);
    for(const {card} of all) observer.observe(card,{attributes:true,attributeFilter:['hidden']});
  }
  for (const event of ['storage','pageshow','brief:progress']) window.addEventListener(event,()=>{store.refresh();showCounts();});
  showCounts();
  if (intro) open(intro);
  else {
    const jump=()=>{
      const card=document.getElementById(location.hash.slice(1));
      if (card?.matches('[data-repo-id][data-project-at]')) open(card);
      else timer.stop();
    };
    document.querySelector('[data-expand-all]')?.addEventListener('click',()=>timer.stop());
    window.addEventListener('brief:layout',()=>timer.stop());
    window.addEventListener('hashchange',jump);
    if (location.hash) jump();
  }
})();
