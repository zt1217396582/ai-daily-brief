from datetime import datetime
from email.utils import format_datetime
from html import escape
from itertools import islice
from xml.etree import ElementTree as ET

from .archive import SOURCE_LABELS, TOPICS, review_time, revision_anchor
from .research import PAPER_DATES
from .sources import chinese_version, clean_url, material_url, passage_url

PUBLIC_ROOT = "https://zt1217396582.github.io/ai-daily-brief/"
ATOM = "http://www.w3.org/2005/Atom"


def entries(editions, topic):
    for edition in editions:
        if not edition["stories"] and not topic:
            yield edition, None
        for story in edition["stories"]:
            if not topic or story.get("topic") == topic:
                yield edition, story


def check_description(note):
    body = f'<p>刊后核对（{escape(note["date"])}）　{escape(note["text"])}</p>'
    if note.get("impact"):
        body += f'<p>核对后的影响　{escape(note["impact"])}</p>'
    for ref in note["sources"]:
        target = material_url(ref)
        if target:
            label = "原始材料" if ref.get("kind") == "primary" else SOURCE_LABELS.get(ref.get("kind"), "补充来源")
            links = f'<a href="{escape(target, quote=True)}">{escape(ref["title"])}</a>'
            if translated := chinese_version(ref):
                links += f' · <a href="{escape(translated, quote=True)}" hreflang="zh">发布方中文版</a>'
            body += f'<p>{label} · {links}</p>'
    return body


def story_description(story):
    note = story.get("correction") or {}
    clarify = note.get("clarifies_original", False)
    original_label = "原刊摘要　" if clarify else ""
    impact_label = "原刊影响" if clarify else "影响"
    fact = story.get("evidence_excerpt")
    impact = story.get("impact_evidence_excerpt")

    def quote_link(text, label):
        target = passage_url(story["source"]["url"], text)
        return f' <a href="{escape(target, quote=True)}">对照{label}原句</a>' if target else ""

    fact_label = ("原刊" if clarify else "") + ("摘要与影响" if fact and fact == impact else "摘要")
    fact_link = quote_link(fact, fact_label)
    impact_link = quote_link(impact, impact_label) if impact != fact else ""
    description = (f'<p>{original_label}{escape(story["summary"])}{fact_link}</p>'
                   f'<p>{impact_label}：{escape(story["impact"])}{impact_link}</p>')
    for resource in story["source"].get("project_links", []):
        if address := clean_url(resource["href"]):
            description += f'<p>项目材料 · <a href="{escape(address, quote=True)}">{escape(resource["label"])}</a></p>'
    if story.get("original_title"):
        description = f'<p>原刊标题　{escape(story["original_title"])}</p>' + description
    original = clean_url(story["source"]["url"], keep_fragment=True)
    if original:
        description += f'<p><a href="{escape(original, quote=True)}">阅读原文</a></p>'
    if revised := story["source"].get("updated_after_issue"):
        local_time = datetime.fromisoformat(revised).strftime("%Y-%m-%d %H:%M")
        description += f'<p>代表原文跨日更新于 {local_time}（香港时间）。</p>'
    paper = story["source"].get("research_paper") or {}
    paper_url = clean_url(paper.get("url"), keep_fragment=True)
    if paper_url:
        name = escape(paper.get("title") or paper_url)
        description += f'<p>报道所引论文 · <a href="{escape(paper_url, quote=True)}">{name}</a></p>'
        label = PAPER_DATES.get(paper.get("date_kind"))
        proof = clean_url(paper.get("date_source"), keep_fragment=True)
        if label and proof and (stamp := paper.get("date") or paper.get("period")):
            description += f'<p><a href="{escape(proof, quote=True)}">{label} · {escape(stamp)}</a></p>'
    seen = {original, paper_url}
    for ref in story.get("sources", []):
        target = clean_url(ref["url"], keep_fragment=True)
        if target and target not in seen:
            seen.add(target)
            kind = (ref.get("review") or {}).get("kind") or ref.get("kind")
            label = SOURCE_LABELS.get(kind, "补充来源")
            title = ref.get("title") or target
            description += f'<p>{label} · <a href="{escape(target, quote=True)}">{escape(title)}</a></p>'
    if note:
        checked = check_description(note)
        description = checked + description if clarify else description + checked
    return description


