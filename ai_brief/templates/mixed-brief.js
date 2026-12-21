// Match only local preferences. The public ranking and archive stay independent.
function mixedBrief(home, news, projects, mode, latest, previews=new Map()) {
  const store = window.briefStore;
  const jobs=JSON.parse(document.querySelector('#catch-jobs')?.textContent || '{}');
  const tasks=item=>(item.dataset.jobs || '').split(' ').filter(Boolean);
  const names = JSON.parse(document.querySelector('#catch-interests').textContent);
  let pref;
  try { pref = JSON.parse(localStorage.getItem(home + '#interests')); } catch {}
  const opt = t => {
    const setting = pref?.topics?.[t];
    return setting?.until && setting.until <= store.today() ? '' : setting?.mode;
  };
  const topics = item => item.dataset.interests.split(' ').filter(Boolean);
  const key = item => item.dataset.changeId ? 'developers/#saved:' + item.dataset.changeId
    : item.dataset.for.replace('/item-', '/#item-').replace(/\/$/, '');
  const saved = k => { try { return store.saved(k); } catch { return false; } };
  const seen=new Map();
  for (const item of document.querySelectorAll('article[data-interests]')) {
    const id=key(item);
    seen.set(id,{key:id,repoId:item.dataset.changeId,title:item.querySelector('h2')?.textContent || '',topics:topics(item),jobs:tasks(item)});
  }
  const records=[...seen.values()];
  const {boosts,avoid,affinity,work}=window.briefRank.feedback(records,records.filter(r=>saved(r.key)),
    id=>store.metadata(id),pref||{},store.today());
  const ranked = [];
  let log;
  try { log=JSON.parse(localStorage.getItem(home+'#desk-picks-v1')); } catch {}
  const prior=window.briefRank.historyFor(log,latest,records).recent;
  for (const item of [...news, ...projects]) {
    const d = item.dataset, id = key(item), repo = !!d.changeId;
    const day = repo ? item.querySelector('[data-log-type]:not([hidden])').dataset.day : d.date;
    const tags = topics(item);
    const text = [...item.querySelectorAll('h2, p, .change-highlight a')].filter(el => !el.closest('[data-log-type]'))
      .map(el => el.textContent).join(' ').toLowerCase();
    const word = Array.isArray(pref?.words) && pref.words.find(w => typeof w === 'string' && w && text.includes(w.toLowerCase()));
    const follow = tags.find(t => opt(t) === 'follow'), pin = tags.filter(t => boosts[t]).sort((a,b)=>boosts[b]-boosts[a])[0];
    const meta = store.metadata(id);
    if (mode === 'brief' && (d.proof === '0' || tags.some(t => opt(t) === 'mute') ||
        pref?.hidden?.includes?.(id) || (saved(id) && meta.stage === '暂不考虑'))) continue;
    const end = repo ? document.querySelector('#project-updates').dataset.last : latest;
    const age = Math.max(0, (Date.parse(end)-Date.parse(day)) / 86400000);
    const tracked = repo && saved(id) && [...item.querySelectorAll('[data-log-type]:not([hidden])')].some(entry=>{
      const log=entry.dataset;
      return log.logType!=='heat' && (meta.seenAt ? Date.parse(log.at)>meta.seenAt : meta.seen && log.day>meta.seen);
    });
    const inUse = tracked && meta.stage==='已经在用';
    const title = item.querySelector('h2').textContent;
    const {score,topic:focus,digest,job,selected,less}=window.briefRank.evaluate({title,summary:text,topics:tags,day,
      ai:d.ai==='1',central:d.central==='1',frontier:d.frontier==='1',jobs:tasks(item),
      specialist:d.specialist==='1',access:d.access?.split(' '),
      kind:repo?'项目':'报道',major:d.kind==='major',trial:repo,step:repo,created:d.created,
      growth:d.growth ? Number(d.growth) : null, industry:repo ? null : Number(d.score)},
      {age,current:opt,word:tracked||word,followed:follow,related:boosts[pin],affinity,work,job:pref?.job,
       avoid:avoid[window.briefRank.evaluate({title,topics:tags}).topic]});
    if (mode==='brief' && (digest || less) && !word && !tracked) continue;
    const reason = inUse ? '在用工具更新' : tracked ? '收藏有进展' : word ? '关键词 · ' + word : follow ? '关注 · ' + names[follow] :
      selected ? '当前用途 · '+jobs[job] : pin ? '收藏相关 · ' + names[pin] : jobs[job] || names[focus] || '行业动态';
    const updateBonus = inUse ? (d.kind==='major'?18:8) : 0;
    const priority = !repo && d.changeWeight && !less && !digest ? window.briefRank.changePriority({
      kind:'报道',proof:Number(d.proof),age,target:word,focus:follow,milestone:{weight:Number(d.changeWeight)},
      ai:d.ai==='1',central:d.central==='1',title
    }) : 0;
    const repeated=prior.has(repo?'repo-'+d.changeId:id) && !tracked;
    const preview=previews.get(repo?'developers/projects/'+d.changeId+'/':d.for);
    const updated=Date.parse(repo?d.seenThrough:d.at);
    const shown=!!preview && !tracked && !(updated>preview);
    ranked.push({item,day,repo,priority,repeated,shown,score:score+(selected?10:0)+updateBonus,reason,family:d.family || id});
  }
  ranked.sort((a,b) => (mode === 'brief' ? Number(a.repeated)-Number(b.repeated) || b.score-a.score : 0) || b.day.localeCompare(a.day));
  if (mode !== 'brief') return ranked;
  // Use the same eligibility and family rules on every pass. Never demote a new
  // release on a watched project just because its repository appeared earlier.
  const chosen=[], used=new Set();
  const unseen=ranked.filter(r=>!r.shown);
  const complement=unseen.length<ranked.length && unseen.length>0;
  for (const pool of [unseen,ranked.filter(r=>r.shown)]) {
    if (chosen.length>=5) break;
    const lead=pool.filter(r=>r.priority && !used.has(r.family))
      .sort((a,b)=>Number(a.repeated)-Number(b.repeated)||b.priority-a.priority)[0];
    const add=row=>{
      if (chosen.length===5 || used.has(row.family)) return;
      used.add(row.family);
      row.complement=complement;
      chosen.push(row);
    };
    if (lead) {
      lead.reason='重大进展 · '+lead.item.dataset.changeLabel;
      add(lead);
    }
    for (const row of pool) {
      if (chosen.filter(r=>r.repo===row.repo).length<(row.repo?2:3)) add(row);
    }
    for (const row of pool) add(row);
  }
  return chosen;
}
