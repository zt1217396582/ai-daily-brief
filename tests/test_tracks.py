import unittest

from ai_brief.tracks import alternatives, collect, hands_on, tags


class TrackTests(unittest.TestCase):
    def test_product_is_not_publisher_or_unrelated_prefix(self):
        self.assertEqual(tags("GitHub 任命 / CopilotKit / Claude Code"), ["claude-code"])
        self.assertEqual(tags("vLLM Ascend 实测 DeepSeek-V4.1"), ["deepseek", "vllm"])

    def test_alternatives_require_explicit_product_and_keep_repo_identity(self):
        def repo(i, text):
            return dict(latest=dict(id=str(i), name=f"team{i}/tool", description=text,
                                    reading=dict(purpose="应用操作")), cards=[dict(day="2026-12-19")])
        projects = [repo(1, "An alternative to OpenAI Skydive for Linux"),
                    repo(2, "Open source ChatGPT Skydive alternative for Mac"),
                    repo(3, "Supports Skydive"), repo(4, "An alternative to SkydiveKit"),
                    repo(5, "An alternative to Claude Code")]
        grouped = alternatives([*projects, projects[0]])
        self.assertEqual([p["id"] for p in grouped["skydive"]], ["1", "2"])
        self.assertNotIn("claude", grouped)
        self.assertEqual(grouped["claude-code"][0]["id"], "5")

    def test_hands_on_requires_a_dated_independent_test_and_honors_review(self):
        ref = dict(url="https://example.org/test", kind="independent", method="test",
                   published="2026-12-15T16:05:00Z")
        story = dict(source=dict(ref, kind="primary"), sources=[
            dict(ref, review=dict(kind="syndicated")), dict(ref, method="document"),
            dict(ref, published="2026-12-16"), dict(ref, first_published_url=ref["url"])])
        self.assertEqual(hands_on(story), [])
        story["sources"].extend([ref, ref])
        self.assertEqual(hands_on(story), [dict(day="2026-12-16", url=ref["url"])])

    def test_only_merge_product_widget_when_the_event_coverage_is_identical(self):
        timeline = [dict(path="mac/"), dict(path="win/")]
        def issue(key):
            story = dict(title="Skydive " + key, share_path=key + "/", source={"url":"https://example.org"})
            return dict(date="2026-12-19", stories=[story])
        issues = [issue("mac"), issue("win")]
        story = issues[0]["stories"][0]
        story["timeline"] = timeline
        collect(issues, [])
        self.assertEqual(story["timeline_track"]["name"], "Skydive")
        self.assertEqual(story["tracks"], [])
        collect([*issues, issue("survey")], [])
        self.assertNotIn("timeline_track", story)
        self.assertEqual(len(story["tracks"][0]["reports"]), 3)
        self.assertEqual(story["timeline"], timeline)

    def test_product_does_not_change_events_or_merge_versions(self):
        stories = [dict(title="DeepSeek " + version, share_path=version, source={"url":"https://example.org"})
                   for version in ("V4.1", "V4")]
        groups = collect([dict(date=f"2026-12-1{2-i}", stories=[s]) for i,s in enumerate(stories)], [])
        self.assertEqual([r["path"] for r in groups[0]["reports"]], ["V4.1", "V4"])
        self.assertNotIn("timeline", stories[0])
