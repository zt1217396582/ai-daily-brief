// Keep articles in editorial order so date navigation, per-story links and
// reading progress remain stable. Move the surrounding panels as actual DOM nodes.
(() => {
  const open=document.getElementById('desk-open'), stream=document.querySelector('.daily-stream');
  const side=document.querySelector('.home-columns > .daily-side');
  const mobile=document.querySelector('#mobile-signals');
  const narrow=matchMedia('(max-width:880px)');
  const previews=new Map([['pulse',3],['hn',2]]);
  if (!open || !stream || !side || !window.HTMLDialogElement?.prototype.showModal) return;
  const storage=window.briefStore.home+'#desk-v1';
  const schema={
    main:[
      ['picks','我的必读','[data-recommend]','ul > li',3],
      ['news','其余本期报道','#important-updates'],
      ['dev','开发者风向精选','#developers',':scope > ul > li'],
      ['game','游戏与图形工程','#graphics-focus',':scope > ul > li'],
      ['official','官方动态','#late-releases, #official','ol > li']
    ],
    side:[
      ['pulse','GitHub 热榜','.pulse:not(.reading-routes)','ol > li'],
      ['hn','HN 开发者热议','#community','ol > li'],
      ['rising','持续升温','[data-chart=rising]','ol > li'],
      ['new','潜力新秀','[data-chart=newcomer]','ol > li'],
      ['paths','跨项目观察','.reading-routes',':scope > a:not(:last-child)'],
      ['week','本周技术观察','.side-week',':scope > .week-choice'],
      ['watch','我的关注更新','[data-following]','ul > li',3],
      ['dates','往期连读','.day-index','nav > a']
    ]
  };
  const catalog=new Map();
  // Keep the lead and its reading controls together above all reorderable panels.
  const before=stream.querySelector('#important-updates');
  const tail=stream.querySelector('.latest-actions');
  const parse=raw=>{
    const config={};
    for (const [name,entries] of Object.entries(schema)) {
      const saved=Array.isArray(raw?.[name]) ? raw[name] : [];
      const options=entries.map(([id,label,selector,items,initial])=>{
        const panel=(name==='main'?stream:side).querySelector(selector) || mobile?.querySelector(selector);
        catalog.set(id,{id,label,panel,items,initial});
        const old=saved.find(row=>row?.id===id);
        // Keep zero as an explicit "all" across breakpoints. Only auto adapts.
        const fallback=previews.has(id) && old?.count!==0 ? -1 : initial || 0;
        return {id,fold:id!=='news' && old?.fold===true,
          count:[1,2,3,4,5,6,8,10,15].includes(old?.count) ? old.count : fallback};
      });
      const order=options.map(row=>row.id);
      const rank=id=>{const index=saved.findIndex(row=>row?.id===id);return index<0 ? saved.length+order.indexOf(id) : index;};
      config[name]=options.sort((a,b)=>rank(a.id)-rank(b.id));
    }
    return config;
  };
  const read=()=>{ try { return parse(JSON.parse(localStorage.getItem(storage))); } catch { return parse(); } };
  const el=(tag,cls='',label='')=>{
    const node=document.createElement(tag);node.className=cls;node.textContent=label;return node;
  };
  function button(cls,text,action) {
    const btn=el('button',cls,text);
    btn.type='button';
    btn.onclick=action;
    return btn;
  }
  const dialog=el('dialog','desk reader-dialog');
  dialog.setAttribute('aria-labelledby','desk-title');
  dialog.innerHTML='<header><div><h2 id="desk-title">自定义首页</h2><p>头条固定在前，以下顺序仅保存在此浏览器。</p></div>'+
    '<button type="button" class="reader-close" aria-label="关闭首页设置">×</button></header>'+
    '<div class="desk-tabs" role="group" aria-label="选择栏目区域"><button type="button" data-area="main">主栏</button>'+
    '<button type="button" data-area="side">侧栏与手机热榜</button></div>'+
    '<div class="desk-rows"></div><footer><button type="button" data-reset>恢复默认</button>'+
    '<span role="status"></span><button type="button" data-apply>应用布局</button></footer>';
  document.body.append(dialog);
  const list=dialog.querySelector('.desk-rows'), status=dialog.querySelector('[role=status]');
  let area='main', draft, moving;
  function move(from,to,focus) {
    const rows=draft[area];
    if (from===to || !rows[to]) return;
    rows.splice(to,0,rows.splice(from,1)[0]);
    show();
    list.children[to]?.querySelector(focus || 'input,button:not(:disabled)')?.focus({preventScroll:true});
  }
  function show() {
    for (const tab of dialog.querySelectorAll('[data-area]'))
      tab.setAttribute('aria-pressed',String(tab.dataset.area===area));
    list.replaceChildren();
    for (const [i,choice] of draft[area].entries()) {
      const {id,label,initial,panel,items}=catalog.get(choice.id);
      const row=el('div','desk-row');
      row.dataset.panel=id;
      const title=el('label','',label);
      if (id!=='news') {
        const toggle=el('input');
        toggle.type='checkbox';
        toggle.checked=!choice.fold;
        toggle.setAttribute('aria-label','展示'+label);
        toggle.onchange=()=>{choice.fold=!toggle.checked;row.classList.toggle('is-folded',choice.fold);};
        title.prepend(toggle);
        row.classList.toggle('is-folded',choice.fold);
      }
      const handle=el('span','desk-handle','⠿');
      handle.draggable=true;
      handle.title='拖动排序';
      handle.setAttribute('aria-hidden','true');
      handle.ondragstart=e=>{ moving=i; e.dataTransfer.setData('text/plain',id); };
      handle.ondragend=()=>{moving=null;};
      row.ondragover=e=>{if (moving!=null) {e.preventDefault();row.classList.add('over');}};
      row.ondragleave=()=>row.classList.remove('over');
      row.ondrop=e=>{e.preventDefault();row.classList.remove('over');if (moving!=null) move(moving,i);moving=null;};
      row.append(handle,title);
      if (items) {
        const count=el('select');
        count.setAttribute('aria-label',label+'展示条数');
        const max=initial?10:Math.max(panel?.querySelectorAll(items).length || 0,choice.count,5);
        for (const n of [1,2,3,4,5,6,8,10,15]) if (n<=max) count.add(new Option(n+' 条',String(n)));
        if (previews.has(id)) count.add(new Option('自动','-1'));
        if (!initial) count.add(new Option('全部','0'));
        count.value=String(choice.count);
        count.onchange=()=>{ choice.count=Number(count.value); };
        row.append(count);
      } else row.append(el('span','desk-fixed','固定展开'));
      for (const [step,symbol,labelPart] of [[-1,'↑','上移'],[1,'↓','下移']]) {
        const action=button(step<0?'up':'down',symbol,()=>move(i,i+step,step<0?'button.up:not(:disabled),button.down':'button.down:not(:disabled),button.up'));
        action.setAttribute('aria-label',labelPart+label);
        action.disabled=!draft[area][i+step];
        row.append(action);
      }
      list.append(row);
    }
  }
  function revealHash() {
    const target=document.getElementById(location.hash.slice(1));
    if (!target) return;
    const panel=target.closest('[data-desk-fold]');
    if (panel) panel.previousElementSibling?.click();
    const item=target.closest('[data-desk-clipped]');
    if (item) item.closest('[data-desk-panel]')?.querySelector('.desk-more')?.click();
    if (item || panel) {
      if (target.closest('details')) target.closest('details').open=true;
      target.scrollIntoView({block:'start'});
    }
  }
  function apply(config) {
    document.querySelectorAll('.desk-peek,.desk-more').forEach(n=>n.remove());
    document.querySelectorAll('[data-desk-clipped]').forEach(n=>delete n.dataset.deskClipped);
    for (const [name,rows] of Object.entries(config)) {
      let anchor=before || tail;
      for (const {id,fold,count} of rows) {
        if (id==='news') { anchor=tail; continue; }
        const {label,panel,items,initial}=catalog.get(id);
        if (!panel) continue;
        if (name==='main') stream.insertBefore(panel,anchor);
        else if (narrow.matches && mobile && previews.has(id)) mobile.append(panel);
        else side.append(panel);
        panel.dataset.deskPanel=id;
        delete panel.dataset.deskFold;
        if (fold) {
          panel.dataset.deskFold='';
          const peek=button('desk-peek',label,()=>{
            delete panel.dataset.deskFold;
            peek.remove();
            if (panel.tagName==='DETAILS') panel.open=true;
            panel.querySelector('summary,a,button')?.focus({preventScroll:true});
          });
          peek.append(el('span','','展开 ⌄'));
          panel.before(peek);
        }
        if (initial) {
          panel.querySelector('.reader-list').dataset.limit=count;
        } else if (items) {
          const limit=count===-1 ? narrow.matches && previews.get(id) : count;
          if (!limit) continue;
          const extra=[...panel.querySelectorAll(items)].slice(limit);
          if (!extra.length) continue;
          extra.forEach(n=>n.dataset.deskClipped='');
          const more=button('desk-more','展开其余 '+extra.length+' 条',()=>{
            const expanded=more.getAttribute('aria-expanded')==='true';
            extra.forEach(n=>n.toggleAttribute('data-desk-clipped',expanded));
            more.setAttribute('aria-expanded',String(!expanded));
            more.textContent=expanded ? '展开其余 '+extra.length+' 条' : '收起';
          });
          more.setAttribute('aria-expanded','false');
          panel.append(more);
        }
      }
    }
    if (mobile) {
      mobile.hidden=!mobile.childElementCount;
      const jump=stream.querySelector('[data-signals-jump]');
      if (jump) jump.hidden=mobile.hidden;
    }
    window.dispatchEvent(new Event('brief:layout'));
    revealHash();
  }
  open.hidden=false;
  open.onclick=()=>{draft=read();status.textContent='';show();dialog.showModal();};
  dialog.querySelector('.reader-close').onclick=()=>dialog.close();
  for (const tab of dialog.querySelectorAll('[data-area]')) tab.onclick=()=>{area=tab.dataset.area;show();};
  dialog.querySelector('[data-reset]').onclick=()=>{draft=parse();show();status.textContent='应用后恢复默认';};
  dialog.querySelector('[data-apply]').onclick=()=>{
    try {localStorage.setItem(storage,JSON.stringify(draft));}
    catch {status.textContent='无法保存到本机';return;}
    // An explicit collapse supersedes the deep link used to enter this view.
    if (location.hash==='#personal-desk' && draft.main.some(r=>r.id==='picks' && r.fold)) {
      const url=new URL(location.href);
      url.hash='';
      url.searchParams.delete('desk');
      try { history.replaceState(history.state,'',url); } catch {}
    }
    dialog.close();
    apply(draft);
  };
  narrow.addEventListener('change',()=>apply(read()));
  window.addEventListener('hashchange',revealHash);
  window.addEventListener('storage',e=>{if (!dialog.open && (e.key===storage || !e.key)) apply(read());});
  apply(read());
})();
