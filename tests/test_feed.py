import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from ai_brief.feed import write_feed


class FeedTests(unittest.TestCase):
    def test_empty_editions_only_in_main_feed_and_guids_match_across_topics(self):
        story = {"title": "开放模型", "summary": "报道", "impact": "可本地使用", "topic": "open",
                 "anchor": "item-abc", "source": {"url": "https://example.org/model"}}
        editions = [{"date": "2026-11-30", "updated": "2026-12-01T03:00:00+08:00", "stories": []},
                    {"date": "2026-11-29", "updated": "2026-11-30T03:00:00+08:00", "stories": [story]}]
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "feed.xml"
            write_feed(dest, editions)
            empty, model = ET.parse(dest).findall(".//item")
            self.assertTrue(empty.findtext("link").endswith("/issues/2026-11-30/"))
            self.assertIn("无入选资讯", empty.findtext("title"))
            for topic, count in (("open", 1), ("policy", 0)):
                write_feed(dest, editions, topic=topic)
                channel = ET.parse(dest).find("channel")
                items = channel.findall("item")
                self.assertEqual(len(items), count)
                self.assertTrue(channel.findtext("link").endswith(f"/topics/{topic}/"))
                if items:
                    self.assertEqual(items[0].findtext("guid"), model.findtext("guid"))
                    self.assertEqual(items[0].findtext("category"), "开源与工具")

    def test_links_and_text_roundtrip(self):
        issue = {"date": "2026-11-30", "updated": "2026-12-01T07:23+08:00", "stories": [
            {"title": "工具 A&B", "summary": "<新版本>", "impact": "C++ 开发者可用", "anchor": "item-123",
             "source": {"url": "https://example.org/release?utm_source=rss#history"}}]}
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "feed.xml"
            write_feed(dest, [issue])
            item = ET.parse(dest).find(".//item")
            self.assertEqual(item.findtext("title"), "工具 A&B")
            self.assertTrue(item.findtext("link").endswith("/issues/2026-11-30/#item-123"))
            self.assertEqual(item.findtext("guid"), item.findtext("link"))
            self.assertIn("&lt;新版本&gt;", item.findtext("description"))
            self.assertIn('href="https://example.org/release#history"', item.findtext("description"))
