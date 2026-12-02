from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from ai_brief.brief import save
from ai_brief.dev_signals import releases, repo_name
from ai_brief.developers import generate, select
from ai_brief.sources import HK


class DeveloperTests(unittest.TestCase):
    def test_category_seats_and_backfill_require_an_example(self):
        rows = [{"id": str(i), "name": f"org/c{i}", "topic": topic, "stars": 50-i, "signals": []}
                for i, topic in enumerate(["ai", "ai", "ai", "ai", "graphics", "infra", "graphics"])]
        picked = select(rows, lambda r: {"example": "docs"} if r["id"] not in ("0", "4") else None)
        self.assertEqual([r["id"] for r in picked], ["1", "2", "6", "5", "3"])
        self.assertEqual(select(rows, lambda _: None), [])

    def test_source_failure_preserves_existing_issue_and_replay_uses_no_api(self):
        today = datetime.now(HK).date()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            yesterday = {"date": "2000-01-01", "cards": []}
            save(root / "developer-editions/2000-01-01.json", yesterday)
            src, api = Mock(), Mock()
            self.assertEqual(generate(root, date(2000, 1, 1), src, api), yesterday)
            src.discover.return_value = []
            with self.assertRaises(RuntimeError):
                generate(root, today, src, api)
            self.assertEqual(sorted(p.stem for p in (root / "developer-editions").iterdir()), ["2000-01-01"])
            api.assert_not_called()

    def test_versions_and_source_identity(self):
        def version(tag, stamp, draft=False):
            return {"name": tag, "tag_name": tag, "html_url": "https://github.com/a/b/releases/tag/" + tag,
                    "published_at": stamp, "draft": draft, "prerelease": False}
        source = Mock()
        source.github.return_value = [version("v3", "2026-12-01T16:00:00Z"), version("v2-rc2", "2026-12-01T15:59:00Z"),
                                      version("v1", "2026-11-28T10:00:00Z"), version("draft", "2026-12-01T10:00:00Z", True)]
        result = releases(source, "a/b", date(2026, 12, 1))
        self.assertEqual([(r["tag"], r["kind"]) for r in result], [("v2-rc2", "preview"), ("v1", "stable")])
        self.assertIn("23:59", result[0]["at"])
        self.assertEqual(repo_name("https://github.com/abc/xyz/tree/main"), "abc/xyz")
        self.assertIsNone(repo_name("https://other.example/abc/xyz"))
        self.assertIsNone(repo_name("https://github.com/topics/xyz"))
