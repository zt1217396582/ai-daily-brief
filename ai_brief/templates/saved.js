window.startLibrary = (rows, {node,button,link,interests}) => {
  const {home,today,saved,setSaved,metadata,saveMeta} = window.briefStore;
  const container = document.getElementById('saved-sections');
  const controls = document.getElementById('library-controls');
  const status = document.getElementById('saved-status');
  const form = controls.querySelector('form');
  const refine=controls.querySelector('.shelf-refine');
  refine.open=!matchMedia('(max-width:660px)').matches;
  const undo = document.getElementById('undo-removal');
  const download = document.getElementById('library-export');
  const stages = ['稍后阅读','准备尝试','已经验证'];
  const projects = window.projectLibrary;
  for (const stage of projects.stages) if (stage!=='已经验证')
    form.elements.stage.add(new Option(projects.stageLabel(stage),stage));
  form.elements.stage.querySelectorAll('option').forEach(option=>{
    if (option.value==='已经验证') option.label='已试过 / 已验证';
  });
  const entries = [...container.querySelectorAll('li[data-key]')].map(el => {
    const key = new URL(el.dataset.key, location.href).href.slice(home.length);
    if (key.startsWith('references/')) {
      const link=el.querySelector('a');
      return {key,el,url:link.href,day:el.querySelector('time').dateTime,title:link.textContent,
        topics:[],updates:[],...rows[key],kind:'快讯',flash:true};
    }
    return {key,el,...rows[key]};
  });
  const requested = new URLSearchParams(location.search).get('scope');
  let scope = [...controls.querySelectorAll('[data-scope]')].some(b=>b.dataset.scope===requested)?requested:'all', removed = '';
  function rememberScope() {
    const url=new URL(location.href);
    if (scope==='all') url.searchParams.delete('scope');
    else url.searchParams.set('scope',scope);
    history.replaceState(history.state,'',url);
  }
  const savedItems = () => entries.filter(r => saved(r.key));
  const news = projects.updates;
  function tagList(m) { return [...new Set((m.tags || '').split(/[,，、\n]+/).map(v => v.trim()).filter(Boolean))]; }
  function reading(r) {
    const meta = metadata(r.key);
    if (window.briefReading && !r.repoId) {
      meta.read = window.briefReading.read(r.flash?r.key:r.url,r.day,r.late);
    } else if (window.projectProgress && r.repoId && r.readAt) {
      meta.read = window.projectProgress.seen(r.repoId,r.readAt);
    }
    return meta;
  }
  function save(r, fields) {
    try {
      if (window.briefReading && !r.repoId && 'read' in fields) {
        window.briefReading.set(r.flash?r.key:r.url,fields.read);
      } else if (window.projectProgress && r.repoId && r.readAt && 'read' in fields) {
        const progress=window.projectProgress;
        progress.refresh();
        progress.set(r.repoId,r.readAt,fields.read);
        progress.save();
        if(!progress.saved()) throw new Error('Storage unavailable');
      } else saveMeta(r.key, fields);
      return true;
    }
    catch { status.textContent = '保存失败，请检查浏览器存储空间。'; return false; }
  }
  function updateTags(items) {
    const select = form.elements.tag;
    const selected = select.value;
    const labels = new Set(items.flatMap(r => tagList(metadata(r.key))));
    select.replaceChildren(new Option('全部标签',''));
    for (const tag of [...labels].sort()) select.add(new Option(tag,tag));
    if (labels.has(selected)) select.value = selected;
  }
  const learning = document.getElementById('learning');
  const month = learning.querySelector('select'), later = document.getElementById('project-later');
  const exportMonth = document.getElementById('month-export');
  const chips = learning.querySelector('.learning-chips');
  let topic = '', overdue = false;
  const belongs = (r,m) => !month.value || m.added?.slice(0,7) === month.value;
  const waitingToTry = (r,m) => !!(r.repoId && m.added &&
    (!m.stage || ['稍后阅读','想试试','准备尝试'].includes(m.stage)) &&
    (Date.parse(today()) - Date.parse(m.added)) >= 14*86400000);
  const sameArea = (r,other) => Object.keys(r.areas || {}).some(k => other.areas?.[k]);
  const relatedItems = r => {
    const byKind = new Map();
    for (const other of Object.values(rows)) {
      if (!other.url || other.url === r.url || other.title === r.title || !sameArea(r,other)) continue;
      const last = byKind.get(other.kind);
      if (!last || other.day > last.day) byKind.set(other.kind,other);
    }
    return [...byKind.values()];
  };
  function updateSummary(items) {
    learning.hidden = !items.length;
    if (!items.length) { topic=''; overdue=false; return; }
    const months = [...new Set([today().slice(0,7),...items.map(r=>metadata(r.key).added?.slice(0,7)).filter(Boolean)])].sort().reverse();
    const selected = month.value;
    if (month.dataset.periods !== months.join(',')) {
      month.replaceChildren(new Option('全部收藏',''),...months.map(m=>new Option(m,m)));
      month.value = months.includes(selected) ? selected : '';
      month.dataset.periods = months.join(',');
    }
    const chosen = items.filter(r => belongs(r,metadata(r.key)));
    const totals = Object.keys(interests).map(t => [t, chosen.filter(r=>r.topics.includes(t)).length]).filter(([,n])=>n);
    if (!totals.some(([t])=>topic===t)) topic='';
    const options = [['',chosen.length],...totals];
    if (chips.dataset.counts !== JSON.stringify(options)) {
      chips.replaceChildren();
      for (const [key,count] of options) {
        const chip = button((interests[key] || '所有方向')+' '+count,()=>{topic=key;update();});
        chip.dataset.subject = key;
        chips.append(chip);
      }
      chips.dataset.counts = JSON.stringify(options);
    }
    for (const chip of chips.children) chip.setAttribute('aria-pressed',String(topic===chip.dataset.subject));
    const sample = chosen.filter(r=>!topic || r.topics.includes(topic));
    const states = sample.map(reading);
    const stats = [['收藏',sample.length],['已读',states.filter(m=>m.read).length],
      ['项目',sample.filter(r=>r.repoId).length],['有笔记',states.filter(m=>m.note?.trim()).length]];
    const grid = learning.querySelector('.month-stats');
    grid.replaceChildren();
    for (const [label,n] of stats) {
      const cell = node('div','');
      cell.append(node('strong',n),node('span',label));
      grid.append(cell);
    }
    const pending = sample.filter(r => waitingToTry(r,metadata(r.key))).length;
    if (!pending) overdue=false;
    later.textContent = (overdue?'返回所选范围':'收藏满两周待尝试')+' · '+pending;
    later.disabled = !pending;
    later.setAttribute('aria-pressed',String(overdue));
    exportMonth.disabled = !sample.length;
    exportMonth.textContent = '导出回顾 · '+sample.length+' 条';
    exportMonth.title = '导出所选月份和方向的 Obsidian Markdown，包含当前进度与笔记';
  }
  later.addEventListener('click',()=>{overdue=!overdue;scope='all';rememberScope();form.elements.stage.value='';
    form.elements.q.value='';form.elements.tag.value='';update();});
  month.addEventListener('change',()=>{
    overdue=false;topic='';scope='all';rememberScope();
    form.elements.stage.value='';form.elements.tag.value='';form.elements.q.value='';update();
  });
  exportMonth.addEventListener('click',()=>{
    const text = value => String(value).replace(/([\\[\]*_<>#|~])/g,'\\$1').replace(/\x60/g,'\\\x60');
    const href = url => new URL(url,home).href.replace(/\(/g,'%28').replace(/\)/g,'%29');
    const period = month.value || '全部收藏', name = interests[topic] || '所有方向';
    const selected = savedItems().filter(r=>belongs(r,metadata(r.key)) && (!topic || r.topics.includes(topic)));
    const md = ['---','tags: [AI早报, 技术回顾]','date: '+today(),'---','','# '+period+' · '+name,'',
      '按收藏月份与方向汇总，共 '+selected.length+' 条。进度截至 '+today()+'。',''];
    for (const r of selected) {
      const m = reading(r);
      md.push('## ['+text(r.title)+']('+href(r.url)+')','',
        [m.added || '早期收藏',m.stage || stages[0],m.read?'已读':'未读',...r.topics.map(t=>interests[t])].join(' · '),'',
        text(r.summary),'');
      if (r.original) md.push('[核对原文]('+href(r.original)+')','');
      if (m.tags) md.push('标签 · '+text(m.tags),'');
      if (m.note) md.push(...text(m.note).split('\n').map(line=>'> '+line),'');
      if (waitingToTry(r,m)) md.push('- [ ] 试用 '+text(r.title)+'，记下适用范围与限制','');
      if (m.watchFor) md.push('等待条件 · '+text(m.watchFor),'');
      for (const [day,label,url] of news(r,m).slice(0,2)) md.push('- '+day+' ['+text(label)+']('+href(url)+')');
      for (const o of relatedItems(r)) md.push('- 相关'+o.kind+' · ['+text(o.title)+']('+href(o.url)+')');
      md.push('');
    }
    saveFile(md,'AI早报回顾-'+period+'-'+name);
  });
  function fields(r, m) {
    const wrap = node('div','','shelf-item');
    wrap.append(node('span', r.day + ' 收录 · ' + (m.added ? m.added + ' 收藏' : '早期收藏') +
      (m.read ? ' · 已读' : ' · 未读'), 'reader-reason'), link(r.url, r.title));
    const changes = news(r,m);
    if (changes.length) {
      const note = node('div','','shelf-update');
      note.append(node('strong',m.stage===projects.waiting?'等待条件有进展 · 请核对发布说明':'收藏有新进展'));
      for (const [day,title,url] of changes) note.append(link(url, day + ' · ' + title));
      note.append(button('标记已查看', () => change({seen:today(),seenAt:Date.now()}, '.shelf-actions select')));
      wrap.append(note);
    } else if (!m.added && r.updates.length) {
      const [day, label, url] = [...r.updates].sort((a,b) => b[0].localeCompare(a[0]))[0];
      wrap.append(link(url,'已收录进展 · ' + day + ' · ' + label));
    }
    const bar = node('div','','shelf-actions');
    const stage = node('select','');
    stage.setAttribute('aria-label','处理状态 · ' + r.title);
    const project = r.kind==='项目';
    const choices=project ? [stages[0], ...projects.stages] : stages;
    if (project && m.stage==='准备尝试') choices.push(m.stage);
    for (const name of choices)
      stage.add(new Option(project ? projects.stageLabel(name) : name,name));
    if (project && (projects.pending(m.stage) || m.stage==='正在体验')) {
      const plan=node('div','','trial-plan');
      if (r.step) plan.append(node('p',r.step));
      if (r.trial) plan.append(link(r.trial,'打开上手材料 ↗'));
      if (plan.childElementCount) wrap.append(plan);
    }
    stage.value = m.stage || stages[0];
    function change(fields, selector) {
      if (!save(r,fields)) return;
      if ('stage' in fields) window.dispatchEvent(new CustomEvent('brief:stage',{detail:r.key}));
      update();
      const target = r.el.hidden ? controls.querySelector('[aria-pressed=true]') : r.el.querySelector(selector);
      target?.focus({preventScroll:!r.el.hidden});
    }
    stage.addEventListener('change', () => change(projects.stageFields(stage.value,m), '.shelf-actions select'));
    bar.append(stage, button(m.read ? '标为未读' : '标为已读', () => {
      change({read:!m.read}, '.shelf-actions button');
    }), button('移除', () => {
      try { removed = r.key; setSaved(r.key,false); undo.hidden = false; undo.focus(); }
      catch { status.textContent = '无法移除收藏'; }
    }, '移除收藏 · ' + r.title));
    const editor = node('details','','shelf-editor');
    editor.open=!!r.el.querySelector('.shelf-editor[open]');
    const summary = node('summary','标签与笔记');
    const tags = node('input','');
    tags.value = m.tags || '';
    tags.maxLength = 250;
    tags.placeholder = '多个标签用逗号分隔';
    tags.setAttribute('aria-label','标签 · ' + r.title);
    const note = node('textarea','');
    note.value = m.note || '';
    note.placeholder = '写下试用计划、测试结果或待查的问题';
    note.setAttribute('aria-label','笔记 · ' + r.title);
    note.rows = 3;
    note.maxLength = 10000;
    const feedback = node('span','', 'minor');
    feedback.setAttribute('role','status');
    function label() {
      const labels = tagList({tags:tags.value});
      summary.textContent = [labels.map(t => '#' + t).join('  '), note.value.trim() ? '编辑笔记' : '添加标签与笔记'].filter(Boolean).join(' · ');
    }
    label();
    editor.append(summary, tags, note, feedback);
    editor.addEventListener('input', () => {
      const ok = save(r,{tags:tags.value,note:note.value});
      feedback.textContent = ok ? '已保存在本机' : '未保存';
      if (ok) {
        r.signature=JSON.stringify(reading(r));
        const items=savedItems();
        label();
        updateTags(items);
        updateSummary(items);
      }
    });
    const areas = Object.entries(r.areas || {});
    if (areas.length) {
      const more = node('details','','shelf-related');
      more.append(node('summary','关联阅读 · '+areas.map(x=>x[1]).join('、')));
      for (const [key,name] of areas) more.append(link('developers/trends/#direction-'+key,name+' · 本周项目对比 →'));
      for (const o of relatedItems(r)) more.append(link(o.url,o.kind+' · '+o.day+' · '+o.title));
      wrap.append(more);
    }
    wrap.append(bar);
    if (project && m.stage===projects.waiting) {
      wrap.append(projects.waitingForm(r.key, r.title, ()=> {
        r.signature='';
        update();
        if (!r.el.hidden) {
          const form = r.el.querySelector('.watch-form');
          form.querySelector('[role=status]').textContent = '已保存在本机';
          form.querySelector('input').focus({preventScroll:true});
        } else controls.querySelector('[aria-pressed=true]')?.focus();
      },m.watchFor || ''));
    }
    wrap.append(editor);
    r.el.replaceChildren(wrap);
  }
  function update() {
    const items = savedItems();
    updateSummary(items);
    controls.hidden = download.hidden = !items.length;
    updateTags(items);
    const q = form.elements.q.value.normalize('NFKC').toLowerCase().split(/\s+/).filter(Boolean);
    const tag = form.elements.tag.value;
    const stage = form.elements.stage.value;
    refine.querySelector('summary').textContent='搜索与筛选'+(q.length || stage || tag ? ' · 已筛选' : '');
    const day = new Date(today());
    day.setUTCDate(day.getUTCDate() - (day.getUTCDay() + 6) % 7);
    const monday = day.toISOString().slice(0,10);
    const counts = {all:0,week:0,unread:0,changed:0,try:0,active:0};
    let count = 0;
    for (const r of entries) {
      r.el.hidden = true;
      if (!saved(r.key)) continue;
      const m = reading(r);
      if (!belongs(r,m) || (topic && !r.topics.includes(topic)) || (overdue && !waitingToTry(r,m))) continue;
      const scopes = {all:true, week:m.added >= monday && m.added <= today(), unread:!m.read, changed:news(r,m).length > 0,
        try:r.repoId && projects.pending(m.stage),active:r.repoId && ['正在体验','已经在用'].includes(m.stage)};
      for (const key of Object.keys(counts)) if (scopes[key]) counts[key]++;
      if (!scopes[scope] || (stage && stage !== (m.stage || stages[0])) || (tag && !tagList(m).includes(tag))) continue;
      const text=[r.title,r.summary,r.impact,r.tags,r.original,m.tags,m.note,m.watchFor,m.stage,
        ...r.topics.map(t=>interests[t])].join(' ').normalize('NFKC').toLowerCase();
      if (!q.every(term=>text.includes(term))) continue;
      count++;
      r.el.hidden = false;
      const signature = JSON.stringify(m);
      if (r.signature !== signature && !r.el.querySelector('details[open] :focus')) {
        fields(r,m);
        r.signature = signature;
      }
    }
    for (const group of container.querySelectorAll('.saved-group')) group.hidden = !group.querySelector('li:not([hidden])');
    for (const el of controls.querySelectorAll('[data-scope]')) {
      el.setAttribute('aria-pressed', String(el.dataset.scope === scope));
      el.querySelector('b').textContent = counts[el.dataset.scope];
    }
    status.textContent = scope==='try' && !counts.try ? '当前范围内没有待试项目。点项目卡上的「想试」即可加入。' :
      items.length ? '显示 ' + count + ' / ' + items.length + ' 条' +
      (count ? (scope==='week'?' · 本周从香港时间周一算起':'') : '，可清除筛选') : '还没有收藏。点新闻、项目或快讯上的「收藏」，下次就能在这里找到。';
  }
  controls.addEventListener('click', e => {
    const key = e.target.closest('[data-scope]')?.dataset.scope;
    if (key) { scope = key; rememberScope(); update(); }
  });
  form.addEventListener('input',update);
  form.addEventListener('reset', () => { month.value=''; topic=''; overdue=false; scope = 'all'; rememberScope(); setTimeout(update,0); });
  form.addEventListener('submit', e => { e.preventDefault(); update(); });
  undo.addEventListener('click', () => {
    try {
      setSaved(removed,true,true);
      undo.hidden = true;
      status.textContent = '已恢复收藏和笔记';
    } catch { status.textContent = '无法恢复收藏'; }
  });
  download.addEventListener('click', () => {
    const text = s => String(s).replace(/([\\[\]*_<>#|~])/g, '\\$1').replace(/\x60/g,'\\\x60');
    const md = ['# AI 早报 · 我的收藏', '', today() + ' 导出全部本机收藏', ''];
    for (const r of savedItems()) {
      const m = reading(r);
      md.push('## [' + text(r.title) + '](' + new URL(r.url, home).href + ')','',
        [r.kind,r.day,m.added ? m.added + ' 收藏' : '早期收藏',m.stage || stages[0],m.read ? '已读' : '未读'].join(' · '),'');
      if (r.original) md.push('[原文或项目](' + encodeURI(r.original).replace(/\)/g,'%29') + ')','');
      if (m.tags) md.push('标签 · ' + text(m.tags),'');
      if (m.stage===projects.waiting && m.watchFor) md.push('等待条件 · ' + text(m.watchFor),'');
      if (m.note) md.push(...text(m.note).split('\n').map(line => '> ' + line),'');
    }
    saveFile(md,'AI早报收藏-'+today());
  });
  function saveFile(md,name) {
    const url = URL.createObjectURL(new Blob([md.join('\n')],{type:'text/markdown;charset=utf-8'}));
    const a = node('a','');
    a.href = url;
    a.download = name + '.md';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url),30000);
  }
  window.addEventListener('storage',event=>{if (!event.key || event.key.startsWith(home)) update();});
  window.addEventListener('pageshow',update);
  window.addEventListener('brief:saves',update);
  window.addEventListener('brief:progress',update);
  update();
  if (location.hash==='#library-controls') {
    (controls.hidden?status:controls).scrollIntoView({block:'start',behavior:'instant'});
  }
};
