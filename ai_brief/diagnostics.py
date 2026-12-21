"""Build the public production dashboard from local immutable records."""
from collections import Counter
from datetime import date, datetime, timedelta
from statistics import median

from .brief import read
from .costs import estimate
from .evidence import coverage, distinct, refs_for, credited, at_cutoff, WINDOW
from .observations import snapshots
from .sources import HK, zoned_timestamp
from ops.punctuality import morning_records

ROLLOUT = date(2026,12,15)
PHASES = (("计划至创建", "scheduled", "created"), ("等待开工", "created", "started"),
          ("生成与构建", "started", "site_ready"), ("部署与核验", "site_ready", "verified_public"))


def elapsed_seconds(start, end):
    a,b = zoned_timestamp(start),zoned_timestamp(end)
    if a and b and a<=b:
        return int((b-a).total_seconds())


def duration(value):
    if value is None:
        return "—"
    minutes, seconds = divmod(int(value),60)
    hours, minutes = divmod(minutes,60)
    return (f"{hours} 小时 " if hours else "")+(f"{minutes} 分 " if minutes else "")+f"{seconds} 秒"


def delivery_stats(receipts, now, first=ROLLOUT):
    local = now.astimezone(HK)
    last = local.date()-timedelta(days=int(local.hour<8))
    days = [last-timedelta(days=n) for n in range(30)]
    sampled = [d for d in days if d>=first]
    results = morning_records(sampled,receipts.values(),local)
    runs = [receipts.get(str(d-timedelta(days=1)),{}) for d in days[:7]]
    rows = []
    for label,start,end in PHASES:
        values = [delta for r in runs if not r.get("provisional")
                  and (delta:=elapsed_seconds(r.get(start),r.get(end))) is not None]
        rows.append(dict(name=label,count=len(values),seconds=median(values) if values else None))
    return dict(phases=rows,first=str(first),sample=len(results),on_time=sum(r["early"] for r in results),
                due=min(7,len(results)),early=sum(r["early"] for r in results[:7]))


def outcomes(issues, receipts, now):
    """Attribute actual searches, checks and newly paired articles separately."""
    from collections import defaultdict
    from .coverage_search import domain
    groups, outlets = defaultdict(list), defaultdict(Counter)
    queries, completions = defaultdict(list), set()
    cost, missing, in_time = 0, False, 0
    for issue in issues:
        day = issue["date"]
        quality = issue.get("quality",{})
        evidence = issue.get("evidence",{})
        originals = {}
        for story in issue["stories"]:
            if story.get("source"):
                originals[story["source"]["url"]] = story
            if story.get("topic"):
                groups[story["topic"]].append(dict(date=day,stories=[story]))
        for row in quality.get("evidence_searches",[]):
            if not row.get("deferred"):
                queries["首发",row["goal"]].append(row)
        for row in evidence.get("searches",{}).values():
            queries["刊后",row["goal"]].append(row)
        for url,status in quality.get("full_checks",{}).items():
            outlets[domain(url)]["首发"] += 1
            outlets[domain(url)]["核实"] += status=="verified"
        for row in evidence.get("attempts",{}).values():
            if row.get("url"):
                tally = outlets[domain(row["url"])]
                tally["刊后"] += 1
                tally["核实"] += row["status"]=="verified"
        automatic = [r for r in evidence.get("items",[]) if r.get("method")!="editor"]
        if evidence.get("usage") or automatic or evidence.get("searches"):
            price = estimate(evidence.get("usage",{}))
            missing |= price is None
            cost += price or 0
        start = zoned_timestamp((receipts.get(day) or {}).get("verified_public"))
        for item in automatic:
            stamp = zoned_timestamp(item.get("checked_at"))
            story = originals.get(item.get("original"))
            key = day,item.get("original")
            if not stamp or stamp>now or not story or key in completions or story.get("count",0)>=2:
                continue
            if at_cutoff(story,stamp-timedelta(microseconds=1))<2<=at_cutoff(story,stamp):
                completions.add(key)
                in_time += int(bool(start and not story.get("added") and start<=stamp<=start+WINDOW))
    rows = []
    for (phase,goal),calls in queries.items():
        amounts = [q.get("usd") for q in calls]
        rows.append(dict(phase=phase,goal=goal,calls=len(calls),links=sum(len(q.get("urls",[])) for q in calls),
                         readable=sum(q["readable"] for q in calls) if all("readable" in q for q in calls) else None,
                         cost=sum(amounts) if None not in amounts else None))
    subjects = [(key,coverage(batch,receipts,now)) for key,batch in groups.items()]
    top = sorted(outlets.items(),key=lambda pair:(-pair[1]["核实"],-pair[1]["首发"]-pair[1]["刊后"],pair[0]))
    return dict(topics=sorted(subjects,key=lambda pair:-pair[1]["total"]),hosts=top,searches=rows,
                completed=len(completions),in_time=in_time,usd=None if missing else cost,
                unit=cost/len(completions) if completions and not missing else None)


