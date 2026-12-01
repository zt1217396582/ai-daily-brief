"""Build natural-week recaps from the articles already included in each issue."""
from collections import defaultdict
from datetime import date, timedelta

from .feed import write_weekly_feed


def collect_weeks(editions):
    groups = defaultdict(list)
    for issue in sorted(editions, key=lambda e: e["date"], reverse=True):
        day = date.fromisoformat(issue["date"])
        groups[day - timedelta(days=day.weekday())].append(issue)
    weeks = []
    for monday, issues in groups.items():
        year, number, _ = monday.isocalendar()
        counts = {issue["date"]: len(issue["stories"]) for issue in issues}
        days = [(monday + timedelta(days=offset)).isoformat() for offset in range(7)]
        stories = [(issue["date"], story) for issue in issues for story in issue["stories"]]
        superseded = {old["href"] for _, story in stories for old in story["previous"]}
        highlights = {}
        # Within each topic prefer an evidenced follow-up, then the latest issue and its published order.
        for day, story in sorted(stories, key=lambda pair: not bool(pair[1]["previous"])):
            if f"issues/{day}/#{story['anchor']}" not in superseded:
                highlights.setdefault(story["topic"], (day, story))
        weeks.append({"id": f"{year}-W{number:02}", "year": year, "number": number,
                      "start": days[0], "end": days[-1], "calendar": {day: counts.get(day) for day in days},
                      "issues": issues, "count": len(stories), "highlights": list(highlights.values())})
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
        page = template.render(week=week, base="../../", older=weeks[i+1] if i+1 < len(weeks) else None,
                               newer=weeks[i-1] if i else None)
        (dest / "index.html").write_text(page, encoding="utf-8")
