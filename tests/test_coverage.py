import json
from datetime import date, datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from ai_brief.api import NewsAPI
from ai_brief.brief import read
from ai_brief.sources import ArticleRejected, inspect_article, HK
from ai_brief.supplements import merge_issues
from ops.coverage_replay import candidates

DAY = date(2026, 12, 10)
ROOT = Path(__file__).resolve().parents[1]


class CoverageTests(TestCase):
    def test_official_dateline_needs_article_and_consistent_day(self):
        url = "https://www.news.gov.hk/chi/2026/12/20261210/20261210_153812_956.html?type=ticker"
        doc = """<meta name="date" content="2026-12-10T12:22:13Z"><meta property="og:title" content="大会揭幕">
        <h1 class="news-title">大会揭幕</h1><span class="news-date">2026年12月10日</span>
        <p>图说文字不应作为原文。</p><div class="newsdetail-content"><p>""" + "大会当天在香港举行。" * 35 + "</p></div>"
        result = inspect_article(doc, url, DAY)
        self.assertEqual(result["published"], "2026-12-10T20:22:13+08:00")
        self.assertNotIn("图说", result["body"])
        for bad in (doc.replace("10日","11日"), doc.replace("news-date","updated"), doc.replace("12:22","17:22")):
            with self.assertRaises(ArticleRejected):
                inspect_article(bad, url, DAY)

    def test_late_interview_included_but_not_automatically_credited(self):
        source = dict(url="https://example.com/news", published=str(DAY), title="Housing fund",
                      body="Lead sentence. " * 150 + "\nFoster told The Standard that figures were based on a survey.")
        client = Mock()
        NewsAPI.select(client, DAY, [source])
        row = json.loads(client.call.call_args.args[2])["articles"][0]
        self.assertIn("Foster told The Standard", row["interview_passage"])
        self.assertNotIn("kind", row)

    def test_seven_historical_queues_and_immutable_evidence(self):
        days = [read(ROOT/"editions"/f"2026-12-{n:02d}.json") for n in range(7,14)]
        self.assertEqual(sum(len(candidates(i)) for i in days), 756)
        issue = days[3]
        original = [(s["title"], s["summary"], s["count"]) for s in issue["stories"]]
        merge_issues(ROOT, [issue])
        reviewed = [s for s in issue["stories"] if "evidence_at" in s]
        self.assertGreaterEqual(len(reviewed), 2)
        self.assertEqual(original, [(s["title"], s["summary"], s["count"]) for s in issue["stories"][:len(original)]])
        for story in reviewed:
            self.assertTrue(any(r.get("review") for r in story["sources"]))
