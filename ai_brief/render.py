import json
import os
import re
from calendar import Calendar, monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from shutil import copyfile
from urllib.parse import urlsplit

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .archive import SOURCE_LABELS, SOURCE_LANGUAGES, TOPICS, index_editions, revision_anchor
from .brief import read
from .covers import write_cover
from .personal import reference_archive, write_reading_lists
from .observations import health as observation_health
from .developers import archive as developer_archive, render_developers
from .discovery import write_discovery
from .feed import PUBLIC_ROOT, revision_entries, write_daily_feed, write_feed, write_paired_feed, write_story_feeds, write_topic_subscriptions, write_updates_feed
from .production import write_reports
from .research import PAPER_DATES
from .sources import HK, chinese_version, clean_url, material_url, passage_url
from .weeks import collect_weeks, write_weeks

ASSETS = Path(__file__).with_name("templates")
DATA = Path(__file__).with_name("data")
HOME_HISTORY = 7


def search_character_pairs(index):
    # Only send spellings that can match this archive. Preserve the original text on screen.
    present = set(json.dumps(index, ensure_ascii=False))
    pairs = []
    for line in (DATA / "TSCharacters.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        traditional, simplified, *_ = line.split()
        if (len(traditional) == len(simplified) == 1 and traditional != simplified
                and (traditional in present or simplified in present)):
            pairs.append(traditional + simplified)
    return "".join(pairs)


def hk_time(value):
    stamp = datetime.fromisoformat(value)
    return stamp.astimezone(HK) if stamp.tzinfo else stamp.replace(tzinfo=HK)


def dated_materials(index):
    by_event = defaultdict(list)
    for row in index:
        for event in row.get("related_dates", []):
            url = clean_url(event.get("url"), keep_fragment=True)
            if url:
                by_event[event["date"]].append({"label": event["label"], "url": url, "title": row["title"],
                                                "issue_date": row["date"], "path": row["story_href"], "topic": row["topic"]})

    return by_event


def write_month_directories(env, output, editions, by_event):
    by_issue = {issue["date"]: issue["stories"] for issue in editions}

    def months_of(days):
        return {month: {day: days[day] for day in group}
                for month, group in groupby(sorted(days, reverse=True), key=lambda day: day[:7])}

    issues, events = months_of(by_issue), months_of(by_event)
    template = env.get_template("month.html")
    for dated, months, alternatives in ((False, issues, events), (True, events, issues)):
        for month, days in months.items():
            year, number = map(int, month.split("-"))
            folder = output / "archive" / month
            if dated:
                folder /= "dates"
            folder.mkdir(parents=True, exist_ok=True)
            other = month if month in alternatives else next(iter(alternatives), None)
            calendar = Calendar().monthdayscalendar(year, number)
            page = template.render(base="../../../" if dated else "../../", month=month, months=months, days=days,
                                   other=other, by_event=dated, has_empty=any(not rows for rows in days.values()),
                                   entry_count=sum(map(len, days.values())), last_day=monthrange(year, number)[1],
                                   calendar_days=[day for week in calendar for day in week])
            (folder / "index.html").write_text(page, encoding="utf-8")
    return next(iter(events), None)


def compact_stars(value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return str(value)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n / 1_000:.1f}k"
    if n >= 1_000:
        return f"{n / 1_000:.2f}k".rstrip("0").rstrip(".") + ("k" if "." not in f"{n / 1_000:.2f}".rstrip("0").rstrip(".") else "")
    return str(n)


def format_compact_stars(value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return str(value)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


LANG_SLUGS = {
    "python": "python", "typescript": "typescript", "javascript": "javascript",
    "rust": "rust", "c++": "cpp", "c": "c", "c#": "csharp", "go": "go",
    "java": "java", "kotlin": "kotlin", "swift": "swift", "ruby": "ruby",
    "zig": "zig", "gdscript": "gdscript", "lua": "lua", "shell": "shell",
    "html": "html", "css": "css", "vue": "vue", "svelte": "svelte", "dart": "dart",
}


def lang_slug(value):
    if not value:
        return "other"
    return LANG_SLUGS.get(str(value).strip().lower(), "other")


def sparkline_geometry(samples):
    if not samples or len(samples) < 2:
        return None
    ordered = list(samples)
    values = [row["stars"] for row in ordered]
    low, high = min(values), max(values)
    span = max(high - low, 1)
    width, height, pad_x, pad_y = 560, 110, 18, 16
    usable_w = width - pad_x * 2
    usable_h = height - pad_y * 2
    dots = []
    try:
        times = [datetime.fromisoformat(s["observed"]).timestamp() for s in ordered]
        if any(t<=s for s,t in zip(times,times[1:])):
            raise ValueError("not monotonic")
    except (TypeError,ValueError):
        times = list(range(len(ordered)))
    for idx, row in enumerate(ordered):
        x = round(pad_x + usable_w*(times[idx]-times[0])/(times[-1]-times[0]), 1)
        ratio = 0.5 if high == low else (row["stars"] - low) / span
        y = round(pad_y + usable_h * (1 - ratio), 1)
        dots.append({"x": x, "y": y, "day": row["day"], "stars": row["stars"], "observed": row["observed"]})
    line = " ".join(f"{d['x']},{d['y']}" for d in dots)
    area = f"{dots[0]['x']},{height - pad_y} {line} {dots[-1]['x']},{height - pad_y}"
    return {
        "width": width, "height": height, "baseline": height - pad_y,
        "line": line, "area": area, "dots": dots,
        "min": low, "max": high, "delta": values[-1] - values[0],
        "start_day": ordered[0]["day"], "end_day": ordered[-1]["day"],
    }


# Use a reviewed short line only while its supporting phrase is still in the
# archived description. Unfamiliar repositories keep complete source text.
_PULSE_LINES = {
    "the-shop/mitnc": ("except Anthropic", "带有 Anthropic 例外条款的 MIT 风格许可"),
    "walidboulanouar/freefall": ("语音或文字", "用语音或文字操控电脑"),
    "ccch1mneyyy/dsh-go": ("SSH", "在同一界面切换本地与远程编程代理"),
    "sudhendra/pretrain-index": ("预训练方法", "检索并对比基础模型预训练方法"),
    "azakhary/humanoit": ("雕刻", "在浏览器里雕刻 3D 角色、预览动画"),
    "kettuai/kettu": ("分屏", "分屏运行多个编程代理"),
}


def pulse_line(text, name):
    text = " ".join((text or "").split())
    phrase, short = _PULSE_LINES.get(name.lower(), (None, None))
    if phrase and phrase in text:
        return short
    repo = re.escape(name.split("/")[-1])
    line = re.sub(rf"^{repo}\s*(?:让你|可以|用于|是一个|是一款|[：:])\s*", "", text, flags=re.I)
    # Avoid cutting technical terms or qualifiers in half.
    first = re.split(r"(?<=[。！？])|(?<=\.) ", line, maxsplit=1)[0]
    return (first if len(first)>=8 else text).rstrip("。")


# Alternate ordinary text and short numeric phrases. Keep the original text
# intact for copy, search, screen readers and evidence links.
_MEASURE = re.compile(
    r"((?:约 ?)?\d{1,5}(?:\.\d{1,3})?(?:[–至-]\d{1,5})? ?"
    r"(?:分钟|小时|秒|个月|天|美元|万元|亿元|元|倍|万次|个|%|％|GB|TB|GHz|毫秒|ms|次))"
)


def register_ui_filters(env):
    env.filters.setdefault("compact_stars", format_compact_stars)
    env.filters.setdefault("lang_slug", lang_slug)
    env.filters.setdefault("sparkline", sparkline_geometry)
    env.filters.setdefault("pulse_line", pulse_line)
    env.filters.setdefault("measure_runs", _MEASURE.split)


def bookmark_origin(value):
    """The static build only needs the public service origin, never a credential."""
    try:
        url = urlsplit(value.strip())
        if (url.hostname and url.path in ('', '/') and not (url.query or url.fragment)
                and url.port != 0 and not any(c in url.netloc for c in '@\\ %')
                and (url.scheme == 'https' or (url.scheme == 'http' and url.hostname in ('127.0.0.1', 'localhost')))):
            return f'{url.scheme}://{url.netloc}'
    except ValueError:
        pass
    return ''


def render(root, output):
    files = sorted((root / "editions").glob("????-??-??.json"), reverse=True)
    if not files:
        raise RuntimeError("尚无已完成的日报。")
    env = Environment(loader=FileSystemLoader(ASSETS), autoescape=select_autoescape(["html"]))
    env.globals["topics"] = TOPICS
    env.globals["public_root"] = PUBLIC_ROOT
    env.globals["bookmark_service"] = bookmark_origin(os.getenv("BOOKMARK_SERVICE_URL", ""))
    env.globals["paper_dates"] = PAPER_DATES
    env.globals["source_labels"] = SOURCE_LABELS
    env.globals["source_languages"] = SOURCE_LANGUAGES
    env.filters["safe_url"] = lambda url: clean_url(url, keep_fragment=True) or "#"
    env.filters["passage_url"] = passage_url
    env.filters["material_url"] = material_url
    env.filters["chinese_version"] = chinese_version
    env.filters["host"] = lambda url: urlsplit(url).hostname or "来源"
    env.filters["clock"] = lambda value: hk_time(value).strftime("%Y-%m-%d %H:%M")
    env.filters["clock_seconds"] = lambda value: hk_time(value).strftime("%Y-%m-%d %H:%M:%S")
    env.filters["source_time"] = lambda value: value if len(value) == 10 else env.filters["clock"](value)
    env.filters["revision_anchor"] = revision_anchor
    env.filters["calendar_date"] = lambda value: f"{int(value[5:7])} 月 {int(value[8:10])} 日"
    env.filters["weekday"] = lambda value: "星期" + "一二三四五六日"[date.fromisoformat(value).weekday()]
    register_ui_filters(env)
    output.mkdir(parents=True, exist_ok=True)
    drafts = [p for p in (root/"provisional").glob("????-??-??.json") if p.stem>files[0].stem]
    if drafts:
        files.insert(0,max(drafts))
    editions = [read(path) for path in files]
    from .supplements import merge_issues
    merge_issues(root, editions)
    from .desk import reading_links
    env.globals["practical_links"] = reading_links(root, editions)
    env.globals['incoming'] = [(issue['date'],item) for issue in editions[:3] for item in issue['additions']]
    index = index_editions(editions)
    from .ranking import enrich
    enrich(editions)
    from .event_links import attach
    attach(root,editions)
    from .boards import reader_check
    from .evidence import source_info, distinct, refs_for, credited
    from .use_cases import milestone
    proofs, checks, changes = {}, {}, {}
    recent_news = str(date.fromisoformat(editions[0]["date"]) - timedelta(days=13))
    for issue in editions:
        for story in issue["stories"]:
            story["proof_labels"] = source_info(story)
            story["reader_check"] = reader_check(story)
            if story["reader_check"] and issue["date"] >= recent_news:
                checks[story["share_path"]] = story["reader_check"]
            proofs[story["share_path"]] = story["proof_count"] = distinct(refs_for(story))
            note = story.get("correction") or {}
            summary = note["text"] if note.get("clarifies_original") else story["summary"]
            primary = next((r for r in refs_for(story) if credited(r)=="primary" and distinct([r])),None)
            change = milestone(story["title"],summary,proof=story["proof_count"],primary=bool(primary))
            if change:
                if primary:
                    change["source"] = primary["url"]
                changes[story["share_path"]] = story["milestone"] = change
    from .boards import discussions, refresh, publish as publish_boards
    front=refresh(root,editions[0])
    from . import visuals
    # Never substitute a generic image for a missing news photo.
    library={}
    approved=visuals.reviewed(output)
    gallery=visuals.assign(editions,front,library,approved)
    from .diagrams import attach as draw_charts
    draw_charts(output,editions,front,gallery)
    from .press import attach as attach_photos
    attach_photos(editions,front)
    scores = {s["share_path"]:s.get("current_heat",s["heat"]) for issue in editions for s in issue["stories"]}
    for row in index:
        heat=scores[row["story_href"]]
        if row["story_href"] in changes:
            row["milestone"]=changes[row["story_href"]]
        row["industry"]=heat["value"]
        if (growth:=heat.get("dimensions",{}).get("增长")) is not None:
            row["growth_score"]=round(100*growth,2)
        row["proof_count"]=proofs[row["story_href"]]
    materials_by_date = dated_materials(index)
    review_days = {}
    for row in index:
        if row.get("note_checked"):
            stamp = int(hk_time(row["note_checked"]).timestamp())
            day = row["date"]
            review_days[day] = max(stamp, review_days.get(day, 0))
    env.globals["review_days"] = review_days
    env.globals["last_review"] = max(review_days.values(), default=0)
    timelines = [story["timeline"] for edition in editions for story in edition["stories"]
                 if story.get("timeline") and story["timeline"][0]["path"] == story["share_path"]]
    timelines.sort(key=lambda group: group[-1]["date"], reverse=True)
    env.globals["timeline_count"] = len(timelines)
    progress_script = (ASSETS / "reading-progress.js").read_text(encoding="utf-8")
    ui_script = (ASSETS / "ui.js").read_text(encoding="utf-8")
    ui_script += "\n" + (ASSETS / "quick-search.js").read_text(encoding="utf-8")
    ui_script += "\n" + (ASSETS / "handoff.js").read_text(encoding="utf-8")
    versions = {}
    for asset in ("brief.css", "media-preference.js", "ui.js", "search.js", "links.js", "punctuality.js", "subscribe.js", "developers.js", "saved.js", "personal.js", "catchup.js", "bookmarks.js", "bookmarks.css", "account.js", "dense.css", "dense.js"):
        content = (ASSETS / asset).read_text(encoding="utf-8")
        if asset == "dense.js":
            content = (ASSETS / "dense-tools.js").read_text(encoding="utf-8") + "\n" + content
        if asset == "ui.js":
            content = ui_script
        if asset == "account.js":
            for name in ("library-sync.js", "progress-sync.js", "preferences-sync.js", "resume-sync.js"):
                content += "\n" + (ASSETS / name).read_text(encoding="utf-8")
        if asset == "brief.css":
            content += "\n" + (ASSETS / "reader-tools.css").read_text(encoding="utf-8")
            content += "\n" + (ASSETS / "edition-design.css").read_text(encoding="utf-8")
            content += "\n" + (ASSETS / "visual.css").read_text(encoding="utf-8")
            content += "\n" + (ASSETS / "project.css").read_text(encoding="utf-8")
            content += "\n" + (ASSETS / "reading.css").read_text(encoding="utf-8")
            content += "\n" + (ASSETS / "news.css").read_text(encoding="utf-8")
        if asset in ("catchup.js", "developers.js"):
            content = "\n".join([(ASSETS / name).read_text(encoding="utf-8")
                                 for name in ("read-timer.js", "project-progress.js", "project-versions.js")] + [content])
        if asset == "catchup.js":
            for name in ("project-queue.js", "mixed-brief.js"):
                content += "\n" + (ASSETS / name).read_text(encoding="utf-8")
        if asset == "personal.js":
            for extra in ("home-layout.js", "my-week.js"):
                content = (ASSETS / extra).read_text(encoding="utf-8") + "\n" + content
        if asset == "links.js":
            content += "\n" + (ASSETS / "edition-nav.js").read_text(encoding="utf-8")
        if asset == "developers.js":
            content += "\n" + (ASSETS / "project-actions.js").read_text(encoding="utf-8")
        if asset == "search.js":
            content = content.replace("/* build:han-pairs */ ''", json.dumps(search_character_pairs(index), ensure_ascii=False))
        if asset in ("search.js", "developers.js"):
            content += "\n" + (ASSETS / "search-scopes.js").read_text(encoding="utf-8")
        if asset in ("search.js", "links.js"):
            content += "\n" + progress_script
        if asset in ("personal.js", "catchup.js"):
            content = (ASSETS / "reader-rank.js").read_text(encoding="utf-8") + "\n" + content
        if asset == "personal.js":
            content = (ASSETS / "reader-feedback.js").read_text(encoding="utf-8") + "\n" + content
        if asset in ("search.js", "links.js", "punctuality.js", "subscribe.js", "developers.js"):
            content += "\n" + ui_script
        if asset in ("developers.js", "personal.js"):
            state = (ASSETS / "project-state.js").read_text(encoding="utf-8")
            state += "\n" + (ASSETS / "watchlist.js").read_text(encoding="utf-8")
            content = state + "\n" + content if asset == "personal.js" else content + "\n" + state
        if asset == "developers.js":
            for name in ("project-views.js", "project-clips.js"):
                content += "\n" + (ASSETS / name).read_text(encoding="utf-8")
        data = content.encode("utf-8")
        (output / asset).write_bytes(data)
        versions[asset] = sha256(data).hexdigest()[:12]
    env.globals["versions"] = versions
    for image in ("share-cover.png",):
        copyfile(ASSETS / image, output / image)
    copyfile(DATA / "opencc-license.txt", output / "opencc-license.txt")
    weeks = collect_weeks(editions)
    env.globals["illustrations"] = library
    last_theme = None
    for week in reversed(weeks):
        if week["highlights"]:
            lead = week["highlights"][0][1]
            week["mast_art"] = visuals.pick(library, lead["themes"], (last_theme,))
            last_theme = (week["mast_art"] or {}).get("theme")
    developer_editions = developer_archive(root)
    visuals.projects(developer_editions,approved,gallery)
    env.globals["render_demo"]=approved.get(("developers/projects/15634981/","rendering"))
    for (key, role), certificate in approved.items():
        if role != "main":
            gallery[key + "#" + role] = certificate
    for edition in editions:
        for item in edition["stories"]:
            for name in ("extra_visual", "trend_visual"):
                if item.get(name):
                    gallery[item["share_path"] + "#" + name] = item[name]
    visuals.catalog(output,gallery)
    developer_issue, projects = render_developers(root, output, env, developer_editions)
    charts, radar = write_discovery(root, output, env, developer_editions, projects, index)
    publish_boards(output,env,front,developer_issue)
    env.globals["discussions"]=discussions(root,front)
    from .catchup import publish as write_queue
    from .tracks import collect as collect_tracks
    env.globals["product_tracks"] = collect_tracks(editions,projects)
    products = {s["share_path"]:s["tracks"] for s in editions[0]["stories"]}
    for s in front["stories"]:
        s["tracks"] = products[s["share_path"]]
    write_queue(output,env,editions,developer_editions,projects)
    from .radar import GRAPHICS
    used = {s["source"]["url"] for s in editions[0]["stories"]}
    cutoff = str(date.fromisoformat(radar.get("observed",editions[0]["date"])[:10])-timedelta(days=6))
    choices = [r for r in radar.get("items",[]) if r["group"] in GRAPHICS and r["url"] not in used and r["at"][:10]>=cutoff
               and r["group"] not in ("社区问答",)]
    choices.sort(key=lambda r:(bool(r.get("note")),r["at"]), reverse=True)
    env.globals["graphics_focus"] = choices[:5]
    from .diagnostics import dashboard, duration, selection_review
    env.globals["selection_review"] = selection_review(root, editions, developer_editions, projects,
        env.globals["practical_links"], env.globals.get("hot_projects", []))
    # Reuse exactly the source pictures already selected for the reading pages.
    photos = {s["share_path"]: s["photo"] for issue in editions[:8] for s in issue["stories"] if s.get("photo")}
    reader_radar, references = reference_archive(root, editions, radar)
    references.update(write_reading_lists(env, output, index, projects, reader_radar, gallery, checks=checks, photos=photos))
    latest = {"date": editions[0]["date"]}
    if editions[0].get("provisional"):
        latest["provisional"] = True
    if radar:
        latest["radar_date"] = radar["observed"][:10]
    if developer_issue:
        latest["developer_date"] = developer_issue["date"]
    (output / "latest.json").write_text(json.dumps(latest), encoding="utf8")
    saved = output / "saved"
    saved.mkdir(exist_ok=True)
    (saved / "index.html").write_text(env.get_template("saved.html").render(
        base="../", stories=index, projects=projects,
        references=sorted(references.items(), key=lambda item: item[1]["day"], reverse=True)), encoding="utf-8")
    write_weeks(env, output, weeks)
    receipts = {file.stem: read(file) for file in (root / "delivery").glob("????-??-??.json")}
    env.filters["duration"] = duration
    env.globals["diagnostics"] = dashboard(root,editions,receipts,datetime.now(HK))
    env.globals["observation"] = observation_health(root)
    from .budget import report as spending_report
    env.globals["budget"] = spending_report(root,editions)
    write_reports(env, output, editions, receipts, index)
    template = env.get_template("brief.html")
    single = env.get_template("single.html")
    prior_issues = editions[1:1 + HOME_HISTORY]
    earlier = editions[1 + HOME_HISTORY]["date"] if len(editions) > 1 + HOME_HISTORY else None
    for i, edition in enumerate(editions):
        edition["has_report"] = bool(edition.get("quality") or edition.get("usage") or edition["date"] in receipts)
        context = {"issue": edition, "previous": editions[i+1]["date"] if i+1 < len(editions) else None,
                   "following": editions[i-1]["date"] if i > 0 else None}
        context["later_materials"] = [m for m in materials_by_date.get(edition["date"], [])
                                      if m["issue_date"] > edition["date"]]
        folder = output / "issues" / edition["date"]
        folder.mkdir(parents=True, exist_ok=True)
        stories = edition["stories"]
        context["reviewed_stories"] = sorted(
            (s for s in stories if s.get("correction")),
            key=lambda s: hk_time(s["correction"].get("updated") or s["correction"]["date"]),
            reverse=True,
        )
        path = f"issues/{edition['date']}/"
        section = f"本期头条 · {len(stories)} 条入选" if stories else "当日刊期"
        headline = stories[0]["title"] if stories else "本期无入选资讯"
        context["cover"] = write_cover(folder, path, edition["date"], section, headline,
                                       visuals.pick(library, stories[0]["themes"]) if stories else edition.get("mast_art"))
        (folder / "index.html").write_text(template.render(**context, base="../../"), encoding="utf-8")
        portable = template.render(**context, base=PUBLIC_ROOT, portable=True)
        (folder / f"ai-brief-{edition['date']}.html").write_text(portable, encoding="utf-8")
        for position, story in enumerate(stories):
            story_dir = output / story["share_path"]
            story_dir.mkdir(parents=True, exist_ok=True)
            cover = write_cover(story_dir, story["share_path"], edition["date"], TOPICS[story["topic"]][0],
                                story["title"], visuals.pick(library, story["themes"]))
            page = single.render(issue=edition, story=story, base="../../../", cover=cover,
                                 position=position + 1, before=stories[position-1] if position else None,
                                 after=stories[position+1] if position+1 < len(stories) else None)
            (story_dir / "index.html").write_text(page, encoding="utf-8")
        if i == 0:
            front["has_report"]=edition["has_report"]
            # Live ranking can change after publication. Keep the dated cover immutable.
            if front["stories"] and front["stories"][0]["title"] != headline:
                live = front["stories"][0]
                context["cover"] = write_cover(output, "", edition["date"], section, live["title"],
                                                visuals.pick(library, live["themes"]))
            (output / "index.html").write_text(template.render(**dict(context,issue=front), base="./", homepage=True, dev=developer_issue, charts=charts,
                                               prior_issues=prior_issues,
                                               earlier=earlier,
                                               issue_dates=[e["date"] for e in editions],
                                               empty_dates=[e["date"] for e in editions if not e["stories"]]), encoding="utf-8")
    write_story_feeds(output, editions)
    search_index = [{**{k: v for k, v in row.items() if k not in ("original", "timeline_id")},
                     "original": clean_url(row["original"], keep_fragment=True)} for row in index]
    index_bytes = json.dumps(search_index, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    (output / "search-index.json").write_bytes(index_bytes)
    dates = [e["date"] for e in editions] + [row["event_date"] for row in index if row.get("event_date")]
    dates.extend(event["date"] for row in index for event in row.get("related_dates", []))
    latest_material_month = write_month_directories(env, output, editions, materials_by_date)
    archive = env.get_template("archive.html").render(editions=editions, weeks=weeks, story_count=len(index), base="./",
                                                      index_version=sha256(index_bytes).hexdigest()[:12],
                                                      earliest=min(dates), latest=max(dates))
    (output / "archive.html").write_text(archive, encoding="utf-8")
    tracking = output / "tracking"
    tracking.mkdir(exist_ok=True)
    (tracking / "index.html").write_text(env.get_template("tracking.html").render(
        base="../", timelines=timelines, story_count=sum(map(len, timelines)), material_month=latest_material_month), encoding="utf-8")
    write_feed(tracking / "feed.xml", editions, tracking=True)
    checked = [story for edition in editions if "quality" in edition for story in edition["stories"]
               if "kind" in story["source"]]
    primary = sum(any(ref.get("kind") == "primary" for ref in [s["source"], *s.get("sources", [])]) for s in checked)
    note_kinds = [{ref.get("kind") for ref in story["correction"]["sources"]}
                  for edition in editions for story in edition["stories"] if story["correction"]]
    about = env.get_template("about.html").render(
        latest=editions[0]["date"], total=len(index), checked=len(checked), primary=primary,
        reviewed=sum(bool(story["source"].get("review")) for edition in editions for story in edition["stories"]),
        with_primary=sum("primary" in row.get("materials", {}) for row in index),
        with_independent=sum("independent" in row.get("materials", {}) for row in index),
        with_both=sum({"primary", "independent"} <= row.get("materials", {}).keys() for row in index),
        language_counts={lang: sum(row.get("language") == lang for row in index) for lang in SOURCE_LANGUAGES},
        cross=sum(story["count"] >= 2 for story in checked), notes=len(note_kinds),
        noted_primary=sum("primary" in kinds for kinds in note_kinds),
        noted_independent=sum("independent" in kinds for kinds in note_kinds), base="./")
    (output / "about.html").write_text(about, encoding="utf-8")
    notes = [(edition["date"], story) for edition in editions for story in edition["stories"] if story["correction"]]
    notes.sort(key=lambda pair: hk_time(pair[1]["correction"].get("updated") or pair[1]["correction"]["date"]), reverse=True)
    notes_dir = output / "updates"
    notes_dir.mkdir(exist_ok=True)
    updates = env.get_template("updates.html")
    corrections = revision_entries(notes, clarifications=True)
    latest_notes = [(day, story, story["correction"]) for day, story in notes]
    (notes_dir / "index.html").write_text(updates.render(entries=latest_notes, base="../", story_count=len(notes),
        correction_count=len(corrections), revision_count=sum(1 + len(story["prior_revisions"]) for _, story in notes)), encoding="utf-8")
    write_updates_feed(notes_dir / "feed.xml", notes)
    clarification_dir = notes_dir / "clarifications"
    clarification_dir.mkdir(exist_ok=True)
    (clarification_dir / "index.html").write_text(updates.render(entries=corrections, base="../../", clarifications=True,
        story_count=len({story["share_path"] for _, story, _ in corrections}), revision_count=len(corrections)), encoding="utf-8")
    write_updates_feed(clarification_dir / "feed.xml", notes, clarifications=True)
    end = date.fromisoformat(editions[0]["date"])
    start = end - timedelta(days=6)
    followups = [(edition["date"], story) for edition in editions if edition["date"] >= start.isoformat()
                 for story in edition["stories"] if story["previous"]]
    groups = {topic: [] for topic in TOPICS}
    monthly = {topic: {} for topic in TOPICS}
    moved = {topic: {} for topic in TOPICS}
    latest_articles = {}
    for row in index:
        latest_articles.setdefault(row["topic"], row)
        monthly[row["topic"]].setdefault(row["date"][:7], []).append(row)
        if former := row.get("former_topic"):
            moved[former].setdefault(row["date"][:7], []).append(row)
        if row["date"] >= start.isoformat():
            groups[row["topic"]].append(row)
    week_materials = {topic: {} for topic in TOPICS}
    for day in sorted(materials_by_date, reverse=True):
        if start.isoformat() <= day <= end.isoformat():
            for material in materials_by_date[day]:
                week_materials[material["topic"]].setdefault(day, []).append(material)
    template = env.get_template("topics.html")
    for topic in (None, *TOPICS):
        folder = output / "topics"
        if topic:
            folder = folder / topic
        folder.mkdir(parents=True, exist_ok=True)
        page = template.render(selected=topic, groups=groups, latest_articles=latest_articles, start=start, end=end,
                               articles=groups.get(topic, []), latest_month=next(iter(monthly.get(topic, {})), None),
                               moved=[row for group in moved.get(topic, {}).values() for row in group],
                               followups=followups, week_materials=week_materials,
                               base="../../" if topic else "../")
        (folder / "index.html").write_text(page, encoding="utf-8")
        if topic:
            write_feed(folder / "feed.xml", editions, topic=topic)
            months = sorted(monthly[topic].keys() | moved[topic].keys(), reverse=True)
            for pos, month in enumerate(months):
                month_dir = folder / month
                month_dir.mkdir(exist_ok=True)
                page = template.render(selected=topic, articles=monthly[topic].get(month, []), month=month,
                                       moved=moved[topic].get(month, []),
                                       month_topics=[key for key in TOPICS if month in monthly[key]],
                                       older=months[pos+1] if pos+1 < len(months) else None,
                                       newer=months[pos-1] if pos else None, base="../../../")
                (month_dir / "index.html").write_text(page, encoding="utf-8")
    write_feed(output / "feed.xml", editions)
    subscription = output / "subscribe"
    subscription.mkdir(exist_ok=True)
    write_daily_feed(subscription / "feed.xml", editions)
    write_topic_subscriptions(subscription / "topics.opml")
    write_paired_feed(subscription / "paired.xml", editions, index)
    (subscription / "index.html").write_text(env.get_template("subscribe.html").render(base="../"), encoding="utf-8")
