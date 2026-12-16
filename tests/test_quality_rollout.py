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
