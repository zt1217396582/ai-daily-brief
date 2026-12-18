// A local, source-linked digest. No model or third-party personalization API.
window.briefWeekly=({all,newest,interests,jobs,node,link})=>{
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
    const candidates=[];
    for (const row of all) {
      if (row.kind==='报道' && !window.briefRank.eligible(row) || row.kind==='材料' || ignored.has(row.key) || options.hidden.includes(row.key) ||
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
      const rank=window.briefRank.evaluate(basis,{current,word:match,followed:follows,related:signals[related],affinity,work,job:options.job,
        avoid:avoid[topic],age:Math.max(0,(Date.parse(end)-Date.parse(row.day))/86400000)});
      if ((rank.digest || rank.less) && !mine && !match) continue;
      const score=rank.score+(mine?15:0)+(release?9:0)+(rank.selected?10:0);
      const reason=match ? '关注 · '+match.name : mine ? '已收藏' : follows ? '关注 · '+interests[follows] :
        rank.selected ? '当前用途 · '+jobs[rank.job] : related ? '收藏相关 · '+interests[related] : jobs[rank.job] || interests[row.topics[0]] || '本期收录';
      const label=release ? release.label+' · '+row.title : row.title;
      const summary=release ? release.text || '查看该版本的原始发布说明，核对变更和兼容性。' : row.summary;
      candidates.push({...row,score,reason,label,project,summary,release,mine,matched:!!(match || mine || follows || related),
        date:release ? release.at.slice(0,10) : row.day, source:release?.url || row.original,
        step:backdated ? '' : row.step,trial:backdated ? '' : row.trial,caveat:backdated ? '' : row.caveat});
    }
    candidates.sort((a,b)=>b.score-a.score || b.date.localeCompare(a.date));
    const stories=candidates.filter(r=>!r.project), projects=candidates.filter(r=>r.project);
    const picked=stories.slice(0,3);
    const todo=projects.find(r=>r.mine && ['想试试','准备尝试','正在体验'].includes(metadata(r.key).stage) && r.step)
      || projects.find(r=>r.step && metadata(r.key).stage!=='等待成熟') || projects[0];
    const explore=projects.find(r=>r!==todo && !r.mine && r.trial) || projects.find(r=>r!==todo && !r.mine);
    const cards=picked.map(row=>({row,title:'本周选读',body:row.impact || row.summary}));
    if (todo) cards.push({row:todo,title:'动手试一个',body:todo.step || todo.summary});
    if (explore) cards.push({row:explore,title:'值得关注',body:explore.summary});
    if (!todo && picked.length) {
      const row=picked[0];
      cards.push({row,title:'深入了解',body:'对照发布方原文，记录这项变化的适用条件和限制。'+row.summary});
    }
    return {start,end,stories:stories.length,projects:projects.length,matches:candidates.filter(r=>r.matched).length,cards};
  }
  function update(settings) {
    context=settings;
    report=build(settings);
    const {start,end,stories,projects,matches,cards}=report;
    root.hidden=false;
    save.disabled=!cards.length;
    root.querySelector('.week-range').textContent=start+' 至 '+end+'　·　'+stories+' 篇报道，'+projects+
      ' 个项目'+(matches?'，其中 '+matches+' 条与关注或收藏相关':'');
    output.replaceChildren();
    if (!cards.length) {
      output.append(node('p','这个时段内暂无符合当前偏好的收录。可切换时段，或调整关注方向。'));
      return;
    }
    const news=node('div','','week-news'), trials=node('div','','week-trials');
    const picks=cards.filter(c=>c.title==='本周选读');
    if (picks.length) {
      news.append(node('h3','本周选读'));
      output.append(news);
    }
    output.append(trials);
    for (const {row:r,title,body} of cards) {
      const item=node('article','','week-entry');
      const head=node('h4','');
      head.append(link(r.url,r.label));
      const detail=node('div','','week-sources');
      if (r.source) detail.append(link(r.source,r.release?'版本说明 ↗':r.project?'GitHub 仓库 ↗':'核对原文 ↗'));
      if (r.trial && r.trial!==r.source) detail.append(link(r.trial,'打开试用入口 ↗'));
      for (const a of detail.children) { a.target='_blank';a.rel='noopener noreferrer'; }
      const story=title==='本周选读';
      if (!story) item.append(node('h3',title));
      item.append(node('span',r.date.slice(5)+' · '+r.reason,'reader-reason'),head,node('p',body));
      if (!story && r.caveat) {
        const notes=node('details','');
        notes.append(node('summary','使用限制'),node('p',r.caveat));
        item.append(notes);
      }
      item.append(detail);
      (story?news:trials).append(item);
    }
    output.classList.toggle('single',!picks.length);
  }
  select.onchange=()=>update(context);
  save.onclick=()=>{
    const {start,end,cards}=report;
    const escape=s=>String(s || '').replace(/[\\*_[\]<>#|\x60]/g,'\\$&').replace(/\s*\n\s*/g,' ');
    const url=s=>new URL(s,home).href.replace(/\(/g,'%28').replace(/\)/g,'%29');
    const lines=['# 我的技术周报 · '+start+' 至 '+end,'','按香港时间的本站收录日期整理。',''];
    for (const {row:r,title,body} of cards) {
      lines.push('## '+title+' · ['+escape(r.label)+']('+url(r.url)+')','',r.date+' · '+escape(r.reason),'',
        (title==='动手试一个'?'- [ ] ':'')+escape(body),'');
      if (r.caveat) lines.push('使用限制 · '+escape(r.caveat),'');
      if (r.source) lines.push('[原始资料]('+url(r.source)+')','');
      if (r.trial && r.trial!==r.source) lines.push('[试用入口]('+url(r.trial)+')','');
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
