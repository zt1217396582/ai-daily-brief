import unittest
import json
from datetime import date

from ai_brief.sources import ArticleRejected, inspect_article
from ai_brief.brief import reference_candidates


class EvidenceTests(unittest.TestCase):
    def test_followup_budget_is_shared_across_articles(self):
        articles = [{"references": ["x", "b", "c", "d"]}, {"references": ["q", "b"]},
                    {"references": ["y", "z"]}]
        self.assertEqual(reference_candidates(articles, {"x"}, 4), ["q", "y", "b", "z"])

    def test_article_container_excludes_footer_sources(self):
        html = ('<meta property="article:published_time" content="2026-11-19T02:00:00+08:00">'
                '<body><h1>公告</h1><div id="artibody"><p>' + "发布正文" * 50 +
                '<a href="https://example.net/release">原始发布</a></p></div>'
                '<div class="footer-wrap"><p><a href="https://other.test/signup">注册</a></p></div></body>')
        article = inspect_article(html, "https://example.org/article", date(2026, 11, 19))
        self.assertEqual(article["references"], ["https://example.net/release"])
        self.assertNotIn("注册", article["body"])

    def test_36kr_payload_belongs_to_current_article(self):
        data = {"articleDetailData": {"itemId": 1234, "publishTime": 1796055916452,
                "widgetTitle": "带原始发布时间的发布稿", "widgetContent": "<p>" + "正文内容" * 60 + "</p>"}}
        html = "<script>window.initialState=" + json.dumps(data) + ";</script>"
        day = date(2026, 12, 1)
        article = inspect_article(html, "https://eu.36kr.com/zh/p/1234", day)
        self.assertEqual(article["title"], data["articleDetailData"]["widgetTitle"])
        self.assertEqual(article["published"], "2026-12-01T00:25:16.452000+08:00")
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(html, "https://eu.36kr.com/zh/p/1234", date(2026, 11, 30))
        for url in ("https://example.org/p/1234", "https://eu.36kr.com/zh/p/5678"):
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(html, url, day)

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
