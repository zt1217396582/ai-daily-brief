// Shared by the daily desk and the three-minute catch-up view. No persisted reader data here.
window.briefRank ||= (() => {
  const defaults={desktop:96,coding:90,game:85,graphics:80,models:84,creative:82,tools:63,ml:47,infra:38};
  const background=/融资|估值|收购|监管|政策|法案|企业采购|战略合作|集群|数据中心|超算|superpod|运营活动|手游|新赛季|公测|财报|政务|融资轮|高管|股价|conference|call for proposals/i;
  const direct=/订阅|额度|涨价|降价|本地部署|显存|可下载|开源插件|免费开放|停止服务|停止支持|下架|(?:API|token).{0,6}(?:费用|定价|价格|限额)|兼容性/i;
  const practical=/实测|基准|对比|演示|工作流|调试|代码审查|代码评审|自动修复|集成|插件|编程|操作电脑|工具调用|兼容|编辑器|截图|渲染|帧时间|部署|tutorial|how to|workshop|plugin|mcp|codex|claude code/i;
  const capability=/新增|上线|正式开放|推出|开源|首个|首次|更新|集成|发布|新版本|支持|允许|增加|引入|降低|减少|加速|节省|new feature/i;
  const bound=n=>Math.max(0,Math.min(100,n));
  function evaluate(r,{current,related=0,word=false,followed=false,age=0}={}) {
    const tags=r.topics || [], text=[r.title,r.summary,r.impact].join(' ');
    const project=r.kind==='项目', guide=r.kind==='材料';
    const less=tags.some(t=>current?.(t)==='less');
    const digest=background.test(r.title) && !direct.test(r.title);
    const topic=tags.slice().sort((a,b)=>(defaults[b]||0)-(defaults[a]||0))[0];
    const base=defaults[topic] || 22;
    const interest=less ? 5 : word ? 100 : followed ? 99 :
      bound(base+Math.min(26,related*6));
    const hands=!!(r.trial && r.step) || !!(guide && r.tutorial);
    const relevant=direct.test(text) || practical.test(text) || /操控电脑|桌面操作|自动审查|生成音乐|图像编辑|面部绑定|autofix/i.test(text);
    const utility=digest ? 10 : hands ? 100 : direct.test(text) ? 93 :
      relevant ? 84 : r.impact ? 52 : 25;
    const launch=Date.parse(r.day+'T23:59:59+08:00')-Date.parse(r.created);
    const newRepo=project && launch>=0 && launch<8*86400000;
    const novelty=bound((newRepo || r.major ? 100 : capability.test(text) ? 85 : guide ? 73 : 52) - 9*age);
    const growth=bound(r.growth ?? 50), industry=bound(r.industry ?? 50);
    const score=interest*.4+utility*.25+novelty*.15+growth*.1+industry*.1;
    const basis=direct.test(text) ? '费用与使用条件' : guide ? '附操作步骤' :
      hands ? '附试用入口' : relevant ? '可用于实际工作' : '';
    return {score,topic,interest,utility,novelty,digest,less,basis,newRepo};
  }
  function eligible(r) {
    if (r.kind==='报道') return r.proof>0 && !!r.original;
    if (r.kind==='项目') return !!(r.trial && r.step && r.original);
    return r.kind==='材料' && !!(r.tutorial && r.step);
  }
  // Require useful evidence before mixing formats. A second option uses the same slot.
  function compose(ranked,limit) {
    const used=new Set(),topics=new Set(),kinds=new Set(),results=[];
    const candidates=ranked.filter(r=>r.age<=6 && !r.rank.less && eligible(r) &&
      (!r.rank.digest || r.target) && (r.target || r.focus || r.rank.utility>=70 && r.score>=58));
    const identities=r=>[r.url,r.original,r.repoId,r.title.trim().toLowerCase()].filter(Boolean);
    const unused=r=>identities(r).every(k=>!used.has(k));
    const reserve=r=>identities(r).forEach(k=>used.add(k));
    function take(r) {
      reserve(r);
      const match=r.compareWith && candidates.find(other=>other.repoId===r.compareWith && unused(other));
      if (match) reserve(match);
      kinds.add(r.kind);
      topics.add(r.rank.topic);
      results.push({...r,match});
    }
    const available=r=>unused(r) && (r.target || r.focus || r.rank.interest>=55);
    while (results.length<limit) {
      const pool=candidates.filter(available);
      if (!pool.length) break;
      const distinct=r=>!topics.has(r.rank.topic);
      const different=r=>!kinds.has(r.kind);
      const current=r=>r.age<=2;
      const next=pool.find(r=>r.target && distinct(r) && current(r)) ||
        pool.find(r=>current(r) && distinct(r) && different(r)) ||
        pool.find(r=>current(r) && different(r)) || pool.find(r=>distinct(r) && different(r)) ||
        pool.find(r=>current(r) && distinct(r)) ||
        pool.find(distinct) || pool[0];
      take(next);
    }
    // One recent, usable tool outside the usual subjects. Never fall back to a muted topic.
    const explore=candidates.find(r=>r.kind==='项目' && !r.target && !r.focus && !r.related &&
      unused(r) && !topics.has(r.rank.topic) && r.rank.interest<70 && (r.rank.newRepo || r.firstPick));
    return {results,explore};
  }
  return {evaluate,eligible,compose};
})();
