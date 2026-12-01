import tempfile
import unittest
from pathlib import Path
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

from ai_brief.feed import ATOM, story_description, write_daily_feed, write_feed, write_story_feeds, write_updates_feed


class FeedTests(unittest.TestCase):
    def test_story_subscriptions_follow_directed_branches_without_duplicate_merged_updates(self):
        base = "https://example.org/brief/"
        dates = dict(a="2026-11-19", b="2026-11-20", c="2026-11-20", d="2026-11-21", x="2026-11-23")
        edges = dict(a="bc", b="d", c="d", d="", x="")

        def href(key):
            return f"issues/{dates[key]}/#item-{key}"

        stories = {key: {"title": key, "anchor": "item-" + key, "share_path": f"stories/{key}/",
                         "summary": "摘要", "impact": "影响", "source": {"url": base + "original"},
                         "followups": [{"href": href(child)} for child in children]}
                   for key, children in edges.items()}
        editions = [{"date": day, "updated": day + "T07:00:00+08:00",
                     "stories": [stories[k] for k in dates if dates[k] == day]} for day in sorted(set(dates.values()))]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            for story in stories.values():
                (output / story["share_path"]).mkdir(parents=True)
            write_story_feeds(output, editions[:1], base)
            seed = output / "stories/a/feed.xml"
            self.assertEqual(ET.parse(seed).findtext(".//item/guid"), base + href("a"))
            write_story_feeds(output, editions, base)
            for key, expected in dict(a="dbca", b="db", c="dc", d="d", x="x").items():
                channel = ET.parse(output / stories[key]["share_path"] / "feed.xml").find("channel")
                self.assertEqual(channel.find(f"{{{ATOM}}}link").get("href"), base + stories[key]["share_path"] + "feed.xml")
                self.assertEqual([item.findtext("guid") for item in channel.findall("item")], [base + href(k) for k in expected])

    def test_readers_can_compare_claims_and_keep_a_shared_excerpt_once(self):
        story = {"summary": "摘要", "impact": "影响", "source": {"url": "https://example.org/a?x=1&y=2"},
                 "evidence_excerpt": "limited to three minutes", "impact_evidence_excerpt": "only for eligible users"}
        html = story_description(story)
        self.assertIn('x=1&amp;y=2#:~:text=limited%20to%20three%20minutes">对照摘要原句', html)
        self.assertIn('only%20for%20eligible%20users">对照影响原句', html)
        story["correction"] = {"date": "2026-12-02", "text": "后来核实", "sources": [], "clarifies_original": True}
        story["impact_evidence_excerpt"] = story["evidence_excerpt"]
        checked = story_description(story)
        self.assertEqual(checked.count(":~:text="), 1)
        self.assertIn("对照原刊摘要与影响原句", checked)
        self.assertLess(checked.index("后来核实"), checked.index("对照原刊摘要与影响原句"))

    def test_tracking_feed_keeps_only_followups_and_links_each_direct_predecessor(self):
        base = "https://example.org/"
        first = {"anchor": "item-a", "title": "第一篇", "summary": "发布", "impact": "读者", "source": {"url": base + "press"}}
        next_story = {**first, "anchor": "item-b", "share_path": "issues/2026-11-21/item-b/", "title": "更新",
                      "previous": [{"date": "2026-11-19", "href": "issues/2026-11-19/#item-a",
                                    "title": "第一篇", "reason": "补充 A&B 的范围"}]}
        issues = [{"date": day, "updated": day + "T07:00:00+08:00", "stories": rows}
                  for day, rows in (("2026-11-21", [next_story]), ("2026-11-20", []), ("2026-11-19", [first]))]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.xml"
            write_feed(path, issues, base, tracking=True)
            root = ET.parse(path)
            items = root.findall(".//item")
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].findtext("link"), base + next_story["share_path"])
            self.assertIn("补充 A&amp;B 的范围", items[0].findtext("description"))
            self.assertIn(base + "issues/2026-11-19/#item-a", items[0].findtext("description"))
            self.assertIn(base + next_story["share_path"] + "#timeline", items[0].findtext("description"))
            self.assertEqual(root.find(".//{" + ATOM + "}link").get("href"), base + "tracking/feed.xml")
            write_feed(path, issues, base)
            self.assertEqual(items[0].findtext("guid"), ET.parse(path).findtext(".//item/guid"))

    def test_clarification_feed_selects_each_revision_by_its_own_type(self):
        checked = {"date": "2026-12-01", "text": "核准适用人群", "sources": [], "clarifies_original": True}
        extra = {"date": "2026-12-02", "text": "另附公司材料", "sources": []}
        story = {"anchor": "item-a", "share_path": "issues/2026-11-30/item-a/", "title": "模型公告",
                 "correction": extra, "prior_revisions": [checked]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.xml"
            notes = [("2026-11-30", story)]
            write_updates_feed(path, notes)
            original = ET.parse(path).findall(".//item")[1]
            write_updates_feed(path, notes, clarifications=True)
            item, = ET.parse(path).findall(".//item")
            self.assertEqual(item.findtext("guid"), original.findtext("guid"))
            self.assertIn("#revision-item-a-", item.findtext("link"))
            self.assertIn("核准适用人群", item.findtext("description"))
            self.assertNotIn("另附公司材料", item.findtext("description"))

    def test_checked_impact_precedes_original_interpretation_in_rss(self):
        note = {"date": "2026-12-02", "text": "已核清适用版本", "impact": "仅 V2 & V3",
                "clarifies_original": True, "sources": []}
        story = {"source": {"url": "https://example.org/article"}, "summary": "原摘要",
                 "impact": "适用于全部账户", "correction": note}
        html = story_description(story)
        self.assertLess(html.index("核对后的影响　仅 V2 &amp; V3"), html.index("原刊影响：适用于全部账户"))

    def test_revision_feed_keeps_each_historical_title_target_and_original_guid(self):
        first = {"date": "2026-11-29", "updated": "2026-11-29T18:01:02+08:00", "text": "首份说明", "sources": []}
        latest = {**first, "date": "2026-11-30", "updated": "2026-11-30T09:31:00+08:00",
                  "text": "范围已核实", "headline": "核实后的标题"}
        story = {"anchor": "item-a", "share_path": "issues/2026-11-28/item-a/", "title": latest["headline"],
                 "original_title": "发刊时的标题", "correction": latest, "prior_revisions": [first]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "feed.xml"
            write_updates_feed(path, [("2026-11-28", story)])
            new, old = ET.parse(path).findall(".//item")
            self.assertIn("核实后的标题", new.findtext("title"))
            self.assertIn("发刊时的标题", old.findtext("title"))
            self.assertNotEqual(new.findtext("link"), old.findtext("link"))
            self.assertTrue(old.findtext("guid").endswith("#note-item-a@" + first["updated"]))
            self.assertIn("首份说明", old.findtext("description"))
            self.assertNotIn("范围已核实", old.findtext("description"))

    def test_whole_issue_feed_groups_stories_and_retains_dated_guid_when_amended(self):
        published, revised = "2026-11-30T05:00:00+08:00", "2026-12-01T22:00:00+08:00"
        story = {"title": "A < B", "summary": "摘要", "impact": "影响", "source": {"url": "https://example.org/paper"},
                 "share_path": "issues/2026-11-29/item-a/", "correction": {"date": "2026-12-01", "updated": revised,
                 "text": "已核实", "sources": [], "clarifies_original": True}}
        issues = [{"date": "2026-11-29", "updated": published, "stories": [story, {**story, "share_path": "issues/2026-11-29/item-b/"}]},
                  {"date": "2026-11-28", "updated": "2026-11-29T06:00:00+08:00", "stories": []}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.xml"
            write_daily_feed(path, issues, "https://example.org/brief/")
            channel = ET.parse(path).find("channel")
            self.assertEqual(channel.find(f"{{{ATOM}}}link").get("href"), "https://example.org/brief/subscribe/feed.xml")
            item, empty = channel.findall("item")
            self.assertEqual(item.findtext("guid"), "https://example.org/brief/issues/2026-11-29/")
            self.assertEqual(parsedate_to_datetime(item.findtext("pubDate")).isoformat(), published)
            self.assertEqual(item.findtext(f"{{{ATOM}}}updated"), revised)
            self.assertEqual(item.findtext("description").count("<h3>"), 2)
            self.assertIn("A &lt; B", item.findtext("description"))
            self.assertIn("本期无入选资讯", empty.findtext("title"))

    def test_check_feed_uses_actual_revisions_and_does_not_invent_an_hour(self):
        note = {"date": "2026-12-01", "text": "核对 A&B", "sources": []}
        story = {"anchor": "item-abc", "share_path": "issues/2026-11-20/item-abc/", "title": "报道", "correction": note}
        notes = [("2026-11-20", story)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.xml"
            write_updates_feed(path, notes)
            original = ET.parse(path).find(".//item")
            self.assertIsNone(original.find("pubDate"))
            self.assertEqual(original.find("guid").get("isPermaLink"), "false")
            self.assertIn("A&amp;B", original.findtext("description"))
            story["prior_revisions"] = [note.copy()]
            note.update(updated="2026-12-02T08:23:11+08:00", date="2026-12-02")
            write_updates_feed(path, notes)
            updated, older = ET.parse(path).findall(".//item")
            self.assertNotEqual(updated.findtext("link"), original.findtext("link"))
            self.assertEqual(older.findtext("link"), original.findtext("link"))
            self.assertEqual(older.findtext("guid"), original.findtext("guid"))
            self.assertIn("查看最新核对", older.findtext("description"))
            self.assertNotEqual(updated.findtext("guid"), original.findtext("guid"))
            self.assertEqual(parsedate_to_datetime(updated.findtext("pubDate")).isoformat(), note["updated"])
            first = path.read_bytes()
            write_updates_feed(path, notes)
            self.assertEqual(path.read_bytes(), first)

    def test_standalone_rss_link_keeps_old_guid_and_deduplicates_supporting_sources(self):
        url = "https://example.org/original"
        extra = {"url": "https://news.example.org/field-report", "kind": "independent", "title": "A&B 实测"}
        story = {"summary": "正文", "impact": "影响", "title": "新模型", "source": {"url": url},
                 "sources": [{"url": url}, extra, {**extra, "url": extra["url"] + "?utm_source=rss"}],
                 "anchor": "item-a", "share_path": "issues/2026-11-30/item-a/", "topic": "models"}
        issue = {"date": "2026-11-30", "updated": "2026-12-01T07:30:00+08:00", "stories": [story]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "feed.xml"
            for topic in (None, "models"):
                write_feed(path, [issue], topic=topic)
                item = ET.parse(path).find(".//item")
                self.assertTrue(item.findtext("link").endswith("/issues/2026-11-30/item-a/"))
                self.assertTrue(item.findtext("guid").endswith("/issues/2026-11-30/#item-a"))
                html = item.findtext("description")
                self.assertEqual(html.count(extra["url"]), 1)
                self.assertIn("A&amp;B 实测", html)
                self.assertIn("独立报道", html)

    def test_material_clarification_precedes_the_original_while_supplement_stays_after_it(self):
        story = {"summary": "原有表述", "impact": "影响", "source": {"url": "https://example.org/a"},
                 "correction": {"date": "2026-12-01", "text": "已核对范围", "sources": []}}
        self.assertTrue(story_description(story).startswith("<p>原有表述"))
        story["correction"]["clarifies_original"] = True
        checked = story_description(story)
        self.assertTrue(checked.startswith("<p>刊后核对"))
        self.assertIn("原刊摘要　原有表述", checked)

    def test_dated_correction_updates_its_feed_without_republishing_the_item(self):
        initial = "2026-12-01T03:00:00+08:00"
        edited = "2026-12-01T15:37:22+08:00"
        story = {"title": "进展", "summary": "摘要", "impact": "影响", "topic": "research",
                 "anchor": "item-one", "source": {"url": "https://example.org/original"},
                 "correction": {"date": "2026-12-01", "updated": edited, "text": "调整开放范围", "sources": []}}
        issue = {"date": "2026-11-30", "updated": initial, "stories": [story]}
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "feed.xml"
            for topic in (None, "research"):
                write_feed(dest, [issue], topic=topic)
                channel = ET.parse(dest).find("channel")
                self.assertEqual(parsedate_to_datetime(channel.findtext("lastBuildDate")).isoformat(), edited)
                item = channel.find("item")
                self.assertEqual(parsedate_to_datetime(item.findtext("pubDate")).isoformat(), initial)
                self.assertEqual(item.findtext("{http://www.w3.org/2005/Atom}updated"), edited)
                self.assertEqual(item.findtext("guid"), item.findtext("link"))
            write_feed(dest, [issue], topic="industry")
            self.assertIsNone(ET.parse(dest).find(".//lastBuildDate"))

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