def pipeline(issues, receipts, now):
    cohort = [i for i in issues if not i.get("provisional")]
    checks = [i["quality"] for i in cohort if i.get("quality",{}).get("inspected")]
    before = sum(q.get("before_focused_search",{}).get("cross_sourced",0) for q in checks)
    after = sum(q.get("after_focused_search",{}).get("cross_sourced",0) for q in checks)
    cost, n, priced = 0,0,0
    for i in cohort:
        amounts = [estimate(i.get("usage",{}))]
        for extra in ("supplement","evidence"):
            usage = i.get(extra,{}).get("usage",{})
            if usage:
                amounts.append(estimate(usage))
        if None not in amounts:
            cost += sum(amounts)
            n += len(i["stories"])
            priced += 1
    checks_by_reason = Counter(a["status"] for i in cohort for a in
                               i.get("evidence",{}).get("attempts",{}).values())
    reviewed = {(i["date"],a["original"]) for i in cohort
                for a in i.get("evidence",{}).get("attempts",{}).values()}
    queries = [q for i in cohort for q in i.get("evidence",{}).get("searches",{}).values()]
    active = [a for i in cohort for a in i.get("evidence",{}).get("attempts",{}).values()
              if a.get("channel")=="search"]
    retries = [(row,i["supplement"]["attempts"].get(key)) for i in cohort
               for key,row in i.get("supplement",{}).get("date_retries",{}).items()]
    stories = [story for i in cohort for story in i["stories"]]
    primary = sum(any(credited(r)=="primary" and distinct([r]) for r in refs_for(s)) for s in stories)
    independent = sum(any(credited(r)=="independent" and distinct([r]) for r in refs_for(s)) for s in stories)
    from .boards import arrange
    required = [arrange([dict(s,heat=s.get("current_heat") or s.get("heat") or {"value":0})
                         for s in i["stories"]]) for i in cohort if all(s.get("source") and s.get("anchor")
                                                                      for s in i["stories"])]
    picks = [s for edition in required for s in edition["stories"][:edition["must"]]]
    targets = [t for q in checks for t in q.get("focused_targets",[])]
    return dict(outcomes=outcomes(cohort,receipts,now),first_targets=len(targets), already_sourced=sum(
                    (t.get("confirmed")==1 if "confirmed" in t else len(t["needed"])==1) for t in targets),
                primary=primary,independent=independent,
                picks=len(picks),paired_picks=sum(s["proof_count"]>=2 for s in picks),
                retries=len(retries),recovered=sum(r["status"]=="readable" for r,_ in retries),
                recovered_published=sum(result=="published" for _,result in retries),
                active_queries=len(queries), active_candidates=sum(len(q["urls"]) for q in queries),
                active_checked=len(active), active_verified=sum(a["status"]=="verified" for a in active),
                reviewed=len(reviewed),issues=len(cohort), evidence_results=checks_by_reason.most_common(),
                checked_pairs=sum(checks_by_reason.values()), coverage=coverage(cohort,receipts,now),
                inspected=sum(q["inspected"] for q in checks),
                readable=sum(q.get("readable_in_window",0) for q in checks),
                chosen=sum(q.get("after_focused_search",{}).get("events",0) for q in checks),
                dated=sum("after_focused_search" in q for q in checks),
                before=before, after=after, per_story=cost/n if n else None, priced=priced,
                cost=cost, stories=n, added=sum(len(i.get("evidence",{}).get("items",[])) for i in cohort))


