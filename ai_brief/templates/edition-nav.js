// Navigate the articles already rendered on the homepage. Reading state lives on each card.
(() => {
  const index=document.getElementById('reading-index');
  if (!index?.showModal) return;
  const bar=document.querySelector('.daily-stream .lead-heading');
  const stream=bar.parentElement;
  const header=document.querySelector('.top');
  const opener=bar.querySelector('.open-editions');
  const locationLabel=bar.querySelector('.reading-location');
  const steps=bar.querySelector('.article-step');
  const dates=[...index.querySelectorAll('.edition-dates button')];
  const latest=dates[0].dataset.date;
  const list=index.querySelector('.edition-list');
  const filter=index.querySelector('input');
  const status=index.querySelector('[role=status]');
  const days=new Map(dates.map(button=>[button.dataset.date,[]]));
  const cards=[...stream.querySelectorAll('article.story[id^="story-"],article.past-story')].map(node=>{
    const date=node.dataset.day || latest;
    const rows=days.get(date);
    // The collapsible guide adds its own h2 before the first headline.
    const title=node.querySelector('.headline-link').textContent.trim();
    // A jump to a date lands on its divider, one header above the first article.
    const marker=rows.length ? node : node.closest('.past-day') || node;
    const card={node,marker,date,title,number:rows.length+1};
    rows.push(card);
    return card;
  });
  if (!cards.length) return;
  const sideLinks=[...document.querySelectorAll('.day-index nav a')];
  let active, selected, frame=0;
  function step(link, target) {
    if (target) {
      link.href='#'+target.node.id;
      link.title=link.getAttribute('aria-label')+' · '+target.title;
      link.removeAttribute('aria-disabled');
    } else {
      link.removeAttribute('href');
      link.removeAttribute('title');
      link.setAttribute('aria-disabled','true');
    }
  }
  // On a narrow screen, release space for the reading line without taking
  // controls away from keyboard users or moving the article underneath them.
  const settings=document.createElement('button');
  settings.className='show-reading-tools';
  settings.type='button';
  settings.textContent='阅读设置';
  const controls=bar.querySelector('.reading-bar');
  controls.after(settings);
  let lastY=scrollY;
  settings.onclick=()=>{
    bar.classList.remove('reading-down');
    controls.querySelector('[aria-pressed="true"],select')?.focus({preventScroll:true});
  };
  function locate() {
    frame=0;
    if (document.documentElement.hasAttribute('data-dense')) return;
    const box=bar.getBoundingClientRect();
    const pinned=box.top<=header.getBoundingClientRect().bottom+1;
    bar.classList.toggle('pinned',pinned);
    if (!pinned || innerWidth>650 || scrollY<lastY-18) bar.classList.remove('reading-down');
    else if (scrollY>lastY+40 && !bar.contains(document.activeElement)) bar.classList.add('reading-down');
    if (!pinned || scrollY<lastY-18 || scrollY>lastY+40) lastY=scrollY;
    // Find the last headline to reach the reading line. Avoid measuring the entire feed on scroll.
    const line=box.bottom+Math.min(60,innerHeight*.085);
    let low=0, high=cards.length;
    while(low<high) {
      const mid=(low+high)>>1;
      if (cards[mid].marker.getBoundingClientRect().top<=line) low=mid+1;
      else high=mid;
    }
    let position=Math.max(0,low-1);
    // A short final story cannot reach the reading line on a tall screen.
    if (pinned && scrollY+innerHeight>=document.documentElement.scrollHeight-1) {
      const target=document.getElementById(location.hash.slice(1));
      const hit=target ? cards.findIndex(item=>item.node===target || item.marker===target) : -1;
      position=hit>=0 && target.getBoundingClientRect().top>=box.bottom-1 ? hit : cards.length-1;
    }
    const card=cards[position];
    // The personal desk, projects and mobile charts interrupt the article flow.
    // Keep the sticky element's geometry stable so anchor offsets never oscillate.
    const bounds=card.node.getBoundingClientRect();
    const reading=bounds.bottom>box.bottom && bounds.top<innerHeight;
    bar.classList.toggle('outside-news',pinned && !reading);
    if (active===card) return;
    active?.node.removeAttribute('data-reading-current');
    active=card;
    card.node.setAttribute('data-reading-current','');
    const time=locationLabel.querySelector('time');
    time.dateTime=card.date;
    time.textContent=card.date.slice(5).replace('-','/');
    locationLabel.querySelector('span').textContent=card.number+' / '+days.get(card.date).length;
    locationLabel.classList.toggle('previous-day',card.date!==latest);
    step(steps.firstElementChild,cards[position-1]);
    step(steps.lastElementChild,cards[position+1]);
    for (const link of sideLinks) {
      if (link.hash==='#day-'+card.date) link.setAttribute('aria-current','location');
      else link.removeAttribute('aria-current');
    }
  }
  function schedule() {
    if (!frame) frame=requestAnimationFrame(locate);
  }

  document.addEventListener('keydown',event=>{
    if (document.documentElement.hasAttribute('data-dense')) return;
    if (event.defaultPrevented || event.isComposing || event.repeat || event.ctrlKey || event.metaKey ||
        event.altKey || event.shiftKey || !['j','k','s'].includes(event.key) ||
        event.target.isContentEditable || event.target.closest('form,input,textarea,select,button,a,summary,[role=textbox]') ||
        document.querySelector('dialog[open]') || !window.getSelection()?.isCollapsed) return;
    const edge=bar.getBoundingClientRect().bottom;
    const before=bar.getBoundingClientRect().top>header.getBoundingClientRect().bottom+Math.min(60,innerHeight*.085);
    const current=active.node.getBoundingClientRect();
    if (event.key==='s') {
      if (!before && current.top<innerHeight && current.bottom>edge) {
        event.preventDefault();
        active.node.querySelector('.save-story:not([hidden])')?.click();
      }
      return;
    }
    const at=before ? -1 : cards.indexOf(active);
    const target=cards[at+(event.key==='j'?1:-1)]?.node;
    if (!target) return;
    event.preventDefault();
    target.focus({preventScroll:true});
    target.scrollIntoView({block:'start',behavior:'instant'});
    window.briefReading?.openStory(target);
    locate();
  });

  function showDate(date, center=false) {
    selected=date;
    const rows=days.get(date);
    const unread=rows.filter(item=>item.node.dataset.read!=='true');
    const shown=filter.checked ? unread : rows;
    for (const button of dates) button.setAttribute('aria-pressed',String(button.dataset.date===date));
    status.textContent=rows.length+' 条报道 · '+unread.length+' 条未读';
    const content=document.createDocumentFragment();
    for (const card of shown) {
      const link=document.createElement('a');
      link.href='#'+card.node.id;
      link.dataset.read=card.node.dataset.read || 'false';
      if (active===card) link.setAttribute('aria-current','location');
      const number=document.createElement('span');
      number.textContent=String(card.number).padStart(2,'0');
      const title=document.createElement('strong');
      title.textContent=card.title;
      const state=document.createElement('small');
      state.textContent=active===card ? '在读' : link.dataset.read==='true' ? '已读' : '未读';
      link.append(number,title,state);
      content.append(link);
    }
    if (!shown.length) {
      const empty=document.createElement('p');
      empty.textContent=rows.length ? '这期已读完，取消「只看未读」可回顾全部。' : '这期没有入选报道。';
      content.append(empty);
    }
    list.replaceChildren(content);
    list.scrollTop=0;
    if (center) list.querySelector('[aria-current]')?.scrollIntoView({block:'center',behavior:'instant'});
  }
  opener.addEventListener('click',()=>{
    filter.checked=false;
    index.showModal();
    showDate(active.date,true);
    index.querySelector('[aria-pressed=true]').focus({preventScroll:true});
  });
  for (const date of dates) date.addEventListener('click',()=>showDate(date.dataset.date));
  filter.addEventListener('change',()=>showDate(selected));
  index.querySelector('.index-close').addEventListener('click',()=>index.close());
  index.addEventListener('click',e=>{
    if (e.target!==index) return;
    const rect=index.getBoundingClientRect();
    if (e.clientX<rect.left || e.clientX>rect.right || e.clientY<rect.top || e.clientY>rect.bottom) index.close();
  });
  function jump(e) {
    const link=e.target.closest('a[href^="#"]');
    if (!link || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    if (index.open) index.close();
    document.getElementById(link.hash.slice(1))?.focus({preventScroll:true});
    // Preserve native anchors, history and the regular hashchange handler.
  }
  list.addEventListener('click',jump);
  steps.addEventListener('click',jump);

  // A mode or type change can resize dozens of cards above the current one.
  function holdPosition(e) {
    if (!bar.classList.contains('pinned') || !e.target.closest('.reader-switch button,.type-control select')) return;
    const node=active.node;
    const top=node.getBoundingClientRect().top;
    const edge=bar.getBoundingClientRect().bottom;
    if (node.getBoundingClientRect().bottom<edge) return;
    requestAnimationFrame(()=>{
      const next=node.getBoundingClientRect();
      const y=next.height+top>edge+60 ? top : edge+12;
      window.scrollBy({top:next.top-y,behavior:'instant'});
      schedule();
    });
  }
  bar.addEventListener('click',holdPosition,true);
  bar.addEventListener('change',holdPosition,true);
  index.hidden=opener.hidden=steps.hidden=locationLabel.hidden=false;
  stream.classList.add('has-reading-index');
  window.addEventListener('scroll',schedule,{passive:true});
  window.addEventListener('pageshow',schedule);
  window.addEventListener('hashchange',schedule);
  window.addEventListener('resize',schedule);
  if (window.ResizeObserver) new ResizeObserver(schedule).observe(stream);
  locate();
})();
