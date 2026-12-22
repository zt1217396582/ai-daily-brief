"""Build permanent project histories and sourced weekly comparisons from saved observations."""
from collections import defaultdict
from datetime import date, timedelta
from html import escape
import re

from .covers import write_cover
from .visuals import pick, themes
from .project_changes import reading_dates, release_change
from .feed import PUBLIC_ROOT, add_digest_item, rss_channel, save_rss

# A shared editorial topic is too broad to call a trend. Match a specific technical problem.
THEMES = {
    "大模型推理与服务": r"\bllm inference\b|inference and serving engine for llms|(?:大语言模型|大模型).{0,16}推理|本机运行受支持的大语言模型",
    "把智能体接入聊天平台": r"(?:智能体|AI 助手|Agent).{0,35}(?:聊天平台|Slack|Telegram|Discord)|(?:Slack|Discord|Telegram).{0,30}(?:智能体|AI 助手)",
    "Kubernetes 集群交付与管理": r"\bKubernetes\b.{0,25}(?:cluster|集群|deployment|management)|(?:管理|部署).{0,18}Kubernetes",
    "客户端数据库访问": r"(?:客户端|client).{0,22}(?:PostgreSQL|MySQL|etcd)|(?:PostgreSQL|MySQL|etcd).{0,18}(?:客户端|client)",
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
            changes.append(release_change(version, prior.get("versions", [])))
    old_signal_urls = {s["url"] for s in prior["signals"]}
    for signal in card["signals"]:
        if signal["kind"] == "engine" and signal["at"] > prior["observed"] and signal["url"] not in old_signal_urls:
            changes.append({"label": signal["title"], "url": signal["url"], "major": not signal.get("preview", False)})
    old, new = prior["example"], card["example"]
    if old["path"] == new["path"] and "entries" in old and "entries" in new:
        for name in sorted(set(new["entries"]) - set(old["entries"]))[:2]:
            changes.append({"label": "新增示例 · " + name, "url": new["url"], "major": True})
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
        for notice in issue.get("release_notices", []):
            project = projects.get(notice["id"])
            if project and project["cards"]:
                project.setdefault("releases", []).append(dict(notice, received=issue.get("updated", day)))
        eligible = []
        for card in issue["cards"]:
            project = projects.setdefault(card["id"], {"cards": [], "samples": []})
            prior = previous.get(card["id"])
            card["developments"] = developments(card, prior)
            card["first_pick"] = prior is None
            card["change_label"] = ("首次收录" if prior is None else "重要更新"
                                    if any(d.get("major") for d in card["developments"])
                                    else "近期更新" if card["developments"] else "再次观察")
            entry = {"day": day, "card": card, "received": issue.get("updated", day)}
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
            return (card["first_pick"], any(d.get("major") for d in card["developments"]),
                    len({s["kind"] for s in card["signals"]}),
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


def write_history(folder, env, editions, root=None):
    from .insights import load_week
    from .trials import profile, release_profile
    projects, weeks = chronicle(editions)
    if root is not None:
        from .dev_discovery import attach_guides
        attach_guides(root, projects)
        for issue in reversed(editions):
            for notice in issue.get("release_notices", []):
                p = projects.get(notice["id"])
                if p and not any(r["url"] == notice["url"] for r in p.get("releases", [])):
                    p.setdefault("releases", []).append(dict(notice, received=issue.get("updated", issue["date"])))
    for p in projects.values():
        if "releases" in p:
            p["releases"].sort(key=lambda r: r["at"])
            card = p["latest"]
            recorded = {v["url"] for v in card.get("versions", [])}
            p["since_pick"] = [r for r in reversed(p["releases"]) if r["url"] not in recorded
                               and r["at"] > card["observed"]][:2]
        for entry in p["cards"]:
            c = entry["card"]
            c["trial"] = profile(c)
        if not p["cards"]:
            p["latest"]["trial"] = profile(p["latest"])
        p["latest"]["readiness"] = release_profile(p, max([p["day"], *(i["date"] for i in editions)]))
    template = env.get_template("dev_archive.html")
    def page(relative, **context):
        dest = folder / relative
        dest.mkdir(parents=True, exist_ok=True)
        project = context.get("project")
        week = context.get("week")
        if project or week:
            library = env.globals.get("illustrations", {})
            if project:
                card = project["latest"]
                headline, section, day = card["name"], "开发者风向", project["day"]
                description = card["reading"]["purpose"]
                keys = themes(headline, description, card["topic"])
            else:
                section, day = "开发者周回顾", f"{week['start']} 至 {week['end']}"
                headline = next(iter(week["themes"]), "本周入选项目与技术进展")
                description = "、".join(week["themes"]) or headline
                keys = themes(headline, description, "open")
            artwork = pick(library, keys)
            path = "developers/" + relative + "/"
            cover = write_cover(dest, path, day, section, headline, artwork)
            context.update(mast_art=artwork, share_path=path, share_text=description,
                           cover=cover, cover_alt=f"{day} · {section} · {headline}")
        (dest / "index.html").write_text(template.render(**context), encoding="utf8")
    ordered = sorted(projects.values(), key=lambda p: (p["day"], p["latest"]["stars"]), reverse=True)
    # The project permalink, catalog and later lists must share the same change timestamp.
    env.globals["week_changes"] = reading_dates(editions, ordered)
    page("projects", catalog=ordered, base="../../")
    for key, project in projects.items():
        page(f"projects/{key}", project=project, pattern=star_pattern(project["samples"]), base="../../../")
    all_weeks = list(reversed(weeks.values()))
    if root is not None:
        for week in all_weeks:
            load_week(root, week)
    env.globals["dev_weeks"] = weeks
    env.globals["latest_comparison"] = next((week for week in all_weeks if week.get("analysis")), None)
    page("weeks", week_list=all_weeks, base="../../")
    def compare_order(item):
        name = item["latest"]["name"].split("/")[-1].lower()
        return {"llama.cpp": 0, "vllm": 1}.get(name, 2)
    page("compare", comparison=sorted(ordered, key=compare_order), base="../../")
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
                parts.append(f'<p><a href="{escape(change["url"], quote=True)}">{escape(change["label"])}</a> {escape(change.get("text", ""))}</p>')
            parts.append(f'<p><a href="{home}projects/{card["id"]}/">项目观察历史</a></p>')
            times.append(add_digest_item(channel, card["name"], link, card["observed"], parts, [edition["updated"]]))
            if len(times) >= 60:
                break
        if len(times) >= 60:
            break
    save_rss(folder / "feed.xml", rss, channel, times)
    return ordered
