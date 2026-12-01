import unittest
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from ai_brief.feed import write_weekly_feed
from ai_brief.weeks import collect_weeks


class WeeklyTests(unittest.TestCase):
    def test_sunday_backfill_updates_the_existing_recap_without_a_second_delivery(self):
        issues = [{"date": "2026-11-21", "updated": "2026-11-22T07:00:00+08:00", "stories": []}]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "feed.xml"
            def recaps():
                write_weekly_feed(path, collect_weeks(issues))
                return ET.parse(path).findall(".//item")
            self.assertEqual(recaps(), [])
            issues.append({"date": "2026-11-23", "updated": "2026-11-24T06:00:00+08:00", "stories": []})
            initial, = recaps()
            self.assertIn("周日（2026-11-22）暂无归档", initial.findtext("description"))
            issues.append({"date": "2026-11-22", "updated": "2026-11-25T10:00:00+08:00", "stories": []})
            repaired, = recaps()
            self.assertEqual(repaired.findtext("guid"), initial.findtext("guid"))
            self.assertEqual(repaired.findtext("pubDate"), initial.findtext("pubDate"))
            self.assertNotIn("暂无归档", repaired.findtext("description"))
            self.assertEqual(repaired.findtext("{http://www.w3.org/2005/Atom}updated"), issues[-1]["updated"])

    def test_feed_waits_for_week_closure_and_keeps_dates_when_highlights_change(self):
        updated = "2027-01-05T10:12:00+08:00"
        story = {"topic": "models", "title": "甲 & 乙", "summary": "原有说法", "impact": "实际范围",
                 "anchor": "item-a", "previous": [], "source": {"url": "https://example.org/primary"},
                 "share_path": "issues/2027-01-01/item-a/", "correction": {"date": "2027-01-05",
                 "updated": updated, "text": "更正了范围", "clarifies_original": True, "sources": []}}
        days = ["2026-12-19", "2026-12-27", "2027-01-01", "2027-01-03", "2027-01-04"]
        issues = [{"date": day, "updated": day + "T23:00:00+08:00",
                   "stories": [story] if day == "2027-01-01" else []} for day in days]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "feed.xml"
            write_weekly_feed(path, collect_weeks(issues))
            channel = ET.parse(path).find("channel")
            current, empty, missing_sunday = channel.findall("item")
            self.assertIn("周日（2026-12-20）暂无归档", missing_sunday.findtext("description"))
            self.assertEqual(parsedate_to_datetime(missing_sunday.findtext("pubDate")).isoformat(), issues[1]["updated"])
            self.assertTrue(current.findtext("guid").endswith("/weeks/2026-W53/"))
            self.assertEqual(current.findtext("guid"), current.findtext("link"))
            self.assertEqual(parsedate_to_datetime(current.findtext("pubDate")).isoformat(), issues[3]["updated"])
            self.assertEqual(parsedate_to_datetime(channel.findtext("lastBuildDate")).isoformat(), updated)
            body = current.findtext("description")
            self.assertIn("收录 2 期，共 1 条", body)
            self.assertLess(body.index("更正了范围"), body.index("原有说法"))
            self.assertIn(story["share_path"], body)
            self.assertIn("https://example.org/primary", body)
            self.assertIn("甲 &amp; 乙", body)
            self.assertIn("均无入选新闻", empty.findtext("description"))

    def test_iso_year_rollover_empty_week_and_followup_precedence(self):
        prior = {"topic": "models", "anchor": "b", "previous": [{"href": "issues/2026-12-30/#a"}]}
        first = {"topic": "industry", "anchor": "a", "previous": []}
        newest = {"topic": "models", "anchor": "c", "previous": []}
        tool = {"topic": "open", "anchor": "d", "previous": []}
        issues = [{"date": "2026-12-30", "stories": [first]}, {"date": "2026-12-31", "stories": [prior]},
                  {"date": "2027-01-04", "stories": []},
                  {"date": "2027-01-01", "stories": [newest, tool]}]
        empty, week = collect_weeks(issues)
        self.assertEqual((empty["id"], empty["count"], empty["highlights"]), ("2027-W01", 0, []))
        self.assertEqual((week["id"], week["start"], week["end"]), ("2026-W53", "2026-12-28", "2027-01-03"))
        self.assertEqual(list(week["calendar"])[-3:], ["2027-01-01", "2027-01-02", "2027-01-03"])
        self.assertEqual((week["calendar"]["2027-01-01"], week["calendar"]["2027-01-02"]), (2, None))
        self.assertEqual(empty["calendar"]["2027-01-04"], 0)
        self.assertEqual(week["count"], 4)
        self.assertEqual(week["highlights"], [("2026-12-31", prior), ("2027-01-01", tool)])
