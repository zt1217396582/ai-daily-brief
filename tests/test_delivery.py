import unittest
from datetime import date, datetime

from ops.delivery import accessible, digest, plan


class DeliveryTests(unittest.TestCase):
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
