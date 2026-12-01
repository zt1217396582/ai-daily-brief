import unittest
from datetime import date, datetime

from ops.delivery import accessible, digest, plan
from ops.punctuality import mornings, summary


class DeliveryTests(unittest.TestCase):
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
        self.assertIn("等待核验", report)
        self.assertIn("actions/runs/1)", report)
        self.assertNotIn("actions/runs/2)", report)
        self.assertEqual(len(mornings(datetime.fromisoformat("2026-12-20T03:00:00+08:00"))), 7)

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
        hashes = {"": digest(b"new"), f"issues/{day}/": digest(b"new")}
        self.assertFalse(accessible(day, hashes, lambda url: b"old" if "issues/" in url else b"new"))
        self.assertTrue(accessible(day, hashes, lambda url: b"new"))
