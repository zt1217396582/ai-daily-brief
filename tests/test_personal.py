import unittest
from ai_brief.developers import observed_releases
from ai_brief.personal import interests, reader_records


class ReaderTests(unittest.TestCase):
    def test_facets_can_overlap_without_partial_hits(self):
        self.assertEqual(interests("Godot shader rendering"), ["game", "graphics"])
        self.assertEqual(interests("Cloud client and video"), [])
        self.assertEqual(interests("Codex CLI"), ["coding", "tools"])
        self.assertEqual(interests("Kubernetes vLLM"), ["ml", "infra"])

    def test_notices_keep_repository_identity_and_skip_repeat_or_stale_observations(self):
        past = [dict(cards=[dict(id="21", observed="2026-12-10T17:00:00+08:00")])]
        release = dict(kind="stable", url="https://github.com/team/a/releases/tag/v2", tag="v2",
                       at="2026-12-11T01:00:00+08:00")
        rows = [dict(id="22", signals=[release]), dict(id="21", signals=[release, release])]
        notices = observed_releases(rows, past)
        self.assertEqual(notices, [{"id": "21", **release}])
        self.assertFalse(observed_releases(rows, past + [dict(cards=[], release_notices=notices)]))
        rows[-1]["basis_date"] = "2026-12-10"
        self.assertFalse(observed_releases(rows, past))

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
