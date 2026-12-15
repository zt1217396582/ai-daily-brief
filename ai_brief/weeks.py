"""Build natural-week recaps from the articles already included in each issue."""
from collections import defaultdict
from datetime import date, timedelta

from .covers import write_cover
from .feed import PUBLIC_ROOT, write_weekly_feed


def collect_weeks(editions):
    groups = defaultdict(list)
    originating_weeks = {}
    later = defaultdict(list)
    for issue in sorted(editions, key=lambda e: e["date"]):
        day = date.fromisoformat(issue["date"])
        monday = day - timedelta(days=day.weekday())
        groups[monday].append(issue)
        for story in issue["stories"]:
            # Only propagate earlier weeks through a verified parent, including across a branch or merge.
            earlier = {week for parent in story["previous"] for week in originating_weeks.get(parent["href"], ())}
            for week in earlier - {monday}:
                later[week].append((issue["date"], story))
            originating_weeks[f"issues/{day}/#{story['anchor']}"] = earlier | {monday}
    weeks = []
    for monday in sorted(groups, reverse=True):
        issues = groups[monday][::-1]
        year, number, _ = monday.isocalendar()
        counts = {issue["date"]: len(issue["stories"]) for issue in issues}
        days = [(monday + timedelta(days=offset)).isoformat() for offset in range(7)]
        stories = [(issue["date"], story) for issue in issues for story in issue["stories"]]
        pairs = [(day, story) for day, story in stories
                 if {"primary", "independent"} <= story.get("materials", {}).keys()]
        superseded = {old["href"] for _, story in stories for old in story["previous"]}
        highlights = {}
        # Within each topic prefer an evidenced follow-up, then the latest issue and its published order.
        for day, story in sorted(stories, key=lambda pair: not bool(pair[1]["previous"])):
            if f"issues/{day}/#{story['anchor']}" not in superseded:
                highlights.setdefault(story["topic"], (day, story))
        reviewed = [(day, story) for day, story in stories
                    if (note := story.get("correction")) and note["date"] > days[-1]]
        reviewed.sort(key=lambda pair: pair[1]["correction"].get("updated") or pair[1]["correction"]["date"], reverse=True)
        weeks.append({"id": f"{year}-W{number:02}", "year": year, "number": number,
                      "start": days[0], "end": days[-1], "calendar": {day: counts.get(day) for day in days},
                      "issues": issues, "count": len(stories), "highlights": list(highlights.values()), "pairs": pairs,
                      "later": sorted(later[monday], key=lambda pair: pair[0], reverse=True), "reviewed": reviewed})
    return weeks


def write_weeks(env, output, weeks):
    folder = output / "weeks"
    folder.mkdir(exist_ok=True)
    write_weekly_feed(folder / "feed.xml", weeks)
    template = env.get_template("weeks.html")
    (folder / "index.html").write_text(template.render(weeks=weeks, base="../"), encoding="utf-8")
    for i, week in enumerate(weeks):
        dest = folder / week["id"]
        dest.mkdir(exist_ok=True)
        path = f"weeks/{week['id']}/"
        period = f"{week['start']} 至 {week['end']}"
        headlines = [story["title"] for _, story in week["highlights"]]
        headline = headlines[0] if headlines else "本周已归档的刊期均无入选新闻"
        section = f"每周回顾 · {len(week['issues'])} 期 · {week['count']} 条"
        cover = write_cover(dest, path, period, section, headline, week.get("mast_art"))
        description = section + "。" + ("。".join(headlines) if headlines else headline)
        page = template.render(week=week, base="../../", share_path=path, share_title=period + " · AI 早报周回顾",
                               share_description=description, cover=cover, cover_alt=f"{period} · {section} · {headline}",
                               older=weeks[i+1] if i+1 < len(weeks) else None,
                               newer=weeks[i-1] if i else None)
        (dest / "index.html").write_text(page, encoding="utf-8")
        offline = template.render(week=week, base=PUBLIC_ROOT, portable=True, portable_url=PUBLIC_ROOT + path,
                                  portable_label="本周在线版")
        (dest / f"ai-brief-{week['id']}.html").write_text(offline, encoding="utf-8")
