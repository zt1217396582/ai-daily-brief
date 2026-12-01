import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from xml.etree import ElementTree as ET

from ai_brief.api import Event, Origin, Selection
from ai_brief.brief import generate
from ai_brief.publisher_feeds import FEEDS, discover_feeds, feed_candidates
from ai_brief.sources import ArticleRejected, inspect_article


DAY = date(2026, 11, 30)
FEED = "https://huggingface.co/blog/feed.xml"
URL = "https://huggingface.co/blog/example/model"


def rss(records):
    root = ET.Element("rss")
    channel = ET.SubElement(root, "channel")
    for target, stamp in records:
        item = ET.SubElement(channel, "item")
        for key, value in (("link", target), ("title", "Model release"), ("pubDate", stamp)):
            ET.SubElement(item, key).text = value
    return ET.tostring(root)


class PublisherFeedTests(unittest.TestCase):
    def test_extra_feed_article_contributes_one_new_reference_before_selection(self):
        extra = URL + "-interview"
        primary = "https://example.org/release"
        later = "https://example.org/related"
        entries = feed_candidates(rss([(extra, "Mon, 30 Nov 2026 14:00:00 GMT")]), FEED, DAY)
        def load(url, day, **kwargs):
            return {"url": url, "published": str(day), "title": url, "body": "正文" * 140,
                    "references": [URL + "/", primary, later] if url == extra else []}
        api = Mock()
        api.discover.return_value = [URL]
        api.select.return_value = Selection(events=[])
        with TemporaryDirectory() as tmp:
            found = {"entries": entries, "checked": [FEED], "unavailable": []}
            issue = generate(DAY, Path(tmp), api_factory=lambda record: api, loader=load, publisher_discovery=lambda day: found)
        self.assertEqual([article["url"] for article in api.select.call_args.args[1]], [URL, extra, primary])
        self.assertEqual(issue["quality"]["publisher_feeds"]["cited_checked"], 1)
        self.assertEqual(issue["quality"]["publisher_feeds"]["cited_added"], 1)

    def test_leiphone_byline_belongs_to_the_article_header(self):
        url = "https://www.leiphone.com/category/robot/abcdef.html"
        html = ('<td class="time">2026-12-01 17:07</td><div class="lphArticle-detail">'
                '<div class="article-title"><h1 class="headTit">机器人采访</h1><div class="msg">'
                '<table><tr><td class="time">2026-11-30 23:51</td></tr></table></div></div>'
                '<div class="article-left"><div class="lph-article-comView"><p>' + "受访者讲述了现场试验和数据采集。"*20 +
                '</p><p>雷峰网<span>(公众号：雷峰网)</span> 雷峰网</p></div></div></div><p>其他新闻</p>')
        article = inspect_article(html, url, DAY)
        self.assertEqual(article["published"], "2026-11-30T23:51:00+08:00")
        self.assertNotIn("公众号", article["body"])
        self.assertNotIn("其他新闻", article["body"])
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(html, url, date(2026, 12, 1))

    def test_broad_chinese_feed_skips_unrelated_items_before_the_limit(self):
        feed = "https://www.ithome.com/rss/"
        base = "https://www.ithome.com/1/035/"
        xml = ET.fromstring(rss([(base + str(n) + ".htm", "Mon, 30 Nov 2026 14:00:00 GMT")
                                 for n in (100, 101, 102, 103)]))
        for item, title in zip(xml.findall("channel/item"), ["AIDA64 更新", "厨房电器上市", "AI 眼镜发布", "大模型开放"]):
            item.find("title").text = title
        self.assertEqual(list(feed_candidates(ET.tostring(xml), feed, DAY)), [base + "102.htm", base + "103.htm"])

    def test_newsroom_feed_distinguishes_two_releases_on_the_same_us_day(self):
        feed = "https://nvidianews.nvidia.com/rss.xml"
        url = "https://nvidianews.nvidia.com/news/compliance"
        xml = rss([(url, "Mon, 30 Nov 2026 14:00:00 GMT"), (url + "-later", "Mon, 30 Nov 2026 17:00:00 GMT")])
        entries = feed_candidates(xml, feed, DAY)
        self.assertEqual(list(entries), [url])
        self.assertEqual(list(feed_candidates(xml, feed, date(2026, 12, 1))), [url + "-later"])
        html = (f'<link rel="canonical" href="{url}"><div class="article"><h1 class="article-title">Model release</h1>'
                '<div class="article-body"><p>' + "Full press release text. " * 18 +
                '</p></div></div><aside><p>unrelated headlines</p></aside>')
        result = inspect_article(html, url, DAY, feed_entry=entries[url])
        self.assertEqual(result["published"], "2026-11-30T22:00:00+08:00")
        self.assertNotIn("unrelated headlines", result["body"])

    def test_date_boundary_trusted_article_urls_and_bounded_results(self):
        xml = rss([(URL, "Sun, 29 Nov 2026 16:00:00 GMT"), (URL + "/", "Mon, 30 Nov 2026 00:00:00 GMT"),
                   (URL + "-tomorrow", "Mon, 30 Nov 2026 16:00:00 GMT"), (URL + "-naive", "Mon, 30 Nov 2026 11:00:00"),
                   ("https://example.org/blog/foreign", "Mon, 30 Nov 2026 00:00:00 GMT"),
                   (URL + "-two", "Mon, 30 Nov 2026 00:05:00 GMT"), (URL + "-three", "Mon, 30 Nov 2026 00:06:00 GMT")])
        self.assertEqual(list(feed_candidates(xml, FEED, DAY)), [URL, URL + "-two"])
        result = discover_feeds(DAY, lambda feed: xml if feed == FEED else b"<html/>")
        self.assertEqual(set(result["unavailable"]), set(FEEDS) - {FEED})
        self.assertEqual(list(result["entries"]), [URL, URL + "-two"])

    def test_publication_evidence_requires_canonical_headline_and_body(self):
        entry = feed_candidates(rss([(URL, "Sun, 29 Nov 2026 16:00:00 GMT")]), FEED, DAY)[URL]
        html = (f'<link rel="canonical" href="{URL}/"><main><div class="blog-content"><h1>Model release</h1>'
                '<div class="overflow-clip"><p>' + "团队介绍了新模型和开放范围。" * 30 + '</p></div></div>'
                '<p>读者留言与推荐文章</p></main>')
        a = inspect_article(html, URL, DAY, feed_entry=entry)
        self.assertEqual((a["published"], a["publication_feed"]), ("2026-11-30T00:00:00+08:00", FEED))
        self.assertNotIn("读者留言", a["body"])
        for invalid in (html.replace(URL, URL + "-else"), html.replace("Model release", "Other release")):
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(invalid, URL, DAY, feed_entry=entry)
        with self.assertRaisesRegex(ArticleRejected, "missing_body"):
            inspect_article(html.replace("团队介绍了新模型和开放范围。" * 30, "一小段"), URL, DAY, feed_entry=entry)
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article('<meta property="article:published_time" content="2026-11-29T07:00:00Z">' + html, URL, DAY, feed_entry=entry)
        a = inspect_article(html, URL, DAY, feed_entry={**entry, "published": "2026-11-30T00:00:00+00:00"})
        self.assertEqual(a["published"], "2026-11-30")

    def test_discovery_is_checkpointed_and_overlapping_articles_are_read_once(self):
        entries = feed_candidates(rss([(URL, "Mon, 30 Nov 2026 01:00:00 GMT")]), FEED, DAY)
        discovery = Mock(return_value={"checked": [FEED], "unavailable": [], "entries": entries})
        loader = Mock(return_value={"url": URL + "/", "title": "Model release", "published": str(DAY),
                                    "body": "正文" * 160, "publication_feed": FEED})
        api = Mock()
        api.discover.return_value = [URL + "/"]
        api.select.return_value = Selection(events=[Event(subject="发布模型", origins=[Origin(ids=[0])],
                                                          primary_ids=[0], independent_reports=[], syndicated_ids=[])])
        api.find_coverage.return_value = []
        api.summarize.side_effect = [RuntimeError("pause"), {"title": "新闻", "summary": "摘要", "impact": "影响"}]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            options = dict(api_factory=lambda record: api, loader=loader, publisher_discovery=discovery)
            with self.assertRaisesRegex(RuntimeError, "pause"):
                generate(DAY, root, **options)
            self.assertEqual(loader.call_count, 1)
            issue = generate(DAY, root, **options)
            discovery.assert_called_once_with(DAY)
            self.assertEqual(api.discover.call_count, 2)
            api.select.assert_called_once()
            loader.assert_called_with(URL + "/", DAY, feed_entry=entries[URL])
            self.assertEqual(issue["quality"]["publisher_feeds"],
                             {"matched": 1, "additional": 0, "readable": 1, "unavailable": [],
                              "by_feed": {FEED: {"matched": 1, "additional": 0, "readable": 1}}})
            self.assertEqual(issue["stories"][0]["source"]["publication_feed"], FEED)
