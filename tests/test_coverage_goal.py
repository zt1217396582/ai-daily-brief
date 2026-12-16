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


class EventRouting(TestCase):
    def test_company_release_boilerplate_and_overlapping_terms_need_a_product(self):
        from ai_brief.evidence import affinity
        from ai_brief.supplements import merge_issues
        pairs = [
            ("15","GitHub Copilot 正式开放 Max",
             "Plugin for Microsoft Foundry is now generally available in the GitHub Copilot app"),
            ("15","中科曙光","具身智能爆发，国产算力能否撑起机器人的“虚拟训练场”？"),
            ("14","同德发布","英伟达开源表格语言预测模型 Kumo-Labs TLP"),
        ]
        for day,title,other in pairs:
            issue=read(ROOT/f"editions/2026-12-{day}.json")
            merge_issues(ROOT,[issue])
            story=next(s for s in issue["stories"] if s["title"].startswith(title))
            self.assertEqual(affinity(story,dict(id="different",title=other)),0,other)
        self.assertGreater(affinity(story,dict(id="new",title="Palit RTX Spark N1X 迷你主机体验")),0)

    def test_sibling_domains_are_one_team_before_search_and_on_reserves(self):
        from ai_brief.ranking import rank_events
        refs = [dict(url=f"https://{sub}.example.org/a",kind="primary",title="Tool release")
                for sub in ("blog","news")]
        events = [dict(sources=refs,subject="Tool release",has_primary=True,confirmed_origins=2) for i in range(16)]
        with TemporaryDirectory() as tmp:
            result=rank_events(Path(tmp),DAY,events)
        self.assertTrue(all(e["confirmed_origins"]==1 for e in result))
        self.assertEqual(coverage_targets(result)[0]["confirmed"],1)

    def test_product_conflicts_and_same_version_evidence(self):
        from ai_brief.evidence import conflicting,profile
        self.assertTrue(conflicting("谷歌上线 Gemini Agent","Gemini Live 智能体开始推送"))
        self.assertTrue(conflicting("GitHub Copilot 开放代码审查","GitHub Copilot cloud sandbox"))
        self.assertFalse(conflicting("GitHub Copilot 决策模型开放预览","Copilot decision models tested"))
        self.assertTrue(conflicting("DeepSeek V4.1 Flash","DeepSeek V4.2 Flash"))
        row=profile("DeepSeek 发布 V4.1-Flash-1214，支持并行工具调用",str(DAY))
        self.assertIn("DeepSeek",row["companies"])
        self.assertIn("parallel",row["capabilities"])
        self.assertEqual(row["version"],"deepseek:4.1-flash-1214")

    def test_explicit_queries_route_short_articles_for_review_with_budget_and_cache(self):
        from ai_brief.coverage_search import recheck
        from ai_brief.evidence import Finding
        events,cache,batches=[],{},[]
        for i in range(4):
            subject=f"Studio {i} Linux 发布"
            primary=dict(url=f"https://issuer.org/{i}",title=subject,kind="primary")
            url=f"https://daily.org/{i}"
            events.append(dict(subject=subject,sources=[primary],candidates=[primary["url"]],has_primary=True))
            cache[url]=dict(url=url,title=f"Review {i}",published=str(DAY),
                            body="The application shipped on Friday. We tested it ourselves. "+"Details. "*20)
            batches.append(dict(subjects=[subject],urls=[url]))
        api=Mock()
        api.call.return_value=Finding(same_action=True,separate_team=True,method="test",publisher="Daily",
            basis="实测桌面端",fact_quote="The application shipped on Friday.",reporting_quote="We tested it ourselves.")
        state=dict(evidence_searches=batches)
        with TemporaryDirectory() as tmp:
            for _ in range(2):
                recheck(DAY,api,events,cache,state,Path(tmp)/"cache.json")
        self.assertEqual([e["confirmed_origins"] for e in events],[2]*4)
        self.assertEqual(api.call.call_count,4)
        self.assertTrue(all(a["route"]=="targeted" for a in state["full_checks"].values()))

    def test_real_matching_cases_do_not_grant_credit_on_title(self):
        from ai_brief.evidence import affinity,unresolved
        from ai_brief.supplements import merge_issues
        for day in ("2026-12-10","2026-12-13","2026-12-14"):
            original=read(ROOT/f"editions/{day}.json")
            archive=read(ROOT/f"editions/{day}.json")
            merge_issues(ROOT,[archive])
            for checked in archive["evidence"]["items"]:
                if checked["checked_at"][:10]>"2026-12-16":
                    continue
                s=next(s for s in archive["stories"] if s["source"]["url"]==checked["original"])
                before=next((r for r in original["stories"] if r["source"]["url"]==checked["original"]),
                            dict(s,sources=[],correction=None))
                ref=next(r for r in s["sources"] if r["url"]==checked["ref"]["url"])
                from ai_brief.observations import identity
                key=identity(ref["url"])
                self.assertTrue(key in {r["id"] for r in unresolved(before)}
                                or affinity(before,dict(id=key,title=ref["title"])))


