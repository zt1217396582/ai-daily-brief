import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from xml.etree import ElementTree as ET

import httpx
from bs4 import BeautifulSoup

from ai_brief.api import NewsAPI, ResearchDigest
from ai_brief.brief import save, source_record
from ai_brief.render import render
from ai_brief.research import current_release_language, older_research, paper_record
from ai_brief.sources import ArticleRejected, inspect_article


class ResearchTests(unittest.TestCase):
    day = date(2026, 12, 1)
    url = "https://research.google/blog/model-study/"
    paper = "https://www.nature.com/articles/s42256-026-01308-7"
    stamp = "2026-12-01T03:25:53+08:00"
    context = {"url": url, "published": stamp, "research_paper": {"date": "2026-09-28"}}

    def test_feed_binds_the_blog_and_extracts_the_paper_without_unrelated_content(self):
        text = "A detailed comparison of a model against two baselines on regional observations. " * 4
        html = (f'<link rel="canonical" href="{self.url}"><main><div class="blog-detail-page"><h1>Regional model</h1>'
                f'<ul class="quicklinks__list"><li><a href="{self.paper}">Paper</a></li></ul>'
                f'<section class="component-as-block"><div class="rich-text"><p>{text}</p>'
                '<ul><li>Limitations of the regional benchmark.</li></ul></div></section>'
                '<p>Unrelated recommendations outside the research text.</p></div></main>')
        entry = {"feed": "https://research.google/blog/rss/", "url": self.url,
                 "title": "Regional model", "published": "2026-11-30T19:25:53+00:00"}
        article = inspect_article(html, self.url, self.day, feed_entry=entry)
        self.assertEqual(article["published"], self.stamp)
        self.assertEqual(article["research_paper"]["url"], self.paper)
        self.assertEqual(article["references"], [self.paper])
        self.assertIn("Limitations", article["body"])
        self.assertNotIn("Unrelated", article["body"])
        with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
            inspect_article(html, self.url, self.day, feed_entry={**entry, "title": "Another study"})
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(html, self.url, date(2026, 11, 30), feed_entry=entry)

    def test_exact_publisher_identity_precise_dates_and_first_preprint_submission(self):
        article = {"DOI": "10.1038/s42256-026-01308-7", "resource": {"primary": {"URL": self.paper}},
                   "published-online": {"date-parts": [[2026, 9, 28]]}, "title": ["Original paper"]}
        reply = httpx.Response(200, json={"message": article})
        with httpx.Client(transport=httpx.MockTransport(lambda req: reply)) as client:
            result = paper_record(self.paper, client)
            self.assertEqual((result["date"], result["date_kind"]), ("2026-09-28", "journal_online"))
        for changes in ({"DOI": "10.1038/other"}, {"published-online": {"date-parts": [[2026, 13]]}},
                        {"resource": {"primary": {"URL": "https://example.org/other"}}}):
            response = httpx.Response(200, json={"message": {**article, **changes}})
            with httpx.Client(transport=httpx.MockTransport(lambda req: response)) as client:
                self.assertEqual(paper_record(self.paper, client), {})
        html = ('<meta name="citation_arxiv_id" content="2609.17496"><meta name="citation_title" content="Paper">'
                '<div class="submission-history">[v1] Tue, 15 Sep 2026 17:37:29 UTC (586 KB)<br>'
                '[v2] Mon, 30 Nov 2026 13:00:00 UTC (600 KB)</div>')
        with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, html=html))) as client:
            record = paper_record("https://arxiv.org/pdf/2609.17496v2", client)
            self.assertEqual((record["date"], record["date_kind"]), ("2026-09-16", "preprint_v1"))
            self.assertEqual(paper_record("https://arxiv.org/pdf/2609.10000", client), {})
        with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(503))) as client:
            self.assertEqual(paper_record(self.paper, client), {})

    def test_acm_publication_month_stays_out_of_daily_evidence_and_keeps_its_proof(self):
        link = "https://dl.acm.org/doi/10.1145/3830398.3830602"
        doi = "10.1145/3830398.3830602"
        item = {"DOI": doi, "resource": {"primary": {"URL": link}}, "title": ["TangiMap"],
                "published-online": {"date-parts": [[2026, 11]]}, "created": {"date-time": "2026-10-31T12:31:58Z"}}
        def metadata(req):
            self.assertEqual(str(req.url), "https://api.crossref.org/works/" + doi)
            return httpx.Response(200, json={"message": item})
        with httpx.Client(transport=httpx.MockTransport(metadata)) as client:
            paper = {"url": link, **paper_record(link, client)}
        self.assertEqual((paper["period"], paper["date_kind"]), ("2026-11", "online_month"))
        self.assertNotIn("date", paper)
        self.assertFalse(older_research(self.day, {"research_paper": paper}))
        source = source_record({**self.context, "title": "MIT introduces TangiMap", "research_paper": paper}, "primary")
        story = {"title": "输入设备研究", "summary": "研究人员介绍团队实验", "impact": "设备设计人员",
                 "source": source, "sources": [source], "count": 1}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            save(root / "editions/2026-12-01.json", dict(date=str(self.day), updated=self.stamp, stories=[story]))
            site = root / "site"
            render(root, site)
            row, = json.loads((site / "search-index.json").read_bytes())
            self.assertNotIn("related_dates", row)
            self.assertNotIn("date", row["paper"])
            self.assertFalse((site / "archive/2026-11/dates/index.html").exists())
            page = BeautifulSoup((site / row["story_href"] / "index.html").read_bytes(), "html.parser", from_encoding="utf-8")
            self.assertEqual(page.select_one(".paper-source time")["datetime"], row["paper"]["period"])
            self.assertEqual(page.select_one(".paper-source small a")["href"], paper["date_source"])
            feed = ET.parse(site / row["story_href"] / "feed.xml").findtext(".//item/description")
            self.assertIn("在线发表月份（出版方未列日） · 2026-11", feed)

    def test_institutional_record_requires_the_same_title_and_unique_scoped_preprint(self):
        link = "https://www.microsoft.com/en-us/research/publication/model-study/"
        arxiv = "https://arxiv.org/abs/2610.22732"
        page = (f'<link rel="canonical" href="{link}"><main class="single-publication"><h1>TokenEconomizer</h1>'
                f'<aside><a href="{arxiv}">Publication</a></aside></main>'
                '<footer><a href="https://arxiv.org/abs/2608.21606">Preprint</a></footer>')
        metadata = ('<meta name="citation_arxiv_id" content="2610.22732"><meta name="citation_title" content="TokenEconomizer">'
                    '<div class="submission-history">[v1] Thu, 15 Oct 2026 23:06:57 UTC (225 KB)</div>')
        def check(publisher, preprint):
            pages = {link: publisher, arxiv: preprint}
            with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, html=pages[str(req.url)]))) as reader:
                return paper_record(link, reader)
        proof = check(page, metadata)
        self.assertEqual((proof["date"], proof["date_source"]), ("2026-10-16", arxiv))
        self.assertEqual(check(page, metadata.replace("TokenEconomizer", "Unrelated publication")), {})
        self.assertEqual(check(page.replace("model-study/", "other/"), metadata), {})
        extra = '<a href="https://arxiv.org/abs/2608.21606">Preprint</a>'
        self.assertEqual(check(page.replace("</aside>", extra + "</aside>"), metadata), {})
        self.assertEqual(check(page.replace("Publication</a>", "Related paper</a>"), metadata), {})

    def test_old_research_needs_evidence_of_a_current_release(self):
        current = "Today we are releasing the evaluation code for the regional model."
        past = "We have open-sourced the code and published the training checkpoints."
        self.assertTrue(older_research(self.day, self.context))
        self.assertFalse(older_research(self.day, {**self.context, "research_paper": {"date": "2026-11-30"}}))
        self.assertTrue(current_release_language("We released the code on November 30, 2026.", self.day, self.context))
        self.assertFalse(current_release_language("We released the code on November 30, 2024.", self.day, self.context))
        for text in ("We are not releasing the weights today.", "Today we plan to release them next year.",
                     "Today we describe the benchmark. We released our measurements in 2020."):
            self.assertFalse(current_release_language(text, self.day, self.context))
        api = object.__new__(NewsAPI)
        item = ResearchDigest(eligible=True, title="团队公开评测代码", summary="区域模型的验证代码现已开放。" * 7,
                              impact="研究人员可以复核结果。", evidence=[current], impact_evidence=current,
                              impact_focus="", development_type="release", current_development_quote=current)
        api.call = Mock(return_value=item)
        article = {**self.context, "body": current + "\n" + past, "title": "Regional model"}
        self.assertIsNotNone(api.summarize(self.day, article, "团队公开评测代码"))
        self.assertIs(api.call.call_args.kwargs["schema"], ResearchDigest)
        api.call.return_value = item.model_copy(update={"current_development_quote": past})
        self.assertIsNone(api.summarize(self.day, article, "团队公开评测代码"))

    def test_paper_links_survive_search_rss_and_the_earlier_month_without_adding_a_news_source(self):
        paper = {"url": self.paper, "title": "Original paper", "date": "2026-09-28", "date_kind": "journal_online",
                 "date_source": "https://api.crossref.org/works/10.1038/s42256-026-01308-7"}
        source = source_record({**self.context, "title": "Research release", "research_paper": paper}, "primary")
        story = {"title": "模型更新", "summary": "区域模型", "impact": "研究人员", "source": source, "sources": [source], "count": 1}
        with TemporaryDirectory() as tmp:
            root, day = Path(tmp), str(self.day)
            save(root / "editions" / (day + ".json"), dict(date=day, updated=self.stamp, stories=[story]))
            site = root / "site"
            render(root, site)
            row, = json.loads((site / "search-index.json").read_bytes())
            self.assertEqual(row["paper"]["href"], self.paper)
            self.assertEqual(set(row["materials"]), {"primary"})
            page = BeautifulSoup((site / row["story_href"] / "index.html").read_bytes(), "html.parser", from_encoding="utf-8")
            self.assertEqual(page.select_one(".paper-source a")["href"], self.paper)
            self.assertEqual(page.select_one("#event-2026-09-28 a")["href"], paper["date_source"])
            self.assertTrue((site / "archive/2026-09/dates/index.html").exists())
            body = ET.parse(site / row["story_href"] / "feed.xml").findtext(".//item/description")
            self.assertIn(self.paper, body)
            self.assertIn("期刊在线发表 · 2026-09-28", body)
