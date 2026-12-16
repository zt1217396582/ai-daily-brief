// Match only local preferences. The public ranking and archive stay independent.
function mixedBrief(home, news, projects, mode, latest) {
  const store = window.briefStore;
  const names = JSON.parse(document.querySelector('#catch-interests').textContent);
  const weight = {coding:22, tools:18, game:17, graphics:17, ml:13, infra:9};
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
  const pins = new Set();
  for (const item of document.querySelectorAll('article[data-interests]')) {
    const id = key(item);
    if (saved(id) && store.metadata(id).stage !== '暂不考虑') topics(item).forEach(t => pins.add(t));
  }
  const ranked = [];
  for (const item of [...news, ...projects]) {
    const d = item.dataset, id = key(item), repo = !!d.changeId;
    const day = repo ? item.querySelector('[data-log-type]:not([hidden])').dataset.day : d.date;
    const tags = topics(item).sort((a,b) => weight[b]-weight[a]);
    const text = [...item.querySelectorAll('h2, p, .change-highlight a')].filter(el => !el.closest('[data-log-type]'))
      .map(el => el.textContent).join(' ').toLowerCase();
    const focus = (d.focus || '').split(' ').filter(Boolean).sort((a,b) => weight[b]-weight[a])[0] || tags[0];
    const word = Array.isArray(pref?.words) && pref.words.find(w => typeof w === 'string' && w && text.includes(w.toLowerCase()));
    const follow = tags.find(t => opt(t) === 'follow'), pin = tags.find(t => pins.has(t));
    const meta = store.metadata(id);
    if (mode === 'brief' && (d.proof === '0' || tags.some(t => opt(t) === 'mute') ||
        pref?.hidden?.includes?.(id) || (saved(id) && meta.stage === '暂不考虑'))) continue;
    const end = repo ? document.querySelector('#project-updates').dataset.last : latest;
    const age = Math.max(0, (Date.parse(end)-Date.parse(day)) / 86400000);
    const heat = repo ? ({major:59,new:56,update:47}[d.kind] || 45) : Number(d.score);
    const tracked = repo && saved(id) && Date.parse(d.seenThrough) > (meta.seenAt || 0);
    const affinity = tracked ? 44 : word ? 40 : follow ? 34 : pin ? 26 : weight[focus] || 0;
    const title = item.querySelector('h2').textContent;
    const actionable = repo ? 0 : /融资|贷款|人事任命|年度人物/.test(title) ? -10 :
      /正式开放|正式上线|开源|更新|工具调用|基准|代码审查|沙箱/.test(title) ? 5 : 0;
    const score = heat + actionable + (tags.some(t => opt(t) === 'less') ? -20 : affinity) - age * 1.6;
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