class ActiveWindows(TestCase):
    def test_use_verified_receipt_and_preserve_existing_news_schedule(self):
        from ops import morning
        from datetime import time
        start=datetime.fromisoformat("2026-12-16T00:27:08+08:00")
        with TemporaryDirectory() as tmp, patch.object(morning,"OBSERVE",True), patch.object(morning,"SLOTS",
                tuple(sorted(morning.COLLECT_SLOTS+morning.NEWS_SLOTS))):
            root=Path(tmp)
            save(root/"editions/2026-12-15.json",dict(updated="2026-12-16T00:18:00+08:00"))
            self.assertFalse(morning.review_ticks(root))
            save(root/"delivery/2026-12-15.json",dict(verified_public=start.isoformat()))
            ticks=sorted(morning.review_ticks(root))
            self.assertEqual(len(ticks),5)
            for stamp,h in zip(ticks,(6,12,24,48,66)):
                self.assertTrue(start+timedelta(hours=h)<=stamp<start+timedelta(hours=h,minutes=15))
            self.assertEqual(morning.next_check(start.replace(hour=6),root),ticks[0])
            self.assertEqual(morning.next_check(start.replace(hour=0,minute=9),root).time(),time(0,17))

    def test_last_opportunity_before_deadline_precedes_today_and_late_checks(self):
        from ai_brief.evidence import active_plan,find_leads
        now=datetime(2026,12,16,20,tzinfo=HK)
        def group(root,h):
            story=dict(title=f"Copilot {h}",summary="Test",source=dict(kind="primary",title="Test",
                       url=f"https://example.org/release/{h}"))
            return dict(date=str((now-timedelta(hours=h)).date()),stories=[story]),dict(items=[],attempts={}),root/"evidence"/f"{h}.json",now-timedelta(hours=h)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            groups=[group(root,h) for h in (8,13,26,49,67,76)]
            plan=active_plan(groups,now)
            self.assertEqual(plan[0][2]["title"],"Copilot 67")
            self.assertEqual(plan[-1][2]["title"],"Copilot 76")
            self.assertEqual(sorted(int(row[-1].rsplit("-",1)[1]) for row in plan),[6,12,24,48,66,72])
            api=Mock()
            api.find_followup.return_value=[]
            for _ in range(2):
                find_leads(groups,now,lambda r:api,1)
            api.find_followup.assert_called_once()
            self.assertEqual(next(iter(groups[4][1]["searches"].values()))["window"],66)


class Outcomes(TestCase):
    def test_real_automatic_pair_is_not_a_mature_result_or_double_counted(self):
        from ai_brief.diagnostics import outcomes
        from ai_brief.evidence import coverage
        from ai_brief.archive import index_editions
        from ai_brief.supplements import merge_issues
        from copy import deepcopy
        issue = read(ROOT/"editions/2026-12-14.json")
        merge_issues(ROOT,[issue])
        index_editions([issue])
        now = datetime.fromisoformat("2026-12-16T20:00:00+08:00")
        receipts = {issue["date"]:read(ROOT/"delivery/2026-12-14.json")}
        data = issue["evidence"]
        row = next(x for x in data["items"] if x["method"]=="test" and "crazyrouter" in x["ref"]["url"])
        data["items"] = [row,deepcopy(row)]
        checks = outcomes([issue],receipts,now)
        stats = coverage([issue],receipts,now)
        self.assertEqual((checks["completed"],checks["in_time"]),(1,1))
        self.assertGreater(checks["unit"],0)
        self.assertEqual(stats["initial"]["paired"],0)
        self.assertEqual(stats["mature"]["total"],0)
        data["usage"] = {}
        self.assertIsNone(outcomes([issue],receipts,now)["unit"])
        row["method"] = "editor"
        data["items"]=[row]
        self.assertEqual(outcomes([issue],receipts,now)["completed"],0)
