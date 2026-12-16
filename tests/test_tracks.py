import unittest

from ai_brief.tracks import collect, tags


class TrackTests(unittest.TestCase):
    def test_product_is_not_publisher_or_unrelated_prefix(self):
        self.assertEqual(tags("GitHub 任命 / CopilotKit / Claude Code"), ["claude-code"])
        self.assertEqual(tags("vLLM Ascend 实测 DeepSeek-V4.1"), ["deepseek", "vllm"])

    def test_product_does_not_change_events_or_merge_versions(self):
        stories = [dict(title="DeepSeek " + version, share_path=version, source={"url":"https://example.org"})
                   for version in ("V4.1", "V4")]
        groups = collect([dict(date=f"2026-12-1{2-i}", stories=[s]) for i,s in enumerate(stories)], [])
        self.assertEqual([r["path"] for r in groups[0]["reports"]], ["V4.1", "V4"])
        self.assertNotIn("timeline", stories[0])