def collection(root, now):
    # Count slots only after instrumentation started. A late sample is assigned to its actual slot.
    samples = {s["slot"]:s for s in snapshots(root,now.date()-timedelta(days=7)) if s.get("slot")}
    if not samples:
        return []
    recent = []
    first = zoned_timestamp(min(samples))
    for step in range(7*6):
        hour = now.replace(hour=4*(now.hour//4),minute=7,second=0,microsecond=0)
        slot = hour-timedelta(hours=step*4+(4 if now<hour else 0))
        if not first or slot<first:
            break
        item = samples.get(slot.isoformat())
        observed = item.get("observed") if item else None
        recent.append(dict(slot=slot.isoformat(),observed=observed,
                           seconds=elapsed_seconds(slot.isoformat(),observed)))
    return recent


def selection_review(root, editions, developers, projects, links, hot_projects=()):
    """Match by repository ID and original URL. No personal feedback enters this report."""
    from .desk import community_lead, event_links, source_references
    from .discovery import daily_step, series_by_id
    from .observations import identity, recent
    from .pool import batches
    if not editions:
        return
    end=date.fromisoformat(editions[0]["date"])+timedelta(days=1)
    start=end-timedelta(days=6)
    issues=[e for e in editions if str(start-timedelta(days=1))<=e["date"]<str(end)]
    period=[d for d in developers if str(start)<=d["date"]<=str(end)]
    snapshots_data=[b for b in batches(root,start) if b["date"]<=str(end)]
    series=series_by_id([*period,*snapshots_data])
    picks={r["id"] for d in period for r in d["cards"]}
    indexed={p["latest"]["id"]:p for p in projects}
    reasons={}
    for d in sorted(period,key=lambda r:r["date"]):
        reasons.update(d.get("discovery",{}).get("outcomes",{}))
    leaders=[]
    comparable=0
    from .hot_projects import peak
    for key,records in series.items():
        best=peak(records)
        if not best:
            continue
        comparable+=1
        if best["gain"]<=0:
            continue
        name=records[-1]["name"]
        known=indexed.get(key)
        status="本周精选" if key in picks else ("已有指南" if known else reasons.get(key,"未见项目卡"))
        url=f"../developers/projects/{key}/" if known else "https://github.com/"+name
        leaders.append(dict(id=key,name=name,url=url,status=status,reason=reasons.get(key, ""),**best))
    top=sorted(leaders,key=lambda r:(-r["gain"],r["id"]))[:20]
    leaders=top[:10]
    brief_ids = {p["id"] for p in hot_projects}
    for row in top:
        row["brief"] = row["id"] in brief_ids and row["id"] not in picks
    from .community import records, openings, ACCEPTED, REASONS
    stories = [s for issue in issues for s in issue["stories"] if s.get("source")]
    published = event_links(stories)
    referenced = source_references(stories)
    checked = {identity(u) for i in issues for u in i.get("quality", {}).get("inspected_urls", [])}
    briefs = {identity(r["url"]): r for r in links}
    manual = {}
    automatic = {}
    checks = list(records(root, start, end))
    for record in sorted(checks, key=lambda r: r["checked"]):
        dest = manual if record.get("recovery") else automatic
        key = record["id"]
        if dest.get(key, {}).get("status") not in ACCEPTED:
            dest[key] = record

    # Keep the historical cohort and denominator stable. A canonical dated section
    # and an incidental citation are useful context but not exact URL matches.
    discussion = {}
    archive = [s for s in snapshots(root, start) if s["observed"][:10] <= str(end)]
    discovered = openings(archive, datetime.combine(end, datetime.max.time(), HK))
    from .dev_sources import hot_discussion
    hot = {r["id"] for snap in archive for r in snap["items"] if hot_discussion(r)}
    retained = {r["id"] for snap in archive for r in snap["items"]
                if r.get("discussion", {}).get("route") in ("watch","release")}
    for row in recent(root, start, until=end):
        day = row.get("first", "")[:10]
        if not str(start) <= day <= str(end) or not row.get("discussion"):
            continue
        key = identity(row["url"])
        core = community_lead(dict(row, kind="discussion"), date.fromisoformat(day))
        if not key or key in discussion or not (core or key in discovered):
            continue
        hn = row["discussion"]
        result = automatic.get(key, {})
        if result.get("status") not in ACCEPTED and key in manual:
            result = manual[key]
        link = briefs.get(key)
        route = "pending"
        if key in published:
            status, route = "正式报道", "published"
        elif link:
            route = "editorial" if link.get("curated") else link.get("origin", "editorial")
            status = {"editorial": "编辑补读", "automatic": "自动补读", "official": "官方补读",
                      "recovery": "本次回查", "log": "开发日志"}.get(route, "补读")
        elif result.get("status") in ACCEPTED and identity(result["target"]) in published:
            status, route = "已引用具体公告段落", "section"
        elif key in referenced:
            status, route = "仅见原文引用", "reference"
        elif key in checked:
            status = "已检查，未刊出"
        else:
            status = "未见收录"
        reason = result.get("status", "")
        note = REASONS.get(reason) or ("HTTP " + reason[5:] if reason.startswith("http_") else reason)
        discussion[key] = dict(title=(link or {}).get("title", result.get("display") or row["title"]),
                               url=hn["url"], original=result.get("target", row["url"]), core=core,
                               points=hn.get("points", 0), status=status, route=route, note=note, result=reason,
                               checked=result.get("checked"), recovery=bool(result.get("recovery")))
    ordered = sorted(discussion.values(), key=lambda r: (-r["points"], r["url"]))
    core = [r for r in ordered if r["core"]]
    routes = Counter(r["route"] for r in ordered)
    direct = {"published", "automatic", "recovery", "editorial", "official", "log"}
    scheduled = [r for r in checks if not r.get("recovery")]
    seats = Counter(reason for d in period for key, reason in d.get("discovery", {}).get("seats", {}).items()
                    if any(c["id"] == key for c in d["cards"]))
    stories = [(issue["date"], s) for issue in issues for s in issue["stories"]]
    major = [dict(day=day, title=s["title"], path=s["share_path"], label=s["milestone"]["label"],
                  official=s["milestone"].get("source"), proof=s["proof_count"])
             for day, s in stories if s.get("milestone")]
    recovered = [dict(n, day=e["date"]) for e in issues for n in e.get("notices", [])
                 if n.get("recovered")]
    daily = []
    for issue in issues:
        quality = issue.get("quality", {})
        rejected = Counter(quality.get("rejections", {}).values())
        daily.append(dict(day=issue["date"], full=len(issue["stories"])>=15,
                          read=quality.get("readable_in_window"), inspected=quality.get("inspected"),
                          missing=rejected["missing_publication_time"],
                          extras=sum(n.get("extra",False) for n in issue.get("notices", [])),
                          budget=any("budget" in reason for reason in quality.get("deferred", [])),
                          recovered=len(issue.get("search_sources", {}).get("低收录补查",[]))))
    gaps = dict(daily=daily, missing=sum(r["missing"] for r in daily),
                full=sum(r["full"] for r in daily), recovered=recovered,
                pending=[r for r in ordered if r["route"]=="pending"], top=top,
                selected=sum(r["id"] in picks for r in top),
                briefs=[r for r in top if r["brief"]], extra=sum(r["brief"] for r in leaders),
                logs=[r for r in links if r.get("label") in ("核对补录","开发日志")])
    if not leaders and not discussion and not major and not recovered and not any(r["inspected"] for r in daily):
        return
    return dict(start=str(start), end=str(end), batches=len(snapshots_data), tracked=len(series), comparable=comparable,
                news_start=str(start-timedelta(days=1)), news_end=str(end-timedelta(days=1)),
                issue_count=len(issues), story_count=len(stories), major=major,
                observed_batches=len(archive), hot_urls=len(hot), retained_urls=len(retained),
                leaders=leaders, gaps=gaps, selected=sum(r["id"] in picks for r in leaders),
                guides=sum(r["status"]=="已有指南" for r in leaders),
                published=sum(len(d["cards"]) for d in period), unique=len(picks), seats=dict(seats),
                community=core, expanded=ordered, routes=routes, matched=sum(r["route"] in direct for r in core),
                all_matched=sum(r["route"] in direct for r in ordered),
                calls=len(scheduled), auto_verified=sum(r["status"] in ACCEPTED for r in automatic.values()),
                recovered=sum(r["status"] in ACCEPTED for r in manual.values()),
                articles=sum(r["result"] == "article" for r in ordered),
                tools=sum(r["result"] == "tool" for r in ordered))


def dashboard(root, editions, receipts, now):
    today = now.astimezone(HK)
    latest = date.fromisoformat(next((i["date"] for i in editions if not i.get("provisional")),editions[0]["date"]))
    periods = []
    for offset in (0,7):
        end = latest-timedelta(days=offset)
        start = end-timedelta(days=6)
        periods.append(pipeline([i for i in editions if str(start)<=i["date"]<=str(end)],receipts,today))
    windows = collection(root,today)
    audits = [read(path) for path in sorted((root/"delivery-audits").glob("????-??-??.json"),reverse=True)[:7]]
    replay = max((root/"quality-replays").glob("????-??-??*.json"),key=lambda p:read(p)["at"],default=None)
    return dict(periods=periods, delivery=delivery_stats(receipts,today), windows=windows,
                sampled=sum(bool(w["observed"]) for w in windows),audits=audits,
                replay=read(replay) if replay else None)
