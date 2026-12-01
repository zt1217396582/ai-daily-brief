import unittest
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from ai_brief.feed import write_weekly_feed
from ai_brief.weeks import collect_weeks


class WeeklyTests(unittest.TestCase):
    def test_postweek_followup_and_nonhighlight_review_update_the_existing_feed_item(self):
        def story(key):
            return {"topic": "models", "title": key, "summary": "当日进展", "impact": "适用范围", "anchor": key,
                    "previous": [], "source": {"url": "https://example.org/" + key},
                    "share_path": "issues/2026-11-22/" + key + "/"}
        lead, prior, followup = (story(key) for key in ("alpha", "beta", "next"))
        issues = [{"date": "2026-11-22", "updated": "2026-11-23T06:00:00+08:00", "stories": [lead, prior]}]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "feed.xml"
            def item():
                write_weekly_feed(path, collect_weeks(issues))
                return ET.parse(path).find(".//item")
            original = item()
            self.assertNotIn("beta", original.findtext("description"))
            followup.update(share_path="issues/2026-11-24/next/", previous=[{"href": "issues/2026-11-22/#beta"}])
            issues.append({"date": "2026-11-24", "updated": "2026-11-25T05:00:00+08:00", "stories": [followup]})
            revised = item()
            self.assertIn("next/#timeline", revised.findtext("description"))
            self.assertEqual(revised.findtext("{http://www.w3.org/2005/Atom}updated"), issues[-1]["updated"])
            prior["correction"] = {"date": "2026-11-26", "clarifies_original": True}
            reviewed = item()
            self.assertIn("beta/#revision-beta-", reviewed.findtext("description"))
            self.assertIn("事实澄清", reviewed.findtext("description"))
            self.assertEqual(reviewed.findtext("{http://www.w3.org/2005/Atom}updated"), "2026-11-26T00:00:00+08:00")
            for key in ("guid", "pubDate"):
                self.assertEqual(reviewed.findtext(key), original.findtext(key))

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

    def test_later_week_follows_verified_parents_and_groups_a_merge_once(self):
        def story(anchor, *parents, checked=None):
            result = {"topic": "models", "anchor": anchor, "previous": [{"href": link} for link in parents]}
            if checked:
                result["correction"] = {"date": checked}
            return result
        root = story("first", checked="2027-01-04")
        other = story("unrelated", checked="2027-01-03")
        from_root = "issues/2026-12-31/#first"
        left, right = story("left", from_root), story("right", from_root)
        separate = story("separate")
        merged = story("joined", "issues/2027-01-04/#left", "issues/2027-01-04/#right")
        branch = story("same-company", "issues/2027-01-04/#separate")
        repeated = story("last", "issues/2027-01-11/#joined")
        editions = [{"date": d, "stories": records} for d, records in [
            ("2027-01-18", [repeated]), ("2027-01-11", [merged, branch]),
            ("2026-12-31", [root, other]), ("2027-01-04", [left, right, separate])]]
        current, third, second, original = collect_weeks(editions)
        self.assertEqual([x["anchor"] for _, x in original["later"]], ["last", "joined", "left", "right"])
        self.assertEqual([x["anchor"] for _, x in second["later"]], ["last", "joined", "same-company"])
        self.assertEqual([x["anchor"] for _, x in third["later"]], ["last"])
        self.assertEqual(current["later"], [])
        self.assertEqual(original["reviewed"], [("2026-12-31", root)])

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
