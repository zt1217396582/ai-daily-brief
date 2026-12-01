import unittest
from datetime import date

from ai_brief.sources import ArticleRejected, inspect_article


class EvidenceTests(unittest.TestCase):
    def test_date_body_and_article_exclusions_are_distinguishable(self):
        day = date(2026, 11, 19)
        article = '<article><h1>Genie 4</h1><p>' + "公开报道的正文" * 55 + '</p></article>'
        stamp = '<meta property="article:published_time" content="{}">'
        for html, reason in [
            (article, "missing_publication_time"),
            (stamp.format("2026-11-19T16:00:00Z") + article, "outside_date"),
            (stamp.format("2026-11-18T18:00:00Z") + "<article>片段</article>", "missing_body")
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ArticleRejected, reason):
                inspect_article(html, "https://example.org/story", day)
        accepted = inspect_article(stamp.format("2026-11-18T18:00:00Z") + article,
                                   "https://example.org/story", day)
        self.assertEqual(accepted["published"], "2026-11-19T02:00:00+08:00")
