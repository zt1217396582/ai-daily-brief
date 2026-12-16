from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from ai_brief.brief import read, save
from ai_brief.evidence import Finding, distinct, follow, shortlist, refs_for, unresolved
from ai_brief.observations import identity
from ai_brief.sources import HK
from ai_brief.supplements import merge_issues

ROOT = Path(__file__).resolve().parents[1]


class Reclassification(TestCase):
    def test_archive_positives_reach_review_if_supplied_during_window(self):
        issue = read(ROOT/"editions/2026-12-10.json")
        checked = read(ROOT/"evidence/2026-12-10.json")["items"]
        rows = []
        for result in checked:
            r = result["ref"]
            if r.get("title"):
                rows.append(dict(id=identity(r["url"]), title=r["title"], url=r["url"], at=r["published"],
                                 first=issue["updated"], kind="publication", official=True, sources=[]))
        batch = shortlist(issue,rows,{"attempts":{}},datetime.fromisoformat(issue["updated"])+timedelta(hours=2))
        candidates = {row["url"] for _,_,row,_ in batch}
        self.assertTrue(all(e["ref"]["url"] in candidates for e in checked if e["method"]=="editor"))

    def test_reclassify_retains_one_link_rechecks_quotes_and_never_edits_edition(self):
        day = "2026-12-10"
        now = datetime(2026,12,11,5,tzinfo=HK)
        main = dict(kind="primary",url="https://publisher.org/update",title="Studio")
        other = dict(kind="unknown", url="https://daily.org/news",title="New tools",
                     published=day+"T15:00:00+08:00")
        story = dict(title="Studio 7", summary="New release", source=main, sources=[main, other],count=1)
        issue = dict(date=day,updated=now.isoformat(),stories=[story])
        fact="Studio 7 is now available for Windows."
        proof="We tested it on two laptops in our lab."
        api=Mock()
        api.call.return_value=Finding(same_action=True,separate_team=True,method="test",publisher="Daily",
                                      basis="测试 Windows 版",fact_quote=fact,reporting_quote=proof)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            save(root/"editions"/(day+".json"),issue)
            for _ in range(2):
                follow(root, now, factory=lambda record:api,loader=Mock(return_value=dict(other,body=fact+" "+proof)))
            api.call.assert_called_once()
            merged=read(root/"editions"/(day+".json"))
            self.assertEqual(merged,issue)
            merge_issues(root,[merged])
            result=merged["stories"][0]
            self.assertEqual((len(result["sources"]), distinct(refs_for(result)),result["count"]),(2,2,1))
            self.assertFalse(list(unresolved(result)))
        for row in [dict(other,kind="syndicated"),dict(other,url=main["url"]),dict(other,url="https://us.publisher.org/b")]:
            self.assertFalse(list(unresolved(dict(story,sources=[row]))))


class NewsroomDates(TestCase):
    def test_publishers_only_date_their_own_articles(self):
        from ai_brief.sources import ArticleRejected, inspect_article
        from ai_brief.desk import entry
        day = datetime(2026,12,15).date()
        body = "<p>" + "Independent article. " * 30 + "</p>"
        url = "https://www.infoq.cn/article/test"
        html = (f'<head><link rel="canonical" href="{url}"></head><div class="article-widget-head">'
                '<h1 class="article-title">Release</h1></div><div class="date-channel-detail">'
                '<ul class="read-time"><li>2026-12-15<div>北京</div></li></ul></div>'
                f'<article><div class="ProseMirror">{body}</div></article>')
        self.assertEqual(inspect_article(html,url,day)["published"], str(day))
        with self.assertRaisesRegex(ArticleRejected,"conflicting_publication_time"):
            inspect_article('<meta property="article:published_time" content="2026-12-15T20:00Z">'+html,url,day)
        rss = entry(dict(url=url,sources=["InfoQ 中文"],official=False,kind="publication",
                         at="2026-12-15T10:00:00+08:00",title="Release"))
        self.assertFalse(rss["trusted"])
        page = f'<head><link rel="canonical" href="{url}"></head><article><h1>Release</h1>{body}</article>'
        self.assertIn("publication_feed", inspect_article(page,url,day,feed_entry=rss))
        for change in [dict(kind="discussion"),dict(title="not this post"),dict(feed="https://elsewhere.com/rss")]:
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(page,url,day,feed_entry={**rss,**change})

    def test_official_date_not_related_post_or_modification(self):
        from ai_brief.sources import ArticleRejected, inspect_article
        day = datetime(2026,12,14).date()
        url = "https://openai.com/index/sample/"
        html = (f'<head><link rel="canonical" href="{url}"></head><main><article>'
                '<p>December 14, 2026</p><h1>News</h1><p>'+"Details. "*74+'</p>'
                '<aside><time datetime="2026-12-15T01:00Z">Other</time></aside></article></main>')
        self.assertEqual(inspect_article(html,url,day)["published"], str(day))
        for wrong in [html.replace("/sample/", "/other/"), html.replace("December 14","Updated December 14")]:
            with self.assertRaisesRegex(ArticleRejected,"missing_publication_time"):
                inspect_article(wrong,url,day)
        a="https://api-docs.deepseek.com/zh-cn/updates/#时间-"
        self.assertNotEqual(identity(a+"2026-12-14"),identity(a+"2026-12-15"))