def rss_channel(home, title, description, *, feed_url=None):
    ET.register_namespace("atom", ATOM)
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    for name, value in (("title", title), ("link", home), ("language", "zh-CN"),
                        ("description", description)):
        ET.SubElement(channel, name).text = value
    ET.SubElement(channel, f"{{{ATOM}}}link", {"href": feed_url or home + "feed.xml", "rel": "self",
                                              "type": "application/rss+xml"})
    return rss, channel


def save_rss(path, rss, channel, timestamps):
    if timestamps:
        last_change = max(datetime.fromisoformat(stamp) for stamp in timestamps)
        ET.SubElement(channel, "lastBuildDate").text = format_datetime(last_change)
    ET.indent(rss, space="  ")
    ET.ElementTree(rss).write(path, encoding="utf-8", xml_declaration=True)


def set_item_fields(item, title, link, published, description, guid=None):
    for name, value in (("title", title), ("link", link), ("guid", guid or link),
                        ("description", description)):
        ET.SubElement(item, name).text = value
    if published:
        ET.SubElement(item, "pubDate").text = format_datetime(datetime.fromisoformat(published))


def add_digest_item(channel, title, link, published, parts, changes):
    item = ET.SubElement(channel, "item")
    updated = max(changes, key=datetime.fromisoformat)
    if datetime.fromisoformat(updated) > datetime.fromisoformat(published):
        ET.SubElement(item, f"{{{ATOM}}}updated").text = updated
    set_item_fields(item, title, link, published, "".join(parts))
    return updated


def append_digest_story(parts, changes, story, base):
    target = escape(base + story["share_path"], quote=True)
    parts.extend([f'<h3><a href="{target}">{escape(story["title"])}</a></h3>', story_description(story)])
    if story.get("added"):
        changes.append(story["added"])
    revised = (story.get("correction") or {}).get("updated")
    if revised:
        changes.append(revised)


def write_daily_feed(path, editions, base=PUBLIC_ROOT):
    rss, channel = rss_channel(base + "subscribe/", "AI 早报 · 每日整期", "每个新闻日一项，含当期全部报道、影响与出处。")
    timestamps = []
    for issue in editions[:30]:
        day, stories, published = issue["date"], issue["stories"], issue["updated"]
        title = f"{day} 早报 · " + (f"{len(stories)} 条新闻" if stories else "本期无入选资讯")
        parts, changes = [], [published]
        for story in stories:
            append_digest_story(parts, changes, story, base)
        if not stories:
            parts.append("<p>当天检索到的报道未满足刊发条件。</p>")
        timestamps.append(add_digest_item(channel, title, f"{base}issues/{day}/", published, parts, changes))
    save_rss(path, rss, channel, timestamps)


def revision_entries(notes, *, clarifications=False):
    versions = [(day, story, note) for day, story in notes
                for note in [story["correction"], *story.get("prior_revisions", [])]
                if not clarifications or note.get("clarifies_original")]
    versions.sort(key=lambda row: review_time(row[2]), reverse=True)
    return versions


def write_updates_feed(path, notes, base=PUBLIC_ROOT, *, clarifications=False):
    home = base + ("updates/clarifications/" if clarifications else "updates/")
    title = "AI 早报 · " + ("事实澄清" if clarifications else "刊后核对")
    description = "核实后对已刊报道作出的事实澄清及其出处。" if clarifications else "已刊报道的事实澄清、补充材料与核对出处。"
    rss, channel = rss_channel(home, title, description)
    timestamps = []
    for day, story, note in revision_entries(notes, clarifications=clarifications)[:60]:
        latest = base + story["share_path"] + "#note-" + story["anchor"]
        stamp = note.get("updated")
        kind = "事实澄清" if note.get("clarifies_original") else "补充材料"
        item = ET.SubElement(channel, "item")
        # Each dated revision can reach readers who already received the initial story or an older note.
        revision = f'{latest}@{stamp or note["date"]}'
        target = base + story["share_path"] + "#" + revision_anchor(story["anchor"], note)
        title = note.get("headline") or story.get("original_title") or story["title"]
        body = f'<p>{day} 刊</p>' + check_description(note)
        if note != story["correction"]:
            body += f'<p>此后已有更新。<a href="{escape(latest, quote=True)}">查看最新核对</a></p>'
        set_item_fields(item, kind + " · " + title, target, stamp, body, guid=revision)
        item.find("guid").set("isPermaLink", "false")
        if stamp:
            timestamps.append(stamp)
    save_rss(path, rss, channel, timestamps)


