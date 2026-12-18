// Only public change records are published. Private annotation sync is opt-in.
(() => {
  const store = window.briefStore;
  if (!store) return;
  const {metadata, saved, saveMeta, setSaved} = store;
  const stages = ['想试试','正在体验','已经验证','已经在用','等待成熟','暂不考虑'];
  // The stored values also belong to the existing backup and sync format.
  const stageLabel = value => value==='已经验证'?'已试过':value==='暂不考虑'?'放弃 / 暂不考虑':value;
  const pending = stage => stage==='想试试' || stage==='准备尝试';
  const waiting = '等待成熟';
  const ignored = '暂不考虑';
  function terms(value) {
    return [...new Set(String(value || '').normalize('NFKC').split(/[,，、\n]+/)
      .map(s => s.trim().replace(/^(?:新增|支持|适配|兼容|等待|添加)\s*/,'')
        .replace(/\s*(?:支持|适配|兼容性?|版本)$/,'').trim().toLowerCase()).filter(Boolean))].slice(0,5);
  }
  function matched(row, words) {
    if (!row.stable) return false;
    if (!words.length) return row.major;
    const statements = [row.text || '', row.evidence || ''].join('\n').normalize('NFKC')
      .toLowerCase().split(/[\n。！？;；,，]|(?:\.\s+)|\s+(?:but|except)\s+/);
    return statements.some(s => {
      if (/(暂不|未|取消|移除|停止|规划|尚无|不再|修复|弃用|不支持|预览|测试版|文档|示例说明|无法|不兼容|暂缓)|\b(?:no|not|without|unsupported|deprecated|removed?|lack\w*|plan\w*|fix\w*|preview|beta|coming soon|drop\w*|documentation|docs?|roadmap|planned|will|future|experimental)\b/.test(s)) return false;
      if (!/(新增|新加入|支持|兼容|适配|可用|引入|加入|可将|可直接|可在|可通过|增加|提供)|\b(?:added|add|new|supports?|supported|introduc\w+|enable\w*|available)\b/.test(s)) return false;
      return words.some(word => {
        const letter = /[a-z0-9_]/;
        for (let pos=s.indexOf(word); pos!==-1; pos=s.indexOf(word,pos+1)) {
          if (!(letter.test(word[0]) && letter.test(s[pos-1] || '')) &&
            !(letter.test(word.at(-1)) && letter.test(s[pos+word.length] || ''))) return true;
        }
        return false;
      });
    });
  }
  function updates(row, m) {
    if (row.kind !== '项目' || !Array.isArray(row.watch))
      return (row.updates || []).filter(([day]) => m.seen && day > m.seen);
    if (m.stage === ignored) return [];
    const wait = m.stage === waiting;
    const words = terms(m.watchFor);
    const cutoff = Math.max(Number(m.seenAt) || 0, wait ? Number(m.watchFrom) || 0 : 0);
    return row.watch.filter(event => {
      const fresh = cutoff ? Date.parse(event.at) > cutoff : m.seen && event.at.slice(0,10) > m.seen;
      return fresh && (!wait || matched(event, words));
    }).map(event => [event.at.slice(0,10), event.label + (event.text ? ' · ' + event.text : ''), event.url]);
  }
  function stageFields(stage, old) {
    const fields = {stage};
    if (stage === waiting && old.stage !== waiting) fields.watchFrom = Date.now();
    return fields;
  }
  function waitingForm(key, label, done, value='') {
    const form = document.createElement('form');
    form.className = 'watch-form';
    const input = document.createElement('input');
    input.type = 'text';
    input.value = value;
    input.placeholder = '例如 Windows、WebGPU';
    input.setAttribute('aria-label','等待条件 · ' + label);
    input.maxLength=100;
    const save = document.createElement('button');
    save.type = 'submit';
    save.textContent = '保存条件';
    const note = document.createElement('small');
    note.textContent = '只看新收录的正式版。输入最多 5 个功能词，命中任一个就提示核对。留空仅看重要更新。';
    const status = document.createElement('span');
    status.setAttribute('role', 'status');
    form.append(input,save,note,status);
    form.addEventListener('submit',e=>{
      e.preventDefault();
      const watchFor = input.value.trim();
      if (watchFor && (!terms(watchFor).length || watchFor.split(/[,，、\n]+/).length>5)) {
        status.textContent='请写 1–5 个具体功能词，或留空。';
        return;
      }
      try {
        if (!saved(key) || metadata(key).stage !== waiting) { status.textContent = '请先设置为「等待成熟」。'; return; }
        if ((metadata(key).watchFor || '') !== watchFor) saveMeta(key, {watchFor, watchFrom:Date.now()});
        status.textContent='已保存在本机';
        done();
      } catch { status.textContent='未保存，请检查浏览器存储。'; }
    });
    return form;
  }
  window.projectLibrary = {stages, waiting, ignored, updates, waitingForm, stageFields, stageLabel, pending};
  // Upgrade existing controls in place so saved state, copy and comparison handlers survive.
  function groupActions(box,bar,holder,save,select,label) {
    if (!bar.matches('.project-actions,.tech-actions') ||
        !box.matches('.view-card,.pair-item,.project-intro') || bar.classList.contains('action-row')) return;
    const start=bar.querySelector('a');
    if (!start) return;
    const menu=document.createElement('details');
    menu.className='action-menu';
    const summary=document.createElement('summary');
    summary.textContent='更多';
    summary.setAttribute('aria-label','更多操作 · '+label);
    const tools=document.createElement('div');
    tools.className='action-tools';
    tools.append(holder);
    for (const control of [...bar.children]) {
      if (control!==start) tools.append(control);
    }
    if (!tools.contains(save)) tools.append(save);
    menu.append(summary,tools);
    menu.addEventListener('keydown',event=>{
      if (event.key==='Escape') { menu.open=false;summary.focus(); }
    });
    const later = document.createElement('button');
    later.className='try-later';
    later.type='button';
    later.addEventListener('click',()=>{
      if (select.value) {
        menu.open=true;
        select.focus();
      } else {
        select.value=stages[0];
        select.dispatchEvent(new Event('change',{bubbles:true}));
        if (!select.value) menu.open=true;
      }
    });
    bar.classList.add('action-row');
    bar.append(later,menu);
    return later;
  }
  const switches = [];
  for (const save of document.querySelectorAll('.dev-bookmark[data-repo]')) {
    const key = 'developers/#saved:' + save.dataset.repo;
    const box = save.closest('article, .project-intro');
    if (!box) continue;
    const label = box.querySelector('.project-name,h2')?.textContent.trim() || save.dataset.repo;
    const holder = document.createElement('div');
    holder.className = 'project-stage';
    const select = document.createElement('select');
    select.setAttribute('aria-label', '使用状态 · '+label);
    select.title = '设置使用状态会加入本机收藏';
    select.add(new Option('使用状态',''));
    stages.forEach(name=>select.add(new Option(stageLabel(name),name)));
    const legacy = ['稍后阅读','准备尝试','已经验证'];
    const status = document.createElement('span');
    status.setAttribute('role', 'status');
    let hideStatus;
    const watch = document.createElement('div');
    watch.className = 'project-watch';
    holder.append(select,status);
    // Keep the dropdown by project actions, including cards whose bookmark is in the title.
    const bar = box.querySelector('.project-actions,.tech-actions,.dev-catalog-foot,.explore-acts') || save.parentElement;
    bar.append(holder);
    bar.after(watch);
    const later=groupActions(box,bar,holder,save,select,label);
    function refresh() {
      let enabled;
      try { enabled = saved(key); } catch { holder.hidden=true; watch.hidden=true; if (later) later.hidden=true; return; }
      const m = enabled ? metadata(key) : {};
      if (legacy.includes(m.stage) && ![...select.options].some(o=>o.value === m.stage)) {
        select.add(new Option(m.stage, m.stage));
      }
      select.value = m.stage || '';
      box.dataset.stage = select.value;
      if (later) {
        later.textContent=pending(select.value)?'待试中':select.value===ignored?'已暂停':stageLabel(select.value) || '想试';
        later.toggleAttribute('data-set',!!select.value);
        later.setAttribute('aria-label',(select.value?'更改状态 · '+select.value:'加入想试清单')+' · '+label);
      }
      if (!enabled) status.textContent = '';
      watch.hidden = m.stage !== waiting;
      if (watch.hidden) watch.replaceChildren();
      else if (!watch.contains(document.activeElement)) {
        watch.replaceChildren(waitingForm(key,label,()=>{},m.watchFor || ''));
      }
    }
    select.addEventListener('change', () => {
      const stage = select.value;
      try {
        const existed = saved(key);
        if (!existed && stage) setSaved(key, true);
        saveMeta(key,stageFields(stage, existed ? metadata(key) : {}));
        status.textContent = existed ? '已保存' : '已收藏';
        if (stage===ignored) status.textContent = '已暂停提醒';
        clearTimeout(hideStatus);
        hideStatus = setTimeout(()=>{ status.textContent = ''; },2300);
        refresh();
        if (stage === waiting) watch.querySelector('input')?.focus({preventScroll:true});
        window.dispatchEvent(new CustomEvent('brief:stage',{detail:key}));
      } catch { refresh(); status.textContent='未保存'; }
    });
    switches.push(refresh);
    refresh();
  }
  if (switches.length) {
    const sync = () => switches.forEach(refresh => refresh());
    window.addEventListener('brief:saves',sync);
    window.addEventListener('storage',event=>{
      if (!event.key || event.key.includes('developers/#saved:')) sync();
    });
    window.addEventListener('pageshow',sync);
  }
})();
