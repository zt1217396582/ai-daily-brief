// Shared by the daily desk and the three-minute catch-up view. No persisted reader data here.
window.briefRank ||= (() => {
  // Topics still name existing explicit preferences. New records use the task
  // and AI evidence instead of a fixed target percentage for each industry.
  const defaults={desktop:96,coding:96,game:88,graphics:87,models:84,creative:80,tools:63,ml:47,infra:38};
  const groupOf=r=>r.rank.job || r.rank.topic;
  const product=r=>(r.title.normalize('NFKC').replace(/[‐‑–]/g,'-')
    .match(/claude code|copilot|opencode|codex|cursor|chatgpt|skydive|deepseek|gemini|vllm|mistral|godot|blender|unreal engine|unity|lyria|\bgpt-[\da-z]+(?:\.\d+)?|pytorch|ollama/i)?.[0] || '').toLowerCase();
  const background=/融资|估值|收购|监管|政策|法案|企业采购|战略合作|集群|数据中心|超算|superpod|运营活动|手游|新赛季|公测|财报|政务|融资轮|高管|股价|conference|call for proposals/i;
  const direct=/订阅|额度|涨价|降价|本地部署|显存|可下载|开源插件|免费开放|停止服务|停止支持|下架|(?:API|token).{0,6}(?:费用|定价|价格|限额)|兼容性/i;
  const practical=/实测|基准|对比|演示|工作流|调试|代码审查|代码评审|自动修复|集成|插件|编程|操作电脑|工具调用|兼容|编辑器|截图|渲染|帧时间|部署|tutorial|how to|workshop|plugin|mcp|codex|claude code/i;
  const capability=/新增|上线|正式开放|推出|开源|首个|首次|更新|集成|发布|新版本|支持|允许|增加|引入|降低|减少|加速|节省|new feature/i;
  const bound=n=>Math.max(0,Math.min(100,n));
  // The original pick and the release being shown can differ.
  function currentChange(r) {
    const latest=r.change?.latest || r.releases?.[0];
    const event=latest ? r.watch?.find(v=>v.url===latest.url) : r.watch?.[0];
    const major=event ? !!(event.stable && event.major && event.evidence) : !latest && !!r.major;
    const note=latest?.text || event?.text || '';
    const routine=!major && (/本地化|新增.{0,4}语[，。]|翻译|bug fixes and reliability|仅修复/i.test(note) &&
      !/支持|加速|录屏|自动化|修复.{0,12}(崩溃|丢失)|安全更新/.test(note) ||
      !!(r.repoId && latest && !r.firstPick && !note));
    // An unread feature from this week still matters when a translation ships later.
    // Never promote an old release just because the project once had a major update.
    const unread=r.change?.additional?.length?r.change.additional:r.change?.entries || r.releases || [];
    const feature=routine && unread.find(v=>v!==latest && v.url!==latest.url && v.stable && v.tag && v.text &&
      v.line===latest.line && Date.parse(v.at)<=Date.parse(latest.at) &&
      Date.parse(latest.at)-Date.parse(v.at)<7*86400000 &&
      r.watch?.some(w=>w.url===v.url && w.stable && w.evidence && (w.major ||
        /录屏|自动化|接入|工具调用|批处理|推理加速|离线运行|安全更新|性能提升|降低.{0,8}(延迟|占用)/.test(v.text))));
    return {major,routine:routine && !feature,feature:feature || null};
  }
  function actionable(r) {
    return !!(r.flash && r.ai && r.central!==false && !r.specialist &&
      (r.tutorial && r.step || r.practice && r.checked && (r.step || r.suggestion || r.tool)) &&
      (r.jobs?.some(j=>['build','automate','create','local','engine'].includes(j)) || practicalTier(r)>=2) &&
      !/仅限获批|企业专属|bug fixes and reliability/i.test(r.title));
  }
  function evaluate(r,{current,related=0,avoid=0,word=false,followed=false,age=0,affinity={},job="",work={}}={}) {
    const tags=r.topics || [], text=[r.title,r.summary,r.impact].join(' ');
    const project=r.kind==='项目', guide=r.kind==='材料';
    const less=tags.some(t=>current?.(t)==='less');
    const digest=background.test(r.title) && !direct.test(r.title);
    const topic=tags.slice().sort((a,b)=>(defaults[b]||0)-(defaults[a]||0))[0];
    const jobs=r.jobs || [];
    const selected=!!job && jobs.includes(job);
    const task=selected ? job : jobs[0];
    const hands=!!(r.trial && r.step) || !!(guide && (r.tutorial && r.step || r.tool && r.checked));
    // A tested route to a first step counts more than mentions of a hot product.
    const base=!Array.isArray(r.jobs) ? defaults[topic] || 22 : selected ? 98 :
      r.central===false && r.ai ? 68 : r.ai ? (task ? 90 : r.frontier || hands ? 84 : 69) : task && hands ? 65 : task ? 58 : 35;
    const interest=less ? 5 : word ? 100 : followed ? 99 :
      bound(base+Math.min(26,related*6)-Math.min(36,avoid*12));
    const relevant=direct.test(text) || practical.test(text) || /操控电脑|桌面操作|自动审查|生成音乐|图像编辑|面部绑定|autofix|opencode|代码分析|帧率|显存|硬件要求|驱动更新|插件兼容/i.test(text);
    const utility=digest ? 10 : hands ? 100 : direct.test(text) ? 93 :
      r.practice && r.step ? 89 : relevant || (task && r.impact) ? 84 : r.frontier ? 78 : r.impact ? 52 : 25;
    const launch=Date.parse(r.day+'T23:59:59+08:00')-Date.parse(r.created);
    const newRepo=project && launch>=0 && launch<8*86400000;
    const significant=r.kind==='报道' && r.proof>0 && r.milestone;
    const {major,routine,feature}=currentChange(r), ready=actionable(r);
    const novelty=bound((routine ? 12 : newRepo || major || significant ? 100 : r.frontier ? 94 : ready ? 91 : capability.test(text) ? 85 : guide ? 73 : 52) - (significant || ready ? 4:9)*age);
    const growth=bound(r.growth ?? 50), industry=bound(r.industry ?? 50);
    // Strong defaults may already be near 100. Keep feedback useful even at that ceiling.
    const personal=less || word || followed || selected ? 0 :
      Math.min(6,Math.max(-6,(affinity[product(r)]||0)+Math.min(related,5)*.6+(work[task]||0)));
    const velocity=r.surge ? Math.max(growth,100-(r.surge.rank-1)*5) : growth;
    // Surface restricted rollouts, but don't assume this reader has the required plan or cluster.
    const friction=word || followed || selected ? 0 : r.specialist ? 18 : Math.min(6,(r.access?.length||0)*3);
    const access=/首批面向少数|仅限获批|私有预览|暂不公开发布|仅供企业/.test(text);
    const usefulness=access ? Math.min(45,utility) : ready ? Math.max(92,utility) : utility;
    const frontier=r.frontier || significant ? 100 : r.ai && r.central!==false ? 76 : 50;
    const score=bound(usefulness*.30+interest*.25+novelty*.20+frontier*.15+
      (velocity+industry)*.05+personal-friction-(routine?22:0));
    const basis=r.tool ? '可直接打开工具' : r.practice ? '已核对原文' :
      direct.test(text) ? '使用条件' : guide ? '附操作步骤' :
      hands ? '附试用入口' : relevant ? '可用于实际工作' : '';
    return {score,topic,job:task,selected,hands,interest,utility:usefulness,novelty,digest,less,basis,newRepo,personal,
      major,routine,feature,ready,access,frontier};
  }
  function rationale(r) {
    const fit=r.rank;
    const why=[];
    if (r.exact) why.push('你明确关注了这个仓库');
    else if (r.target) why.push('匹配关注的关键词或仓库');
    else if (fit.selected && r.taskName) why.push('符合当前用途「'+r.taskName+'」');
    else if (r.focus) why.push('属于你关注的方向');
    else if (fit.personal>0) why.push('收藏或近期反馈提高了相似内容的排序');
    if (fit.feature) why.push('本周值得回看的版本是 '+fit.feature.tag+'，后续小更新保留在版本记录里');
    if (r.signalOnly) why.push('仅依据本站快照与仓库自述，尚未核对上手条件');
    else if (r.pending) why.push('仍待交叉核实');
    else if (fit.routine) why.push('仅列出小幅更新，未优先推荐');
    else if (fit.ready) why.push('附可核对的操作方法或接入说明');
    else if (fit.major) why.push('当前版本有已核实的重要变化');
    else if (r.milestone?.label) why.push(r.milestone.label);
    else if (r.repoId && fit.hands) why.push('提供上手步骤和试用入口');
    else if (r.group==='lead' && r.kind==='报道') why.push('本期值得了解的行业进展');
    else if (r.followUpdate) why.push('收藏的项目有更新');
    else if (r.group==='other' && !why.length) why.push('近期收录，供按需查阅');
    if (fit.access) why.push('开放范围有限，先核对使用条件');
    if (!why.length) why.push(r.flash || r.label || '近期收录');
    return why.join('。')+'。';
  }
  function feedbackSummary(options,today) {
    const recent=d=>d && d<=today && Date.parse(today)-Date.parse(d)<7*86400000;
    const skip=new Set((options.hidden||[]).filter(key=>recent(options.dismissed?.[key])));
    const useful=Object.entries(options.helpful||{}).filter(([k,d])=>recent(d) && !skip.has(k)).length;
    return {useful,skip:skip.size,total:useful+skip.size};
  }
  function eligible(r) {
    if (r.kind==='报道') return r.proof>0 && !!r.original;
    if (r.kind==='项目') return !!(r.trial && r.step && r.original);
    if (r.launch) return !!(r.flash && r.original && r.publishedDay && r.first && r.milestone?.source===r.original);
    return r.kind==='材料' && !!(r.tutorial && r.step || r.practice && r.checked && r.original &&
      (r.tool || r.ai || r.step || r.jobs?.length));
  }
  const identity=r=>r.repoId?'repo-'+r.repoId:r.key||r.url;
  // The inbox compares editions, not the publication day of a late article.
  const arrivalKey=r=>r.repoId ? identity(r)+'@'+(r.readAt||r.day) : identity(r);
  function arrivals(rows,prior,now) {
    // Revisiting a tab or switching layouts is still the same half-hour visit.
    const valid=x=>Array.isArray(x) && x.every(v=>typeof v==='string');
    const recent=prior && prior.at<=now && now-prior.at<1800000;
    const base=recent ? prior.base : prior?.keys;
    const previous=valid(base)?new Set(base):null;
    const keys=rows.map(arrivalKey);
    return {snapshot:{at:now,keys,base:previous?[...previous]:null},
      isNew:r=>!!previous && !previous.has(arrivalKey(r)),hasPrior:!!previous};
  }

  // Each row has exactly one destination. Suppressed recommendations stay
  // searchable further down, even when they are no longer a lead.
  function inbox(rows,history,issueDay) {
    const groups={lead:[],follow:[],trial:[],other:[]};
    const occupied=new Set(), seen=new Set();
    const mainStory=r=>r.kind==='报道' && r.proof>0 && r.ai && r.central!==false &&
      (r.frontier || r.industry>=65 || r.rank.utility>=80 && !r.specialist);
    const rank=r=>r.score+Math.min(16,changePriority(r)*.18)+
      (r.exact?30:0)+(r.rank.selected?(r.jobs?.[0]===r.rank.job?25:13):0)+
      (mainStory(r) && r.day===issueDay ? 10+Math.max(0,(r.industry||50)-50)*.4 : 0)+
      (r.flash && r.context==='兼容性检查'?10:0)+(r.fresh?6:0);
    const sorted=[...rows].sort((a,b)=>rank(b)-rank(a));
    const canLead=r=>!r.bundled && !r.wasRead && !r.pending && !r.ignored && !r.rank.less && !r.rank.digest && !r.rank.routine &&
      !history?.last.has(identity(r));
    const anchors=new Map(), names=new Set();
    const choose=(label,fn,order)=>{
      const options=sorted.filter(r=>canLead(r) && fn(r) && !names.has(product(r)||r.team||identity(r)));
      const found=(order ? options.sort(order) : options)[0];
      if (found) {anchors.set(found,label);names.add(product(found)||found.team||identity(found));}
    };
    // A topic subscription should not demote the day's most important industry story.
    // Rank within each purpose, leaving empty positions for another qualified item.
    choose('官方首发',r=>r.launch && eligible(r) && r.age<=1,(a,b)=>b.first.localeCompare(a.first));
    choose('今天能用',r=>(r.rank.ready || r.rank.selected && r.rank.hands && !r.specialist) && !r.rank.access);
    choose('能力更新',r=>!r.rank.access && !r.specialist && changePriority(r)>0 && practicalTier(r)>=2,
      (a,b)=>changePriority(b)-changePriority(a));
    choose('行业动向',r=>mainStory(r) && r.day===issueDay && !r.specialist,
      (a,b)=>Number(!!b.frontier)-Number(!!a.frontier) || (b.industry||0)-(a.industry||0) || b.proof-a.proof);
    if (anchors.size<3) choose('值得试',r=>!r.rank.access && !r.specialist &&
      r.repoId && r.rank.hands && r.ai && r.central!==false && (r.firstPick || r.rank.major));
    // Prefer a verified change with a concrete step over a recurring explainer.
    const tools=new Set(), explicit=new Set();
    for (const r of sorted) {
      if (explicit.size===2) break;
      const key=product(r)||r.team||identity(r);
      if (r.exact && canLead(r) && r.rank.hands && !names.has(key)) {
        explicit.add(r);names.add(key);
      }
    }
    for(const r of sorted) {
      if (tools.size===2) break;
      const key=product(r)||r.team||identity(r);
      if (r.rank.selected && r.rank.hands && !r.rank.access && canLead(r) && !names.has(key)) {
        tools.add(r);names.add(key);
      }
    }
    const breakout=sorted.filter(r=>r.burst && r.guide && r.rank.hands && !r.specialist &&
      (r.ai || r.target || r.focus) && canLead(r) && !names.has(product(r)||r.team||identity(r)))
      .sort((a,b)=>b.burst.end.slice(0,10).localeCompare(a.burst.end.slice(0,10)) || a.burst.rank-b.burst.rank)[0];
    if (breakout) {tools.add(breakout);names.add(product(breakout)||breakout.team||identity(breakout));}
    const quickScore=r=>rank(r)+(r.checked?10:0)+(r.context==='代理与工具'?6:0)+(r.step?3:0);
    for (const r of sorted.filter(r=>r.rank.ready).sort((a,b)=>quickScore(b)-quickScore(a))) {
      const name=product(r)||r.team||identity(r);
      if (tools.size<4 && canLead(r) && r.rank.ready && !r.rank.access && !names.has(name)) {
        tools.add(r);names.add(name);
      }
    }
    sorted.unshift(...anchors.keys(),...explicit,...tools);
    for (const r of sorted) {
      const id=identity(r);
      if (seen.has(id)) continue;
      seen.add(id);
      if (r.bundled) {groups.other.push(r);continue;}
      const prior=history?.last.get(id);
      const newer=prior && r.repoId && r.rank.major && r.watch?.some(e=>e.stable && e.major && e.evidence && e.at.slice(0,10)>prior);
      const cooled=prior && !newer;
      const muted=r.rank.less || r.rank.digest || r.ignored;
      const name=product(r) || r.team || id;
      const watched=r.target || r.focus || r.followUpdate;
      const important=anchors.has(r) || mainStory(r) || changePriority(r)>0 || r.flash && (r.context==='兼容性检查' ||
        r.practice && r.ai && r.central!==false && r.topics.includes('coding')) ||
        r.rank.major && r.ai && r.rank.hands;
      if (!r.pending && !muted && !r.rank.routine && !cooled && !r.wasRead && important &&
          !occupied.has(name) && groups.lead.length<3) {
        groups.lead.push({...r,priorityLabel:anchors.get(r) || (r.kind==='报道'?'行业动向':'值得看')});
        occupied.add(name);
      } else if (anchors.has(r) && !occupied.has(name)) {
        groups.follow.push({...r,priorityLabel:anchors.get(r)});
        occupied.add(name);
      } else if (explicit.has(r)) {
        groups.follow.push({...r,priorityLabel:'关注仓库'});
        occupied.add(name);
      } else if (tools.has(r)) {
        groups[watched && groups.follow.length<4?'follow':'trial'].push(r);
        occupied.add(name);
      } else if (watched && !r.pending && !muted && !cooled && !r.wasRead && !r.rank.routine && groups.follow.length<4 && !occupied.has(name)) {
        groups.follow.push(r);
        occupied.add(name);
      } else if (!r.pending && !muted && !r.rank.routine && !cooled && !r.wasRead && r.rank.hands && !r.specialist &&
                 !occupied.has(name) && groups.trial.length<8) {
        groups.trial.push(r);
        occupied.add(name);
      } else groups.other.push(r);
    }
    return groups;
  }
  const majorRelease=r=>(r.watch||[]).find(v=>v.stable && v.major && v.url && v.evidence && v.at);
  function revision(r) {
    const change=r.repoId && majorRelease(r);
    return identity(r)+(change?'@'+change.url:'');
  }
  function historyFor(log,day,rows=[]) {
    const saved={};
    const recent=new Set(),products=new Set(),last=new Map(),counts={};
    const indexed=new Map(rows.map(r=>[identity(r),r]));
    for (const [date,keys] of Object.entries(log||{})) {
      const age=(Date.parse(day)-Date.parse(date))/86400000;
      if (!Array.isArray(keys) || !(age>=0 && age<7)) continue;
      saved[date]=keys.filter(k=>typeof k==='string').slice(0,48);
      if (age>0) saved[date].forEach(k=>{
        const id=k.startsWith('repo-')?k.split('@')[0]:k;
        recent.add(k);
        recent.add(id);
        if (!last.has(id) || last.get(id)<date) last.set(id,date);
        const row=indexed.get(id);
        if (!row) return;
        if (age<=2 && product(row)) products.add(product(row));
        const group=row.jobs?.[0] || evaluate(row).topic;
        if (group) counts[group]=(counts[group]||0)+1;
      });
    }
    function record({results,explore}) {
      const displayed=results.flatMap(r=>r.match ? [r,r.match] : [r]);
      if (explore) displayed.push(explore);
      const keys=new Set(saved[day]||[]);
      displayed.forEach(r=>keys.add(revision(r)));
      return {...saved,[day]:Array.from(keys).slice(-48)};
    }
    return {recent,record,products,last,counts};
  }
  // Use concrete capabilities and the route to try them, not a publisher whitelist.
  function practicalTier(r) {
    if (!r.ai || r.specialist || r.central===false) return 0;
    const text=[r.title,r.impact,r.step].join(' ');
    if (/编程|自动化|代码审查|代码评审|工具调用|跨应用|电脑操作|操作电脑|桌面操控|工作流|coding agent|computer use|claude code|codex|\bmcp\b/i.test(text)) return 3;
    if (/语音|视频|网页|浏览器|本地|推理|渲染|图像|游戏|webgpu|on.device|inference|voice|browser/i.test(text)) return 2;
    return r.frontier || r.trial || r.tutorial ? 1 : 0;
  }
  // One protected news position. Never turn the editorial priority into a public popularity score.
  function changePriority(r) {
    if (!r.milestone || !(r.kind==='报道' && r.proof || r.launch && eligible(r)) || r.age<0 || r.age>6 || r.rank?.less || r.rank?.digest) return 0;
    if (r.launch) return 100-10*r.age;
    return 50+r.milestone.weight*7-3*r.age+Math.min(r.proof,2)+(r.target?18:r.focus?11:0)+2*practicalTier(r);
  }
  // Require useful evidence before mixing formats. A second option uses the same slot.
  function compose(ranked,limit,recent=new Set(),{issueDay,products=new Set(),last=new Map(),counts={},mode='daily',skip=new Set(),job=''}={}) {
    const used=new Set(),topics=new Set(),kinds=new Set(),covered=new Set(),results=[];
    const cooling=r=>{
      if (recent.has(revision(r))) return true;
      if (!recent.has(identity(r))) return false;
      const release=r.repoId && majorRelease(r);
      return !release || !last.has(identity(r)) || release.at.slice(0,10)<=last.get(identity(r));
    };
    const availableNow=ranked.filter(r=>r.age>=0 && r.age<=6 && !skip.has(identity(r)) &&
      !r.rank.less && !r.rank.routine && eligible(r) && (!r.rank.digest || r.target) &&
      (!job || r.jobs?.includes(job)) && (mode!=='try' || r.rank.hands) &&
      (r.launch || r.target || r.focus || r.rank.selected || r.rank.utility>=70 && r.score>=58));
    const candidates=availableNow.filter(r=>(!r.anchor || mode==='daily' && r.day===issueDay) &&
      (mode!=='daily' || !cooling(r)));
    // Use exposure only as a tiebreaker. Do not override explicit interests or evidence.
    function adjusted(r) {
      if (r.target || r.focus || r.rank.selected) return r.score;
      const repeated=Math.min(3,counts[groupOf(r)] || 0);
      return r.score-repeated-(r.anchor?6:0)-(products.has(product(r))?5:0)+practicalTier(r);
    }
    if (products.size || issueDay || job || Object.keys(counts).length) candidates.sort((a,b)=>adjusted(b)-adjusted(a));
    const identities=r=>[r.url,r.original,r.repoId,r.title.trim().toLowerCase()].filter(Boolean);
    const unused=r=>identities(r).every(k=>!used.has(k));
    const reserve=r=>identities(r).forEach(k=>used.add(k));
    function take(r) {
      reserve(r);
      const match=r.compareWith && candidates.find(other=>other.repoId===r.compareWith && unused(other));
      if (match) reserve(match);
      if (product(r)) covered.add(product(r));
      if (match && product(match)) covered.add(product(match));
      kinds.add(r.kind);
      topics.add(groupOf(r));
      results.push({...r,match});
    }
    const available=r=>unused(r) && (r.launch || r.target || r.focus || r.rank.interest>=55);
    let priority=mode==='daily' && !job && limit>0 && candidates.filter(r=>available(r) && changePriority(r))
      .sort((a,b)=>changePriority(b)-changePriority(a)||b.score-a.score)[0];
    // A previous pick is an unread reminder only when there is no other useful news.
    // It cannot take another position or hide a new event for the same product.
    if (!priority && mode==='daily' && !job && limit>0 &&
        !candidates.some(r=>r.kind==='报道' && available(r) && (r.target || r.focus || r.central || r.ai))) {
      priority=availableNow.filter(r=>!r.anchor && cooling(r) && available(r) && changePriority(r))
        .sort((a,b)=>(last.get(identity(a))||'').localeCompare(last.get(identity(b))||'') || changePriority(b)-changePriority(a))[0];
    }
    if (priority) take({...priority,important:true,reason:'重大进展 · '+priority.milestone.label});
    const explicit=candidates.find(r=>r.exact && r.rank.hands && available(r));
    if (explicit && results.length<limit) take(explicit);
    const currentNews=candidates.filter(r=>r.kind==='报道' && r.day===issueDay && available(r));
    const everyday=currentNews.filter(r=>r.target || r.focus || r.rank.selected || !r.specialist);
    const fresh=!priority && everyday.find(r=>r.target || r.focus || r.rank.selected || (r.central ?? r.ai)!==false);
    while (results.length<limit) {
      // Reserve the first news position for the current edition. A public lead is a jump link.
      const due=fresh && unused(fresh);
      const choices=candidates.filter(r=>available(r) && (!r.anchor || r===fresh) &&
        (!due || r.kind!=='报道' || r===fresh));
      if (!choices.length) break;
      if (due && (results.length>0 || limit===1)) {
        take(fresh);
        continue;
      }
      // Keep the strongest actionable AI candidates in play even if a different
      // format could fill an empty slot. Explicit choices override this preference.
      const preferred=choices.filter(r=>r.target || r.focus || r.rank.selected || (r.central ?? r.ai)!==false);
      const range=preferred.length ? preferred : choices;
      const alternatives=range.filter(r=>r.target || !covered.has(product(r)));
      const pool=alternatives.length?alternatives:range;
      const distinct=r=>!topics.has(groupOf(r));
      const different=r=>!kinds.has(r.kind);
      const current=r=>r.age<=2;
      const complement=due && pool.find(r=>current(r) && groupOf(r)!==groupOf(fresh) &&
        adjusted(r)>=adjusted(pool[0])-3);
      const next=pool.find(r=>(r.target || r.focus) && distinct(r) && current(r)) ||
        (mode==='daily' && !job && results.length===1 && !kinds.has('项目') &&
          (pool.find(r=>r.repoId && r.rank.hands && r.ai && current(r) && distinct(r)) ||
           pool.find(r=>r.repoId && r.rank.hands && r.ai && current(r)))) ||
        (mode==='daily' && !job && results.length===2 && !kinds.has('材料') &&
          pool.find(r=>r.kind==='材料' && r.ai && (r.step || r.tutorial || r.practice) && current(r))) ||
        (mode==='try' && results.length>0 && pool.find(r=>r.tool && distinct(r))) ||
        (mode==='try' && pool.find(r=>current(r) && distinct(r) && r.rank.job && r.tool)) ||
        (mode==='try' && pool.find(r=>current(r) && distinct(r) && r.rank.job)) ||
        (results.length===0 && pool.find(r=>r.rank.hands && r.ai && current(r) && (!due || groupOf(r)!==groupOf(fresh)))) ||
        complement ||
        pool.find(r=>current(r) && distinct(r) && different(r)) ||
        pool.find(r=>current(r) && different(r)) || pool.find(r=>distinct(r) && different(r)) ||
        pool.find(r=>current(r) && distinct(r)) ||
        pool.find(distinct) || pool[0];
      take(next);
    }
    // One recent, usable tool outside the usual subjects. Never fall back to a muted topic.
    const explore=mode==='daily' && !job ? candidates.find(r=>r.kind==='项目' && !r.target && !r.focus && !r.related && !r.avoid &&
      unused(r) && !topics.has(groupOf(r)) && r.rank.interest<70 && (r.rank.newRepo || r.firstPick)) : undefined;
    const hasMore=candidates.some(r=>unused(r) && !r.anchor && available(r));
    return {results,explore,hasMore};
  }
  // Pair evidence on different days. A shared task is a reading path, not proof
  // of adoption or growth. Show both dates and direct links, even for past pilots.
  function directions(ranked,limit,job='',paths={}) {
    const rows=ranked.filter(r=>r.age>=0 && r.age<=6 && (r.central ?? r.ai) && eligible(r) &&
      !r.rank.less && !r.rank.digest && r.jobs?.length && (!job || r.jobs.includes(job)));
    const owner=r=>r.repoId ? r.title.split('/')[0].toLowerCase() : '';
    const groups=[],used=new Set(),taken=new Set();
    const projects=rows.filter(r=>r.repoId && r.rank.hands);
    const news=rows.filter(r=>!r.repoId && (r.frontier || r.practice || r.rank.hands));
    const routes=[];
    for (const signal of [...news,...projects]) {
      for (const key of signal.paths || []) {
        const route=paths[key];
        if (!route || (job && !signal.jobs.includes(job))) continue;
        for (const example of projects) {
          if (example.day===signal.day || !example.paths?.includes(key) || example.original===signal.original ||
            owner(example)===owner(signal) || example.team && example.team===signal.team) continue;
          const relevance=signal.score+example.score+(signal.repoId?0:7)+(example.rank.job===route.job?3:0)+
            (signal.paths[0]===key?4:0)+(example.paths[0]===key?4:0)+(signal.tool?5:0);
          routes.push({job:route.job,key,signal,example,relevance,route});
        }
      }
    }
    routes.sort((a,b)=>b.relevance-a.relevance);
    for (const distinct of [true,false]) {
      for (const group of routes) {
        const {key,signal,example}=group;
        if (used.has(identity(signal)) || used.has(identity(example)) || taken.has(key) ||
            distinct && groups.some(g=>g.job===group.job)) continue;
        groups.push(group);
        used.add(identity(signal));
        used.add(identity(example));
        taken.add(key);
        if (groups.length>=limit) return groups;
      }
    }
    return groups;
  }
  function feedback(all,pins,meta,options,today) {
    const boosts={},avoid={},affinity={},stages={},work={},muted=new Set(options.hidden);
    if (options.learn===false) return {boosts,avoid,affinity,stages,work};
    const increase=(table,key,amount)=>{if(key)table[key]=Math.min(5,(table[key]||0)+amount);};
    const strengths={'准备尝试':3,'想试试':3,'正在体验':4,'已经在用':5};
    const paused=new Set();
    for (const r of pins) {
      const stage=meta(r.key).stage;
      if (stage==='暂不考虑' || muted.has(r.key)) { paused.add(r.key); continue; }
      // Trying a tool indicates interest, not an endorsement of the result.
      const strength=stage==='已经验证' && r.repoId ? 2 : Object.hasOwn(strengths,stage)?strengths[stage]:1;
      const name=strength>1?stage:'收藏';
      stages[name]=(stages[name]||0)+1;
      increase(affinity,product(r),strength);
      increase(work,r.jobs?.[0],strength);
      const topic=evaluate(r).topic;
      for (const t of r.topics||[]) increase(boosts,t,t===topic?strength:1);
    }
    const trials=new Set();
    for (const r of all) {
      const when=options.helpful?.[r.key];
      if (when && when<=today && Date.parse(today)-Date.parse(when)<14*86400000 && !muted.has(r.key) && !paused.has(r.key)) {
        // Recent explicit feedback fades before it expires. A stored project stage
        // remains an independent, durable preference.
        const strongest=Date.parse(today)-Date.parse(when)<7*86400000;
        if (r.jobs?.length) increase(work,r.jobs[0],strongest?4:2);
        else increase(boosts,evaluate(r).topic,strongest?3:1);
        increase(affinity,product(r),strongest?2:1);
        stages['有用']=(stages['有用']||0)+1;
      } else if (!muted.has(r.key) && !paused.has(r.key)) {
        // A deliberate visit to an example is weak evidence. Auto-read is never input.
        const opened=options.trial?.[r.key],task=r.jobs?.[0];
        if (task && opened && opened<=today && Date.parse(today)-Date.parse(opened)<7*86400000 && !trials.has(task)) {
          trials.add(task);
          increase(work,task,1);
          stages['打开上手指南']=(stages['打开上手指南']||0)+1;
        }
      }
      const day=options.dismissed?.[r.key];
      if (muted.has(r.key) && day && day<=today && Date.parse(today)-Date.parse(day)<14*86400000) {
        const name=product(r), task=r.jobs?.[0];
        // Skipping one product should not mute an entire field like AI programming.
        if (name) affinity[name]=Math.max(-5,(affinity[name]||0)-4);
        else {
          increase(avoid,evaluate(r).topic,1);
          if (task) work[task]=Math.max(-5,(work[task]||0)-2);
        }
      }
    }
    return {boosts,avoid,affinity,stages,work};
  }
  return {evaluate,eligible,compose,feedback,rationale,feedbackSummary,historyFor,directions,identity,product,changePriority,arrivals,inbox};
})();
