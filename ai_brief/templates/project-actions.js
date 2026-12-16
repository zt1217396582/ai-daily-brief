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
  const index = new Map([...document.querySelectorAll('.tech-panel')].map(row=>[row,
    [row.dataset.terms, row.querySelector('.project-name').textContent, row.querySelector('.dev-purpose').textContent,
      row.querySelector('.tech-details').textContent].join(' ').toLowerCase()]));
  const matches = () => {
    const terms = keywords.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const filtering = !!(terms.length || kind.value);
    const together = filtering || document.documentElement.dataset.projectView==='gallery';
    let total=0;
    for (const lane of lanes) {
      const more=lane.querySelector('.tech-more');
      const grid=lane.querySelector('.tech-grid');
      const extra=more?.querySelector('.tech-grid');
      const rows=[...lane.querySelectorAll('.tech-panel')];
      let count=0;
      for (const row of rows) {
        if (row.closest('.tech-more')) row.dataset.extended = '1';
        const material=kind.value==='demo' ? !!row.querySelector('.play-demo') : !kind.value || row.dataset.trial===kind.value;
        const ok=terms.every(term=>index.get(row).includes(term)) && material;
        row.hidden = !ok;
        if (ok) count++;
        const parent=together ? grid : extra;
        if (row.dataset.extended && row.parentElement!==parent) parent.append(row);
      }
      lane.hidden = filtering && !count;
      const nav = document.querySelector('.lane-nav a[href="#'+lane.id+'"]');
      nav.querySelector('b').textContent = count;
      nav.hidden = lane.hidden;
      if (more) {
        more.hidden = together;
        if (!filtering && rows.some(r=>r.dataset.extended && '#'+r.id===location.hash)) more.open = true;
      }
      const related = lane.querySelector('.graphics-extra');
      if (related) related.hidden = filtering;
      total+=count;
    }
    form.querySelector('[type=reset]').hidden=!filtering;
    form.querySelector('[role=status]').textContent = filtering ?
      (total ? '匹配 '+total+' 个项目' : '没有匹配项目，请换关键词或清除筛选。') : '';
  };
  function apply(){
    const url=new URL(location.href);
    for (const [key,value] of [['q',keywords.value.trim()],['trial',kind.value]]) {
      if (value) url.searchParams.set(key,value); else url.searchParams.delete(key);
    }
    url.hash='';
    history.replaceState(history.state,'',url);
    matches();
  }
  const params=new URLSearchParams(location.search);
  keywords.value=params.get('q')||'';
  kind.value=params.get('trial')||'';
  form.hidden=false;
  form.addEventListener('input',e=>{ if(!e.isComposing)apply(); });
  form.addEventListener('submit',e=>{e.preventDefault();apply();});
  form.addEventListener('reset',()=>setTimeout(apply,0));
  keywords.addEventListener('compositionend',apply);
  window.addEventListener('brief:layout',matches);
  window.addEventListener('brief:clips',matches);
  matches();
})();
