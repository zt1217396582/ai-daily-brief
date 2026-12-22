// Resolve results locally. A query can contain a private note or URL, so don't
// put it in location/history, or pass it to the public archive.
(() => {
  const store=window.briefStore, trigger=document.querySelector('.nav-tools a[aria-label="往期搜索"]');
  if (!store || !trigger || window.briefIndex) return;
  let pending;
  const {home}=store;
  window.briefIndex=()=>pending ||= fetch(document.querySelector('[data-reader]')?.dataset.reader ||
    new URL('reader-index.json',home),{referrerPolicy:'no-referrer'}).then(response=>{
      if (!response.ok) throw new Error();
      return response.json();
    }).catch(error=>{pending=null;throw error;});
  if (!window.HTMLDialogElement?.prototype.showModal) return;
  const dialog=document.createElement('dialog');
  dialog.className='quick-find reader-dialog';
  dialog.setAttribute('aria-label','站内快搜');
  dialog.innerHTML='<header><input type="search" autocomplete="off" aria-label="搜索网站、新闻、项目和笔记" '+
    'placeholder="搜索网站、新闻、项目和笔记" aria-autocomplete="list" aria-controls="quick-results" spellcheck="false" autofocus>'+
    '<button type="button" class="reader-close" aria-label="关闭搜索">×</button></header>'+
    '<div class="quick-tabs" role="group" aria-label="搜索范围"></div>'+
    '<div id="quick-results"></div><footer><span role="status"></span><a>往期高级搜索 →</a></footer>';
  const tabs=dialog.querySelector('.quick-tabs'),box=dialog.querySelector('input'),results=dialog.querySelector('#quick-results');
  const status=dialog.querySelector('[role=status]');
  dialog.querySelector('footer a').href=trigger.href;
  dialog.querySelector('.reader-close').onclick=()=>dialog.close();
  trigger.title='站内快搜 · Ctrl / ⌘ K';
  trigger.setAttribute('aria-label','站内快搜，Ctrl 或 Command 加 K');
  trigger.setAttribute('aria-keyshortcuts','Control+k Meta+k');
  trigger.setAttribute('aria-haspopup','dialog');
  trigger.querySelector('span').textContent='搜索';
  document.body.append(dialog);
  const shortcuts=[['网站','saved/#websites','我的网站'],['收藏','saved/','新闻与项目收藏'],
    ['项目','saved/?scope=try#library-controls','想试清单'],['项目','saved/?scope=active#library-controls','使用中的工具'],
    ['关注','following/','关注更新'],['周报','following/#my-week','我的技术周报'],
    ['项目','developers/radar/','技术雷达'],['补读','catchup/','跨日补读']];
  const account=window.briefAccount;
  const norm=value=>String(value || '').normalize('NFKC').toLowerCase().trim();
  let scope='全部',selected=-1,rows=[],loading=false,failed=false,webError=false,webLoading=false;
  const make=(tag,label,cls='')=>{
    const el=document.createElement(tag);
    el.textContent=label;
    el.className=cls;
    return el;
  };
  function select(n,scroll=true) {
    const links=results.querySelectorAll('a');
    if (!links.length) { box.removeAttribute('aria-activedescendant'); return; }
    selected=(n+links.length)%links.length;
    links.forEach((a,i)=>a.classList.toggle('chosen',i===selected));
    const choice=links[selected];
    box.setAttribute('aria-activedescendant',choice.id);
    if (scroll) choice.scrollIntoView({block:'nearest'});
  }
  function render() {
    if (!dialog.open) return;
    const query=norm(box.value), terms=query.split(/\s+/).filter(Boolean);
    const candidates=[];
    function add(row,extra='',boost=0) {
      if (scope!=='全部' && scope!==row.kind && !(scope==='收藏' && row.saved)) return;
      const title=norm(row.title),content=title+' '+norm(extra);
      if (!terms.every(term=>content.includes(term))) return;
      const score=boost+(title===query?100:title.startsWith(query)?65:title.includes(query)?40:0);
      candidates.push({...row,score});
    }
    for (const site of account?.sites || []) {
      try {
        const url=new URL(site.url);
        if (['https:','http:'].includes(url.protocol) && !url.username && !url.password)
          add({kind:'网站',title:site.name,url:url.href,info:[site.group,url.hostname].filter(Boolean).join(' · ')},
            site.url+' '+(site.group || ''),site.pinned ? 26 : 18);
      } catch {}
    }
    if (scope==='全部' && !query) {
      for (const [kind,url,title] of shortcuts) add({kind,url,title,info:'快捷入口'},'',19);
    } else {
      for (const row of rows) add(row,row.search,row.saved ? 9 : 0);
    }
    if (scope==='网站' && !account?.active)
      add({kind:'网站',title:'连接 GitHub',url:'saved/#websites',info:'打开我的网站'},query);
    candidates.sort((a,b)=>b.score-a.score || (b.day || '').localeCompare(a.day || ''));
    const items=candidates.slice(0,60).map((row,i)=>{
      const a=make('a','');
      a.id='quick-result-'+i;
      a.href=new URL(row.url,home).href;
      if (row.url.startsWith('http')) {
        a.target='_blank'; a.rel='noopener noreferrer';
        a.onclick=()=>dialog.close();
      }
      const title=make('strong',row.title);
      const body=make('span','');
      body.append(title,make('small',row.info));
      const mark=make('span',row.kind,'quick-kind');
      mark.dataset.kind=row.kind;
      a.append(mark,body,make('span',a.target ? '↗' : '→'));
      return a;
    });
    results.replaceChildren(...items);
    if (!items.length) results.append(make('p',loading || webLoading ? '正在读取…' :
      failed ? '归档暂时无法读取，请稍后重试。' : '没有匹配结果，试试更短的关键词或切换范围。'));
    results.scrollTop=0;
    status.textContent=webError ? '网站暂未载入' : failed ? '归档暂时不可用' :
      candidates.length>60 ? '显示前 60 条，请细化关键词' : (query ? candidates.length+' 条结果' : '↑ ↓ 选择　回车打开');
    for (const btn of tabs.children) btn.setAttribute('aria-pressed',String(btn.textContent===scope));
    select(0,false);
  }
  function collect(data) {
    if (!dialog.open) return;
    rows=[];
    for (const [key,r] of Object.entries(data.rows)) {
      if (!['项目','报道'].includes(r.kind) && !r.practice && !r.flash) continue;
      let saved=false,meta={};
      try { saved=store.saved(key); if (saved) meta=store.metadata(key); } catch {}
      const info=[r.day,saved?'已收藏':'',meta.tags,meta.stage].filter(Boolean).join(' · ');
      const search=[r.summary,r.impact,r.original,r.tags,meta.tags,meta.note,meta.watchFor,meta.stage,
        ...(r.jobs || []).map(j=>data.jobs?.[j]),...r.topics.map(t=>data.interests[t])].join(' ');
      rows.push({kind:r.repoId?'项目':r.flash || r.practice?'补读':'新闻',title:r.title,day:r.day,url:r.url,info,search,saved});
    }
  }
  function open() {
    if (document.querySelector('dialog[open]')) return;
    scope='全部'; box.value=''; failed=webError=false;
    dialog.showModal();
    box.focus();
    loading=true;
    window.briefIndex().then(collect).catch(()=>{failed=true;}).finally(()=>{loading=false;render();});
    if (account?.active && !account.sites) {
      webLoading=true;
      account.websites().catch(()=>{webError=true;}).finally(()=>{webLoading=false;render();});
    }
    render();
  }
  for (const label of ['全部',...(account?['网站']:[]),'新闻','项目','补读','收藏']) {
    const btn=make('button',label);
    btn.type='button';
    btn.onclick=()=>{scope=label;render();box.focus();};
    tabs.append(btn);
  }
  box.oninput=render;
  box.onkeydown=e=>{
    if (e.isComposing) return;
    if (['ArrowUp','ArrowDown'].includes(e.key)) {
      e.preventDefault();
      select(selected+(e.key==='ArrowUp'?-1:1));
    } else if (e.key==='Enter') {
      e.preventDefault();
      results.querySelector('.chosen')?.click();
    } else if (e.key==='Escape') { e.preventDefault(); dialog.close(); }
  };
  trigger.addEventListener('click',e=>{
    if (!e.ctrlKey && !e.shiftKey && !e.metaKey && !e.altKey && e.button===0) {e.preventDefault();open();}
  });
  window.addEventListener('keydown',e=>{
    if (!e.defaultPrevented && !e.isComposing && !e.altKey && !e.shiftKey && (e.metaKey || e.ctrlKey) && e.key.toLowerCase()==='k') {
      e.preventDefault();
      if (dialog.open) dialog.close(); else open();
    }
  });
  function clear() {
    if (dialog.open) dialog.close();
    rows=[]; results.replaceChildren(); box.value='';
  }
  dialog.onclose=clear;
  dialog.onclick=e=>{if (e.target===dialog) dialog.close();};
  window.addEventListener('brief:sites',e=>{if (e.detail) render(); else if (dialog.open) clear();});
  window.addEventListener('pagehide',clear);
})();
