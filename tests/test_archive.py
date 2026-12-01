import unittest
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from ai_brief.archive import anchor, index_editions
from ai_brief.brief import previous_coverage, save


def record(url, title, references=()):
    return {"title": title, "source": {"url": url}, "summary": title, "references": list(references)}


class ArchiveTests(unittest.TestCase):
    def test_verified_source_time_is_scoped_to_the_original_edition(self):
        url = "https://commandline.microsoft.com/microsoft-decision-model-ga/"
        original, other = record(url, "Microsoft Decision"), record(url, "另一项进展")
        index_editions([{"date": "2026-11-18", "stories": [original]}, {"date": "2026-11-26", "stories": [other]}])
        self.assertEqual(original["source"]["published"], "2026-11-18T02:10:02+08:00")
        self.assertNotIn("published", other["source"])

    def test_selection_sees_recent_matching_products_only(self):
        with TemporaryDirectory() as temp:
            editions = Path(temp)
            day = date(2026, 11, 26)
            same = record("https://example.org/robot", "公司发布 RoboRSI-27B")
            unrelated = record("https://example.org/app", "公司推出地图应用")
            save(editions / "2026-11-25.json", {"stories": [same, unrelated]})
            save(editions / "2026-11-15.json", {"stories": [same]})
            article = {"title": "每日简讯", "body": "公司介绍 RoboRSI-27B", "url": "https://example.org/news"}
            earlier = previous_coverage(day, editions, [article])
            self.assertEqual([(r["date"], r["title"]) for r in earlier], [("2026-11-25", same["title"])])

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
