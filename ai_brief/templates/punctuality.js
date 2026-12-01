(() => {
  const section = document.querySelector('#punctuality');
  const list = section.querySelector('.morning-list');
  const recorded = new Map(Array.from(list.children, item => [item.dataset.morning, item]));
  const hkOffsetMs = 8 * 60 * 60 * 1000;
  const dayMs = 24 * 60 * 60 * 1000;
  const isoDay = timestamp => new Date(timestamp).toISOString().slice(0, 10);

  function updateWindow() {
    const now = Date.now();
    // The HK 08:00 deadline falls at UTC midnight, every day.
    const today = isoDay(now + hkOffsetMs);
    const lastDue = isoDay(now);
    const slot = today + (today === lastDue ? '-due' : '-pending');
    if (section.dataset.slot === slot) return;
    section.dataset.slot = slot;
    if (today < section.dataset.first) return;
    let due = 0, early = 0, late = 0;
    const rows = [];
    for (let stamp = Date.parse(lastDue) - 6 * dayMs; stamp <= Date.parse(today); stamp += dayMs) {
      const day = isoDay(stamp);
      if (day < section.dataset.first) continue;
      const reached = day <= lastDue;
      let row = recorded.get(day);
      if (!row) {
        row = document.createElement('li');
        row.dataset.morning = day;
        const time = document.createElement('time');
        time.dateTime = time.textContent = day;
        row.append(time, ' ', document.createElement('span'));
      }
      const verified = Date.parse(row.dataset.verified);
      if (reached) {
        due++;
        if (verified < stamp) early++;
        else if (Number.isFinite(verified)) late++;
      }
      if (!row.dataset.verified) row.querySelector('span').textContent = reached ? '缺少核验记录' : '尚未到 08:00';
      rows.push(row);
    }
    list.replaceChildren(...rows.reverse());
    section.querySelector('#morning-count').textContent =
      '已到 08:00 的 ' + due + ' 日中，' + early + ' 日提前核验，' + late + ' 日首次核验较晚，' + (due - early - late) + ' 日缺少记录。';
  }
  updateWindow();
  window.addEventListener('pageshow', updateWindow);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) updateWindow(); });
})();
