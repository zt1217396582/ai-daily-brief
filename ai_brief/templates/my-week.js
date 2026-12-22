// A local, source-linked digest. No model or third-party personalization API.
window.briefWeekly=({all,newest,interests,jobs,paths,node,link,button,message,useful})=>{
  const root=document.getElementById('my-week');
  if (!root) return;
  const {home,metadata}=window.briefStore;
  const select=root.querySelector('select'), output=root.querySelector('.week-digest');
  const save=root.querySelector('[data-week-export]');
  const day=(end,n)=>new Date(Date.parse(end)-86400000*n).toISOString().slice(0,10);
  let context,report;
  function build({targets,options,current,pins,signals,avoid,affinity,work}) {
    const end=day(newest,Number(select.value)*7), start=day(end,6);
    const within=date=>date>=start && date<=end;
    const liked=new Set(), saved=new Set(), ignored=new Set();
    for (const row of pins) {
      if (metadata(row.key).stage===window.projectLibrary.ignored) {ignored.add(row.key);continue;}
      saved.add(row.key);
      if (options.learn!==false) row.topics.forEach(t=>liked.add(t));
    }
    const candidates=[],ranker=window.briefRank;
    const waiting=key=>['想试试','准备尝试','正在体验'].includes(metadata(key).stage);
    // Pending work is a live list, never backfill a historical report with today's tasks.
    const queue=end===newest ? pins.filter(r=>waiting(r.key) && !options.hidden.includes(r.key) &&
      !r.topics.some(t=>current(t)==='mute')).sort((a,b)=>(metadata(b.key).time||0)-(metadata(a.key).time||0)) : [];
    const pending=new Set(queue.map(r=>r.key));
    for (const row of all) {
      if (!ranker.eligible(row) || row.signalOnly || row.bundled || ignored.has(row.key) || options.hidden.includes(row.key) ||
          row.topics.some(t=>current(t)==='mute')) continue;
      const versions=(row.watch || []).filter(event=>within(event.at.slice(0,10)) && event.stable);
      const relevant=versions.find(event=>targets.some(t=>window.briefWatch.releaseMatch(t,row,event)));
      const release=relevant || (!within(row.day) || saved.has(row.key) ? versions[0] : null);
      if (!within(row.day) && !release) continue;
      // Never use a later project description to explain a previous week's release.
      const backdated=row.day>end;
      if (backdated && !release) continue;
      const project=row.kind==='项目';
      const match=targets.find(t=>release ? window.briefWatch.releaseMatch(t,row,release) : window.briefWatch.matches(t,row));
      const follows=row.topics.find(t=>current(t)==='follow');
      const related=row.topics.find(t=>liked.has(t));
      const mine=saved.has(row.key);
      const topic=window.briefRank.evaluate(row).topic;
      const basis=backdated ? {...row,summary:release.text,day:release.at.slice(0,10),topics:[],jobs:[],trial:null,step:null,growth:null,surge:null,ai:false,central:false,frontier:false} : row;
      const date=release ? release.at.slice(0,10) : row.day;
      const age=(Date.parse(end)-Date.parse(date))/86400000;
      const rank=ranker.evaluate(basis,{current,word:match,followed:follows,related:signals[related],affinity,work,job:options.job,
        avoid:avoid[topic],age});
      if ((rank.digest || rank.less) && !mine && !match) continue;
      const score=rank.score+(mine?15:0)+(release?9:0)+(rank.selected?10:0);
      const reason=match ? '关注 · '+match.name : mine ? '已收藏' : follows ? '关注 · '+interests[follows] :
        rank.selected ? '当前用途 · '+jobs[rank.job] : related ? '收藏相关 · '+interests[related] : jobs[rank.job] || interests[row.topics[0]] || '本期收录';
      const label=release ? release.label+' · '+row.title : row.caption?.[0] || row.title;
      const summary=release ? release.text || '查看该版本的原始发布说明，核对变更和兼容性。' : row.summary;
      candidates.push({...row,score,reason,label,project,summary,release,mine,rank,age,target:match,focus:follows,matched:!!(match || mine || follows || related),
        date,source:release?.url || row.original || row.url,
        step:backdated ? '' : row.step,trial:backdated ? '' : row.trial,caveat:backdated ? '' : row.caveat});
    }
    candidates.sort((a,b)=>b.score-a.score || b.date.localeCompare(a.date));
    const stories=candidates.filter(r=>r.kind==='报道'), projects=candidates.filter(r=>r.project);
    const guides=candidates.filter(r=>r.kind==='材料');
    const cards=[], used=new Set(queue.map(ranker.identity)), names=new Set(), sources=new Set(queue.map(r=>r.original||r.url));
    const name=r=>ranker.product(r) || r.team || ranker.identity(r);
    const available=r=>!used.has(ranker.identity(r)) && !sources.has(r.source) && !names.has(name(r)) && !r.rank.routine;
    function pick(pool,title,body) {
      const r=pool.find(available);
      if (!r) return;
      cards.push({row:r,title,body:body(r)});
      used.add(ranker.identity(r));names.add(name(r));sources.add(r.source);
    }
    const qualified=stories.filter(r=>ranker.changePriority(r)>0 && !r.specialist)
      .sort((a,b)=>ranker.changePriority(b)-ranker.changePriority(a));
    pick(qualified,'能力更新',r=>r.impact || r.summary);
    pick(guides.filter(r=>r.step && (r.rank.ready || r.rank.selected || r.target || r.tutorial)),'实用技巧',r=>r.step);
    const focus=stories.filter(r=>!r.specialist || r.matched || r.rank.selected);
    while (cards.length<3) {
      const before=cards.length;
      const chosen=new Set(cards.map(c=>c.row.rank.job));
      pick([...focus.filter(r=>!chosen.has(r.rank.job)),...focus],'本周选读',r=>r.impact || r.summary);
      if (cards.length===before) break;
    }
    const tools=projects.filter(r=>r.step && r.trial && !r.rank.access && !pending.has(r.key) &&
      (!r.mine || !['等待成熟','已经验证','已经在用'].includes(metadata(r.key).stage)));
    pick(tools,'本周可试',r=>r.step);
    const first=cards.find(c=>c.row.project)?.row;
    pick([...tools.filter(r=>r.rank.job!==first?.rank.job),...tools],'本周可试',r=>r.step);
    // A direction needs two separate GitHub owners, a shared task and two dates.
    const examples=projects.filter(r=>available(r) && r.team && within(r.day) && !r.release);
    const [direction]=ranker.directions(examples,1,options.job,paths);
    return {start,end,stories:stories.length,projects:projects.length,guides:guides.length,
      matches:candidates.filter(r=>r.matched).length,cards,queue,direction,learn:options.learn!==false};
  }
  function update(settings) {
    context=settings;
    report=build(settings);
    const {start,end,stories,projects,guides,matches,cards,direction,queue,learn}=report;
    root.hidden=false;
    save.disabled=!cards.length && !direction && !queue.length;
    root.querySelector('.week-range').textContent=start+' 至 '+end+'　·　从 '+stories+' 篇报道、'+guides+' 条实用资料和 '+projects+
      ' 个项目中选出 '+cards.length+' 条'+(matches?'　·　候选中 '+matches+' 条与关注或收藏相关':'');
    output.replaceChildren();
    if (save.disabled) {
      output.append(node('p','这个时段内暂无符合当前偏好的收录。可切换时段，或调整关注方向。'));
      return;
    }
    const news=node('div','','week-news'), trials=node('div','','week-trials');
    if (cards.some(c=>!c.row.project)) {
      news.append(node('h3','值得带走的变化'));
      output.append(news);
    }
    if (cards.some(c=>c.row.project) || queue.length) output.append(trials);
    if (queue.length) {
      const todo=node('div','','week-todo');
      todo.append(node('h3','接着试 · '+queue.length));
      for (const r of queue.slice(0,3)) {
        const line=node('div','');
        const done=button('已验证',()=>{
          try {
            window.briefStore.saveMeta(r.key,{stage:'已经验证'});
            window.dispatchEvent(new CustomEvent('brief:stage',{detail:r.key}));
            message('已标记为已经验证，收藏和笔记仍可查看。');
            const target=root.querySelector('.week-todo button') || select;
            target.focus({preventScroll:true});
          } catch {message('未能保存试用状态');}
        },'完成试用 '+r.title);
        line.dataset.key=r.key;
        line.append(link(r.url,r.caption?.[0] || r.title),done);
        todo.append(line);
      }
      todo.append(link('saved/','管理全部收藏 →'));
      trials.append(todo);
    }
    if (cards.some(c=>c.row.project)) trials.append(node('h3','本周可试'));
    for (const {row:r,title,body} of cards) {
      const item=node('article','','week-entry');
      item.dataset.key=r.key;
      item.dataset.date=r.date;
      const head=node('h4','');
      head.append(link(r.url,r.label));
      const detail=node('div','','week-sources');
      if (r.source) detail.append(link(r.source,r.release?'版本说明 ↗':r.project?'GitHub 仓库 ↗':r.publisher ? r.publisher+' ↗':'核对原文 ↗'));
      if (r.trial && r.trial!==r.source) detail.append(link(r.trial,'打开试用入口 ↗'));
      for (const a of detail.children) { a.target='_blank';a.rel='noopener noreferrer'; }
      const story=!r.project;
      item.append(node('span',r.date.slice(5)+' · '+(story?title+' · ':'')+r.reason,'reader-reason'),head);
      if (!story && r.summary && r.summary!==body) item.append(node('p',r.summary));
      const paragraph=node('p','',story?'':'week-step');
      for (const [i,part] of (body||'').split(/\x60([^\x60\n]+)\x60/).entries())
        paragraph.append(i%2?node('code',part):part);
      item.append(paragraph);
      if (r.caveat) {
        const notes=node('details','');
        notes.append(node('summary','使用限制'),node('p',r.caveat));
        item.append(notes);
      }
      if (learn) detail.append(useful(r));
      if (!story || r.step) window.briefHandoff?.attach(detail,r.key);
      item.append(detail);
      (story?news:trials).append(item);
    }
    output.classList.toggle('single',!news.isConnected || !trials.isConnected);
    if (direction) {
      const {route,signal,example}=direction, group=node('section','','week-direction');
      group.append(node('span','不同团队在做同一件事','reader-reason'),node('h3',route.title),node('p',route.action));
      for (const r of [signal,example].sort((a,b)=>a.day.localeCompare(b.day))) {
        const a=link(r.original,r.day.slice(5)+' · '+r.title+' ↗');
        a.target='_blank';a.rel='noopener noreferrer';a.dataset.key=r.key;a.dataset.team=r.team;
        group.append(a);
      }
      output.append(group);
    }
  }
  select.onchange=()=>update(context);
  save.onclick=()=>{
    const {start,end,cards,direction,queue}=report;
    const escape=s=>String(s || '').replace(/[\\*_[\]<>#|\x60]/g,'\\$&').replace(/\s*\n\s*/g,' ');
    const url=s=>new URL(s,home).href.replace(/\(/g,'%28').replace(/\)/g,'%29');
    const lines=['# 我的技术周报 · '+start+' 至 '+end,'','按香港时间的本站收录日期整理。',''];
    for (const {row:r,title,body} of cards) {
      lines.push('## '+title+' · ['+escape(r.label)+']('+url(r.url)+')','',r.date+' · '+escape(r.reason),'',
        (r.project?'- [ ] ':'')+escape(body),'');
      if (r.caveat) lines.push('使用限制 · '+escape(r.caveat),'');
      if (r.source) lines.push('[原始资料]('+url(r.source)+')','');
      if (r.trial && r.trial!==r.source) lines.push('[试用入口]('+url(r.trial)+')','');
    }
    if (queue.length) {
      lines.push('## 接着试 · 当前待试清单','');
      for (const r of queue) lines.push('- [ ] ['+escape(r.caption?.[0]||r.title)+']('+url(r.url)+')');
    }
    if (direction) {
      lines.push('','## '+escape(direction.route.title),'',escape(direction.route.action),'');
      for (const r of [direction.signal,direction.example].sort((a,b)=>a.day.localeCompare(b.day)))
        lines.push('- '+r.day+' · ['+escape(r.title)+']('+url(r.original)+')');
    }
    const a=node('a','');
    const file=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/markdown;charset=utf-8'}));
    a.download='我的技术周报-'+end+'.md';
    a.href=file;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(file),30000);
  };
  return {update};
};
