window.startLibrary = (rows, {node,button,link}) => {
  const {home,today,saved,setSaved,metadata,saveMeta} = window.briefStore;
  const container = document.getElementById('saved-sections');
  const controls = document.getElementById('library-controls');
  const status = document.getElementById('saved-status');
  const form = controls.querySelector('form');
  const undo = document.getElementById('undo-removal');
  const download = document.getElementById('library-export');
  const stages = ['稍后阅读','准备尝试','已经验证'];
  const projects = window.projectLibrary;
  for (const stage of projects.stages) form.elements.stage.add(new Option(stage,stage));
  const entries = [...container.querySelectorAll('li[data-key]')].map(el => {
    const key = new URL(el.dataset.key, location.href).href.slice(home.length);
    return {key,el,...rows[key]};
  });
  let scope = 'all', removed = '';
  const savedItems = () => entries.filter(r => saved(r.key));
  const news = projects.updates;
  function tagList(m) { return [...new Set((m.tags || '').split(/[,，、\n]+/).map(v => v.trim()).filter(Boolean))]; }
  function reading(r) {
    const meta = metadata(r.key);
    if (window.briefReading && r.key.startsWith('issues/')) {
      meta.read = window.briefReading.read(r.url,r.day,r.late);
    } else if (window.projectProgress && r.repoId && r.readAt) {
      meta.read = window.projectProgress.seen(r.repoId,r.readAt);
    }
    return meta;
  }
  function save(r, fields) {
    try {
      if (window.briefReading && r.key.startsWith('issues/') && 'read' in fields) {
        window.briefReading.set(r.url,fields.read);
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
    for (const name of project ? [stages[0], ...projects.stages, ...stages.slice(1)] : stages) stage.add(new Option(name,name));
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
      if (ok) { label(); updateTags(savedItems()); }
    });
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
    controls.hidden = download.hidden = !items.length;
    updateTags(items);
    const q = form.elements.q.value.trim().toLowerCase();
    const tag = form.elements.tag.value;
    const stage = form.elements.stage.value;
    const day = new Date(today());
    day.setUTCDate(day.getUTCDate() - (day.getUTCDay() + 6) % 7);
    const monday = day.toISOString().slice(0,10);
    const counts = {all:0,week:0,unread:0,changed:0};
    let count = 0;
    for (const r of entries) {
      r.el.hidden = true;
      if (!saved(r.key)) continue;
      const m = reading(r);
      const scopes = {all:true, week:m.added >= monday && m.added <= today(), unread:!m.read, changed:news(r,m).length > 0};
      for (const key of Object.keys(counts)) if (scopes[key]) counts[key]++;
      if (!scopes[scope] || (stage && stage !== (m.stage || stages[0])) || (tag && !tagList(m).includes(tag))) continue;
      if (q && ![r.title,m.tags,m.note,m.watchFor].join(' ').toLowerCase().includes(q)) continue;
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
    status.textContent = items.length ? '显示 ' + count + ' / ' + items.length + ' 条' +
      (count ? ' · 本周从香港时间周一算起' : '，可清除筛选') : '还没有收藏。在报道或项目上点「收藏」，下次就能在这里找到。';
  }
  controls.addEventListener('click', e => {
    const key = e.target.closest('[data-scope]')?.dataset.scope;
    if (key) { scope = key; update(); }
  });
  form.addEventListener('input',update);
  form.addEventListener('reset', () => { scope = 'all'; setTimeout(update,0); });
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
    const url = URL.createObjectURL(new Blob([md.join('\n')],{type:'text/markdown;charset=utf-8'}));
    const a = node('a','');
    a.href = url;
    a.download = 'AI早报收藏-' + today() + '.md';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url),30000);
  });
  window.addEventListener('storage',update);
  window.addEventListener('pageshow',update);
  window.addEventListener('brief:saves',update);
  update();
};
