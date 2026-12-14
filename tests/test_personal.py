import unittest
from ai_brief.personal import interests, reader_records


class ReaderTests(unittest.TestCase):
    def test_facets_can_overlap_without_partial_hits(self):
        self.assertEqual(interests("Godot shader rendering"), ["game", "graphics"])
        self.assertEqual(interests("Cloud client and video"), [])
        self.assertEqual(interests("Codex CLI"), ["coding", "tools"])
        self.assertEqual(interests("Kubernetes vLLM"), ["ml", "infra"])

    def test_followups_use_saved_keys_and_read_only_new_evidence(self):
        post = dict(title="a", date="2026-12-11", summary="s", impact="i",
                    href="a", story_href="a/", original="https://example.org/test")
        next_post = dict(post, title="b", date="2026-12-12", href="b", story_href="b/", previous_hrefs=["a"])
        card = dict(id="2", name="a/x", reading={"purpose":"tools"}, topic="infra", description="",
                    url="https://github.com/a/x", developments=[])
        updated = dict(card, developments=[{"label":"正式版 1.1", "url":"https://github.com/a/x/releases/tag/v1.1"}])
        projects = [dict(latest=updated, day="2026-12-13", cards=[
            dict(day="2026-12-11", card=card), dict(day="2026-12-13", card=updated)])]
        rows = reader_records([next_post,post], projects, {})
        self.assertEqual(rows["a"]["updates"], [["2026-12-12","b","b/"]])
        self.assertFalse(rows["b"]["updates"])
        self.assertEqual(rows["developers/#saved:2"]["updates"][0][:2], ["2026-12-13","正式版 1.1"])
