// Website addresses only live in the connected view. No URL cache or favicon service.
(() => {
  'use strict';
  const account=window.briefAccount;
  const get=id=>document.getElementById(id);
  const shelf=get('websites'),strip=get('web-strip');
  if (!shelf && !strip) return;
  const status=get('web-status');
  if (shelf) shelf.hidden=false;
  if (!account) {
    if (status) status.textContent='网站同步尚未配置。新闻与项目收藏可照常使用。';
    return;
  }
  const grid=(shelf || strip).querySelector('.web-grid,.web-shortcuts');
  const connect=get('web-connect'), disconnect=get('web-disconnect'), trust=get('web-trust');
  const retry=get('web-retry'),refresh=get('web-refresh'),backup=get('web-export'),form=get('web-add');
  const editor=get('web-editor'), fields=editor.querySelector('form'), feedback=editor.querySelector('[role=status]');
  const confirm=get('web-confirm'),library=get('web-library'),search=get('web-search'),icons=get('web-icons');
  const preferences=account.prefix+'icons';
  const errors={
    authorization:'GitHub 未完成授权，请重新连接。',
    owner:'这个 GitHub 账号没有查看收藏的权限。',
    repository:'请检查 GitHub App 对私有收藏仓库的读写权限。',
    session:'连接已过期，请重新连接 GitHub。',
    missing:'找不到收藏文件，请从私有仓库历史恢复。',
    damaged:'收藏文件格式异常，已停止写入。',
    full:'收藏文件已满，请先备份并整理。',
    invalid:'请检查网站名称、分组和网址。',
    duplicate:'已收藏这个网址，请修改链接。',
    conflict:'清单在其他设备上发生了变化，请刷新后再试。',
    limit:'GitHub 请求暂时受限，请稍后重试。',
    storage:'浏览器未允许会话存储，暂时无法连接。'
  };
  let group='', moving, editing, removing, retryAction, busy=false, generation=0, loaded=0;
  let showIcons=false;
  try { showIcons=localStorage.getItem(preferences)==='1'; } catch {}
  function element(tag,cls,label) {
    const el=document.createElement(tag);
    el.className=cls;
    if (label) el.textContent=label;
    return el;
  }
  function button(cls,label,text,click) {
    const el=element('button',cls,text);
    el.type='button';
    el.title=label;
    el.setAttribute('aria-label',label);
    el.onclick=click;
    return el;
  }
  function message(text,state='') {
    if (editor.open) feedback.textContent=text;
    if (status) {
      status.textContent=text;
      status.dataset.state=state;
    }
  }
  function setBusy(value) {
    busy=value;
    for (const root of [library,editor,refresh,backup,get('web-quick-add'),get('web-compact-add')]) {
      if (!root) continue;
      root.setAttribute('aria-busy',String(value));
      if (root.matches('button')) root.disabled=value;
      for (const el of root.querySelectorAll('button,input')) el.disabled=value;
    }
  }
  function clear() {
    generation++;
    moving=editing=removing=retryAction=null;
    group='';
    loaded=0;
    grid.replaceChildren();
    get('web-groups').replaceChildren();
    if (editor.open) editor.close();
    fields.reset();
    feedback.textContent='';
    setBusy(false);
    if (strip) strip.hidden=true;
    if (shelf) {
      shelf.classList.remove('web-populated');
      if (confirm.open) confirm.close();
      confirm.querySelector('p').textContent='';
      form.reset();
      search.value='';
      shelf.querySelector('.web-tabs').replaceChildren();
      get('web-count').textContent=get('web-help').textContent='';
      library.hidden=retry.hidden=disconnect.hidden=refresh.hidden=backup.hidden=true;
    }
  }
  function address(value) {
    const text=value.trim();
    if (!text || /[\u0000-\u001f\u007f\\]/.test(text)) throw new Error();
    const hasScheme=/^[a-z][\w+.-]*:/i.test(text) && !/^[\w.-]+:\d+(?:[/?#]|$)/.test(text);
    const url=new URL(hasScheme ? text : 'https://'+text);
    if (!['https:','http:'].includes(url.protocol) || url.username || url.password || url.href.length>4096) throw new Error();
    return url;
  }
  function siteLink(site) {
    const url=address(site.url);
    const host=url.hostname.replace(/^www\./,'');
    const link=element('a','web-link');
    link.href=url.href;
    link.target='_blank';
    link.rel='noopener noreferrer';
    link.title=site.name+' · '+url.href;
    const mark=element('span','web-icon',Array.from(site.name)[0].toUpperCase());
    mark.setAttribute('aria-hidden','true');
    mark.style.setProperty('--hue',String([...host].reduce((n,c)=>(n*31+c.charCodeAt(0))%360,0)));
    if (showIcons && url.protocol==='https:' && !url.port && /^[\w.-]+\.[a-z]{2,}$/i.test(host)
        && !/\.(?:internal|localhost|local|lan|home|test|invalid|arpa)$/i.test(host)) {
      const icon=element('img','');
      icon.alt='';
      icon.width=icon.height=24;
      icon.referrerPolicy='no-referrer';
      icon.loading='lazy';
      icon.decoding='async';
      icon.onload=()=>{ mark.classList.add('has-icon'); mark.replaceChildren(icon); };
      icon.onerror=()=>icon.remove();
      icon.src=new URL('/favicon.ico',url.origin).href;
      mark.append(icon);
    }
    const label=element('span','web-name');
    label.append(element('strong','',site.name));
    if (shelf) label.append(element('small','',(site.group ? site.group+' · ' : '')+
      (site.name===host ? (url.href===url.origin+'/'?'网站首页':url.pathname+url.search+url.hash) : host)));
    link.append(mark,label);
    return link;
  }
  const ordered=()=>[...(account.sites || [])].sort((a,b)=>Number(!!b.pinned)-Number(!!a.pinned));
  const peers=site=>ordered().filter(x=>!!x.pinned===!!site.pinned);
  function moveTo(site,target) {
    const list=peers(site), from=list.findIndex(s=>s.id===site.id);
    if (busy || from===target || from<0 || target<0 || target>=list.length) return;
    const before=list[target+(from<target ? 1 : 0)]?.id || null;
    sync({op:'move',id:site.id,before});
  }
  function openEditor(site) {
    editing=site;
    fields.reset();
    feedback.textContent='';
    get('web-edit-title').textContent=site ? '编辑网站' : '添加常用网站';
    fields.elements.address.value=site?.url || '';
    fields.elements.label.value=site?.name || '';
    fields.elements.category.value=site?.group || (!site && group.startsWith('g:') ? group.slice(2) : '');
    fields.elements.pinned.checked=site ? !!site.pinned : !!strip || group==='*';
    fields.querySelector('[data-remove]').hidden=!site;
    fields.querySelector('.web-move').hidden=!site || peers(site).length<2;
    if (site) {
      const list=peers(site);
      for (const control of fields.querySelectorAll('[data-step]')) {
        const delta=Number(control.dataset.step);
        control.disabled=!list[list.indexOf(site)+delta];
        control.onclick=()=>moveTo(site,list.indexOf(site)+delta);
      }
    }
    editor.showModal();
    fields.elements[site ? 'label':'address'].focus();
  }
  function tile(site) {
    const item=element('li','web-card');
    item.dataset.id=site.id;
    const handle=element('span','web-grip','⠿');
    handle.title='拖动调整同类网站的顺序';
    handle.setAttribute('aria-hidden','true');
    handle.draggable=true;
    handle.ondragstart=e=>{
      moving=site;
      e.dataTransfer.effectAllowed='move';
      e.dataTransfer.setData('text/plain',site.id);
      item.classList.add('moving');
    };
    handle.ondragend=()=>{
      moving=null;
      item.classList.remove('moving');
      grid.querySelectorAll('.drop-here').forEach(el=>el.classList.remove('drop-here'));
    };
    item.ondragover=e=>{
      if (!moving || !!moving.pinned!==!!site.pinned || moving.id===site.id) return;
      e.preventDefault();
      item.classList.add('drop-here');
    };
    item.ondragleave=e=>{if (!item.contains(e.relatedTarget)) item.classList.remove('drop-here');};
    item.ondrop=e=>{
      e.preventDefault();
      item.classList.remove('drop-here');
      if (moving) moveTo(moving,peers(moving).indexOf(site));
    };
    const pin=button('web-pin',(site.pinned?'取消固定 ':'固定到首页 ')+site.name,site.pinned?'★':'☆',
      ()=>sync({op:'pin',id:site.id,pinned:!site.pinned}));
    pin.setAttribute('aria-pressed',String(!!site.pinned));
    const edit=button('web-more','编辑 '+site.name,'•••',()=>openEditor(site));
    item.append(handle,siteLink(site),pin,edit);
    return item;
  }
  function display() {
    const sites=ordered();
    const labels=[...new Set(sites.map(s=>s.group).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'zh'));
    get('web-groups').replaceChildren(...labels.map(name=>new Option(name,name)));
    if (strip) {
      grid.replaceChildren(...sites.slice(0,6).map(siteLink));
      if (!sites.length) grid.append(element('span','minor','添加常用网站，随时打开'));
      strip.hidden=false;
      return;
    }
    const subsets=[['','全部',sites],['*','已固定',sites.filter(s=>s.pinned)],
      ...labels.map(name=>['g:'+name,name,sites.filter(s=>s.group===name)]),['-','未分组',sites.filter(s=>!s.group)]]
      .filter(([id,,items])=>!id || items.length);
    if (!subsets.some(([id])=>id===group)) group='';
    const tabs=shelf.querySelector('.web-tabs');
    tabs.replaceChildren(...subsets.map(([id,title,items])=>{
      const el=button('web-tab',title,title+' '+items.length,()=>{
        group=id;
        display();
        tabs.querySelector('[aria-pressed=true]').focus({preventScroll:true});
      });
      el.removeAttribute('aria-label');
      el.setAttribute('aria-pressed',String(group===id));
      return el;
    }));
    tabs.hidden=subsets.length<2;
    const query=search.value.toLowerCase().trim();
    const matches=subsets.find(([id])=>id===group)[2].filter(s=>[s.name,s.url,s.group].join(' ').toLowerCase().includes(query));
    grid.replaceChildren(...matches.map(tile));
    get('web-count').textContent=sites.length ? String(sites.length) : '';
    shelf.classList.toggle('web-populated',sites.length>0);
    get('web-filters').hidden=backup.hidden=!sites.length;
    get('web-help').textContent=!sites.length ? '添加后，网站会出现在首页常用栏。' :
      !matches.length ? '没有匹配的网站，换个关键词或切换分组。' :
      '星标网站优先出现在首页。拖动左侧手柄，或点「•••」编辑和排序。';
    library.hidden=refresh.hidden=false;
    if (group==='' || group==='-') form.elements.category.placeholder='分组（选填）';
    else form.elements.category.placeholder=group.startsWith('g:') ? group.slice(2) : '分组（选填）';
  }
  function connected() {
    const label=account.remembered ? '此设备保持连接至 '+new Date(account.until+28800000).toISOString().slice(0,10) :
      account.error==='temporary' ? '此设备无法保持连接，仅当前标签页有效' : '仅当前标签页有效';
    return '已同步至 GitHub · '+label;
  }
  async function sync(change) {
    if (busy || !account.active) return;
    const check=generation;
    setBusy(true);
    if (retry) retry.hidden=true;
    message(change ? '正在保存…' : '正在读取网站收藏…');
    try {
      if (!change) {
        await account.websites(true);
        if (check===generation) message(connected(),'ok');
      } else {
        const result=await account.request('/bookmarks',change);
        if (check!==generation) return;
        const duplicate=result.unchanged && change.op==='add';
        if (!duplicate && change.op==='add') {
          form?.reset();
          if (search) search.value='';
          group='';
        }
        if (editor.open && !duplicate) editor.close();
        account.setSites(result.sites);
        message(duplicate ? '已收藏这个网址。' : connected(),duplicate?'':'ok');
        try { localStorage.setItem(account.prefix+'updated',crypto.randomUUID()); } catch {}
        if (shelf && !duplicate) {
          const card=grid.querySelector('[data-id="'+change.id+'"]');
          const target=card?.querySelector(change.op==='pin'?'.web-pin':'.web-more');
          setTimeout(()=>target?.focus({preventScroll:true}),0);
        }
      }
      loaded=Date.now();
      retryAction=null;
    } catch (error) {
      if (check!==generation) return;
      retryAction=change;
      if (retry) retry.hidden=!!editor.open || ['conflict','duplicate'].includes(error.message);
      message(errors[error.message] || (change?'保存尚未确认，请重试。':'未能读取收藏，请重试。'),'error');
    } finally { if (check===generation) setBusy(false); }
  }
  function submit(e) {
    e.preventDefault();
    if (busy) return;
    const input=e.currentTarget.elements;
    try {
      const url=address(input.address.value);
      const name=input.label.value.trim() || url.hostname.replace(/^www\./,'').slice(0,120);
      const category=input.category.value.trim() || (e.currentTarget===form && group.startsWith('g:') ? group.slice(2) : '');
      const original=e.currentTarget===form ? null : editing;
      sync({op:original?'edit':'add',previous:original || undefined,id:original?.id || crypto.randomUUID(),
        url:url.href,name,group:category,pinned:input.pinned?.checked ?? group==='*'});
    } catch {
      if (editor.open) feedback.textContent='请填写有效的 HTTP 或 HTTPS 网址。';
      else message('请填写有效的 HTTP 或 HTTPS 网址。','error');
      input.address.focus();
    }
  }
  function start() {
    clear();
    if (shelf) {
      trust.hidden=account.active || !account.canRemember();
      connect.hidden=account.active;
      disconnect.hidden=!account.active;
      if (!account.active) {
        message(errors[account.error] || (account.error?'连接未完成，请重试。':'连接 GitHub，在电脑和手机上使用同一份网站收藏。'),account.error?'error':'');
        retry.hidden=!account.error || !!errors[account.error];
      }
    }
    if (account.active) sync();
  }
  fields.onsubmit=submit;
  editor.querySelector('[data-close]').onclick=()=>editor.close();
  editor.onclose=()=>{ fields.reset(); feedback.textContent=''; editing=null; };
  editor.oncancel=e=>{if (busy) e.preventDefault();};
  if (strip) get('web-quick-add').onclick=()=>openEditor(null);
  if (shelf) {
    connect.onclick=async()=>{
      try { await account.connect(!trust.hidden && trust.querySelector('input').checked); }
      catch { message(errors.storage,'error'); }
    };
    disconnect.onclick=async()=>{
      try { await account.disconnect(); }
      catch { if (!account.active) message('已在此浏览器断开，未能确认远端授权失效。'); }
    };
    get('web-compact-add').onclick=()=>openEditor(null);
    form.onsubmit=submit;
    form.oninput=()=>{ retryAction=null; retry.hidden=true; };
    search.oninput=display;
    icons.checked=showIcons;
    icons.onchange=()=>{
      showIcons=icons.checked;
      try { localStorage.setItem(preferences,showIcons?'1':'0'); } catch {}
      display();
    };
    backup.onclick=()=>{
      const blob=new Blob([JSON.stringify({version:1,sites:ordered()},null,2)],{type:'application/json'});
      const url=URL.createObjectURL(blob);
      const a=element('a','');
      a.href=url; a.download='我的网站-'+new Date().toISOString().slice(0,10)+'.json';
      a.click();
      setTimeout(()=>URL.revokeObjectURL(url),30000);
    };
    fields.querySelector('[data-remove]').onclick=()=>{
      removing=editing;
      editor.close();
      confirm.returnValue='';
      confirm.querySelector('p').textContent='从所有设备的清单中移除「'+removing.name+'」。';
      confirm.showModal();
    };
    confirm.onclose=()=>{
      if (removing && confirm.returnValue==='remove') sync({op:'remove',id:removing.id});
      removing=null;
      confirm.querySelector('p').textContent='';
    };
    retry.onclick=()=>account.active ? sync(retryAction) : account.retry();
    refresh.onclick=()=>sync();
  }
  window.addEventListener('brief:sites',e=>{ if (e.detail) display(); else clear(); });
  window.addEventListener('brief:account',start);
  // The deferred account script may have completed before this script ran.
  let started=false;
  window.addEventListener('brief:account',()=>{started=true;},{once:true});
  account.ready.then(()=>{if (!started) start();});
  document.addEventListener('visibilitychange',()=>{
    if (!document.hidden && account.active && Date.now()-loaded>60000 && !editor.open && !confirm?.open) sync();
  });
})();
