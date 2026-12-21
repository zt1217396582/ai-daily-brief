// A comparison can span several lists. The shortlist lives only in this browser tab.
(() => {
  const controls = [...document.querySelectorAll('[data-compare-id]')];
  if (!controls.length) return;
  const home = document.querySelector('.brand').href;
  const key = home + '#compare-v1';
  const tray = document.createElement('aside');
  tray.className = 'comparison-tray';
  tray.setAttribute('aria-label', '项目对比栏');
  tray.hidden = true;
  const names = document.createElement('div'), hint = document.createElement('span');
  const action = document.createElement('a'), clear = document.createElement('button');
  hint.setAttribute('role','status');
  clear.type = 'button';
  clear.textContent = '清空';
  tray.append(names, action, clear, hint);
  document.body.append(tray);
  let pair = [], persistent = true;
  function draw(message='') {
    tray.hidden = !pair.length;
    document.body.classList.toggle('pair-active', !tray.hidden);
    names.replaceChildren();
    for (const project of pair) {
      const chip = document.createElement('button');
      chip.type = 'button';
      const label = document.createElement('span');
      label.textContent = project.name.split('/').pop();
      chip.append(label,' ×');
      chip.title = '移除 ' + project.name;
      chip.setAttribute('aria-label',chip.title);
      chip.addEventListener('click', () => {
        pair = pair.filter(p => p.id !== project.id);
        save();
        if (pair.length) names.firstElementChild.focus();
      });
      names.append(chip);
    }
    for (const control of controls) {
      const picked = pair.some(p=>p.id===control.dataset.compareId);
      control.hidden = false;
      control.setAttribute('aria-pressed',String(picked));
      control.textContent = picked ? '已选对比 ✓' : '加入对比';
      control.title = (picked?'移除 ':'加入对比 ') + control.dataset.name;
    }
    const url = new URL('developers/compare/', home);
    pair.forEach((p,i) => url.searchParams.set(i?'b':'a',p.id));
    action.href = url.href;
    action.textContent = pair.length === 2 ? '对比两项 →' : '选第二项 →';
    hint.textContent = message || (persistent ? '' : '选择仅本页有效');
    hint.hidden = !hint.textContent;
  }
  function save(){
    try { sessionStorage.setItem(key, JSON.stringify(pair)); }
    catch { persistent = false; }
    draw();
  }
  function restore(){
    if (persistent) {
      try {
        const rows = JSON.parse(sessionStorage.getItem(key) || '[]');
        pair = Array.isArray(rows) ? rows.filter(p => p && /^\d+$/.test(p.id)
          && typeof p.name==='string' && p.name.length<200).slice(0,2) : [];
      } catch { persistent = false; }
    }
    draw();
  }
  clear.addEventListener('click',()=>{pair=[];save();});
  for (const control of controls) {
    control.addEventListener('click', () => {
      const id = control.dataset.compareId;
      if (pair.some(p=>p.id===id)) pair = pair.filter(p=>p.id!==id);
      else if (pair.length === 2) { draw('已选两项，点项目名可移除。'); return; }
      else pair.push({id, name:control.dataset.name});
      save();
    });
  }
  window.addEventListener('pageshow',restore);
  restore();
})();

