import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from ai_brief.feed import write_feed


class FeedTests(unittest.TestCase):
    def test_links_and_text_roundtrip(self):
        issue = {"date": "2026-11-30", "updated": "2026-12-01T07:23+08:00", "stories": [
            {"title": "工具 A&B", "summary": "<新版本>", "impact": "C++ 开发者可用", "anchor": "item-123",
             "source": {"url": "https://example.org/release"}}]}
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "feed.xml"
            write_feed(dest, [issue])
            item = ET.parse(dest).find(".//item")
            self.assertEqual(item.findtext("title"), "工具 A&B")
            self.assertTrue(item.findtext("link").endswith("/issues/2026-11-30/#item-123"))
            self.assertEqual(item.findtext("guid"), item.findtext("link"))
            self.assertIn("&lt;新版本&gt;", item.findtext("description"))
            self.assertIn('href="https://example.org/release"', item.findtext("description"))
