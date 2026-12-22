"""Surface smaller projects without turning a trend, a publish date or a self-report into a review."""
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re

from .project_images import load_index, preview
from .sources import HK


SHELVES = {
    "desktop": ("电脑操作助手", "能通过语音、文字或编程工具操作桌面的项目。先看系统要求、权限与上手步骤。"),
    "burst": ("快速增长", "近一天净增至少 100 星，按实测增量列出前十。时间以两次观察为准。"),
    "community": ("HN 热议", "最近采到的 Hacker News 讨论达到 100 分或 50 条评论。讨论热度不代表使用评价。"),
    "day": ("24 小时", "观察时建仓不超过 24 小时，至少 15 星。按总星数发现，不代表一天内的星数净增。"),
    "three": ("近 3 天", "观察时建仓不超过 72 小时，至少 35 星。"),
    "seven": ("近 7 天", "观察时建仓不超过 168 小时，至少 100 星。"),
    "gems": ("冷门宝藏", "当前不超过 1,500 星，18–30 小时内至少两段净增，累计增加至少 5 星且增幅达 2%。近 30 天核对过用途、许可与上手材料。"),
    "potential": ("潜力黑马", "两次观测相隔 18–30 小时，起点 20–3,000 星，净增至少 5 星且增长至少 2%。"),
    "created": ("近期建仓", "近 30 天创建的公开仓库，附已识别的许可。建仓日可能早于公开日期。"),
    "niche": ("小众工具", "最近核对时不超过 1,000 星，有明确用途和入门材料。"),
    "alternative": ("开源替代", "项目明确说明替代对象，并有正式版与许可记录。迁移前仍需验证功能差异。"),
    "maker": ("作者自荐", "从 Show HN 发现，直达讨论。作者身份和用户评价分开判断。"),
    "return": ("值得再看", "近七天新增能力、重要版本变化或可核对的新示例。"),
}


def attach_guides(root, projects):
    """Join checked README guides to real pool samples. Never fabricate a daily pick."""
    guides = json.loads(Path(__file__).with_name("project_guides.json").read_text(encoding="utf8"))
    samples = {key: [] for key in guides if key not in projects}
    if not samples:
        return
    dates = {g.get("snapshot_day",g["checked"]) for g in guides.values()}
    # Read the date of each actual check even after the rolling observation window moves on.
    folders = [root / "project-observations" / day for day in sorted(dates)]
    paths = [file for folder in folders for file in sorted(folder.glob("????.json"))]
    paths += [root / "developer-editions" / f"{day}.json" for day in dates]
    for path in paths:
        if not path.exists():
            continue
        batch=json.loads(path.read_text(encoding="utf8"))
        for row in [*batch.get("observations", []), *batch.get("incoming", [])]:
            key = row["id"]
            if key in samples and row["name"] == guides[key]["name"] and row["observed"][:10] == guides[key].get("snapshot_day", guides[key]["checked"]):
                samples[key].append(dict(row, day=row["observed"][:10]))
    index = load_index()
    for key, series in samples.items():
        g = guides[key]
        if (check := g.get("snapshot")) and (root/"developer-editions"/f"{g['checked']}.json").is_file():
            if check["observed"][:10] == g["checked"] and check["id"] == key:
                series.append(dict(check, name=g["name"], day=g["checked"], language=g.get("language")))
        if not series:
            continue
        row = max(series, key=lambda v: v["observed"])
        example = g["example"]
        card = dict(g, id=key, guide=True, language=row.get("language") or g.get("language"), observed=row["observed"],
                    stars=row["stars"], url="https://github.com/"+g["name"], signals=[],
                    versions=[row["version"]] if row.get("version") else [],
                    example=dict(url=example, label="上手材料", path=example))
        card["project_photo"] = preview(card, index)
        projects[key] = dict(latest=card, day=g["checked"], cards=[], samples=sorted(series,key=lambda r:r["observed"]))


def gems(projects, samples, day):
    from .discovery import daily_step
    if not day:
        return {}
    result = {}
    for p in projects:
        c = p["latest"]
        series = samples.get(c["id"], [])
        if not series or series[-1]["day"]!=day or c["name"]!=series[-1]["name"]:
            continue
        if (not 0 <= (date.fromisoformat(day)-date.fromisoformat(p["day"])).days < 30
                or not c.get("reading",{}).get("purpose") or not c.get("example",{}).get("url")
                or c.get("license") in (None,"","NOASSERTION","OTHER")):
            continue
        current = series[-1]
        step = daily_step(series)
        if current.get("license") not in (None,c["license"]) or not step or current["stars"]>1500 or step["gain"]<5:
            continue
        base = current["stars"]-step["gain"]
        if base < 1 or step["gain"]/base < .02:
            continue
        window = [r for r in series if r["observed"]>=step["start"]]
        if sum(b["stars"]>a["stars"] for a,b in zip(window,window[1:])) < 2:
            continue
        result[c["id"]] = (f'{step["start"][5:16].replace("T"," ")} 至 {current["observed"][5:16].replace("T"," ")}'
                           f' · {base:,} → {current["stars"]:,} 星（+{step["gain"]}） · {c["license"]}')
    return result


def recent_shelves(card, day):
    from .pool import WINDOWS
    if not card.get("created") or not card.get("observed") or card["observed"][:10]!=day:
        return
    at = datetime.fromisoformat(card["observed"])
    created = datetime.fromisoformat(card["created"]).astimezone(HK)
    for key, (hours, floor) in zip(("day", "three", "seven"), WINDOWS):
        if timedelta(0)<=at-created<=timedelta(hours=hours) and card["stars"]>=floor:
            yield key


