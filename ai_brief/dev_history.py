"""Build permanent project histories and sourced weekly comparisons from saved observations."""
from collections import defaultdict
from datetime import date, timedelta
from html import escape
import re

from .feed import PUBLIC_ROOT, add_digest_item, rss_channel, save_rss

# A shared editorial topic is too broad to call a trend. Match a specific technical problem.
THEMES = {
    "本地模型推理": r"\blocal (?:llm|inference)|\bon-device inference|\bllm-inference\b|本地推理|端侧推理",
    "模型训练与微调": r"\bfine[- ]tuning\b|\bpre[- ]?training\b|模型微调|预训练",
    "为 AI 提取网页内容": r"web scrap(?:e|ing)|web crawl(?:er|ing)|网页抓取|网页提取",
    "可编程视频渲染": r"video rendering|render.{0,28}(?:to |into )?(?:mp4|video)|(?:视频|MP4).{0,5}渲染",
    "GPU 着色器调试": r"shader debug|graphics debugger|着色器调试",
    "游戏场景实时渲染": r"real[- ]time (?:3d |graphics )?rendering|实时渲染",
    "数据库迁移": r"database migration|schema migration|数据库迁移",
    "构建缓存": r"build cach(?:e|ing)|remote cach(?:e|ing)|构建缓存",
}


def developments(card, prior):
    if prior is None:
        return []
    previous = {v["tag"] for v in prior.get("versions", [])}
    changes = []
    for version in card.get("versions", []):
        if version["tag"] not in previous and version["at"] > prior["observed"]:
            changes.append({"label": ("正式版 " if version["kind"] == "stable" else "预览版 ") + version["tag"],
                            "url": version["url"]})
    old_signal_urls = {s["url"] for s in prior["signals"]}
    for signal in card["signals"]:
        if signal["kind"] == "engine" and signal["at"] > prior["observed"] and signal["url"] not in old_signal_urls:
            changes.append({"label": signal["title"], "url": signal["url"]})
    old, new = prior["example"], card["example"]
    if old["path"] == new["path"] and "entries" in old and "entries" in new:
        for name in sorted(set(new["entries"]) - set(old["entries"]))[:2]:
            changes.append({"label": "新增示例 · " + name, "url": new["url"]})
    return changes


def chronicle(editions):
    projects, weeks = {}, {}
    previous, featured_ids = {}, set()
    for issue in sorted(editions, key=lambda e: e["date"]):
        day = issue["date"]
        monday = date.fromisoformat(day)
        monday -= timedelta(days=monday.weekday())
        key = monday.strftime("%G-W%V")
        week = weeks.setdefault(key, {"key": key, "start": str(monday), "end": str(monday + timedelta(days=6)),
                                     "days": [], "themes": defaultdict(dict), "returning": []})
        week["days"].append(day)
        for row in issue.get("observations", []):
            projects.setdefault(row["id"], {"cards": [], "samples": []})["samples"].append({"day": day, **row})
        eligible = []
        for card in issue["cards"]:
            project = projects.setdefault(card["id"], {"cards": [], "samples": []})
            prior = previous.get(card["id"])
            card["developments"] = developments(card, prior)
            card["first_pick"] = prior is None
            entry = {"day": day, "card": card}
            earlier = [r for r in project["samples"] if r["day"] < day]
            if earlier and earlier[-1]["observed"] < card["observed"]:
                card["prior"] = earlier[-1]
                card["gain"] = card["stars"] - earlier[-1]["stars"]
            project["cards"].append(entry)
            project["latest"] = card
            project["day"] = day
            previous[card["id"]] = card
            if card["id"] not in featured_ids or card["developments"]:
                eligible.append(card)
            if card["developments"]:
                week["returning"].append(entry)
            evidence = " ".join([card["description"], *card.get("topics", []), card["reading"]["purpose"]])
            for label, pattern in THEMES.items():
                if re.search(pattern, evidence, re.I):
                    week["themes"][label][card["id"]] = entry
        def priority(card):
            return (bool(card["developments"]), len({s["kind"] for s in card["signals"]}),
                    any(v.get("example") for v in card.get("versions", [])))
        issue["featured"] = sorted(eligible, key=priority, reverse=True)[:2]
        featured_ids.update(c["id"] for c in issue["featured"])
        issue["week"] = key
    for week in weeks.values():
        week["themes"] = {label: list(entries.values()) for label, entries in week["themes"].items()
                          if len({e["card"]["team"] for e in entries.values()}) >= 2}
    return {k: v for k, v in projects.items() if v["cards"]}, weeks


def star_pattern(samples):
    if len(samples) < 3:
        return ""
    a, b, c = samples[-3:]
    if any(date.fromisoformat(y["day"]) - date.fromisoformat(x["day"]) != timedelta(days=1) for x, y in ((a,b),(b,c))):
        return ""
    if a["stars"] < b["stars"] < c["stars"]:
        return "连续两段观察的总星数均有净增"
    if a["stars"] < b["stars"] and c["stars"] <= b["stars"]:
        return "上一段观察有净增，最近一段持平或回落"
    return ""


def write_history(folder, env, editions):
    projects, weeks = chronicle(editions)
    template = env.get_template("dev_archive.html")
    def page(relative, **context):
        dest = folder / relative
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "index.html").write_text(template.render(**context), encoding="utf8")
    ordered = sorted(projects.values(), key=lambda p: (p["day"], p["latest"]["stars"]), reverse=True)
    page("projects", catalog=ordered, base="../../")
    for key, project in projects.items():
        page(f"projects/{key}", project=project, pattern=star_pattern(project["samples"]), base="../../../")
    all_weeks = list(reversed(weeks.values()))
    page("weeks", week_list=all_weeks, base="../../")
    for week in all_weeks:
        page("weeks/" + week["key"], week=week, base="../../../")
    home = PUBLIC_ROOT + "developers/"
    rss, channel = rss_channel(home, "AI 早报 · 开发者风向", "首次选读及值得重新试用的项目进展。")
    times = []
    for edition in editions:
        for card in edition["cards"]:
            if not card["first_pick"] and not card["developments"]:
                continue
            link = home + edition["date"] + "/#repo-" + card["id"]
            parts = [f'<p>{escape(card["reading"]["purpose"])}</p>', f'<p>{escape(card["reading"]["first_step"])}</p>',
                     f'<p><a href="{escape(card["example"]["url"], quote=True)}">打开官方示例</a></p>']
            for change in card["developments"]:
                parts.append(f'<p><a href="{escape(change["url"], quote=True)}">{escape(change["label"])}</a></p>')
            parts.append(f'<p><a href="{home}projects/{card["id"]}/">项目观察历史</a></p>')
            times.append(add_digest_item(channel, card["name"], link, card["observed"], parts, [edition["updated"]]))
            if len(times) >= 60:
                break
        if len(times) >= 60:
            break
    save_rss(folder / "feed.xml", rss, channel, times)
    return ordered
