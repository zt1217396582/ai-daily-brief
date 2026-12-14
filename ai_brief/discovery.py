"""Build developer discovery pages using only dated observations and archived source links."""
from collections import defaultdict
from datetime import date, datetime, timedelta

from .radar import GRAPHICS, latest


def comparison(current, previous):
    seconds = (datetime.fromisoformat(current["observed"]) - datetime.fromisoformat(previous["observed"])).total_seconds()
    if seconds <= 0:
        return None
    return {"start": previous["observed"], "minutes": round(seconds / 60),
            "gain": current["stars"] - previous["stars"]}


def trends(editions, projects):
    groups = {"burst": [], "rising": [], "newcomer": [], "release": []}
    if not editions:
        return groups
    last = max(e["date"] for e in editions)
    cutoff = (date.fromisoformat(last) - timedelta(days=6)).isoformat()
    samples = defaultdict(list)
    history = {p["latest"]["id"]: p for p in projects}
    for issue in sorted(editions, key=lambda e: e["date"]):
        for row in issue.get("observations", []):
            samples[row["id"]].append({**row, "day": issue["date"]})
    for key, series in samples.items():
        row = series[-1]
        if row["day"] != last or len(series) < 2:
            continue
        step = comparison(row, series[-2])
        if not step or not 360 <= step["minutes"] <= 2160:
            continue
        entry = {**row, "project": history.get(key), "samples": series[-7:]}
        if step["gain"] >= 100 and series[-2]["day"] >= cutoff:
            groups["burst"].append({**entry, **step})
        if len(series) >= 3:
            a, b, c = series[-3:]
            previous = comparison(b, a)
            if (previous and min(step["gain"], previous["gain"]) > 0
                    and all((date.fromisoformat(y["day"]) - date.fromisoformat(x["day"])).days == 1
                            for x, y in ((a, b), (b, c)))):
                groups["rising"].append({**entry, **comparison(c, a), "samples": series[-3:]})
    for group in ("burst", "rising"):
        groups[group].sort(key=lambda item: item["gain"], reverse=True)
        groups[group] = groups[group][:8]
    for project in projects:
        card = project["latest"]
        if project["day"] < cutoff:
            continue
        entry = {**card, "day": project["day"], "project": project, "samples": project["samples"][-7:]}
        if card["stars"] <= 3000 and project["cards"][0]["day"] >= cutoff and card.get("example"):
            groups["newcomer"].append(entry)
        versions = [v for v in card.get("versions", []) if cutoff <= v["at"][:10] <= last and v["kind"] == "stable"]
        if versions:
            groups["release"].append({**entry, "version": versions[0]})
    groups["release"].sort(key=lambda row: row["version"]["at"], reverse=True)
    return groups


def write_discovery(root, output, env, editions, projects):
    snapshot = latest(root)
    charts = trends(editions, projects)
    day = editions[0]["date"] if editions else ""
    for path, title in (("trends", "技术趋势"), ("graphics", "游戏与图形工程")):
        groups = defaultdict(list)
        for item in snapshot.get("items", []):
            if (item["group"] in GRAPHICS) == (path == "graphics"):
                groups[item["group"]].append(item)
        folder = output / "developers" / path
        folder.mkdir(parents=True, exist_ok=True)
        featured = [p for p in projects if p["latest"]["topic"] == "graphics"][:6]
        html = env.get_template("discovery.html").render(
            base="../../", title=title, dev_tab=path, radar=snapshot, groups=groups,
            charts=charts, day=day, featured=featured)
        (folder / "index.html").write_text(html, encoding="utf8")
    return charts, snapshot
