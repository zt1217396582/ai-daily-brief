from datetime import date,datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock,patch
from ai_brief.api import locate_quote
from ai_brief.brief import same_copy,save,read,coverage_targets
from ai_brief.desk import gaps
from ai_brief.sources import pdf_article,ArticleRejected
from ai_brief.supplements import analyze,merge_issues,within
from ai_brief import observations as obs


class Desk(TestCase):
    def test_coverage(self):
        self.assertEqual(len(gaps({})),6)
        self.assertNotIn("AI 工程",gaps({"coverage":{"AI 工程":3}}))
        high={t:5 for t in gaps({})}
        weak={"游戏与图形":1,"产业与政策":1}
        full={"coverage":high,"qualified":{**high,**weak}}
        fallback=gaps(dict(full,practical_coverage=0))
        self.assertIn("AI 编程",fallback)
        self.assertEqual(len(fallback),len(gaps(full)))
        target = dict(confirmed_origins=1,has_primary=True,sources=[],subject="v2")
        self.assertEqual(len(coverage_targets([target]*10)),1)

    def test_verbatim(self):
        self.assertEqual(locate_quote("GPT 5 模型", "支持ＧＰＴ  5\n模型升级"),"ＧＰＴ  5\n模型")
        self.assertNotIn(locate_quote("5% 更快","6% 更快"),"6% 更快")
        self.assertNotIn(locate_quote("跨 段","跨\n\n段"),"跨\n\n段")
        a=dict(body="This item has been announced to the engineering team. "*20+"Version 5")
        self.assertTrue(same_copy(a,dict(body="  "+a['body'])))
        self.assertFalse(same_copy(a,dict(body=a["body"][:-1]+"6")))

    def test_preprint_first_date_and_url(self):
        from ai_brief.sources import preprint_source
        raw=b'<meta name="citation_arxiv_id" content="2612.01234"><meta name="citation_title" content="Title"><div class="submission-history">[v1] Sat, 12 Dec 2026 20:00:00 UTC</div>'
        article=preprint_source(raw,"2612.01234",date(2026,12,13))
        self.assertTrue(article["url"].endswith("v1"))
        self.assertEqual(obs.identity(article["url"]),obs.identity(article["feed"]))
        with self.assertRaises(ArticleRejected):
            preprint_source(raw,"2612.01234",date(2026,12,12))

    def test_untrusted_pdf(self):
        with self.assertRaises(ArticleRejected):
            pdf_article(b"", "https://arxiv.org/pdf/x",date.today(),None)

    def test_append_without_rebilling(self):
        day=date(2026,12,13)
        now=datetime.fromisoformat('2026-12-14T05:43:00+08:00')
        url='https://github.blog/changelog/test/'
        lead=dict(id=obs.identity(url),official=True,sources=["GitHub Changelog"],kind="publication",url=url,
                  at='2026-12-13T04:14:56+08:00',first=now.isoformat(),title="Copilot",topics=["AI 编程"])
        self.assertFalse(within(dict(lead,first=(now+timedelta(days=1)).isoformat())))
        with TemporaryDirectory() as tmp,patch("ai_brief.supplements.leads",return_value=[lead]):
            root=Path(tmp)
            base=dict(date=str(day),stories=[],updated="2026-12-14T01:00+08:00",
                      quality={"rejections":{url:"summary_quote_unverified"}})
            save(root/"editions"/"2026-12-13.json",base)
            save(root/"bulletins"/"sample.json",[lead])
            api=Mock()
            api.summarize.return_value=dict(title="新版本",summary="更新")
            event=dict(candidates=[url],subject="Copilot",sources=[],kinds={url:"primary"},confirmed_origins=1)
            loader=Mock(return_value=dict(title="Copilot",published=lead["at"],url=url,body="x"*500))
            with patch("ai_brief.supplements.ranked_events",return_value=[event]):
                for _ in range(2):
                    analyze(root,now,factory=lambda cb:api,loader=loader)
            self.assertEqual(api.summarize.call_count,1)
            self.assertEqual(api.select.call_count,1)
            self.assertEqual(read(root/"editions"/"2026-12-13.json"),base)
            merge_issues(root,[base])
            self.assertEqual(len(base['stories']),1)
            self.assertEqual(base['notices'],[])

    def test_domain_search_and_story_budget(self):
        from ai_brief.api import Event, Origin, Selection
        from ai_brief.brief import generate
        day=date(2026,12,13)

        class Fake:
            def __init__(self, record):
                self.topics=[]
                self.chosen=[]
                self.summaries=[]

            def discover_topic(self, today, topic, entries):
                self.topics.append(topic)
                return [f"https://press.example/{len(self.topics)}/{n}" for n in range(3)]

            def find_coverage(self, today, targets, exclude):
                self.chosen.extend(targets)
                return []

            def select(self, today, articles, earlier):
                return Selection(events=[Event(subject=a["title"],origins=[Origin(ids=[i])],primary_ids=[i],
                                        syndicated_ids=[],independent_reports=[]) for i,a in enumerate(articles)])

            def summarize(self, today, article, subject):
                self.summaries.append(subject)
                return dict(title=subject,summary="测试摘要",impact="测试影响")

        def fetch(url, today):
            return dict(title="AI SDK 发布 "+url,body="Content "*90+url,url=url,published=str(day)+"T15:00:00+08:00")
        with TemporaryDirectory() as tmp:
            api=Fake(None)
            for _ in range(2):
                issue=generate(day,Path(tmp),api_factory=lambda cb:api,loader=fetch)
            self.assertEqual(len(api.topics),6)
            self.assertEqual(len(api.chosen),10)
            self.assertEqual(len(api.summaries),15)
            self.assertEqual(len(issue["stories"]),15)
            self.assertEqual(len(issue["quality"]["events"]),18)
            self.assertIn("增长",issue["stories"][0]["heat"]["missing"])
