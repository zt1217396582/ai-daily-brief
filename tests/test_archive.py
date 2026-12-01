import unittest
from copy import deepcopy

from ai_brief.archive import anchor, index_editions


def record(url, title, references=()):
    return {"title": title, "source": {"url": url}, "summary": title, "references": list(references)}


class ArchiveTests(unittest.TestCase):
    def test_link_survives_reordering(self):
        records = [record("https://example.org/a", "甲"), record("https://example.org/b", "乙")]
        def links(rows):
            return {r["original"]: r["href"] for r in index_editions([{"date": "2026-11-18", "stories": rows}])}
        self.assertEqual(links(deepcopy(records)), links(deepcopy(records[::-1])))

    def test_followup_requires_citation_and_specific_product(self):
        source = "https://example.org/first"
        old = record(source, "Google 在 Project Genie 推出 Genie 4")
        next_story = record("https://example.org/api", "Google 将 Genie 4 加入开发者 API", [source])
        unrelated = record("https://example.org/news", "Google 推出 Gemini 4 Neon", [source])
        same_brand = record("https://example.org/more", "Google 发布另一款产品", [source])
        uncited = record("https://example.org/unconfirmed", "Genie 4 的下一次更新")
        index_editions([{"date": "2026-11-19", "stories": [old]},
                        {"date": "2026-11-20", "stories": [next_story, unrelated, same_brand, uncited]}])
        self.assertEqual(next_story["previous"][0]["href"], "issues/2026-11-19/#" + anchor(source))
        for s in (unrelated, same_brand, uncited):
            self.assertEqual(s["previous"], [])
