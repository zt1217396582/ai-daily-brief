import unittest
from types import SimpleNamespace

from ai_brief.archive import index_editions
from ai_brief.insights import compare, Decision, Option


class SelectionTests(unittest.TestCase):
    def test_reading_is_not_a_shared_event_or_a_different_model_variant(self):
        stories = [{"source": {"url": f"https://site{i}.example/announcement", "kind": kind},
                    "title": title, "summary": "摘要", "impact": "影响"}
                   for i, (kind, title) in enumerate([("primary", "公开 Qwen4-35B-A3B 权重"),
                     ("independent", "实测 Qwen4-35B-A3B 的显存占用"),
                     ("independent", "实测 Qwen4-35B-A3B-GGUF 文件")])]
        index_editions([{"date": "2026-12-04", "stories": stories}])
        self.assertEqual(stories[0]["other_readings"][0]["label"], "独立报道")
        self.assertEqual(stories[1]["other_readings"][0]["title"], stories[0]["title"])
        self.assertEqual(stories[2]["other_readings"], [])
        self.assertFalse(stories[1]["previous"])

    def test_decision_requires_two_teams_and_quotes_from_the_correct_sources(self):
        entries = [{"card": {"name": name, "id": name, "team": name, "description": "",
                             "reading": {"evidence": [name + " reference passage"]}}} for name in ("a", "b")]
        decision = Decision(question="?", experiment="check", unknown="?", options=[
            Option(name=x, when="local", quote=x + " reference passage") for x in ("a", "b")])
        api = SimpleNamespace(call=lambda *args, **kwargs: decision)
        self.assertEqual(len(compare(entries, api)["options"]), 2)
        decision.options[1].quote = "a reference passage"
        self.assertIsNone(compare(entries, api))
