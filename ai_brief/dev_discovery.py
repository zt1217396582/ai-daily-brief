"""Surface smaller projects without turning a trend, a publish date or a self-report into a review."""
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re

from .project_images import load_index, preview
from .sources import HK


SHELVES = {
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
    dates = {g["checked"] for g in guides.values()}
    # Read the date of each actual check even after the rolling observation window moves on.
    folders = [root / "project-observations" / day for day in sorted(dates)]
    paths = [file for folder in folders for file in sorted(folder.glob("????.json"))]
    paths += [root / "developer-editions" / f"{day}.json" for day in dates]
    for path in paths:
        if not path.exists():
            continue
        for row in json.loads(path.read_text(encoding="utf8")).get("observations", []):
            key = row["id"]
            if key in samples and row["name"] == guides[key]["name"] and row["observed"][:10] == guides[key]["checked"]:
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
    for r in charts.get("newcomer", ()):
        reason = (f"{r['start'][5:16].replace('T', ' ')} 至 {r['observed'][5:16].replace('T', ' ')}，"
                  f"{r['stars']-r['gain']:,} → {r['stars']:,} 星（+{r['relative']:.1%}）")
        add(r["id"], "potential", reason, "../trends/#newcomer", r)
    for k, p in rows.items():
        c = p["latest"]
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
        if c.get("created") and c.get("license") not in (None, "", "NOASSERTION"):
            created = datetime.fromisoformat(c["created"]).astimezone(HK).date()
            if 0 <= (end - created).days < 30:
                add(c["id"], "created", f"{created} 建仓 · {c['license']}", "https://github.com/"+c["name"], c)
    return sorted(selected.values(), key=lambda r: ("gems" not in r["shelves"],not r["project"], -len(r["shelves"]), -int(r["card"]["stars"])))


def publish(folder, env, projects, charts, observations, day, samples=None):
    rows = collections(projects, charts, observations, day, samples)
    dest = folder / "discover"
    dest.mkdir(exist_ok=True)
    (dest / "index.html").write_text(env.get_template("discover.html").render(
        base="../../", day=day, rows=rows, shelves=SHELVES,
        counts={key: sum(key in r["shelves"] for r in rows) for key in SHELVES}), encoding="utf8")