class PostPublication(TestCase):
    def test_early_late_and_expired_searches_keep_cutoffs_and_cache(self):
        from ai_brief.evidence import coverage
        from ai_brief.sources import inspect_article, ArticleRejected
        from ai_brief.budget import BudgetLimit
        start = datetime(2026,12,10,7,tzinfo=HK)
        for h in (2,26,80,170):
            now = start+timedelta(hours=h)
            day = "2026-12-09"
            main = dict(kind="primary",url="https://publisher.org/update",title="Studio")
            story = dict(title="Studio 7",summary="New release",source=main,sources=[main],count=1)
            issue = dict(date=day,updated=start.isoformat(),stories=[story])
            fact="Studio 7 launched on December 9."
            quote="Our team ran it on three computers."
            url="https://daily.org/news"
            html=(f'<meta property="article:published_time" content="{(now-timedelta(hours=1)).isoformat()}">'
                  f'<article><h1>Testing Studio 7</h1><p>{fact} {quote}</p><p>{"More detail. "*32}</p></article>')
            def load_article(url,day,**kwargs):
                with self.assertRaisesRegex(ArticleRejected,"outside_date"):
                    inspect_article(html,url,day)
                return inspect_article(html,url,day,**kwargs)
            api=Mock()
            api.find_followup.return_value=[main["url"],"https://forum.publisher.org/discussion",url,url]
            api.call.side_effect=[BudgetLimit(), Finding(same_action=True,separate_team=True,method="test",
                publisher="Daily",basis="设备实测",fact_quote=fact,reporting_quote=quote)]
            with TemporaryDirectory() as tmp:
                root=Path(tmp)
                save(root/"editions"/(day+".json"),issue)
                for _ in range(3):
                    follow(root,now,searches=1,factory=lambda record:api,loader=load_article)
                if h in (2,170):
                    api.find_followup.assert_not_called()
                    continue
                api.find_followup.assert_called_once()
                self.assertEqual(api.call.call_count,2)
                merge_issues(root,[issue])
                self.assertEqual(len(issue["evidence"]["attempts"]),1)
                self.assertEqual(len(issue["evidence"]["items"]),1)
                stats=coverage([issue],{day:dict(verified_public=start.isoformat())},start+timedelta(days=8))
                self.assertEqual((stats["initial"]["paired"],stats["mature"]["paired"],stats["paired"]),
                                 (0,int(h<=72),1))


class EditorialGate(TestCase):
    def test_high_attention_does_not_grant_credit_or_extra_slots(self):
        from ai_brief.boards import arrange
        def row(title,kind,score):
            return dict(title=title,anchor=str(score),source=dict(kind=kind,url="https://press.org/article"),
                        heat=dict(value=score))
        unverified=row("Some rumor","unknown",100)
        duplicate=row("GitHub Copilot chat","primary",93)
        result=arrange([unverified,duplicate,row("GitHub Copilot file editing","primary",96),
                        row("GitHub Actions release","independent",82),row("GitHub Copilot news","syndicated",95)])
        self.assertEqual((result["must"],result["confirmed"]),(2,3))
        self.assertEqual(result["stories"][0]["companions"][0]["anchor"],duplicate["anchor"])
        self.assertEqual([s["anchor"] for s in result["stories"]],["96","82","93","100","95"])
        self.assertEqual(arrange([unverified])["must"],0)
        self.assertEqual(arrange([])["confirmed"],0)


