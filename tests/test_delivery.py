import unittest
import json
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from unittest.mock import patch

from ops.delivery import SITE_REVISION, accessible, archived_day, build_hashes, checkpoint_prefix, digest, plan
from ops.punctuality import morning_records, morning_summary, mornings, record_first, reports_with_records, summary


class DeliveryTests(unittest.TestCase):
    def test_static_publish_defaults_to_latest_complete_file_even_after_midnight(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaisesRegex(ValueError, "暂无"):
                archived_day(folder)
            for stamp in ("2026-11-29", "2026-11-30"):
                (folder / f"{stamp}.json").write_text("{}")
            self.assertEqual(archived_day(folder), date(2026, 11, 30))
            self.assertEqual(archived_day(folder, date(2026, 11, 29)), date(2026, 11, 29))
            with self.assertRaisesRegex(ValueError, "尚无"):
                archived_day(folder, date(2026, 12, 1))

    def test_public_report_waits_for_deadline_and_includes_days_without_an_edition(self):
        report = {"issue_date": "2026-12-02", "verified_public": "2026-12-02T20:00:00Z", "run": "93"}
        before = datetime.fromisoformat("2026-12-02T23:59:59Z")
        rows = morning_records(mornings(before), [report], before)
        self.assertEqual([row["status"] for row in rows], ["缺少核验记录", "08:00 前已核验"])
        self.assertIn("1 日中，0 日提前核验", morning_summary(rows))
        after = datetime.fromisoformat("2026-12-03T00:00:00Z")
        rows = morning_records(mornings(after), [report], after)
        self.assertEqual(morning_summary(rows), "已到 08:00 的 2 日中，1 日提前核验，0 日首次核验较晚，1 日缺少记录。")

    def test_partial_cache_only_matches_the_same_edition_and_committed_checkpoint(self):
        with TemporaryDirectory() as tmp:
            folder, day = Path(tmp), date(2026, 11, 29)
            empty = checkpoint_prefix(day, folder)
            self.assertNotEqual(empty, checkpoint_prefix(date(2026, 11, 30), folder))
            file = folder / f"{day}.json"
            file.write_bytes(b'{"stage":1}')
            initial = checkpoint_prefix(day, folder)
            self.assertNotEqual(empty, initial)
            self.assertEqual(initial, checkpoint_prefix(day, folder))
            file.write_bytes(b'{"stage":2}')
            self.assertNotEqual(initial, checkpoint_prefix(day, folder))

    def test_receipt_keeps_earliest_across_offsets_and_uses_artifacts_for_missing_days(self):
        day = "2026-12-01"
        first = {"issue_date": day, "verified_public": "2026-12-01T23:57:00Z", "run": "101"}
        later = {**first, "verified_public": "2026-12-02T08:10:00+08:00", "run": "102"}
        absent = {**first, "issue_date": "2026-12-02", "run": "104"}
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch("ops.punctuality.published_reports", return_value=[first]) as api:
                self.assertTrue(record_first(later, folder, "example/test"))
                self.assertFalse(record_first(later, folder, "example/test"))
                api.assert_called_once_with("example/test", [date(2026, 12, 2)])
            self.assertEqual(json.loads((folder / f"{day}.json").read_bytes()), first)
            days = [date(2026, 12, 2), date(2026, 12, 3)]
            with patch("ops.punctuality.published_reports", return_value=[absent]) as api:
                self.assertEqual(list(reports_with_records("example/test", days, folder)), [first, absent])
            api.assert_called_once_with("example/test", days[1:])

    def test_first_verification_only_and_missing_days_stay_in_denominator(self):
        now = datetime.fromisoformat("2026-12-05T07:59:59+08:00")
        days = mornings(now)
        self.assertEqual(len(days), 4)
        reports = [
            {"issue_date": "2026-12-01", "verified_public": stamp, "run": run}
            for stamp, run in [("2026-12-02T12:00:00+08:00", 2), ("2026-12-01T23:55:00Z", 1)]
        ] + [{"issue_date": "2026-12-02", "verified_public": "2026-12-03T08:00:00+08:00", "run": 3}]
        report = summary(days, reports, now, "example/test")
        self.assertIn("3 日中，1 日提前核验，1 日首次核验较晚，1 日缺少记录", report)
        self.assertIn("尚未到 08:00", report)
        self.assertIn("actions/runs/1)", report)
        self.assertNotIn("actions/runs/2)", report)
        before = mornings(datetime.fromisoformat("2026-12-20T07:59:59+08:00"))
        after = mornings(datetime.fromisoformat("2026-12-20T00:00:00Z"))
        self.assertEqual((before[0], len(before)), (date(2026, 12, 13), 8))
        self.assertEqual(after, before[1:])

    def test_public_availability_and_its_verifying_run_are_independent(self):
        morning = date(2026, 12, 2)
        stamp = "2026-12-02T07:14:00+08:00"
        for meta, label in [
            ({"scheduled": "2026-12-01T21:43:00Z"}, "05:43 定时运行"),
            ({"scheduled": None, "publish_only": False}, "手动生成或补跑"),
            ({"scheduled": None, "publish_only": True}, "手动发布归档"),
            ({"scheduled": None}, "手动运行"), ({}, ""),
        ]:
            with self.subTest(meta=meta):
                receipt = {"issue_date": "2026-12-01", "verified_public": stamp, **meta}
                row, = morning_records([morning], [receipt], datetime.fromisoformat(stamp))
                self.assertTrue(row["early"])
                self.assertEqual(row["trigger"], label)

    def test_late_primary_and_backup_agree(self):
        day = date(2026, 12, 1)
        for cron, utc, hour in [("17 16 * * *", "2026-12-02T05:15:00Z", 0),
                                ("43 21 * * *", "2026-12-02T08:12:00Z", 5),
                                ("43 21 * * *", "2026-12-02T16:01:00Z", 5)]:
            with self.subTest(cron=cron, utc=utc):
                target, slot = plan(datetime.fromisoformat(utc), cron)
                self.assertEqual(target, day)
                self.assertEqual(slot.hour, hour)

    def test_only_a_fully_published_edition_can_skip_redeployment(self):
        day = date(2026, 11, 18)
        hashes = {"": digest(b"new"), f"issues/{day}/": digest(b"new"), SITE_REVISION: digest(b"new")}
        self.assertFalse(accessible(day, hashes, lambda url: b"old" if "issues/" in url else b"new"))
        self.assertTrue(accessible(day, hashes, lambda url: b"new"))

    def test_backup_detects_changes_outside_the_two_issue_pages(self):
        day = date(2026, 11, 30)
        with TemporaryDirectory() as tmp:
            site = Path(tmp)
            folder = site / "issues" / str(day)
            folder.mkdir(parents=True)
            for page in (site / "index.html", folder / "index.html"):
                page.write_bytes(b"edition")
            feed = site / "feed.xml"
            feed.write_bytes(b"old feed")
            original = build_hashes(site, day)
            self.assertEqual(build_hashes(site, day), original)
            remote_marker = (site / SITE_REVISION).read_bytes()
            def remote(url):
                return remote_marker if SITE_REVISION in url else b"edition"
            self.assertTrue(accessible(day, original, remote))
            feed.write_bytes(b"corrected feed")
            updated = build_hashes(site, day)
            self.assertEqual(original[""], updated[""])
            self.assertFalse(accessible(day, updated, remote))