def collections(projects, charts, observations, day, samples=None):
    if not day:
        return []
    end = date.fromisoformat(day)
    selected = {}
    rows = {p["latest"]["id"]: p for p in projects}

    def add(key, shelf, why, url, raw=None):
        project = rows.get(key)
        card = project["latest"] if project else raw
        if not card:
            return
        row = selected.setdefault(key, dict(id=key, card=card, project=project, shelves={},
                                           repo="https://github.com/" + card["name"]))
        row["shelves"][shelf] = dict(why=why, url=url)

    for key,proof in gems(projects,samples or {},day).items():
        add(key, "gems", proof, "../radar/#repo-" + key)
    from .dev_sources import hot_discussion
    for r in charts.get("burst", ()):
        add(r["id"], "burst", f'{r["start"][5:16].replace("T"," ")} 至 {r["observed"][5:16].replace("T"," ")} · 净增 {r["gain"]:,} 星',
            "https://github.com/"+r["name"], r)
    for r in charts.get("community", ()):
        if hot_discussion(r):
            hn=r["discussion"]
            add(r["id"], "community", f'{hn["sampled"][5:16].replace("T"," ")} · HN {hn["points"]} 分 · {hn["comments"]} 条评论',
                hn["url"], r)
    for r in charts.get("newcomer", ()):
        reason = (f"{r['start'][5:16].replace('T', ' ')} 至 {r['observed'][5:16].replace('T', ' ')}，"
                  f"{r['stars']-r['gain']:,} → {r['stars']:,} 星（+{r['relative']:.1%}）")
        add(r["id"], "potential", reason, "../trends/#newcomer", r)
    for k, p in rows.items():
        c = p["latest"]
        text=" ".join([c.get("description",""),c.get("reading",{}).get("purpose",""),*c.get("topics",[])])
        if re.search(PROBLEMS["桌面操作助手"],text,re.I) and c.get("example",{}).get("url"):
            add(k,"desktop",p["day"]+" 核对 · 查看试用步骤",c["example"]["url"])
        if c["stars"] <= 1000 and c.get("example", {}).get("url"):
            add(k, "niche", f"{p['day']} 核对 · {c['stars']:,} 星", c["example"]["url"])
        if (re.search(r"\b(?:alternative to|replacement for)\b|开源替代", c.get("description", ""), re.I)
                and c.get("license") not in (None, "", "NOASSERTION")
                and any(v.get("kind") == "stable" for v in c.get("versions", []))):
            add(k, "alternative", c["description"][:150], c["readme"])
        for record in reversed(p["cards"]):
            for signal in record["card"].get("signals", []):
                if signal.get("kind") == "show" and "maker" not in selected.get(k, {}).get("shelves", {}):
                    add(k, "maker", signal["at"][:10] + " · Show HN 讨论", signal["url"])
            if record["day"] >= str(end - timedelta(days=6)):
                for change in record["card"].get("developments", []):
                    if change.get("major") and "return" not in selected.get(k, {}).get("shelves", {}):
                        add(k, "return", record["day"] + " · " + (change.get("text") or change["label"]), change["url"])
    for c in [*(p["latest"] for p in projects), *observations]:
        if not c.get("name"):
            continue
        url="https://github.com/"+c["name"]
        for key in recent_shelves(c,day):
            created=datetime.fromisoformat(c["created"]).astimezone(HK)
            add(c["id"], key, f"{created:%m-%d %H:%M} 建仓 · {c['observed'][11:16]} 观察到 {c['stars']:,} 星",url,c)
        if c.get("created") and c.get("license") not in (None, "", "NOASSERTION"):
            created = datetime.fromisoformat(c["created"]).astimezone(HK).date()
            if 0 <= (end - created).days < 30:
                add(c["id"], "created", f"{created} 建仓 · {c['license']}", "https://github.com/"+c["name"], c)
    return sorted(selected.values(), key=lambda r: (not r["project"],not bool(r["shelves"].keys() & {"day","three","seven","gems"}), -len(r["shelves"]), -int(r["card"]["stars"])))


PROBLEMS = {
    "桌面操作助手": r"computer[- ]use|desktop[- ]agent|screen agent|skydive|桌面操作",
    "代码审查": r"code review|pull request review|代码审查",
    "本地推理": r"local inference|on.device inference|本地推理|本地运行大模型",
    "帧分析": r"frame capture|frame debugger|图形调试|逐帧调试",
}


def pairings(projects, day):
    if not day:
        return []
    start=(date.fromisoformat(day)-timedelta(days=6)).isoformat()
    pairs=[]
    ordered=sorted(projects,key=lambda p:p["day"],reverse=True)
    for title, pattern in PROBLEMS.items():
        teams={}
        for p in ordered:
            c=p["latest"]
            if not start<=p["day"]<=day or not c.get("example",{}).get("url"):
                continue
            text=" ".join([c.get("description",""),c["reading"]["purpose"],*c.get("topics",[])])
            if re.search(pattern,text,re.I):
                teams.setdefault(c["name"].split("/")[0].casefold(),c)
        if len(teams)>=2:
            a,b=list(teams.values())[:2]
            pairs.append(dict(title=title,a=a,b=b))
    return pairs


def publish(folder, env, projects, charts, observations, day, samples=None):
    rows = collections(projects, charts, observations, day, samples)
    pairs=pairings(projects,day)
    for pair in pairs:
        a,b=pair["a"],pair["b"]
        a.setdefault("compare_with",b["id"])
        b.setdefault("compare_with",a["id"])
    dest = folder / "discover"
    dest.mkdir(exist_ok=True)
    (dest / "index.html").write_text(env.get_template("discover.html").render(
        base="../../", day=day, rows=rows, shelves=SHELVES, pairs=pairs,
        counts={key: sum(key in r["shelves"] for r in rows) for key in SHELVES}), encoding="utf8")