class ReaderAndRecovery(TestCase):
    def test_checks_need_a_matching_release_and_a_real_link(self):
        from ai_brief.boards import reader_check
        url="https://lab.org/release"
        row=dict(title="更新并行工具调用",source=dict(url=url,kind="primary"))
        self.assertEqual(reader_check(row)["href"],url)
        self.assertFalse(reader_check(dict(row,title="季度财报")))
        self.assertFalse(reader_check(dict(row,correction=dict(clarifies_original=True))))
        self.assertFalse(reader_check(dict(row,source=dict(url=url,kind="unknown"))))

    def test_observation_only_schedules_after_complete_edition_once_per_slot(self):
        from ai_brief.observations import review_day, path_for
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            now=datetime(2026,12,16,8,9,tzinfo=HK)
            self.assertIsNone(review_day(root,now))
            save(root/"editions/2026-12-15.json",dict(stories=[]))
            self.assertEqual(review_day(root,now),"2026-12-15")
            save(path_for(root,now),{})
            self.assertFalse(review_day(root,now))
            self.assertFalse(review_day(root,now+timedelta(hours=4)))
            self.assertEqual(review_day(root,now+timedelta(hours=8)),"2026-12-15")

    def test_old_date_rejection_reenters_selection_once_without_rebilling(self):
        from unittest.mock import patch
        from ai_brief.supplements import analyze
        from ai_brief.budget import BudgetLimit
        now=datetime(2026,12,16,9,tzinfo=HK)
        url="https://www.infoq.cn/article/retry"
        article=dict(url=url,published="2026-12-13",title="Copilot release",body="Copilot "*200)
        event=dict(candidates=[url],subject="Copilot",sources=[],kinds={url:"unknown"},confirmed_origins=0)
        original=dict(date="2026-12-13",updated="2026-12-14T00:20:00+08:00",stories=[],
                      quality=dict(rejections={url:"missing_publication_time",url+"2":"http_403"}))
        with TemporaryDirectory() as tmp,patch("ai_brief.supplements.ranked_events",return_value=[event]):
            root=Path(tmp)
            save(root/"editions/2026-12-13.json",original)
            api=Mock()
            api.summarize.side_effect=[BudgetLimit(),dict(title="新内容",summary="证据")]
            loader=Mock(return_value=article)
            with self.assertRaises(BudgetLimit):
                analyze(root,now,factory=lambda cb:api,loader=loader)
            for _ in range(2):
                analyze(root,now,factory=lambda cb:api,loader=loader)
            api.select.assert_called_once()
            self.assertEqual(api.summarize.call_count,2)
            self.assertEqual({c.args[0] for c in loader.call_args_list},{url})
            self.assertEqual(read(root/"editions/2026-12-13.json"),original)
            extra=read(root/"supplements/2026-12-13.json")
            self.assertNotIn("selection",extra)
            self.assertEqual(len(extra["stories"]),1)
            self.assertEqual(extra["date_retries"][identity(url)]["status"],"readable")
            self.assertEqual(extra["attempts"][identity(url)],"published")


class OfficialAnnouncements(TestCase):
    def test_nearest_listing_and_matching_canonical_prevent_misattribution(self):
        import httpx
        from ai_brief.observations import source_rows, confirm_announcements
        from ai_brief.supplements import within
        now=datetime(2026,12,16,13,tzinfo=HK)
        html="""<main><article><article><header><a href="/news/announcements">News</a>
        <time>Nov 9, 2026</time></header><a href="/featured"><h2>Old headline</h2></a></article>
        <ul><li><a href="/news/article"><h3>New policy</h3></a><time>Dec 15, 2026</time></li>
        <li><a href="/news/report"><h3>New research</h3></a><time>Dec 15, 2026</time></li>
        <li><a href="//other.example/"><h3>Ignore</h3></a><time>Dec 15, 2026</time></li></ul>
        </article></main>"""
        items,_=source_rows("Anthropic",html.encode(),now)
        self.assertEqual([r["title"] for r in items],["New policy","New research"])
        self.assertEqual(items[0]["url"],"https://www.anthropic.com/news/article")
        def page(request):
            return httpx.Response(200,headers={"content-type":"text/html"},text=f"""
                <head><link rel="canonical" href="{request.url}"/>
                <meta property="article:published_time" content="2026-12-15T00:00Z"></head>
                <main><article><h1>New policy</h1><time datetime="2026-12-15"></time></article></main>""")
        with httpx.Client(transport=httpx.MockTransport(page)) as client:
            confirm_announcements(client,items,now)
        self.assertTrue(items[0]["date_only"])
        self.assertTrue(within(dict(items[0],first=now.isoformat())))
        self.assertFalse(within(dict(items[1],first=now.isoformat())))
