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

class CrossCheckTests(TestCase):
    def setUp(self):
        from ai_brief.evidence import Finding
        self.now = datetime(2026,12,12,10,tzinfo=HK)
        self.story = dict(title="Atlas Studio 4.2 launches on Linux", count=1,
                          summary="Linux support in Atlas Studio 4.2",
                          source=dict(url="https://atlas.com/release", kind="primary",
                                      published="2026-12-10",title="Atlas Studio 4.2"))
        self.action="Atlas Studio 4.2 launches on Linux"
        self.proof="We tested the new Linux version with our own suite."
        self.article=dict(url="https://other.org/report",published="2026-12-12T08:00:00+08:00",
                          title=self.action,body=self.action+"\n"+self.proof)
        self.verdict=Finding(same_action=True,separate_team=True,method="test",fact_quote=self.action,
                             reporting_quote=self.proof,publisher="Other",basis="该编辑部自行测试了 Linux 版。")

    def test_guard_attribution_and_action(self):
        from ai_brief.evidence import validate
        for patch,reason in [({"method":"reprint"},"same_editorial_origin"),({"same_action":False},"different_action"),
                             ({"separate_team":False},"same_editorial_origin"),({"reporting_quote":"not in article"},"quote_unverified"),
                             ({"fact_quote":"Atlas Studio 4.3 launches on Linux"},"quote_unverified")]:
            self.assertEqual(validate(self.story,self.article,self.verdict.model_copy(update=patch),self.now)[1],reason)
        self.assertIsNone(validate(self.story,dict(self.article,url="https://news.atlas.com/story"),self.verdict,self.now)[0])
        self.assertIsNotNone(validate(self.story,self.article,self.verdict,self.now)[0])

    def test_incremental_window_and_idempotence(self):
        from tempfile import TemporaryDirectory
        from datetime import timedelta
        from ai_brief.evidence import follow, coverage, in_window
        from ai_brief.observations import identity
        from ai_brief.brief import save
        day=str(DAY)
        issue=dict(date=day,updated="2026-12-11T03:00:00+08:00",stories=[self.story])
        receipt=dict(verified_public="2026-12-11T03:01:00+08:00")
        self.assertTrue(in_window(self.now,self.now+timedelta(hours=72)))
        self.assertFalse(in_window(self.now,self.now+timedelta(hours=72,seconds=1)))
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"editions"/(day+".json")
            save(path,issue)
            save(root/"delivery"/path.name,receipt)
            row=dict(id=identity(self.article["url"]),title=self.article["title"],at=self.article["published"],
                     kind="publication",url=self.article["url"],first=self.article["published"],sources=[],official=False)
            save(root/"observations/2026-12-12/0807.json",dict(items=[row]))
            api=Mock()
            api.call.return_value=self.verdict
            for _ in range(2):
                follow(root,self.now,loader=Mock(return_value=self.article), factory=lambda record:api)
            api.call.assert_called_once()
            self.assertEqual(read(path),issue)
            merged=read(path)
            merge_issues(root,[merged])
            self.assertEqual(len(merged["stories"]),1)
            self.assertEqual(len(merged["stories"][0]["sources"]),1)
            result=coverage([merged],{day:receipt},self.now+timedelta(days=4))
            self.assertEqual((result["initial"]["paired"],result["mature"]["paired"],result["paired"]),(0,1,1))
            self.assertEqual(coverage([merged],{day:receipt},self.now)["pending"],1)

class TargetedTests(TestCase):
    def test_gap_routing_and_recent_blocks(self):
        from ai_brief.coverage_search import avoid_hosts,queries
        data = [dict(subject=s,needed=n,known=[]) for s,n in
                (("产品发布",["原始发布"]),("模型测试",["独立报道"]),("收购",["独立报道"]))]
        self.assertEqual([g for g,_ in queries(data)], ["official","test","report"])
        self.assertIn("apnews.com",avoid_hosts(ROOT,date(2026,12,14)))

    def test_limited_work_persists_before_retry(self):
        from ai_brief.coverage_search import targeted
        from ai_brief.budget import BudgetLimit
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            targets=[dict(subject="模型",needed=n,known=[]) for n in [["原始发布"],["独立报道"]]]
            api=Mock()
            api.find_gap.side_effect=[["https://example.org/a"],BudgetLimit("coverage")]
            path=root/"progress"/"a.json"
            self.assertEqual(targeted(api,root,DAY,targets,set(),{},path),["https://example.org/a"])
            self.assertTrue(read(path)["evidence_searches"][-1]["deferred"])
            self.assertEqual(targeted(api,root,DAY,targets,set(),read(path),path),["https://example.org/a"])
            self.assertEqual(api.find_gap.call_count,2)

    def test_full_text_cannot_create_a_second_team(self):
        from ai_brief.coverage_search import recheck
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            event=dict(subject="Release",sources=[dict(url="https://press.example.org/a",kind="primary"),
                        dict(url="https://example.org/b",kind="independent")])
            recheck(DAY,Mock(),[event],{}, {},Path(tmp)/"test.json")
            self.assertEqual(event["confirmed_origins"],1)
