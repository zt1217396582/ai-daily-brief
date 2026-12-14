import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from ai_brief.costs import estimate, request_stats
from ops.morning import HK, checks, next_check


class MorningTests(unittest.TestCase):
    def test_probes_dispatch_only_incomplete_work(self):
        now = datetime(2026, 12, 14, 6, tzinfo=HK)
        self.assertEqual(next_check(now), now + timedelta(minutes=75))
        rescue = next_check(next_check(now))
        self.assertEqual(rescue, now + timedelta(minutes=100))
        self.assertEqual(next_check(rescue), now + timedelta(hours=2))
        self.assertEqual(next_check(next_check(rescue)), now + timedelta(days=1))
        with TemporaryDirectory() as temp:
            root = Path(temp)
            public = {"date": "2026-12-13", "developer_date": "2026-12-14"}
            self.assertEqual(checks(now.date(), {}, root), {"daily.yml": {"date":"2026-12-13"}, "developers.yml":{}})
            for path in ["editions/2026-12-13.json", "developer-editions/2026-12-14.json", "delivery/2026-12-13.json"]:
                (root / path).parent.mkdir()
                (root / path).touch()
            self.assertEqual(checks(now.date(), public, root), {"developers.yml": {}})
            (root / "radar-editions").mkdir()
            (root / "radar-editions/2026-12-14.json").touch()
            self.assertTrue(checks(now.date(), public, root)["daily.yml"]["publish_only"])
            public["radar_date"] = "2026-12-14"
            self.assertEqual(checks(now.date(), public, root), {})
            self.assertEqual(checks(now.date(), {}, root), {"daily.yml": {"date":"2026-12-13", "publish_only": True}})

    def test_cache_and_duplicate_request_measurement(self):
        row = {"input_tokens": 1000000, "output_tokens": 100000, "searches": 1,
               "token_details": {"cached_input": {"tokens": 200000}, "cache_write_input": {"tokens": 100000}}}
        self.assertAlmostEqual(estimate({"gpt-6.2-astra": row}), 5.6 + 4 + .08 + 1 + .01)
        self.assertIsNone(estimate({"unknown": row}))
        self.assertEqual(request_stats({"request_keys":["a","b","a"]})["duplicates"], 1)