def write_topic_subscriptions(path, base=PUBLIC_ROOT):
    root = ET.Element("opml", version="2.0")
    ET.SubElement(ET.SubElement(root, "head"), "title").text = "AI 早报 · 主题订阅"
    folder = ET.SubElement(ET.SubElement(root, "body"), "outline", text="AI 早报")
    for key, (title, _) in TOPICS.items():
        home = f"{base}topics/{key}/"
        ET.SubElement(folder, "outline", text=title, title=title, type="rss", htmlUrl=home, xmlUrl=home + "feed.xml")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def write_feed(path, editions, base=PUBLIC_ROOT, *, topic=None, tracking=False):
    home = f"{base}topics/{topic}/" if topic else base
    title = f"AI 早报 · {TOPICS[topic][0]}" if topic else "AI 早报"
    description = f"{title}的新闻、影响与原文。"
    stream = entries(editions, topic)
    if tracking:
        home, title = base + "tracking/", "AI 早报 · 事件新进展"
        description = "已报道事件有可核实的后续时，收录新报道、此前进展及关联依据。"
        stream = ((edition, story) for edition, story in stream if story and story.get("previous"))
    write_news_items(path, stream, base, home, title, description, tracking=tracking)


def write_paired_feed(path, editions, index, base=PUBLIC_ROOT):
    pairs = {row["story_href"]: row["materials"] for row in index
             if {"primary", "independent"} <= row.get("materials", {}).keys()}
    stream = ((edition, story) for edition, story in entries(editions, None) if story and story["share_path"] in pairs)
    write_news_items(path, stream, base, base + "archive.html?source=paired", "AI 早报 · 原始材料与独立报道",
                     "同一报道中的当事方材料与外部独立采写，按原刊日期排列。", tracking=False, pairs=pairs, feed_url=base + "subscribe/paired.xml")


def paired_description(story, materials):
    note = story.get("correction") or {}
    fact = note["text"] if note.get("clarifies_original") else story["summary"]
    impact = note.get("impact") or story["impact"]
    body = f"<p>{escape(fact)}</p><p>影响　{escape(impact)}</p>"
    for kind, name in (("primary", "原始材料"), ("independent", "独立报道")):
        source = materials[kind]
        provenance = "刊后补入" if source["added"] else "原刊所附"
        body += f'<p>{name}（{provenance}） · <a href="{escape(source["href"], quote=True)}">{escape(source["label"])}</a>'
        if source.get("chinese_href"):
            body += f' · <a href="{escape(source["chinese_href"], quote=True)}" hreflang="zh">发布方中文版</a>'
        body += "</p>"
    return body


def write_news_items(path, stream, base, home, title, description, *, tracking, pairs=None, feed_url=None):
    rss, channel = rss_channel(home, title, description, feed_url=feed_url)
    items = list(islice(stream, 60))
    timestamps = [edition["updated"] for edition, _ in items]
    for _, story in items:
        if story and story.get("added"):
            timestamps.append(story["added"])
        note = (story or {}).get("correction") or {}
        if note.get("updated"):
            timestamps.append(note["updated"])
    for edition, story in items:
        item = ET.SubElement(channel, "item")
        link = f"{base}issues/{edition['date']}/"
        if story is None:
            title = f"{edition['date']} 早报 · 本期无入选资讯"
            description = "<p>当天检索到的报道未满足刊发条件。</p>"
        else:
            title = story["title"]
            link += "#" + story["anchor"]
            description = paired_description(story, pairs[story["share_path"]]) if pairs is not None else story_description(story)
            if tracking:
                for prior in story.get("previous", []):
                    url = escape(base + prior["href"], quote=True)
                    description += f'<p>承接 {escape(prior["date"])} 刊 · <a href="{url}">{escape(prior["title"])}</a>'
                    description += f'　{escape(prior["reason"])}</p>' if prior.get("reason") else '</p>'
                if story.get("timeline") or story.get("previous"):
                    timeline = escape(base + story["share_path"] + "#timeline", quote=True)
                    description += f'<p><a href="{timeline}">完整进展时间线</a></p>'
            if story.get("topic") in TOPICS:
                ET.SubElement(item, "category").text = TOPICS[story["topic"]][0]
            if (story.get("correction") or {}).get("updated"):
                ET.SubElement(item, f"{{{ATOM}}}updated").text = story["correction"]["updated"]
        target = base + story["share_path"] if story and story.get("share_path") else link
        set_item_fields(item, title, target, (story or {}).get("added") or edition["updated"], description, guid=link)
    save_rss(path, rss, channel, timestamps)


