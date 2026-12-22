// All matching uses the public index and local preferences. Optional, explicit
// GitHub checks use anonymous public requests and never receive the app token.
(() => {
  const store=window.briefStore;
  if (!store || window.briefWatch) return;
  const home=store.home, prefsKey=home+'#interests', seenKey=home+'#watch-seen';
  const norm=s=>String(s || '').normalize('NFKC').toLowerCase().trim();
  const repository='GitHub 仓库', word='关键词';
  const names=['OpenAI','Anthropic','Google','Microsoft','NVIDIA','Meta','DeepSeek','阿里巴巴','字节跳动'];
  const aliases=[['Google','谷歌'],['NVIDIA','英伟达'],['微软','Microsoft'],['苹果','Apple'],['英特尔','Intel'],['字节跳动','ByteDance']];
  function slug(value) {
    const name=value.trim().replace(/^https:\/\/github\.com\//i,'').replace(/\/$/,'').replace(/\.git$/i,'');
    return /^[a-z\d][a-z\d-]{0,38}\/[\w.-]{1,100}$/i.test(name) && !['.','..'].includes(name.split('/')[1]) ? name : '';
  }
  const targets=options=>[...(options.words || []).map(name=>({name,kind:word})),
    ...(Array.isArray(options.targets)?options.targets:[])];
  const same=(a,b)=>a.kind===b.kind && ((a.id && b.id && String(a.id)===String(b.id)) || norm(a.name)===norm(b.name));
  function change(options,item,add) {
    if (item.kind===word) {
      options.words=(options.words || []).filter(name=>norm(name)!==norm(item.name));
      if (add) options.words.push(item.name);
    } else {
      options.targets=(options.targets || []).filter(t=>!same(t,item));
      if (add) options.targets.push(item);
    }
  }
  function contains(text,pattern) {
    const token=/[a-z0-9_]/;
    if (!pattern) return false;
    for (let pos=text.indexOf(pattern);pos>=0;pos=text.indexOf(pattern,pos+1)) {
      if (token.test(pattern[0]) && token.test(text[pos-1] || '')) continue;
      if (/[a-z_]/.test(pattern.at(-1)) && /[a-z_]/.test(text[pos+pattern.length] || '')) continue;
      if (/\d/.test(pattern.at(-1)) && /\d/.test(text[pos+pattern.length] || '')) continue;
      return true;
    }
    return false;
  }
  function matches(item,row) {
    if (item.kind===repository)
      return row.repoId ? (item.id ? String(item.id)===String(row.repoId) : norm(row.title)===norm(item.name))
        : contains(row.text,norm(item.name));
    const variants=item.kind==='公司' && aliases.find(group=>group.some(s=>norm(s)===norm(item.name)));
    const text=row.repoId && item.kind!==word ? norm([row.title,row.summary].join(' ')) : row.text;
    return (variants || [item.name]).some(term=>contains(text,norm(term)));
  }
  function releaseMatch(item,row,release) {
    if (item.kind===repository) return matches(item,row);
    return matches(item,{text:norm([release.label,release.text,release.evidence].join(' '))});
  }
  function read() {
    try { return JSON.parse(localStorage.getItem(prefsKey)) || {}; } catch { return {}; }
  }
  const controls=[...document.querySelectorAll('button[data-owner-repo]')];
  function updateButtons() {
    const items=targets(read());
    for (const btn of controls) {
      const target={kind:repository,name:slug(btn.dataset.ownerRepo),id:btn.dataset.projectId};
      if (!target.name) continue;
      const on=items.some(item=>same(item,target));
      btn.textContent=on?'已关注版本':'关注版本';
      btn.setAttribute('aria-pressed',String(on));
      btn.setAttribute('aria-label',(on?'取消关注版本 ':'关注版本 ')+target.name);
      btn.hidden=false;
      btn.onclick=()=>{
        try {
          const current=read();
          change(current,target,!on);
          localStorage.setItem(prefsKey,JSON.stringify(current));
          window.dispatchEvent(new Event('brief:preferences-edit'));
          window.dispatchEvent(new Event('brief:tracks'));
          updateButtons();
        } catch {btn.textContent='本机未保存';}
      };
    }
  }
  if (controls.length) {
    updateButtons();
    window.addEventListener('storage',e=>{if (!e.key || e.key===prefsKey) updateButtons();});
    window.addEventListener('pageshow',updateButtons);
  }
  const idFor=row=>[row.key,row.day,row.url].join('|');
  function seen() {
    try { return new Set(JSON.parse(localStorage.getItem(seenKey)) || []); }
    catch {return new Set();}
  }
  function mark(rows) {
    const state=seen();
    for (const row of rows) state.add(idFor(row));
    try {localStorage.setItem(seenKey,JSON.stringify([...state].slice(-600)));return true;}
    catch {return false;}
  }
  function mount({all,button,link,node,message,options,save,refresh}) {
    const panel=document.getElementById('my-tracks');
    if (!panel) return;
    panel.hidden=false;
    const form=panel.querySelector('form'), kind=form.elements.kind, input=form.elements.term;
    const tags=panel.querySelector('.watch-tags'),samples=panel.querySelector('.watch-samples');
    const github=panel.querySelector('#watch-github'), repos=panel.querySelector('.watch-repos');
    const versions=panel.querySelector('.watch-versions');
    const list=document.getElementById('track-options');
    const manage=panel.querySelector('[data-manage-tracks]');
    let compact=targets(options()).length>0 && location.hash!=='#my-tracks';
    function toggleSettings() {
      panel.classList.toggle('compact-tracks',compact);
      manage.textContent=compact?'＋ 管理关注':'收起设置';
      manage.setAttribute('aria-expanded',String(!compact));
      form.hidden=compact;
      samples.hidden=compact;
    }
    manage.onclick=()=>{
      compact=!compact;
      toggleSettings();
      if (!compact) input.focus({preventScroll:true});
    };
    window.addEventListener('hashchange',()=>{
      if (location.hash==='#my-tracks') {compact=false;toggleSettings();}
    });
    const follow=document.querySelector('.watch-panel');
    const toggle=follow.querySelector('[data-watch-new]'), more=follow.querySelector('[data-watch-more]');
    const markPage=follow.querySelector('[data-watch-seen]'), ul=follow.querySelector('ul');
    const catalogs=all.filter(r=>r.repoId).sort((a,b)=>b.day.localeCompare(a.day));
    let selection='',newOnly=false,page=[],request;
    const map={
      [word]:['例如 Claude Code、Godot 或 vLLM',['Claude Code','vLLM','Godot','WebGPU','MCP']],
      [repository]:['owner/repo 或完整 GitHub 仓库地址',catalogs.map(row=>row.title)],
      '模型':['例如 DeepSeek、Gemini 或 Qwen',['DeepSeek','Gemini','Qwen','Lyria','Claude']],
      '公司':['例如 OpenAI、英伟达或 Anthropic',names]
    };
    function suggest() {
      const [tip,values]=map[kind.value];
      input.placeholder=tip;
      input.maxLength=kind.value===repository?180:60;
      list.replaceChildren(...values.map(v=>new Option(v,v)));
      const items=targets(options());
      const examples=values.filter(v=>!items.some(t=>norm(t.name)===norm(v))).slice(0,3);
      samples.replaceChildren();
      if (examples.length) {
        samples.append(node('span','快捷添加'));
        for (const term of examples) samples.append(button('＋ '+term,()=>add(term,kind.value)));
      }
    }
    function add(value,type) {
      value=value.trim();
      if (type===word && /^https:\/\/github\.com\//i.test(value)) type=repository;
      if (type===repository) {
        value=slug(value);
        if (!value) return message('请填写 owner/repo 或 GitHub 仓库首页链接。');
      }
      if (!value || (type!==repository && value.length>60)) return message('请输入 1–60 个字符。');
      const target={name:value,kind:type};
      const repo=type===repository && catalogs.find(r=>norm(r.title)===norm(value));
      if (repo) target.id=repo.repoId;
      const current=options();
      if (targets(current).some(item=>same(item,target))) return message('已经关注「'+value+'」。');
      change(current,target,true);
      input.value='';
      selection='';
      newOnly=false;
      save('已关注「'+value+'」'+(type===repository && !repo ? '。本站暂无收录，可在下方直接核对公开版本。':'。'));
    }
    form.onsubmit=e=>{e.preventDefault();add(input.value,kind.value);};
    kind.onchange=()=>{suggest();input.focus();};
    panel.querySelector('header a').onclick=()=>{ document.getElementById('preferences').open=true; };
    async function checkRepo(name) {
      if (!slug(name)) return;
      request?.abort();
      const controller=request=new AbortController();
      versions.textContent='正在核对 '+name+'…';
      try {
        const response=await fetch('https://api.github.com/repos/'+slug(name)+'/releases?per_page=5',{
          credentials:'omit',referrerPolicy:'no-referrer',redirect:'error',
          signal:AbortSignal.any([controller.signal,AbortSignal.timeout(12000)])
        });
        if (!response.ok) throw new Error();
        const data=await response.json();
        if (controller!==request) return;
        const releases=data.filter(r=>!r.draft && r.tag_name && Number.isFinite(Date.parse(r.published_at)));
        versions.replaceChildren(node('strong',name+' · '+(releases.length?'GitHub 公开版本':'暂无公开版本')));
        for (const r of releases) {
          const url=new URL(r.html_url);
          if (url.origin!=='https://github.com' || !norm(url.pathname).startsWith('/'+norm(name)+'/releases/')) continue;
          const anchor=link(url.href,store.today(Date.parse(r.published_at))+' · '+(r.prerelease?'预览版':'正式版')+' · '+r.tag_name+' ↗');
          anchor.referrerPolicy='no-referrer';
          versions.append(anchor);
        }
      } catch { if (controller===request) versions.textContent='未能查询该公开仓库。请核对名称或稍后重试，已收录的内容仍可浏览。'; }
    }
    toggle.onclick=()=>{newOnly=!newOnly;ul.dataset.limit=10;refresh();};
    markPage.onclick=()=>{
      if (!mark(page)) return message('无法在本机保存已看状态。');
      message('已标记本页关注更新，不改变早报阅读进度。');
      refresh();
    };
    more.onclick=()=>{ul.dataset.limit=Number(ul.dataset.limit)+10; refresh();};
    function controls(items) {
      if (!items.length) compact=false;
      manage.hidden=!items.length;
      toggleSettings();
      const reposOnly=items.filter(t=>t.kind===repository && slug(t.name));
      const identity=item=>item.kind+'|'+item.name;
      if (!items.some(t=>identity(t)===selection)) selection='';
      tags.replaceChildren();
      for (const target of items) {
        const chosen=identity(target)===selection;
        const chip=node('div','','watch-chip');
        const item=button((target.kind===repository?'仓库':target.kind)+' · '+target.name,()=>{
          selection=chosen ? '' : identity(target);ul.dataset.limit=10;refresh();
          [...tags.querySelectorAll('[aria-pressed]')].find(btn=>btn.textContent===item.textContent)?.focus({preventScroll:true});
        });
        item.setAttribute('aria-pressed',String(chosen));
        chip.append(item,button('×',()=>{
          change(options(),target,false);
          request?.abort();request=null;
          versions.replaceChildren();
          save('已取消关注「'+target.name+'」。');
          input.focus();
        },'取消关注 '+target.name));
        tags.append(chip);
      }
      github.hidden=!reposOnly.length;
      repos.replaceChildren(...reposOnly.map(t=>button(t.name,()=>checkRepo(t.name))));
      suggest();
    }
    function feed(rows,state) {
      const visible=selection ? rows.filter(r=>r.tracks?.some(t=>t.kind+'|'+t.name===selection)) : rows;
      const unread=visible.filter(r=>!state.has(idFor(r)));
      const shown=newOnly ? unread : visible;
      const amount=Number(ul.dataset.limit);
      page=shown.slice(0,amount);
      follow.querySelector('[data-watch-totals]').textContent=(selection?'筛选中 · ':'')+visible.length+' 条更新 · '+unread.length+' 条未看';
      toggle.setAttribute('aria-pressed',String(newOnly));
      toggle.textContent=newOnly?'显示全部':'只看未读';
      markPage.disabled=!page.some(row=>!state.has(idFor(row)));
      more.hidden=shown.length<=amount;
      more.textContent='查看更多 · 还有 '+Math.max(0,shown.length-amount)+' 条';
      return shown;
    }
    return {controls,feed,empty:()=>newOnly?'当前范围已看完。':
      '近两周没有匹配的收录。可换个关注词，或直接核对 GitHub 公开版本。'};
  }
  function activeRows(all,items,cutoff,current,hidden) {
    const rows=[];
    for (const row of all) {
      if (row.proof===0 || hidden.includes(row.key) || row.topics.some(t=>current(t)==='mute')) continue;
      const covered=new Set();
      for (const r of row.watch || []) {
        if (Date.parse(r.at.slice(0,10))<cutoff) continue;
        const matched=items.filter(t=>releaseMatch(t,row,r));
        if (!matched.length) continue;
        matched.forEach(t=>covered.add(t));
        rows.push({...row,day:r.at.slice(0,10),url:r.url,update:true,tracks:matched,
          title:row.title+' · '+r.label,summary:r.text,
          reason:matched[0].kind===repository?'关注仓库':'版本提及 · '+matched[0].name});
      }
      const tracks=items.filter(t=>!covered.has(t) && matches(t,row));
      if (tracks.length && Date.parse(row.day)>=cutoff) {
        rows.push({...row,tracks,reason:tracks[0].kind+' · '+tracks[0].name});
      }
    }
    return rows;
  }
  window.briefWatch={targets,matches,releaseMatch,idFor,seen,mark,mount,activeRows};
})();