// Search the entire radar, including collapsed projects. No network request is involved.
(() => {
  const form = document.querySelector('.radar-search');
  if (!form) return;
  const lanes = [...document.querySelectorAll('.tech-lane')];
  const keywords = form.elements.terms, kind = form.elements.kind;
  const result = document.querySelector('.radar-result');
  const tabs = new Map([...document.querySelectorAll('.lane-nav [data-lane]')].map(tab=>[tab.dataset.lane, tab]));
  let direction = '';
  function filterUrl(lane) {
    const url = new URL(location.href);
    for (const [key,value] of [['q',keywords.value.trim()],['trial',kind.value],['lane',lane]]) {
      if (value) url.searchParams.set(key,value); else url.searchParams.delete(key);
    }
    url.hash = '';
    return url;
  }
  const index = new Map([...document.querySelectorAll('.tech-panel')].map(row=>[row,
    [row.dataset.terms, row.querySelector('.project-name').textContent, row.querySelector('.dev-purpose').textContent,
      row.querySelector('.tech-details').textContent].join(' ').toLowerCase()]));
  const matches = () => {
    const terms = keywords.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const filtering = !!(terms.length || kind.value);
    const together = filtering || !!direction || document.documentElement.dataset.projectView==='gallery';
    let total=0, visible=0;
    for (const lane of lanes) {
      const selected=!direction || direction===lane.id;
      const more=lane.querySelector('.tech-more');
      const grid=lane.querySelector('.tech-grid');
      const extra=more?.querySelector('.tech-grid');
      const rows=[...lane.querySelectorAll('.tech-panel')];
      let count=0;
      for (const row of rows) {
        if (row.closest('.tech-more')) row.dataset.extended = '1';
        const material=kind.value==='demo' ? !!row.querySelector('.play-demo') : !kind.value || row.dataset.trial===kind.value;
        const ok=terms.every(term=>index.get(row).includes(term)) && material;
        row.hidden = !ok || !selected;
        if (ok) count++;
        const parent=together && selected ? grid : extra;
        if (row.dataset.extended && row.parentElement!==parent) parent.append(row);
      }
      lane.hidden = !selected || (filtering && !count);
      tabs.get(lane.id).querySelector('b').textContent = count;
      if (selected) visible+=count;
      if (more) {
        more.hidden = together;
        if (!filtering && rows.some(r=>r.dataset.extended && '#'+r.id===location.hash)) more.open = true;
      }
      const related = lane.querySelector('.graphics-extra');
      if (related) related.hidden = filtering;
      total+=count;
    }
    tabs.get('').querySelector('b').textContent = total;
    for (const [key,tab] of tabs) {
      if (key===direction) tab.setAttribute('aria-current','true');
      else tab.removeAttribute('aria-current');
      tab.href=filterUrl(key);
    }
    result.hidden = !filtering && visible>0;
    const active=kind.closest('.project-options')?.querySelector('[data-filter-state]');
    if (active) active.textContent=kind.value?' · '+kind.selectedOptions[0].textContent:'';
    document.documentElement.toggleAttribute('data-radar-filtering',filtering && visible===1);
    result.querySelector('[role=status]').textContent = visible ? '匹配 '+visible+' 个项目' :
      total ? '本方向暂无匹配，其他方向有 '+total+' 个项目' : '没有匹配项目，试试其他关键词';
  };
  function apply() {
    history.replaceState(history.state,'',filterUrl(direction));
    matches();
  }
  function restore() {
    const params=new URLSearchParams(location.search);
    keywords.value=params.get('q') || '';
    kind.value=params.get('trial') || '';
    if (kind.selectedIndex<0) kind.selectedIndex=0;
    direction=tabs.has(params.get('lane')) ? params.get('lane') : '';
    matches();
  }
  for (const [lane,tab] of tabs) {
    tab.hidden=false;
    tab.addEventListener('click',e=>{
      if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      if (lane===direction) return;
      direction=lane;
      history.pushState(history.state,'',filterUrl(lane));
      matches();
    });
  }
  form.hidden=false;
  kind.addEventListener('change',apply);
  form.addEventListener('input',e=>{ if(!e.isComposing) apply(); });
  form.addEventListener('submit',e=>{e.preventDefault();apply();keywords.blur();});
  form.addEventListener('reset',e=>{
    e.preventDefault();
    direction=keywords.value=kind.value='';
    apply();
    keywords.focus({preventScroll:true});
  });
  keywords.addEventListener('compositionend',apply);
  document.addEventListener('keydown',e=>{
    if (e.defaultPrevented || e.key!=='/' || e.ctrlKey || e.altKey || e.metaKey || e.isComposing ||
        e.target.isContentEditable || e.target.closest('input,select,textarea,[role=textbox]') || document.querySelector('dialog[open]')) return;
    e.preventDefault();
    keywords.focus();
    keywords.select();
    form.scrollIntoView({block:'center'});
  });
  window.addEventListener('popstate',restore);
  window.addEventListener('brief:layout',matches);
  window.addEventListener('brief:clips',matches);
  restore();
})();

// A real sample (or a gap) for every day. The detailed table remains usable without JS.
for (const plot of document.querySelectorAll('.spark-plot')) {
  const slider=plot.querySelector('input');
  const days=[...plot.querySelectorAll('g')];
  const [date,delta]=plot.previousElementSibling.querySelectorAll('small');
  const latest=days.findIndex(day=>day.classList.contains('selected'));
  let active=latest;
  function show(index) {
    const day=days[index];
    days[active].classList.remove('selected');
    day.classList.add('selected');
    active=index;
    slider.value=index+1;
    date.textContent=day.querySelector('title').textContent;
    delta.textContent=day.dataset.delta;
    slider.setAttribute('aria-valuetext',date.textContent+'，'+delta.textContent);
  }
  slider.addEventListener('input',()=>show(slider.valueAsNumber-1));
  slider.addEventListener('pointermove',e=>{
    if (e.pointerType!=='mouse' || e.buttons || slider===document.activeElement) return;
    const bounds=plot.getBoundingClientRect();
    const index=Math.min(6,Math.max(0,Math.round(((e.clientX-bounds.left)/bounds.width*260-10)/40)));
    if (index!==active) show(index);
  });
  slider.addEventListener('pointerleave',()=>{if (slider!==document.activeElement) show(latest);});
  slider.addEventListener('blur',()=>show(latest));
  show(latest);
  slider.hidden=false;
}