def write_story_feeds(output, editions, base=PUBLIC_ROOT):
    records = {f"issues/{issue['date']}/#{story['anchor']}": (issue, story)
               for issue, story in entries(sorted(editions, key=lambda e: e["date"], reverse=True), None) if story}
    order = {href: i for i, href in enumerate(records)}
    recent = {}
    # Each edge points into a later issue. Children already have their deduplicated streams.
    for href, (_, story) in records.items():
        descendants = {item for child in story.get("followups", [])
                       for item in recent.get(child["href"], ())}
        stream = sorted(descendants, key=order.__getitem__)[:59] + [href]
        recent[href] = stream
        write_news_items(output / story["share_path"] / "feed.xml", (records[key] for key in stream),
                         base, base + story["share_path"], "AI 早报 · " + story["title"] + " · 后续",
                         "从本篇开始，收录有明确承接关系的最近 59 条后续进展。", tracking=True)


def write_weekly_feed(path, weeks, base=PUBLIC_ROOT):
    home = base + "weeks/"
    rss, channel = rss_channel(home, "AI 早报 · 每周回顾", "汇集一周的主题选读和原文。周日缺刊时，在下一周出刊后补发。")
    issue_times = {issue["date"]: issue["updated"] for week in weeks for issue in week["issues"]}
    timestamps = []
    earliest_later_issue = None
    for week in weeks:
        issues = week["issues"]
        changes = [issue["updated"] for issue in issues]
        first_issue = min(changes, key=datetime.fromisoformat)
        sunday = issues[0]["date"] == week["end"]
        closure = [earliest_later_issue] if earliest_later_issue else []
        if sunday:
            closure.append(issues[0]["updated"])
        earliest_later_issue = min([first_issue, *closure], key=datetime.fromisoformat)
        if not closure:
            continue
        # The recap requires both an archived issue from this week and evidence it has ended.
        published = max(first_issue, min(closure, key=datetime.fromisoformat), key=datetime.fromisoformat)
        changes.append(published)
        coverage = f'收录 {len(issues)} 期，共 {week["count"]} 条新闻'
        title = f'{week["start"]} 至 {week["end"]} · 每周回顾'
        link = home + week["id"] + "/"
        parts = [f"<p>{coverage}。</p>"]
        if not sunday:
            parts.append(f'<p>周日（{week["end"]}）暂无归档，本次汇总已收录的刊期。</p>')
        for _, story in week["highlights"]:
            append_digest_story(parts, changes, story, base)
        if not week["count"]:
            parts.append("<p>本周收录的刊期均无入选新闻。</p>")
        if week["later"] or week["reviewed"]:
            parts.append("<h3>这一周之后</h3>")
        for day, story in week["later"]:
            target = escape(base + story["share_path"] + "#timeline", quote=True)
            parts.append(f'<p>{day} 后续报道 · <a href="{target}">{escape(story["title"])}</a></p>')
            changes.append(issue_times[day])
        for day, story in week["reviewed"]:
            note = story["correction"]
            version = revision_anchor(story["anchor"], note)
            target = escape(base + story["share_path"] + "#" + version, quote=True)
            kind = "事实澄清" if note.get("clarifies_original") else "补充材料"
            parts.append(f'<p>{note["date"]} {kind} · <a href="{target}">{escape(story["title"])}</a>（{day} 原刊）</p>')
            changes.append(review_time(note).isoformat())
        timestamps.append(add_digest_item(channel, title, link, published, parts, changes))
        if len(timestamps) == 52:
            break
    save_rss(path, rss, channel, timestamps)
