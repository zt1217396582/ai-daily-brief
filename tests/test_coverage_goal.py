from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from ai_brief.brief import coverage_targets, read, save
from ai_brief.coverage_search import queries, targeted
from ai_brief.sources import HK

ROOT = Path(__file__).resolve().parents[1]
DAY = date(2026,12,15)


class FirstPass(TestCase):
    def test_prioritize_single_credit_reserve_repairs_and_cap_unique_urls(self):
        def event(i, counted):
            ref = dict(url=f"https://desk.org/{i}", title=f"Studio {i}", kind="primary" if counted else "unknown")
            return dict(subject=f"Studio {i} 发布", sources=[ref], confirmed_origins=int(counted),has_primary=counted)
        events = [event(i,i>=4) for i in range(15)]
        plan = coverage_targets(events)
        self.assertEqual([e["confirmed"] for e in plan],[1,1,1,0,1,1,1,0,1,1])
        self.assertEqual(queries(plan)[0][1][0]["headlines"],["Studio 4"])
        api=Mock()
        api.find_gap.side_effect=lambda d,g,rows,*args,**kw: [
            f"https://press.org/{rows[0]['subject'].split()[1]}/{n}" for n in range(8)]
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"p.json"
            result=targeted(api,root,DAY,plan,set(),{},path)
            self.assertEqual(len(set(result)),60)
            self.assertEqual(targeted(api,root,DAY,plan,set(),read(path),path),result)
            self.assertEqual(api.find_gap.call_count,10)


class DatedSources(TestCase):
    def test_article_scopes_and_dates_do_not_leak_from_neighboring_stories(self):
        from ai_brief.sources import inspect_article, ArticleRejected
        url="https://www.solidot.org/story?sid=21"
        body="这是该篇新闻的完整内容，含背景与事实依据。"*14
        page=(f'<head><link rel="canonical" href="{url}"></head><div class="articles">'
              '<div class="ct_tittle"><h2>模型发布</h2></div><div class="talk_time">作者 发表于 2026年12月15日 12时04分</div>'
              f'<div class="p_mainnew">{body}</div></div>')
        self.assertEqual(inspect_article(page,url,DAY)["published"],"2026-12-15T12:04:00+08:00")
        with self.assertRaises(ArticleRejected):
            inspect_article(page,url+"2",DAY)
        url="https://news.rthk.hk/rthk/ch/component/k2/8888-20261215.htm"
        doc=(f'<head><link rel="canonical" href="{url}"></head><h1>新闻标题</h1><div class="items_content">'
             '<div class="createddate">2026-12-15 HKT 08:51</div>'
             f'<div class="itemFullText">{body}</div></div>')
        self.assertEqual(inspect_article(doc,url,DAY)["body"],body)
        with self.assertRaises(ArticleRejected):
            inspect_article(doc.replace('2026-12-15','2026-12-14'),url,DAY)

    def test_routes_and_journal_metadata(self):
        from ai_brief.sources import context_only,published_pdf
        self.assertTrue(context_only("https://github.com/org/repo"))
        self.assertFalse(context_only("https://github.com/org/repo/releases/tag/v1"))
        self.assertFalse(context_only("https://huggingface.co/blog/welcome"))
        self.assertTrue(context_only("https://quote.eastmoney.com/unify/r/1"))
        url="https://journal.org/paper"
        page=('<head><meta name="citation_publication_date" content="2026-12-14T17:30:00Z">'
              '<meta name="citation_title" content="News study"><link rel="canonical" href="/paper">'
              '<meta name="citation_pdf_url" content="/paper.pdf"></head><main><h1>News study</h1></main>')
        self.assertEqual(published_pdf(page,url,DAY)["url"],url+".pdf")
        self.assertIsNone(published_pdf(page.replace("17:30","10:30"),url,DAY))
