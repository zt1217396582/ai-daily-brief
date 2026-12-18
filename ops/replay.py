"""Offline publication and observation replay. No fetching or model calls."""
from pathlib import Path
from collections import Counter
from datetime import date,datetime
from ai_brief.archive import index_editions
from ai_brief.brief import read
from ai_brief.budget import report
from ai_brief.discovery import trends,comparison,series_by_id
from ai_brief.developers import archive
from ai_brief.observations import identity
from ai_brief.pool import batches
from ai_brief.ranking import enrich
from ai_brief.supplements import merge_issues


def measure(issues):
    stories=[s for issue in issues for s in issue["stories"]]
    firsts=[{identity(s["source"]["url"]) for s in issue["stories"]} for issue in issues]
    counts=Counter()
    for issue in issues:
        q=issue.get("quality",{})
        counts.update({k:q.get(k,0) for k in ("inspected","readable_in_window")})
    paired=multi=0
    for s in stories:
        kinds=[r.get("kind") for r in s.get("sources",[])]
        paired+=int("primary" in kinds and "independent" in kinds)
        multi+=int(s.get("count",0)>=2)
    return dict(issues=len(issues),stories=len(stories),**counts,paired=paired,multi=multi,
                repeated_in_issue=len(stories)-sum(map(len,firsts)),empty=sum(not x for x in firsts))


def queue_replay(past, samples, start, end):
    from datetime import datetime, timedelta
    from ai_brief.dev_sources import supplement_queue
    from ai_brief.developers import prepare_watch, growth_pools
    # Only include public signals available when work on this edition began.
    # Keep the actual cooldown and also suppress previously simulated seats.
    previous = sorted((d for d in past if d["date"] < str(start)), key=lambda d: d["date"])
    rows = []
    for issue in sorted((d for d in past if str(start) <= d["date"] <= str(end)), key=lambda d: d["date"]):
        day = issue["date"]
        observed = [row["observed"] for row in issue.get("observations", []) if row["observed"][:10]==day]
        if not observed:
            previous.append(issue)
            continue
        at = datetime.fromisoformat(min(observed))
        since = str(at.date() - timedelta(days=2))
        inputs = [s for s in samples if since <= s["date"] <= day and s.get("observed") and
                  datetime.fromisoformat(s["observed"]) <= at]
        watch = prepare_watch(inputs, at, previous)
        queue = [r for r in supplement_queue(watch) if not r.get("cooling")]
        moving, backlog = growth_pools(queue)
        priority = moving[:2]
        taken = {r["id"] for r in priority}
        overflow = [r for r in backlog if r["id"] not in taken][:1]
        fast = {r["id"]: dict(r["surge"]) for r in watch if r.get("surge")}
        rows.append(dict(day=day, samples=len(inputs), candidates=len(fast),
                         priority=[r["name"] for r in priority], carry=[r["name"] for r in overflow],
                         ids=[r["id"] for r in priority+overflow]))
        previous.append(dict(date=day, cards=issue["cards"] + priority + overflow,
                             discovery=dict(fast=fast)))
    return rows


def review_seats(root, issues, developers, samples):
    from datetime import timedelta
    from ai_brief.desk import reading_links
    from ai_brief.diagnostics import selection_review
    if not developers or not issues:
        return
    end = date.fromisoformat(issues[0]["date"]) + timedelta(days=1)
    rows = queue_replay(developers, samples, end-timedelta(days=6), end)
    review = selection_review(root, issues, developers, [], reading_links(root, issues))
    if not review:
        return
    for row in rows:
        print(row["day"], "当时快照", row["samples"], "增长优先", row["priority"], "补选", row["carry"])
    missing = {r["id"] for r in review["leaders"] if r["status"] != "本周精选"}
    simulated = {key for row in rows for key in row["ids"]}
    print("增长前十实际入选", review["selected"], "漏选中可优先核验", len(simulated & missing), "/", len(missing))
    print("按当时观察和实际冷却回放，假定优先候选通过材料检查，后续模拟不再重复占位。未生成或改写精选。")
    print("热议原文收录", review["matched"], "/", len(review["community"]),
          "扩大范围", review["all_matched"], "/", len(review["expanded"]), dict(review["routes"]))
    print("自动核对通过", review["auto_verified"], "另有历史回查通过", review["recovered"])


def replay(root):
    issues=[read(path) for path in sorted((root/"editions").glob("????-??-??.json"),reverse=True)]
    print("原刊合计",measure(issues))
    print("最近七期",measure(issues[:7]))
    print("原刊及次晨栏目均费",report(root,issues)["average"])
    original=[(i["date"],[s["source"]["url"] for s in i["stories"]]) for i in issues]
    merge_issues(root,issues)
    index=index_editions(issues)
    enrich(issues)
    assert len({i["story_href"] for i in index})==len(index)
    for issue,(day,urls) in zip(issues,original):
        assert issue["date"]==day and urls==[s["source"]["url"] for s in issue["stories"][:len(urls)]]
        assert len(issue["stories"])<=15
    print("合并补刊后",measure(issues),"官方动态",sum(len(i["notices"]) for i in issues))
    from ai_brief.diagnostics import dashboard
    from ai_brief.sources import HK
    receipts={f.stem:read(f) for f in (root/"delivery").glob("*.json")}
    stats=dashboard(root,issues,receipts,datetime.now(HK))
    print("最近七期按核实时间",stats["periods"][0]["coverage"])
    print("最近七个早晨耗时",stats["delivery"]["phases"])
    print("当前均费",report(root,issues)["average"])
    old=archive(root)
    periods=list(batches(root))
    if not periods or not old:
        return
    review_seats(root, issues, old, periods)
    legacy=[]
    for series in series_by_id(old).values():
        if len(series)<2 or series[-1]["day"]!=old[0]["date"]:
            continue
        latest,prev=series[-1],series[-2]
        step=comparison(latest,prev)
        if step and 360<=step["minutes"]<=2160 and step["gain"]>=100:
            legacy.append((step["gain"],latest["name"]))
    stats={}
    baseline=trends(old,[])
    new=trends(old+periods,[],metrics=stats)
    print("上次日采旧规则",sorted(legacy,reverse=True)[:10])
    print("同组快照新规则",[(r["gain"],r["name"]) for r in baseline["burst"]])
    print("当前观察池",stats)
    print("最新样本各榜", {name:len(items) for name,items in new.items()})
    print("最新爆发",[(r["gain"],r["name"]) for r in new["burst"]])
    print("历史不包含完整搜索响应或完整正文，不能据此还原已消失页面或估算漏报总量。")


if __name__=="__main__":
    replay(Path.cwd())
