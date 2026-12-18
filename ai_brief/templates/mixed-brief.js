// Match only local preferences. The public ranking and archive stay independent.
function mixedBrief(home, news, projects, mode, latest) {
  const store = window.briefStore;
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
    seen.set(id,{key:id,title:item.querySelector('h2')?.textContent || '',topics:topics(item)});
  }
  const records=[...seen.values()];
  const {boosts,avoid,affinity}=window.briefRank.feedback(records,records.filter(r=>saved(r.key)),
    id=>store.metadata(id),pref||{},store.today());
  const ranked = [];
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
    const tracked = repo && saved(id) && Date.parse(d.seenThrough) > (meta.seenAt || 0);
    const title = item.querySelector('h2').textContent;
    const {score,topic:focus,digest}=window.briefRank.evaluate({title,summary:text,topics:tags,day,
      kind:repo?'项目':'报道',major:d.kind==='major',trial:repo,step:repo,created:d.created,
      growth:d.growth ? Number(d.growth) : null, industry:repo ? null : Number(d.score)},
      {age,current:opt,word:tracked||word,followed:follow,related:boosts[pin],affinity,
       avoid:avoid[window.briefRank.evaluate({title,topics:tags}).topic]});
    if (mode==='brief' && digest && !word && !tracked) continue;
    const reason = tracked ? '收藏有进展' : word ? '关键词 · ' + word : follow ? '关注 · ' + names[follow] :
      pin ? '收藏相关 · ' + names[pin] : names[focus] || '行业动态';
    ranked.push({item, day, repo, score, reason, family:d.family || id});
  }
  ranked.sort((a,b) => (mode === 'brief' ? b.score-a.score : 0) || b.day.localeCompare(a.day));
  if (mode !== 'brief') return ranked;
  // Leave space for two hands-on projects when available. Never fill with heat-only entries.
  const chosen = [], used = new Set();
  for (const row of ranked) {
    if (used.has(row.family) || chosen.filter(r => r.repo === row.repo).length >= (row.repo ? 2 : 3)) continue;
    used.add(row.family);
    chosen.push(row);
  }
  for (const row of ranked) {
    if (chosen.length >= 5) break;
    if (!used.has(row.family)) { chosen.push(row); used.add(row.family); }
  }
  return chosen.sort((a,b) => b.score-a.score);
}
