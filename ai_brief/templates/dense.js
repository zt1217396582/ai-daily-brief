// Home-only view. Keep the server-rendered edition intact, including its anchor targets.
(() => {
  const root = document.documentElement;
  const reader = document.getElementById('dense-reader');
  const toggle = document.getElementById('home-view');
  const store = window.briefStore, news = window.briefReading, projects = window.projectProgress;
  if (!reader || !toggle || !store || !news || !projects || !window.briefIndex) return;
  const find = (selector, parent=reader) => parent.querySelector(selector);
  const list = find('.dense-list'), pane = find('.dense-pane'), range = find('select');
  const toolbar = find('.dense-toolbar'), tabs = [...toolbar.querySelectorAll('button[data-feed]')];
  const unread = find('.dense-unread'), empty = find('.dense-empty');
  const notice = document.getElementById('dense-notice');
  const mobile = matchMedia('(max-width: 760px)');
  const pref = store.home + '#home-view';
  const newest = [reader.dataset.news, reader.dataset.projects].sort().pop();
  const short = day => day.slice(5).replace('-', '.');
  const template = name => document.getElementById('dense-'+name).content.firstElementChild.cloneNode(true);
  const itemNodes = new Map(), failedImages = new Set();
  let items, pool, exposure, visible = [], current, open = false, loading = false, activePhotoMode;
  let scope = 'all', onlyUnread = true, keepOpen;
  const groups=new Map(), groupNames={lead:'优先阅读',follow:'关注更新',trial:'值得尝试',other:'其他动态'};
  const positions = {classic:0, dense:0};
  const tools=window.installDenseTools({reader,toolbar,mobile,store,advance});
  const resume=find('.dense-resume'),lastKey=store.home+'#inbox-position';
  let bookmarkKey='';
  try {bookmarkKey=localStorage.getItem(lastKey)||'';} catch {}

  const bar=find('.resume-bar');
  const queueBar=find('.resume-queue');
  let resumed=null;
  function restoreQueue(point) {
    resumed=null;
    if (point?.scope==='saved' || !Array.isArray(point?.queue) || !point.queue.includes(point.key)) return;
    const available=new Set(pool.map(r=>r.key));
    const keys=[...new Set(point.queue.filter(k=>available.has(k)))];
    if (!keys.includes(point.key)) return;
    resumed={keys,range:point.range};
    if (point.range==='since') range.querySelector('[value=since]').disabled=false;
  }
  function leaveQueue() {
    if (!resumed) return;
    resumed=null;
    fillList();
  }
  const panels={start:'h2',update:'.version-delta',links:'.dense-links',impact:'.dense-impact',
    media:'.dense-media figure',limits:'details.dense-limits'};
  let cloud, editionKeys=[], localAt=0, dismissed=0, tracking, positionTimer;
  try {
    localAt=Number(localStorage.getItem(lastKey+'-at'))||0;
    dismissed=Number(localStorage.getItem(lastKey+'-dismissed'))||0;
  } catch {}
  function offerResume() {
    const checkpoint=window.briefResume?.latest();
    const [,value,at]=checkpoint||[];
    try {localAt=Math.max(localAt,Number(localStorage.getItem(lastKey+'-at'))||0);} catch {}
    cloud=at>Math.max(localAt,dismissed) && pool?.some(r=>r.key===value.key) &&
      !(value.device==='recent' && bookmarkKey===value.key) ? value : null;
    bar.hidden=!cloud;
    if (cloud) {
      const row=pool.find(r=>r.key===cloud.key);
      const from=cloud.device==='recent'?'最近已读':cloud.device==='phone'?'手机':'电脑';
      find('b',bar).textContent=from+' · '+new Date(at).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
      find('span',bar).textContent=(cloud.range==='since' && cloud.queue?'离开期间 · ':'')+(row.caption?.[0]||row.title);
      if (cloud.baseline.length && range.value!=='since') {
        const prior=new Set(cloud.baseline);
        for (const r of pool) r.fresh=!prior.has(r.repoId?'repo-'+r.repoId+'@'+(r.readAt||r.day):r.key);
        for (const r of items) r.fresh=!prior.has(r.repoId?'repo-'+r.repoId+'@'+(r.readAt||r.day):r.key);
        const option=range.querySelector('[value=since]');
        option.disabled=false;
        option.title='与上次跨设备阅读时的收件箱对比';
        option.textContent='离开期间 · '+pool.filter(r=>r.fresh&&!read(r)&&!r.bundled).length+' 未读';
      }
    }
    const previous=pool?.find(row=>row.key===bookmarkKey);
    resume.hidden=!!cloud || !previous || current?.key===bookmarkKey;
    if (!previous) return;
    resume.title='继续读 · '+previous.title;
    resume.setAttribute('aria-label',resume.title);
  }
  function dismissResume() {
    dismissed=window.briefResume?.latest()?.[2]||0;
    try {localStorage.setItem(lastKey+'-dismissed',String(dismissed));} catch {}
    offerResume();
  }
  function resumeReading(entry) {
    const point=entry?.[1] || cloud || window.briefHandoff?.recent().find(r=>r[1].key===bookmarkKey)?.[1];
    const previous=pool?.find(r=>r.key===(point?.key||bookmarkKey));
    if (!previous) return;
    if (point) {
      bookmarkKey=point.key;
      localAt=Math.max(localAt,entry?.[2] ?? (point===cloud ? window.briefResume?.latest()?.[2] : 0) ?? 0);
      try {localStorage.setItem(lastKey,bookmarkKey);localStorage.setItem(lastKey+'-at',String(localAt));} catch {}
      scope=point.scope;
      onlyUnread=point.onlyUnread;
      restoreQueue(point);
      range.value=point.range==='since' && !resumed?'7':point.range;
      fillList();
    }
    if (!items.some(r=>r.key===bookmarkKey)) {resumed=null;range.value='7';fillList();}
    const row=items.find(r=>r.key===bookmarkKey);
    if (!row) return;
    if (row.reportKey) scope='flash';
    if (scope!==row.type && !(scope==='saved' && saved(row))) scope='all';
    groups.get(row.group).folded=false;
    go(row,true,false);
    if (point) tracking={row,panel:point.panel,ready:true};
    if (point && point.panel!=='start') {
      const block=find(panels[point.panel],find('.dense-detail'));
      if (block && !block.hidden) {
        if (block.tagName==='DETAILS') block.open=true;
        if (point.panel==='impact') block.querySelector('details')?.setAttribute('open','');
        block.scrollIntoView({block:'center',behavior:'instant'});
      }
    }
  }
  function checkpoint(panel='start') {
    if (!current || current!==tracking?.row || !open || document.hidden || tracking.panel===panel) return;
    if (!tracking.ready) { tracking.pending=panel;return; }
    tracking.panel=panel;
    bookmarkKey=current.key;
    localAt=Date.now();
    // A handoff only needs public record IDs. Never serialize saved lists, private
    // metadata, hidden inputs or URLs. Reuse the original order across devices.
    const queue=resumed?.keys || visible.map(r=>r.key);
    const include=scope!=='saved' && queue.length<=480 && queue.includes(current.key);
    window.briefHandoff?.remember({key:current.key,device:mobile.matches?'phone':'desktop',panel,
      range:range.value,scope,onlyUnread,baseline:editionKeys.length<=480?editionKeys:[],
      ...(include ? {queue} : {})});
  }
  function sectionChanged(event) {
    if (!tracking || tracking.row!==current || !open) return;
    if (event.type==='scroll' && !mobile.matches && event.target!==pane) return;
    clearTimeout(positionTimer);
    positionTimer=setTimeout(()=>{
      const detail=find('.dense-detail');
      if (!tracking || !detail || tracking.row!==current) return;
      if (event.type==='toggle' && event.target.open && detail.contains(event.target)) {
        for (const [name,selector] of Object.entries(panels)) if (event.target.closest(selector)) return checkpoint(name);
      }
      const top=mobile.matches?toolbar.getBoundingClientRect().bottom:pane.getBoundingClientRect().top;
      const limit=top+Math.min(180,innerHeight*.23);
      if (detail.getBoundingClientRect().bottom<limit || detail.getBoundingClientRect().top>limit) return;
      const sections=Object.entries(panels).map(([name,s])=>[name,find(s,detail)?.getBoundingClientRect()])
        .filter(([,rect])=>rect?.height && rect.top<=limit).sort((a,b)=>b[1].top-a[1].top);
      checkpoint(sections[0]?.[0]||'start');
    },event.type==='scroll'?800:400);
  }
  window.addEventListener('brief:resume',()=>{if (items) offerResume();});
  window.addEventListener('brief:continue',e=>{
    if (!open || !pool?.some(r=>r.key===e.detail[1].key)) return;
    e.preventDefault();
    resumeReading(e.detail);
  });
  window.addEventListener('scroll',sectionChanged,{passive:true});
  pane.addEventListener('scroll',sectionChanged,{passive:true});
  reader.addEventListener('toggle',sectionChanged,true);

  // Before the toolbar sticks, the date and optional website shortcuts also occupy screen space.
  let fitFrame=0, paneTop;
  function fitPane() {
    if (!open || mobile.matches || fitFrame) return;
    fitFrame=requestAnimationFrame(()=>{
      fitFrame=0;
      if (!open || mobile.matches) return;
      const top=Math.ceil(toolbar.getBoundingClientRect().bottom);
      if (top===paneTop) return;
      paneTop=top;
      pane.style.setProperty('--pane-top',top+'px');
    });
  }

  function message(text='') {
    notice.textContent = text;
    notice.hidden = !text;
  }
  function saved(row) {
    try { return store.saved(row.key); } catch { return false; }
  }
  const keyOf = row => row.flash ? row.key : row.url;
  const read = row => row.repoId ? projects.seen(row.repoId,row.at) : news.read(keyOf(row),row.day,row.late);
  function leaveStory() {
    news.stop();
    clearTimeout(positionTimer);
    tracking=null;
    keepOpen=null;
  }
  function mark(row,automatic=false) {
    const value = automatic || !read(row);
    // Keep the article under the reader's eyes, but remove it from the unread counts now.
    keepOpen=automatic && onlyUnread ? row : null;
    try {
      if (row.repoId) {
        projects.refresh();
        projects.set(row.repoId,row.at,value);
        projects.save();
        window.dispatchEvent(new Event('brief:inbox'));
        if (!projects.saved()) throw new Error();
      } else news.set(keyOf(row),value);
      if (value && scope==='all' && ['lead','trial'].includes(row.group)) {
        // Record an actual recommendation, not every hidden or scrolled-past card.
        const log=store.home+'#desk-picks-v1';
        try {
          const history=window.briefRank.historyFor(JSON.parse(localStorage.getItem(log)),newest);
          localStorage.setItem(log,JSON.stringify(history.record({results:[row]})));
          window.dispatchEvent(new Event('brief:preferences-edit'));
        } catch {}
      }
    } catch { message('浏览器未能保存阅读进度，标记仅在本页有效。'); }
    refresh();
  }
  function bookmark(row) {
    try { store.setSaved(row.key,!saved(row)); }
    catch { message('无法保存收藏，请检查浏览器的本地存储设置。'); }
  }

  // Score once per visit. A save or a read must never reorder the list under the pointer.
  function rankedRows(index) {
    let prefs;
    try { prefs=JSON.parse(localStorage.getItem(store.home+'#interests')); } catch {}
    prefs ||= {};
    const baseline=projects.snapshot();
    const all = Object.entries(index.rows).map(([key,r])=>{
      if (!r.repoId) return {...r,key};
      const change=window.briefVersions.delta(r.releases,r.readAt,baseline[r.repoId]);
      const arrived=change?.entries.reduce((day,v)=>v.at.slice(0,10)>day?v.at.slice(0,10):day,r.day);
      return {...r,key,change,pickDay:r.day,day:arrived && arrived<=newest?arrived:r.day};
    });
    const targets = window.briefWatch.targets(prefs), rank = window.briefRank;
    const {affinity,work,boosts,avoid} = rank.feedback(all,all.filter(saved),store.metadata,prefs,store.today());
    const setting = key => {
      const v=prefs.topics?.[key];
      return v?.until && v.until<=store.today() ? '' : v?.mode || '';
    };
    const result=[];
    let log;
    try { log=JSON.parse(localStorage.getItem(store.home+'#desk-picks-v1')); } catch {}
    exposure=rank.historyFor(log,newest,all);
    const arrivalStore=store.home+'#inbox-visit-v1';
    let previous;
    try { previous=JSON.parse(localStorage.getItem(arrivalStore)); } catch {}
    const recent=all.filter(row=>row.kind!=='材料'||row.flash).filter(row=>{
      const age=(Date.parse(newest)-Date.parse(row.day))/86400000;
      return age>=0 && age<7;
    });
    const visit=rank.arrivals(recent,previous,Date.now());
    try { localStorage.setItem(arrivalStore,JSON.stringify(visit.snapshot)); } catch {}
    editionKeys=visit.snapshot.keys;
    const since=range.querySelector('[value=since]');
    since.disabled=!visit.hasPrior;
    since.title=visit.hasPrior?'与本机上次访问对比，最多七天':'下次访问时可对比新增内容';
    for (const row of recent) {
      const age=(Date.parse(newest)-Date.parse(row.day))/86400000;
      if (!(age>=0 && age<7) || prefs.hidden?.includes(row.key) || row.topics.some(t=>setting(t)==='mute')) continue;
      row.text=[row.title,row.summary,row.tags,row.impact,row.change?.label].join(' ').normalize('NFKC').toLowerCase();
      row.age=age;
      row.type=row.repoId ? 'project' : row.flash ? 'flash' : 'news';
      row.at=row.readAt || row.day+'T00:00:00+08:00';
      row.fresh=visit.isNew(row);
      row.wasRead=read(row);
      if (saved(row)) {
        const meta=store.metadata(row.key);
        row.followUpdate=!!window.projectLibrary?.updates(row,meta).length;
        row.ignored=meta.stage==='暂不考虑';
      }
      row.pending=!!row.signalOnly || row.type==='news' && !row.proof;
      row.target=targets.some(t=>window.briefWatch.matches(t,row));
      row.exact=!!row.repoId && targets.some(t=>t.kind==='GitHub 仓库' && window.briefWatch.matches(t,row));
      row.focus=row.topics.some(t=>setting(t)==='follow');
      const related=Math.max(0,...row.topics.map(t=>boosts[t]||0));
      row.rank=rank.evaluate(row,{current:setting,age,word:row.target,followed:row.focus,related,
        affinity,work,job:prefs.job,avoid:avoid[rank.evaluate(row).topic]||0});
      row.score=row.rank.score + (row.target ? 15 : row.focus ? 8 : 0)
        + rank.changePriority(row)*.14 - age*3;
      row.taskName=index.jobs?.[row.rank.job];
      row.label=row.flash || (row.pending ? '待交叉核实' : row.milestone?.label || index.jobs?.[row.rank.job] ||
        index.interests?.[row.rank.topic] || row.kind);
      result.push(row);
    }
    result.sort((a,b)=>Number(a.pending)-Number(b.pending) || b.score-a.score || b.day.localeCompare(a.day));
    return result;
  }

  function fillList() {
    const order=resumed && new Map(resumed.keys.map((k,i)=>[k,i]));
    const rows=pool.filter(row=>order ? order.has(row.key) : range.value==='since' ? row.fresh : row.age<Number(range.value));
    const reports=new Map(rows.filter(r=>r.type==='news').map(r=>[r.key,r]));
    for (const row of pool) {row.bundled=false;row.updatesFromSource=[];}
    for (const row of rows) {
      row.wasRead=read(row);
      const report=reports.get(row.reportKey);
      if (report && !report.pending && !order) {
        report.updatesFromSource.push(row);
        row.bundled=true;
      }
    }
    const buckets=order ? {other:rows.sort((a,b)=>order.get(a.key)-order.get(b.key))} :
      window.briefRank.inbox(rows,exposure,reader.dataset.news);
    items=Object.entries(buckets).flatMap(([key,values])=>values.map(r=>({...r,group:key})));
    const nodes=document.createDocumentFragment();
    groups.clear();
    itemNodes.clear();
    for (const [key,name] of Object.entries(groupNames)) {
      const section=template('group'), button=find('button',section), ol=find('ol',section);
      section.dataset.group=key;
      ol.id='inbox-'+key;
      button.setAttribute('aria-controls',ol.id);
      find('strong',button).textContent=key==='follow' && buckets.follow?.some(r=>r.priorityLabel==='行业动向')
        ? (buckets.follow.length===1?'行业动向':'行业与关注') : name;
      groups.set(key,{section,button,ol,count:0,folded:false});
      nodes.append(section);
    }
    for (const row of items) {
      const li=createRow(row);
      li.hidden=true;
      itemNodes.set(row,li);
      groups.get(row.group).ol.append(li);
    }
    list.replaceChildren(nodes);
  }

  function href(raw) {
    if (!raw) return '';
    try {
      const url=new URL(raw,store.home);
      return url.protocol==='https:' || url.href.startsWith(store.home) ? url.href : '';
    } catch { return ''; }
  }
  function mediaMode() {
    return root.classList.contains('text-only') ? 'text' : root.classList.contains('source-images') ? 'source' : 'local';
  }
  function picture(row) {
    if (activePhotoMode==='text') return;
    const pic=row.photo;
    if (activePhotoMode==='source' && href(pic?.source)) {
      const src=[pic.preview,pic.backup].map(href).find(s=>s && !failedImages.has(s));
      if (src) return {src, full:src===href(pic.backup) ? src : href(pic.url)||src, alt:pic.alt,
        credit:pic.credit||'原图', source:href(pic.source)};
    }
    const src=href(row.thumb);
    if (src && !failedImages.has(src)) return {src,full:src,credit:'查看图表说明',source:href(row.url)};
  }
  function image(pic,alt) {
    const img=new Image();
    img.loading='lazy';
    img.decoding='async';
    img.referrerPolicy='no-referrer';
    img.alt=alt;
    img.src=pic.src;
    return img;
  }
  function thumbnail(row,box) {
    find('img',box)?.remove();
    if (row.photo?.detailOnly) return;
    const pic=picture(row);
    if (!pic) return;
    const img=image(pic,'');
    img.onload=()=>img.classList.add('ready');
    img.onerror=()=>{failedImages.add(pic.src);thumbnail(row,box);};
    box.append(img);
  }
  function link(parent,path,text) {
    const url=href(path);
    if (!url) return;
    const a=document.createElement('a');
    a.textContent=text; a.href=url;
    if (!url.startsWith(store.home)) {
      a.target='_blank'; a.rel='noopener noreferrer';
    }
    parent.append(a);
    return a;
  }
  function illustration(row,box) {
    box.replaceChildren();
    const pic=picture(row);
    if (!pic) return;
    // Reuse the site's keyboard and touch lightbox and its source caption.
    const figure=document.createElement('figure'), a=document.createElement('a');
    a.className='inspect-visual'; a.href=pic.source;
    a.dataset.original=pic.full;
    a.dataset.photo=pic.src;
    a.setAttribute('aria-label','放大查看 · '+row.title);
    const img=image(pic,pic.alt||row.title);
    img.onerror=()=>{failedImages.add(pic.src);illustration(row,box);};
    const caption=document.createElement('figcaption');
    link(caption,pic.source,pic.credit+' ↗');
    a.append(img); figure.append(a,caption); box.append(figure);
  }

  // Category marks are used only in the list, never as source photographs.
  const icons = {
    flash:'M14 2 4 14h7l-1 8 10-12h-7z',
    cube:'M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
    audio:'M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-10v6',
    paper:'M5 2h10l4 4v16H5zM14 2v5h5M8 11h8M8 15h8M8 18h4',
    chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
    cursor:'M9 18H3V4h18v8M10 10l4 12 2-5 5-2z',
    code:'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
    model:'M10 3Q10 12 1 12q9 0 9 9 0-9 9-9-9 0-9-9ZM19 2v6m-3-3h6'
  };
  // Text marks identify the subject when a publisher image is absent or disabled.
  // They are never loaded from a remote favicon service.
  const marks=[
    [/^claude code|^anthropic/i,'Claude','copper'],
    [/^codex\b/i,'Codex','sea'],
    [/^opencode\b/i,'OC','ink'],
    [/^github|^copilot|^how github copilot|^these are the copilot/i,'GH','ink'],
    [/^openai\b|^chatgpt\b/i,'OpenAI','sea'],
    [/^gemini\b|^谷歌.*Gemini/i,'Gemini','sky'],
    [/^perplexity/i,'PPLX','sea'],
    [/^vllm\b/i,'vLLM','sky'],
    [/^pytorch/i,'PT','copper'],
    [/^mistral\b/i,'M','copper'],
    [/^rust\b|rustup\b|crates\.io/i,'Rust','copper'],
    [/^microsoft|^visual studio/i,'MS','sky'],
    [/^unreal|^epic/i,'UE','ink'],
    [/^unity\b/i,'U','ink']
  ];
  function monogram(thumb,row) {
    const mark=!row.repoId && marks.find(([re])=>re.test(row.title) || row.flash && re.test(row.publisher||''));
    if (!mark || mark[1].length<3) {
      thumb.dataset.symbol='';
      thumb.dataset.tone={cube:'sky',audio:'sea',chip:'sea',cursor:'sky',code:'sky',paper:'ink',model:'sea',flash:'copper'}[thumb.dataset.icon];
      return;
    }
    const badge=document.createElement('span');
    badge.textContent=mark[1];badge.className='dense-brand';
    if (mark[1].length>3) badge.classList.add('word');
    thumb.dataset.tone=mark[2];
    thumb.append(badge);
  }
  function category(row) {
    const text=row.title+' '+row.summary;
    if (/3D|渲染|图形|blender|unreal|unity|shader|rendering/i.test(text)) return 'cube';
    if (/语音|音频|音色|audio|voice|webrtc/i.test(text)) return 'audio';
    if (/论文|实测|研究|报告/.test(text)) return 'paper';
    if (/显存|芯片|GPU|CUDA/i.test(text)) return 'chip';
    if (/操作鼠标|桌面|操控电脑/.test(text)) return 'cursor';
    if (row.flash && row.tutorial) return 'paper';
    return row.rank.topic==='coding' || row.repoId ? 'code' : row.flash?'flash':'model';
  }
  function listText(row) {
    if (row.flash) {
      if (row.launch) return [row.title,row.channels.length?row.channels.length+' 份平台说明 · '+row.channels.slice(0,2).map(c=>c.label).join('、')+' 等':row.summary];
      if (row.caption) return row.caption;
      const cut=row.title.search(/[，：]/);
      if (cut>=8 && row.title.length-cut>7 && /[\u4e00-\u9fa5]/.test(row.title))
        return [row.title.slice(0,cut),row.title.slice(cut+1)];
      const detail=row.context || (row.summary!==row.flash && row.summary!==row.step ? row.summary : row.publisher);
      return [row.title, [row.flash,detail].filter(Boolean).join(' · ')];
    }
    if (row.repoId) {
      const name=row.title.split('/').pop();
      const summary=row.summary.toLowerCase().startsWith(name.toLowerCase()+' ') ?
        row.summary.slice(name.length).trimStart().replace(/^Studio\s+/i,'') : row.summary;
      const version=row.rank.feature || row.change?.latest;
      if (row.rank.feature) return [name,version.tag+' · '+version.text.split('。')[0]];
      const note=version?.text && (row.change.additional.length || row.pickDay<row.day || !row.firstPick) ?
        version.text : summary;
      // Preserve conditions and negation. Let the layout wrap long clauses.
      const cleaned=note.replace(/^(?:让你|让用户|帮助开发者|帮开发者|帮助用户|让开发者|开发者现在可以|开发者可以|用户可以)/,'');
      const first=cleaned.split(/[，。；]/)[0];
      const caption=first.length>=11 && !/^(?:如果|当|只要|从此版本起|升级前|对于)/.test(first) ?
        first : cleaned.split(/[。；]/)[0];
      return [name,caption];
    }
    // Only split at a natural phrase boundary. Keep qualifiers and the full original in the detail.
    const cut=row.title.search(/[：，]/);
    if (cut>=8 && row.title.length>cut+6)
      return [row.title.slice(0,cut).replace(/^OpenAI 将 Skydive 开放至 Windows$/,'Skydive 登陆 Windows'),
        (row.pending?'待核实 · ':'')+row.title.slice(cut+1)];
    return [row.title,row.pending?'待交叉核实 · '+row.summary:row.impact||row.summary];
  }
  function createRow(row) {
    const li=document.createElement('li'), choice=template('row');
    const [title,brief]=listText(row);
    li.dataset.key=row.key;
    li.className='dense-'+row.type;
    const thumb=find('.dense-thumb',choice);
    if (row.priorityLabel) li.dataset.priority=row.priorityLabel;
    thumb.dataset.icon=category(row);
    monogram(thumb,row);
    find('path',thumb).setAttribute('d',icons[thumb.dataset.icon]);
    find('strong',choice).textContent=title;
    const subtitle=find('.dense-text>span',choice);
    subtitle.textContent=brief;
    const purpose=row.signalOnly?'热榜线索':row.priorityLabel || (row.group==='other' && (row.target || row.focus || row.followUpdate) && !row.pending?'关注':'');
    if (purpose) {
      const tag=document.createElement('b');
      tag.className='dense-purpose';
      tag.textContent=purpose+' · ';
      subtitle.prepend(tag);
    }
    if (row.pending) subtitle.className='dense-pending';
    const date=find('time',choice);
    date.dateTime=row.day; date.textContent=short(row.day);
    const control=find('.dense-open',choice);
    control.title=row.title;
    control.setAttribute('aria-label',row.caption ? row.caption.join('，') : row.title);
    const line=document.createElement('span');
    line.className='dense-expanded';
    let origin=row.publisher;
    if (!origin && row.original) {
      try {origin=new URL(row.original).hostname.replace(/^www\./,'');} catch {}
    }
    const source=document.createElement('b'),stamp=document.createElement('span');
    source.textContent=(row.pending?'待交叉核实 · ':row.flash?'快讯 · ':'')+(origin || row.kind);
    if (row.pending) source.className='dense-pending';
    stamp.textContent=row.day+(row.flash?' '+row.timing:row.pickDay<row.day?' 收录更新':row.repoId?' 观察':' 刊');
    line.append(source,stamp);
    control.append(line);
    li.append(choice);
    return li;
  }
  // Keep the exact editorial wording available. Collapse only substantial
  // overlap and never shorten a qualifier or omit the source.
  function overlapping(summary,impact) {
    const pairs=text=>{
      const s=text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
      return new Set(Array.from(s.slice(1),(_,i)=>s.slice(i,i+2)));
    };
    const main=pairs(summary),extra=pairs(impact);
    return extra.size>=14 && [...extra].filter(pair=>main.has(pair)).length>=extra.size*.72;
  }
  function relatedReading(row,article) {
    if (mobile.matches || row.pending || row.photo || !row.flash) return;
    const product=window.briefRank.product(row);
    const matches=visible.filter(other=>other.key!==row.key && !other.pending && !other.bundled && !read(other))
      .map(other=>({other,common:(row.jobs||[]).find(j=>other.jobs?.includes(j))}))
      .map(({other,common})=>({other,reason:product && product===window.briefRank.product(other)?'同一产品':
        common && row.topics.some(t=>other.topics.includes(t))?'相同用途':''}))
      .filter(x=>x.reason).sort((a,b)=>Number(b.reason==='同一产品')-Number(a.reason==='同一产品')).slice(0,2);
    if (!matches.length) return;
    const aside=document.createElement('section'), label=document.createElement('h3');
    aside.className='dense-related'; label.textContent='延伸阅读';aside.append(label);
    for(const {other,reason} of matches){
      const action=document.createElement('button'), note=document.createElement('span');
      action.type='button'; action.dataset.act='related'; action.dataset.key=other.key;
      note.textContent=reason;
      action.append(note,document.createTextNode(listText(other)[0]+' →'));
      aside.append(action);
    }
    find('.dense-reason',article).before(aside);
  }
  function showDetail(row,parent) {
    const article=template('detail');
    const heading=find('h2',article), text=find('.dense-summary',article);
    heading.textContent=row.caption?.[0]||row.title;
    find('.dense-reason p',article).textContent=window.briefRank.rationale(row);
    if (!['lead','trial','follow'].includes(row.group)) find('.dense-reason summary',article).textContent='收录依据与反馈';
    const tag=find('.dense-meta strong',article);
    tag.textContent=row.signalOnly?'热榜线索 · 未核实使用条件':row.flash ? '快讯 · '+row.flash : row.label;
    if (row.pending) tag.className='dense-pending';
    const date=find('time',article);
    date.dateTime=row.day; date.textContent=row.day+(row.flash?' '+row.timing:row.pickDay<row.day?' 收录更新':row.repoId?' 观察':' 刊');
    text.textContent=row.summary;
    const links=find('.dense-links',article);
    if (row.flash) {
      text.textContent=row.context ? row.context+' · '+row.publisher :
        row.summary===row.flash || row.summary===row.step ? row.publisher : row.summary;
      if (row.caption) {
        const sourceText=row.summary && row.summary!==row.step && row.summary!==row.flash &&
          !row.summary.startsWith(row.publisher+' · ') && !['开发日志','原文补读','实践指南'].includes(row.summary) ? row.summary:'';
        text.textContent=sourceText && sourceText.length>row.caption[1].length ? sourceText:row.caption[1];
        const original=document.createElement('details'), name=document.createElement('summary');
        name.textContent='原文标题 · '+row.publisher;
        original.append(name,document.createTextNode(row.title));
        text.after(original);
      }
      link(links,row.url,row.tool?'打开工具 ↗':row.practice==='开发日志'?'查看更新日志 ↗':'查看原文 ↗');
      if (row.launch) {
        const source=document.createElement('details'), label=document.createElement('summary');
        label.textContent='官方原文标题 · '+row.publisher;
        source.append(label,document.createTextNode(row.tags));
        text.after(source);
        text.textContent='原文 '+row.publishedDay+' · 香港时间 '+row.first.slice(5,16).replace('T',' ')+' 发现';
        if (row.channels.length) {
          const channels=document.createElement('div'), title=document.createElement('b');
          channels.className='launch-platforms';
          title.textContent='各平台接入说明';
          channels.append(title);
          for (const channel of row.channels) link(channels,channel.url,channel.label+' ↗');
          links.before(channels);
        }
      }
      if (row.thread) link(links,row.thread,'社区讨论 ↗');
    } else if (row.repoId) {
      if (row.change) text.after(window.briefVersions.panel(row.change,true));
      if (row.burst) {
        const note=document.createElement('p'), m=row.burst;
        note.className='burst-note';
        const when=v=>v.slice(5,16).replace('T',' ');
        note.textContent=when(m.start)+' 至 '+when(m.end)+' 香港时间 · 净增 '+m.gain.toLocaleString('zh-CN')+' ★ · '+(m.batch?when(m.batch)+' 批次':'当日')+'第 '+m.rank+' 名';
        text.after(note);
      }
      const trial=link(links,row.trial,'上手指南 ↗');
      if (trial) trial.dataset.trialKey=row.key;
      link(links,row.original,'GitHub ↗');
    } else {
      link(links,row.milestone?.source,'官方说明 ↗');
      link(links,row.original,'原文 ↗');
      for (const note of row.updatesFromSource) link(links,note.url,'官方更新日志 ↗');
    }
    if (!row.flash && !row.signalOnly) link(links,row.url,row.repoId?'项目详情 →':'完整报道 →');
    if (!row.pending) window.briefHandoff?.attach(links,row.key);
    illustration(row,find('.dense-media',article));
    const why=find('.dense-impact',article), step=row.step||row.impact||row.suggestion;
    why.hidden=!step;
    find('h3',why).textContent=row.suggestion?'本站建议':row.flash?'如何使用':row.repoId?'第一步':'对你的影响';
    find('p',why).textContent=step;
    if (!row.repoId && !row.flash && step && overlapping(row.summary,step)) {
      const fold=document.createElement('details'),summary=document.createElement('summary');
      summary.textContent='对你的影响';
      fold.className='dense-overlap';
      fold.append(summary,find('p',why));
      why.replaceChildren(fold);
    }
    if (row.caveat || row.audience) {
      const more=document.createElement('details'), label=document.createElement('summary');
      more.className='dense-limits';
      label.textContent='环境与限制'; more.append(label);
      for (const note of [row.audience,row.caveat].filter(Boolean)) {
        const p=document.createElement('p'); p.textContent=note; more.append(p);
      }
      why.after(more);
    }
    relatedReading(row,article);
    parent.append(article);
    if (!mobile.matches) pane.scrollTop=0;
  }

  function refresh(force=false) {
    if (!open || !items) return;
    tools.fit();
    tools.dismiss();
    const before=visible.indexOf(current);
    const totals={all:0,project:0,news:0,flash:0,saved:0};
    const grouped=scope==='all' && !resumed;
    const added=resumed?.range==='since' ? items.filter(r=>!read(r)).length :
      pool.filter(row=>row.fresh && !read(row) && !row.bundled).length;
    for (const group of groups.values()) { group.count=0;group.held=false; }
    visible=[];
    for (const row of items) {
      const seen=read(row), kept=saved(row);
      const allowed=!(onlyUnread && seen);
      if (allowed) {
        if (!row.bundled) totals.all++;
        totals[row.type]++;
        if (kept) totals.saved++;
      }
      const group=groups.get(row.group);
      const held=row===keepOpen && row===current;
      const show=(allowed || held) && (scope==='all'?!row.bundled:(scope==='saved'?kept:row.type===scope));
      const li=itemNodes.get(row);
      if (show && allowed) group.count++;
      if (held) group.held=true;
      if (!show || grouped && group.folded) { li.hidden=true; continue; }
      visible.push(row);
      if (li.hidden || force) thumbnail(row,find('.dense-thumb',li));
      li.hidden=false;
      li.dataset.read=String(seen);
      const star=find('.dense-save',li);
      star.setAttribute('aria-pressed',String(kept));
      star.setAttribute('aria-label',(kept?'取消收藏':'收藏')+' · '+row.title);
    }
    for (const group of groups.values()) {
      group.button.hidden=!grouped;
      group.section.hidden=!group.count && !group.held;
      group.button.setAttribute('aria-expanded',String(!group.folded));
      find('span',group.button).textContent=group.count || '已读完';
    }
    for (const tab of tabs) {
      tab.setAttribute('aria-pressed',String(tab.dataset.feed===scope));
      find('span',tab).textContent=totals[tab.dataset.feed];
    }
    unread.setAttribute('aria-pressed',String(onlyUnread));
    const start=new Date(Date.parse(newest)-((Number(range.value)||7)-1)*86400000);
    find('.dense-period').textContent=range.value==='since' ? '近 7 天新增' : short(start.toISOString().slice(0,10))+' – '+short(newest);
    const since=range.querySelector('[value=since]');
    if (!since.disabled) since.textContent='离开期间 · '+added+' 未读';
    empty.hidden=!!visible.length || grouped && !!totals.all;
    list.hidden=!empty.hidden;
    if (!empty.hidden) find('p',empty).textContent=range.value==='since'?'这次没有符合筛选条件的新增内容。':onlyUnread?'此范围没有未读内容。':
      scope==='saved'?'这几天还没有收藏，点标题右侧的书签即可收藏。':'此范围暂无内容。';
    if (!visible.includes(current)) current=mobile.matches ? null : visible[Math.min(visible.length-1,Math.max(before,0))];
    queueBar.hidden=!resumed;
    if (resumed) {
      const i=items.indexOf(current);
      const left=visible.slice(visible.indexOf(current)+1).length;
      find('span',queueBar).textContent=(resumed.range==='since'?'离开期间':'接续阅读')+' · '+
        (i<0 ? visible.length+' 条可读' : (i+1)+' / '+items.length+' · 后面 '+left+' 条');
    }
    offerResume();
    for (const row of visible) {
      const button=find('.dense-open',itemNodes.get(row));
      button.removeAttribute(mobile.matches?'aria-current':'aria-expanded');
      button.setAttribute(mobile.matches?'aria-expanded':'aria-current',String(current===row));
    }
    let detail=find('.dense-detail');
    const parent=mobile.matches ? itemNodes.get(current) : pane;
    if (force || !current || detail?.dataset.key!==current.key || detail.parentNode!==parent) {
      detail?.remove();
      if (!current) return;
      showDetail(current,parent);
      detail=find('.dense-detail'); detail.dataset.key=current.key;
    }
    const done=find('[data-act=read]',detail);
    done.textContent=read(current)?'恢复未读':'标为已读';
    const pin=find('[data-act=pin]',detail);
    pin.setAttribute('aria-pressed',String(saved(current)));
    pin.setAttribute('aria-label',saved(current)?'取消收藏':'收藏');
    pin.title=pin.getAttribute('aria-label')+' (S)';
    const useful=find('[data-act=helpful]',detail);
    const {learn,helpful,hidden}=window.briefFeedback.state(current.key);
    const dismiss=find('[data-act=dismiss]',detail);
    dismiss.hidden=!learn;
    dismiss.setAttribute('aria-pressed',String(!!hidden));
    dismiss.textContent=hidden?'撤销不感兴趣':'不感兴趣';
    useful.hidden=!learn;
    useful.setAttribute('aria-pressed',String(helpful));
    useful.textContent=helpful?'有用 ✓':'有用';
    for (const act of ['prev','next']) find('[data-act='+act+']',detail).hidden=visible.length<2;
  }

  function remember() {
    const state={key:current?.key,scope,onlyUnread,range:range.value,queue:resumed?.keys};
    try { history.replaceState({...history.state,dense:state},''); } catch {}
  }
  function go(row,focus=false,deliberate=true) {
    leaveStory();
    current=row;
    if (row) {
      // Incoming marks must not replace a story just opened on this device.
      if (onlyUnread) keepOpen=row;
    }
    refresh();
    remember();
    if (!current) return;
    const button=find('.dense-open',itemNodes.get(current));
    if (focus) button.focus({preventScroll:true});
    const bounds=button.getBoundingClientRect();
    if (bounds.top<toolbar.getBoundingClientRect().bottom ||
        bounds.bottom>innerHeight-70 || (mobile.matches && bounds.top>innerHeight*.35)) {
      button.scrollIntoView({block:'start',behavior:'instant'});
    }
    if (deliberate) {
      tracking={row};
      const target=mobile.matches ? itemNodes.get(row) : pane;
      const finish=()=>{
        if (!open || current!==row || tracking?.row!==row) return;
        tracking.ready=true;
        checkpoint(tracking.pending);
        if (!read(row)) mark(row,true);
      };
      if (read(row)) window.briefReadTimer.watch(row.key,target,()=>{
        if (open && current===row && tracking?.row===row) {
          tracking.ready=true;
          checkpoint(tracking.pending);
        }
      });
      else if (row.repoId) projects.watch(row.repoId,row.at,target,finish);
      else news.watch(keyOf(row),target,finish);
    }
  }
  function advance(direction) {
    if (!visible.length || visible.length===1 && visible[0]===current) return;
    const pos=visible.indexOf(current);
    go(visible[pos<0?0:(pos+direction+visible.length)%visible.length],true);
  }
  function closeDetail() {
    const row=current;
    if (!row) return;
    const index=visible.indexOf(row),old=itemNodes.get(row);
    const y=old.getBoundingClientRect().top;
    go(null);
    const target=visible.includes(row)?row:visible[Math.min(visible.length-1,index)];
    const button=target && find('.dense-open',itemNodes.get(target));
    if (!button) {unread.focus();return;}
    button.focus({preventScroll:true});
    const desired=Math.max(toolbar.getBoundingClientRect().bottom+2,Math.min(innerHeight*.4,y));
    window.scrollBy({top:button.getBoundingClientRect().top-desired,behavior:'instant'});
  }
  function filter() {
    leaveStory();
    current=null;
    refresh();
    remember();
    if (reader.getBoundingClientRect().top<0) reader.scrollIntoView({block:'start',behavior:'instant'});
  }
  function changePhotos() {
    const mode=mediaMode();
    if (!open || mode===activePhotoMode) return;
    activePhotoMode=mode;
    // Discard hidden previews too, so a filter can't bring back a disabled remote image.
    for (const li of itemNodes.values()) find('.dense-thumb img',li)?.remove();
    refresh(true);
  }
  reader.addEventListener('click',event=>{
    const button=event.target.closest('button');
    if (!button) return;
    if (button.classList.contains('inbox-group')) {
      const name=button.closest('.inbox-section').dataset.group;
      const group=groups.get(name);
      group.folded=!group.folded;
      if (group.folded && current?.group===name) { leaveStory();current=null; }
      refresh();
      return;
    }
    const row=visible.find(r=>itemNodes.get(r)===button.closest('li'));
    if (button.dataset.feed) { scope=button.dataset.feed; leaveQueue(); filter(); return; }
    if (button===unread) { onlyUnread=!onlyUnread; leaveQueue(); filter(); return; }
    switch (button.dataset.act) {
      case 'related': {
        const next=visible.find(r=>r.key===button.dataset.key);
        if(next) go(next,true);
        break;
      }
      case 'resume': resumeReading(); break;
      case 'dismiss-resume': dismissResume(); break;
      case 'end-queue': resumed=null;scope='all';range.value='7';fillList();filter();break;
      case 'reset': resumed=null;scope='all'; onlyUnread=false; range.value='7'; fillList(); filter(); break;
      case 'open': if (mobile.matches && current===row) closeDetail(); else go(row); break;
      case 'close': closeDetail(); break;
      case 'pin': if (current) bookmark(current); break;
      case 'prev': advance(-1); break;
      case 'next': advance(1); break;
      case 'dismiss':
        if (current) {
          const hidden=window.briefFeedback.dismiss(current.key);
          find('.dense-reason small').textContent=hidden===null?'未能保存，请检查浏览器存储。':
            hidden?'下次打开时隐藏本条，两周内减少类似推荐。已收藏的条目仍在收藏页。':'已撤销。';
          refresh();
        }
        break;
      case 'helpful':
        if (current) {
          const active=window.briefFeedback.record(current.key,'helpful');
          if (active) find('.dense-reason small').textContent='';
          message(active===null?'当前浏览器无法保存。':active?'已标为有用，两周内优先考虑相似用法。':'已取消有用标记。');
          refresh();
        }
        break;
      case 'read': leaveStory(); mark(current); remember(); break;
      case 'save': bookmark(row); break;
    }
  });
  range.addEventListener('change',()=>{resumed=null;fillList();filter();});
  document.addEventListener('keydown',event=>{
    if (!open || !items || event.defaultPrevented || event.isComposing || event.repeat ||
        event.ctrlKey || event.metaKey || event.altKey || event.shiftKey ||
        event.target.isContentEditable || event.target.closest('form,input,textarea,select,summary,[role=textbox],.display-tools,dialog') ||
        document.querySelector('dialog[open],.display-tools[open]') || !window.getSelection()?.isCollapsed) return;
    if (event.key==='j'||event.key==='k') advance(event.key==='j'?1:-1);
    else if (event.key==='s' && current) bookmark(current);
    else if (event.key==='Escape' && mobile.matches && current) closeDetail();
    else return;
    event.preventDefault();
  });

  function wantsDense() {
    const url=new URL(location.href);
    if ((url.hash && url.hash!=='#main') || url.searchParams.has('desk')) return false;
    const view=url.searchParams.get('view');
    if (view) return view==='dense';
    try { return localStorage.getItem(pref)==='dense'; } catch { return false; }
  }
  function display(dense) {
    if (open!==dense) leaveStory();
    open=dense;
    root.toggleAttribute('data-dense',dense);
    reader.hidden=!dense;
    toggle.title=dense?'切换到经典布局':'切换到双栏速读';
    toggle.setAttribute('aria-label',toggle.title);
    tools.fit();
    if (dense) tools.width();
    if (dense) fitPane();
  }
  async function switchView(dense,manual=false) {
    const view=dense?'dense':'classic';
    if (manual) {
      positions[open?'dense':'classic']=scrollY;
      const url=new URL(location.href);
      url.hash='';
      url.searchParams.delete('desk');
      url.searchParams.set('view',view);
      try { history.replaceState({...history.state,briefViewport:null},'',url); } catch {}
    }
    message();
    display(dense);
    if (open && !items && !loading) {
      loading=true;
      reader.setAttribute('aria-busy','true');
      try {
        pool=rankedRows(await window.briefIndex());
        const previous=history.state?.dense;
        const query=new URL(location.href).searchParams;
        const requested=query.get('feed');
        if (query.get('days')==='7') range.value='7';
        if (tabs.some(t=>t.dataset.feed===requested)) {scope=requested;onlyUnread=false;}
        if (query.get('days')==='since' && !range.querySelector('[value=since]').disabled) range.value='since';
        if (previous) {
          restoreQueue(previous);
          if (tabs.some(t=>t.dataset.feed===previous.scope)) scope=previous.scope;
          onlyUnread=!!previous.onlyUnread;
          if (['3','7'].includes(previous.range) || (previous.range==='since' && !range.querySelector('[value=since]').disabled)) range.value=previous.range;
        }
        fillList();
        if (previous) {
          current=items.find(r=>r.key===previous.key);
          if (onlyUnread && current) keepOpen=current;
        }
      } catch {
        if (open) {
          display(false);
          message('速读索引暂时不可用，已恢复经典布局。可再次点击速读重试。');
        }
        return;
      } finally { loading=false;reader.removeAttribute('aria-busy'); }
    }
    if (open!==dense) return;
    if (!dense && manual) window.dispatchEvent(new Event('brief:layout'));
    if (open && items) {
      const changed=activePhotoMode!==mediaMode();
      activePhotoMode=mediaMode();
      refresh(changed);
    }
    if (manual) {
      try { localStorage.setItem(pref,view); window.dispatchEvent(new Event('brief:preferences-edit')); }
      catch { message('布局已切换。浏览器不允许保存偏好。'); }
      window.scrollTo({top:positions[view],behavior:'instant'});
    }
  }
  mobile.addEventListener('change',()=>{ if (open) refresh(true); });
  window.addEventListener('scroll',fitPane,{passive:true});
  window.addEventListener('resize',fitPane);
  const shortcuts=document.getElementById('web-strip');
  if (shortcuts && window.ResizeObserver) new ResizeObserver(fitPane).observe(shortcuts);
  window.addEventListener('hashchange',()=>{
    if (wantsDense()===open) return;
    switchView(!open);
    const target=document.getElementById(location.hash.slice(1));
    if (target) target.scrollIntoView({block:'start',behavior:'instant'});
  });
  window.addEventListener('brief:photos',changePhotos);
  function mergeInPlace() {
    const detail=mobile.matches && current && find('.dense-detail');
    const top=detail && detail.getBoundingClientRect().top;
    refresh();
    if (detail?.isConnected && open && top<innerHeight && top+detail.offsetHeight>0) {
      const shift=detail.getBoundingClientRect().top-top;
      if (Math.abs(shift)>1) window.scrollBy({top:shift,behavior:'instant'});
    }
  }
  for (const event of ['brief:read','brief:saves','storage','pageshow','brief:progress'])
    window.addEventListener(event,mergeInPlace);
  toggle.addEventListener('click',()=>switchView(!open,true));
  toggle.hidden=false;
  switchView(wantsDense());
})();
