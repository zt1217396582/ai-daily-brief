from datetime import datetime
from email.utils import format_datetime
from html import escape
from itertools import islice
from xml.etree import ElementTree as ET

from .sources import clean_url

PUBLIC_ROOT = "https://zt1217396582.github.io/ai-daily-brief/"


def write_feed(path, editions, base=PUBLIC_ROOT):
    atom = "http://www.w3.org/2005/Atom"
    ET.register_namespace("atom", atom)
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    for name, value in (("title", "AI 早报"), ("link", base), ("language", "zh-CN"),
                        ("description", "前一个香港自然日的 AI 新闻、影响与原文。"),
                        ("lastBuildDate", format_datetime(datetime.fromisoformat(editions[0]["updated"])))):
        ET.SubElement(channel, name).text = value
    ET.SubElement(channel, f"{{{atom}}}link", {"href": base + "feed.xml", "rel": "self",
                                            "type": "application/rss+xml"})
    items = ((edition, story) for edition in editions for story in edition["stories"])
    for edition, story in islice(items, 60):
        item = ET.SubElement(channel, "item")
        link = f"{base}issues/{edition['date']}/#{story['anchor']}"
        description = f'<p>{escape(story["summary"])}</p><p>影响：{escape(story["impact"])}</p>'
        original = clean_url(story["source"]["url"])
        if original:
            description += f'<p><a href="{escape(original, quote=True)}">阅读原文</a></p>'
        note = story.get("correction")
        if note:
            description += f'<p>刊后核对（{escape(note["date"])}）　{escape(note["text"])}</p>'
            for ref in note["sources"]:
                target = clean_url(ref["url"])
                if target:
                    description += f'<p><a href="{escape(target, quote=True)}">{escape(ref["title"])}</a></p>'
        for name, value in (("title", story["title"]), ("link", link), ("guid", link),
                            ("pubDate", format_datetime(datetime.fromisoformat(edition["updated"]))),
                            ("description", description)):
            ET.SubElement(item, name).text = value
    ET.indent(rss, space="  ")
    ET.ElementTree(rss).write(path, encoding="utf-8", xml_declaration=True)
