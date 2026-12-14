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
