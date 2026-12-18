import unittest
from ai_brief.developers import observed_releases
from ai_brief.personal import interests, reader_records, watch_changes


class ReaderTests(unittest.TestCase):
    def test_practical_facets_and_evidence(self):
        self.assertIn("desktop",interests("ChatGPT 推送 Skydive，支持语音操控电脑"))
        self.assertIn("models",interests("Running a model on a 12 GB GPU"))
        self.assertIn("creative",interests("3D character editor"))
        self.assertNotIn("game",interests("游戏公测，手游开启新赛季"))
        item=dict(title="Unity 插件",url="https://example.org/unity",source="AMD",group="渲染",at="2026-12-15")
        def eligible(row):
            return next(iter(reader_records([],[],{"items":[row]}).values()))["tutorial"]
        self.assertFalse(eligible(item))
        with_note=dict(item,note=dict(trial="对比帧时间",quote="frame timings",problem="图形分析"))
        self.assertTrue(eligible(with_note))
        self.assertFalse(eligible(dict(with_note,group="社区讨论")))

    def test_facets_can_overlap_without_partial_hits(self):
        self.assertEqual(interests("Godot shader rendering"), ["game", "graphics"])
        self.assertEqual(interests("Cloud client and video"), [])
        self.assertEqual(interests("Codex CLI"), ["coding", "tools"])
        self.assertEqual(interests("Kubernetes vLLM"), ["ml", "infra"])
        self.assertIn("graphics", interests("Blender asset tools for Codex"))
        self.assertNotIn("graphics", interests("vLLM GPU inference"))
        self.assertIn("graphics", interests("vLLM GPU inference for Vulkan rendering"))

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

    def test_notice_and_pick_share_one_first_seen_timestamp_and_release_evidence(self):
        stamp = "2026-12-13T00:52:00+08:00"
        v = dict(kind="stable", at="2026-12-12T09:00:00+08:00", tag="v2",
                 url="https://github.com/team/a/releases/tag/v2")
        notice = dict(v, received=stamp, highlights="Added support for WebGPU")
        watch = watch_changes(dict(cards=[], releases=[notice]))
        self.assertEqual(watch[0]["at"], stamp)
        self.assertEqual(watch[0]["evidence"], notice["highlights"])
        self.assertTrue(watch[0]["stable"])
        c = dict(versions=[v], developments=[dict(label="正式版 v2", url=v["url"], text="新增 WebGPU 支持", major=True)])
        results = watch_changes(dict(cards=[dict(day="2026-12-14", card=c)], releases=[notice]))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["at"], stamp)
        self.assertTrue(results[0]["major"])
        self.assertEqual(results[0]["evidence"], notice["highlights"])

    def test_notice_prefers_evidence_when_one_signal_lacks_it(self):
        past = [dict(cards=[dict(id="21", observed="2026-12-10T17:00:00+08:00")])]
        release = dict(kind="preview", url="https://github.com/team/a/releases/tag/v3", tag="v3",
                       at="2026-12-11T01:00:00+08:00")
        rows = [dict(id="21", signals=[release, dict(release, highlights="Added support for Windows")])]
        notices = observed_releases(rows, past)
        changes = watch_changes(dict(cards=[], releases=notices))
        self.assertFalse(changes[0]["stable"])
        self.assertEqual(changes[0]["evidence"], "Added support for Windows")
