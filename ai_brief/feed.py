from datetime import datetime
from email.utils import format_datetime
from html import escape
from itertools import islice
from xml.etree import ElementTree as ET

from .archive import TOPICS
from .sources import clean_url

PUBLIC_ROOT = "https://zt1217396582.github.io/ai-daily-brief/"


def entries(editions, topic):
    for edition in editions:
        if not edition["stories"] and not topic:
            yield edition, None
        for story in edition["stories"]:
            if not topic or story.get("topic") == topic:
                yield edition, story


def story_description(story):
    note = story.get("correction") or {}
    clarify = note.get("clarifies_original", False)
    original_label = "原刊摘要　" if clarify else ""
    description = f'<p>{original_label}{escape(story["summary"])}</p><p>影响：{escape(story["impact"])}</p>'
    original = clean_url(story["source"]["url"], keep_fragment=True)
    if original:
        description += f'<p><a href="{escape(original, quote=True)}">阅读原文</a></p>'
    if note:
        checked = f'<p>刊后核对（{escape(note["date"])}）　{escape(note["text"])}</p>'
        for ref in note["sources"]:
            target = clean_url(ref["url"], keep_fragment=True)
            if target:
                checked += f'<p><a href="{escape(target, quote=True)}">{escape(ref["title"])}</a></p>'
        description = checked + description if clarify else description + checked
    return description


def write_feed(path, editions, base=PUBLIC_ROOT, *, topic=None):
    atom = "http://www.w3.org/2005/Atom"
    ET.register_namespace("atom", atom)
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    home = f"{base}topics/{topic}/" if topic else base
    title = f"AI 早报 · {TOPICS[topic][0]}" if topic else "AI 早报"
    for name, value in (("title", title), ("link", home), ("language", "zh-CN"),
                        ("description", f"{title}的新闻、影响与原文。")):
        ET.SubElement(channel, name).text = value
    items = list(islice(entries(editions, topic), 60))
    timestamps = [edition["updated"] for edition, _ in items]
    for _, story in items:
        note = (story or {}).get("correction") or {}
        if note.get("updated"):
            timestamps.append(note["updated"])
    if timestamps:
        last_change = max(datetime.fromisoformat(stamp) for stamp in timestamps)
        ET.SubElement(channel, "lastBuildDate").text = format_datetime(last_change)
    ET.SubElement(channel, f"{{{atom}}}link", {"href": home + "feed.xml", "rel": "self",
                                              "type": "application/rss+xml"})
    for edition, story in items:
        item = ET.SubElement(channel, "item")
        link = f"{base}issues/{edition['date']}/"
        if story is None:
            title = f"{edition['date']} 早报 · 本期无入选资讯"
            description = "<p>当天检索到的报道未满足刊发条件。</p>"
        else:
            title = story["title"]
            link += "#" + story["anchor"]
            description = story_description(story)
            if story.get("topic") in TOPICS:
                ET.SubElement(item, "category").text = TOPICS[story["topic"]][0]
            if (story.get("correction") or {}).get("updated"):
                ET.SubElement(item, f"{{{atom}}}updated").text = story["correction"]["updated"]
        for name, value in (("title", title), ("link", link), ("guid", link),
                            ("pubDate", format_datetime(datetime.fromisoformat(edition["updated"]))),
                            ("description", description)):
            ET.SubElement(item, name).text = value
    ET.indent(rss, space="  ")
    ET.ElementTree(rss).write(path, encoding="utf-8", xml_declaration=True)
