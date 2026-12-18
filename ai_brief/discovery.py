"""Build developer discovery pages using only dated observations and archived source links."""
from collections import defaultdict
from datetime import date, datetime, timedelta

from .radar import GRAPHICS, latest
from .game_tools import graphics_data


def comparison(current, previous):
    seconds = (datetime.fromisoformat(current["observed"]) - datetime.fromisoformat(previous["observed"])).total_seconds()
    if seconds <= 0:
        return None
    return {"start": previous["observed"], "minutes": round(seconds / 60),
            "gain": current["stars"] - previous["stars"]}


def series_by_id(editions):
    samples=defaultdict(dict)
    for issue in editions:
        for row in issue.get("observations",[]):
            samples[row["id"]][row["observed"]]={**row,"day":row["observed"][:10]}
    return {k:[v[t] for t in sorted(v)] for k,v in samples.items()}


def daily_step(series):
    candidates=[step for r in series[:-1] if (step:=comparison(series[-1],r)) and 1080<=step["minutes"]<=1800]
    return min(candidates,key=lambda s:abs(s["minutes"]-1440),default=None)


def comparable(rows,history):
    return sum(bool(daily_step(history[row["id"]])) for row in rows if row["id"] in history)


def trends(editions, projects, *, metrics=None):
    groups = {k:[] for k in ("burst","rising","newcomer","release","acceleration","community")}
    if not editions:
        return groups
    samples=series_by_id(editions)
    latest=max(editions,key=lambda e:e.get("observed",e["date"]))
    last=latest["date"]
    cutoff = (date.fromisoformat(last)-timedelta(days=6)).isoformat()
    history = {p["latest"]["id"]:p for p in projects}
    if metrics is not None:
        rows=latest.get("observations",[])
        count=comparable(rows,samples)
        metrics.update(at=latest.get("observed"),total=len(rows),comparable=count,
                       percent=round(100*count/len(rows)) if rows else 0,missing=latest.get("missing",0))
    for key,series in samples.items():
        row=series[-1]
        if row["day"]!=last:
            continue
        entry={**row,"project":history.get(key),"samples":series[-7:]}
        if (v:=row.get("version")) and cutoff<=v["at"][:10]<=last and v["kind"]=="stable":
            groups["release"].append(entry)
        if (hn:=row.get("discussion")) and (datetime.fromisoformat(row["observed"])-datetime.fromisoformat(hn["sampled"])).total_seconds()<=86400:
            groups["community"].append(entry)
        step=daily_step(series)
        if step:
            base=row["stars"]-step["gain"]
            if step["gain"]>=100:
                groups["burst"].append({**entry,**step})
            if 20<=base<=3000 and step["gain"]>=5 and step["gain"]/base>=.02:
                groups["newcomer"].append({**entry,**step,"relative":step["gain"]/base})
        daily=list({s["day"]:s for s in series}.values())
        if len(daily)>=3:
            a,b,c=daily[-3:]
            if all((date.fromisoformat(y["day"])-date.fromisoformat(x["day"])).days==1 and
                    y["stars"]>x["stars"] and 360<=comparison(y,x)["minutes"]<=2160
                    for x,y in ((a,b),(b,c))):
                groups["rising"].append({**entry,**comparison(c,a),"samples":daily[-3:]})
        if len(series)>=3:
            a,b,c=series[-3:]
            old,new=comparison(b,a),comparison(c,b)
            if old and new and all(120<=i["minutes"]<=1800 for i in (old,new)) and old["gain"]>=0 and new["gain"]>=5:
                before,after=[60*i["gain"]/i["minutes"] for i in (old,new)]
                if after>before:
                    groups["acceleration"].append({**entry,**new,"before":before,"after":after,"previous":old})
    existing={r['id'] for r in groups['release']}
    for project in projects:
        card=project["latest"]
        if project["day"]<cutoff or card["id"] in existing:
            continue
        versions=[v for v in card.get("versions",[]) if cutoff<=v["at"][:10]<=last and v["kind"]=="stable"]
        if versions:
            groups["release"].append({**card,"day":project["day"],"project":project,"version":versions[0]})
    for key,items in groups.items():
        if key=="release":
            items.sort(key=lambda i:i["version"]["at"],reverse=True)
        elif key=="community":
            items.sort(key=lambda i:(i["discussion"]["points"],i["discussion"]["comments"]),reverse=True)
        elif key=="acceleration":
            items.sort(key=lambda i:i["after"]-i["before"],reverse=True)
        else:
            items.sort(key=lambda i:i.get("relative",i["gain"]),reverse=True)
        groups[key]=items[:10]
    return groups


def write_discovery(root, output, env, editions, projects, news=()):
    snapshot = latest(root)
    from .pool import batches
    recent=list(batches(root, date.fromisoformat(editions[0]["date"])-timedelta(days=8))) if editions else []
    stats={}
    charts = trends([*editions,*recent], projects,metrics=stats)
    if recent and "supplemental" in recent[0]:
        latest_pool=recent[0]
        stats["intake"]=dict(at=latest_pool["observed"],supplemental=latest_pool["supplemental"],
            admitted=latest_pool["admitted"],discovered=latest_pool["discovered"],
            searches={k:v for k,v in latest_pool["sources"].items() if k.startswith("新建仓库 ")})
    env.globals["pool_stats"]=stats
    from .tech_radar import publish as publish_radar
    observed=stats.get("at") or max((p["latest"]["observed"] for p in projects),default=None)
    samples=series_by_id([*editions,*recent])
    # Add a comparison to the reader index without mutating archived picks or their timestamps.
    for project in projects:
        card=project["latest"]
        history=samples.get(card["id"],[])
        if history and observed and history[-1]["day"]==observed[:10] and (step:=daily_step(history)):
            card["measured_growth"]={**step,"before":history[-1]["stars"]-step["gain"],"end":history[-1]["observed"]}
    publish_radar(output/"developers",env,projects,samples,observed,snapshot)
    day = recent[0]["date"] if recent else editions[0]["date"] if editions else ""
    from .directions import weekly
    env.globals["cross_paths"] = weekly(projects,day,news,snapshot.get("items",[]),{e["date"] for e in editions})
    from .dev_discovery import publish as publish_discovery
    publish_discovery(output/"developers", env, projects, charts, recent[0]["observations"] if recent else [], day, samples)
    for path, title in (("trends", "技术趋势"), ("graphics", "游戏与图形工程")):
        groups = defaultdict(list)
        for item in snapshot.get("items", []):
            if (item["group"] in GRAPHICS) == (path == "graphics"):
                groups[item["group"]].append(item)
        folder = output / "developers" / path
        folder.mkdir(parents=True, exist_ok=True)
        context = graphics_data(groups, projects) if path == "graphics" else {}
        html = env.get_template("discovery.html").render(
            base="../../", title=title, dev_tab=path, radar=snapshot, groups=groups,
            charts=charts, day=day, **context)
        (folder / "index.html").write_text(html, encoding="utf8")
    return charts, snapshot
