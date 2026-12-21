from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import csv
import json
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from ai_brief.api import Digest, Event, FollowupCheck, NewsAPI, Origin, ReportingEvidence, Selection, focused_passage
from ai_brief.brief import check_prior_story, coverage_counts, coverage_targets, distinct_articles, generate, ranked_events
from ai_brief.render import render
from ai_brief.production import period_summary, write_source_export
from ai_brief.archive import source_materials
from ai_brief.sources import ArticleRejected, MAX_BODY_CHARS, clean_url, parse_article


DAY = date(2026, 11, 18)


REPORTING = "记者在现场记录了三组测试结果。"


def report(index):
    return ReportingEvidence(id=index, quote=REPORTING)


def article(url, day):
    return {"url": url, "title": "测试稿 " + url.rsplit("/", 1)[-1], "published": str(day), "body": "示例正文" * 80 + REPORTING}


class DailyTests(unittest.TestCase):
    def test_reported_percentages_match_their_own_evidence_and_keep_units(self):
        from ai_brief.api import stated_rates
        evidence = "Its success rate rose from 19 to 52.8 percent in this run."
        scope = "The test was conducted only on the selected tasks."
        self.assertEqual(stated_rates(evidence), stated_rates("从19％到百分之52.80"))
        self.assertEqual(stated_rates("19%-52.8%"), stated_rates(evidence))
        self.assertNotEqual(stated_rates("下降5个百分点"), stated_rates("下降5%"))
        self.assertEqual(stated_rates("１，２５０％ 至 1,250.5%"), stated_rates("1250% to 1250.50%"))
        self.assertEqual(stated_rates("-.5 to .9 percentage points"), stated_rates("-0.5个百分点至0.9个百分点"))
        self.assertNotEqual(stated_rates("2,000%"), stated_rates("20%"))
        self.assertNotEqual(stated_rates("1,250.5%"), stated_rates("250.5%"))
        material = dict(article("https://example.org/test", DAY), body=evidence + "\n" + scope)
        claim = Digest(eligible=True, title="成功率为52.8%", summary="这次对照评测沿用了同一模型和同一组任务。" * 4,
                       impact="使用方可以按评测的任务范围参考结果。", evidence=[evidence], impact_evidence=scope, impact_focus="")
        api = object.__new__(NewsAPI)
        api.call = Mock(return_value=claim)
        self.assertIsNotNone(api.summarize(DAY, material, "结果"))
        for changed in ({"title":"成功率为58.2%"}, {"title":"提高52.8个百分点"}, {"impact":"用户成功率可达52.8%"}):
            api.call = Mock(return_value=claim.model_copy(update=changed))
            reasons = []
            self.assertIsNone(api.summarize(DAY, material, "结果", on_rejection=reasons.append))
            self.assertEqual(reasons, ["summary_rate_unverified"])
            self.assertEqual(api.call.call_count, 2)

    def test_revised_source_needs_a_verbatim_timing_marker(self):
        from ai_brief.api import cutoff_excerpt
        body = "午后简报 · 16:00\n出版方在这一版公布了新消息。"
        self.assertEqual(cutoff_excerpt("午后简报 · 16:00", body, DAY), "午后简报 · 16:00")
        self.assertEqual(cutoff_excerpt("午后简报 · 15:30", body, DAY), "")
        self.assertEqual(cutoff_excerpt("出版方在这一版公布了新消息。", body, DAY), "")
        self.assertEqual(cutoff_excerpt("午后简报 · 16:00", body + "\n" + body, DAY), "")

    def test_revised_source_explicit_times_must_belong_to_the_hong_kong_edition(self):
        from ai_brief.api import cutoff_excerpt
        day = date(2026, 12, 1)
        for stamp in ("2026-12-01T15:59:59Z", "2026-11-30T11:00:00-0500", "2026-12-01 23:30+08:00"):
            quote = "The vote ended at " + stamp
            self.assertEqual(cutoff_excerpt(quote, quote, day), quote)
        for stamp in ("2026-12-01T16:00:00Z", "2026-12-01T11:30:00-05:00", "2026-11-30T15:59:59Z",
                      "2026-12-01T15:59:59Z and was updated at 2026-12-01T16:00:00Z"):
            quote = "The vote ended at " + stamp
            self.assertEqual(cutoff_excerpt(quote, quote, day), "")

    def test_selection_surfaces_late_attribution_and_explicit_qualification(self):
        intro = "This article covers a news event. " * 30
        interview = "The founder told TechCrunch in an interview that the team had finished testing."
        caveat = "The announcement doesn’t directly mention automation as a cause."
        source = {**article("https://example.org/report", DAY), "body": intro + "\n" + interview + "\n" + caveat}
        api = NewsAPI.__new__(NewsAPI)
        api.call = Mock(return_value=Selection(events=[]))
        api.select(DAY, [source])
        row = json.loads(api.call.call_args.args[2])["articles"][0]
        self.assertEqual(row["interview_passage"], interview)
        self.assertEqual(row["qualification"], caveat)
        api.select(DAY, [{**source, "body": interview + "\n" + caveat}])
        row = json.loads(api.call.call_args.args[2])["articles"][0]
        self.assertNotIn("interview_passage", row)
        self.assertNotIn("qualification", row)

    def test_comparison_counts_empty_editions_and_preserves_missing_metering(self):
        history = [{"date": "2026-11-29", "has_usage": True, "total": {"requests": 2, "searches": 0}},
                   {"date": "2026-11-30", "has_usage": False, "total": {}}]
        index = [{"date": "2026-11-30", "materials": {"primary": {}, "independent": {}}},
                 {"date": "2026-11-22", "materials": {"primary": {}}}]
        period = period_summary("2026-11-24", "2026-11-30", history, index)
        self.assertEqual([period[key] for key in ("issues", "measured", "stories", "primary", "independent", "paired")],
                         [2, 1, 1, 1, 1, 1])
        self.assertEqual(period["total"]["searches"], 0)
        self.assertIsNone(period["total"]["input_tokens"])
        self.assertIsNone(period_summary("2026-12-01", "2026-12-07", history, index)["total"]["requests"])

    def test_link_coverage_uses_the_original_urls_even_when_checked_later(self):
        url = "https://example.org/report"
        raw = {"url": url + "?utm_source=daily", "title": "=原刊标题", "kind": "unknown"}
        unknown = {"url": "https://example.net/coverage", "title": "另一篇"}
        refs = [{"url": url, "title": "事后确认出处", "kind": "independent"},
                {"url": "https://example.org/paper.pdf#page=3", "title": "公告第三页", "kind": "primary"}]
        note = {"sources": refs}
        materials = source_materials(str(DAY), [raw, unknown], note)
        self.assertFalse(materials["independent"]["added"])
        self.assertTrue(materials["primary"]["added"])
        story = {"share_path": "issues/2026-11-18/test/", "title": "+带符号的标题", "source": raw,
                 "sources": [raw, unknown], "correction": note}
        edition = {"date": str(DAY), "stories": [story]}
        index = [{"date": str(DAY), "story_href": story["share_path"], "materials": materials}]
        stats = period_summary(str(DAY), str(DAY), [], index)
        self.assertEqual(stats["included"], {"primary": 0, "independent": 1, "paired": 0})
        self.assertEqual(stats["paired"], 1)
        with TemporaryDirectory() as temp:
            path = Path(temp) / "sources.csv"
            write_source_export(path, [edition], index)
            with path.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 3)
        self.assertEqual([(x["链接出处"], x["现核实的材料类型"]) for x in rows],
                         [("原刊所附", "独立报道"), ("原刊所附", "类型未核实"), ("刊后补入", "原始材料")])
        self.assertEqual(rows[0]["材料标题"], "'=原刊标题")
        self.assertEqual(rows[0]["报道标题"], "'+带符号的标题")
        self.assertEqual(rows[-1]["材料网址"], "https://example.org/paper.pdf#page=3")

    def test_long_announcement_keeps_late_access_terms_without_merging_incomplete_articles(self):
        lead = "Today we are releasing a model with open weights."
        access = "At launch we support machines with at least 32 GB of RAM."
        second = "Both a hosted preview and downloadable model weights are available."
        filler = "".join(f"<p>Measurement {i} covered a separate dataset and configuration.</p>" for i in range(350))
        html = (f'<meta property="article:published_time" content="{DAY}T07:00:00+08:00"><article><h1>Release</h1>'
                f'<p>{lead}</p>{filler}<h2>Availability</h2><p>{access}</p><p>{second}</p><h2>Credits</h2>'
                '<p>Not a launch condition; this is the editorial credit.</p></article>')
        item = parse_article(html, "https://example.org/news/model", DAY)
        self.assertTrue(item["body_truncated"])
        self.assertLessEqual(len(item["body"]), MAX_BODY_CHARS)
        self.assertTrue(item["body"].startswith(lead))
        self.assertTrue(item["body"].endswith(access + "\n" + second))
        self.assertNotIn("editorial credit", item["body"])
        other = {**item, "url": "https://example.org/news/mirror"}
        self.assertEqual(len(distinct_articles([item, other])[0]), 2)
        short = parse_article(html.replace(filler, "<p>" + "Full paragraph. " * 12 + "</p>"), item["url"], DAY)
        self.assertNotIn("body_truncated", short)
        self.assertIn("editorial credit", short["body"])

    def test_failed_quote_retry_offers_only_original_sentences_and_limits_attempts(self):
        release = "Today we are releasing a model with public weights."
        spec = "Mini uses 26.4 billion total parameters and activates 3.4 billion per token."
        scope = "At launch Mac users need at least 32 GB of RAM."
        body = release + "\n" + spec + "\n\n" + scope
        story = {**article("https://example.org/mini", DAY), "body": body}
        wrong = Digest(eligible=True, title="团队公布模型权重", summary="这是一段关于模型开放范围的中文报道。" * 6,
                       impact="Mac 用户需要至少 32 GB 内存。", evidence=["Mini uses 26.1 billion total parameters."],
                       impact_evidence=scope, impact_focus="")
        correct = wrong.model_copy(update={"evidence": [release, spec]})
        api = object.__new__(NewsAPI)
        api.call = Mock(side_effect=[wrong, correct])
        self.assertIsNotNone(api.summarize(DAY, story, "公开权重"))
        retry = json.loads(api.call.call_args_list[1].args[2])
        self.assertEqual(set(retry["verbatim_sentences"]), {release, spec, scope})
        self.assertNotIn("26.1", json.dumps(retry))
        self.assertNotIn("verbatim_sentences", json.loads(api.call.call_args_list[0].args[2]))
        crossed = correct.model_copy(update={"evidence": [spec + "\n\n" + scope]})
        api.call = Mock(return_value=crossed)
        self.assertIsNone(api.summarize(DAY, story, "公开权重"))
        self.assertEqual(api.call.call_count, 2)

    def test_summary_anchor_preserves_the_unit_in_the_verified_nominated_quote(self):
        material = article("https://example.org/sessions", DAY)
        focus = "up to 3 minutes per generation"
        limit = f"Explore for {focus} (up from 60 seconds)."
        intro = "This update unlocks access to Genie 4, new upgrades to Genie 3, the Project Genie agent and other features."
        material["body"] = intro + "\n" + limit
        result = Digest(eligible=True, title="Genie 4 开放，Genie 3 上限延至 3 分钟",
                        summary="Genie 3 的单次时长上限从 60 秒延至 3 分钟。" * 3, impact="用户可探索更久。",
                        evidence=[focus, intro, limit], impact_evidence=limit, impact_focus=focus)
        api = object.__new__(NewsAPI)
        api.call = Mock(return_value=result)
        self.assertEqual(api.summarize(DAY, material, "探索时长")["evidence_excerpt"], focus)

    def test_short_impact_quote_must_be_unique_and_inside_the_full_support(self):
        material = article("https://example.org/report", DAY)
        change = "will not allow their orders to be shipped"
        support = "The manufacturer told buyers it " + change + " to the region."
        other = "The company opened a new service center."
        material["body"] = support + "\n" + other
        result = Digest(eligible=True, title="部分订单暂缓发货", summary="厂商通知了当地买家。" * 10,
                        impact="部分买家的订单暂不能发货。", evidence=[support], impact_evidence=support, impact_focus=change)
        api = object.__new__(NewsAPI)
        api.call = Mock(return_value=result)
        self.assertEqual(api.summarize(DAY, material, "交付")["impact_evidence_excerpt"], change)
        api.call.return_value = result.model_copy(update={"impact_focus": other})
        self.assertNotEqual(api.summarize(DAY, material, "交付").get("impact_evidence_excerpt"), other)
        material["body"] += "\n" + change
        api.call.return_value = result
        self.assertNotEqual(api.summarize(DAY, material, "交付").get("impact_evidence_excerpt"), change)

    def test_selection_exposes_verifiable_testing_for_new_and_revisited_news(self):
        text = "旧刊已介绍的产品背景。" * 100 + "\n记者现场实测了两个版本。\n在相同机器上，十项任务中有两项结果不同。"
        source = {**article("https://example.org/method", DAY), "body": text}
        api = object.__new__(NewsAPI)
        api.call = Mock(return_value=Selection(events=[]))
        previous = [{"date": "2026-11-17", "title": "此前已发布", "summary": "公开测试版本"}]
        for history in (previous, []):
            api.select(DAY, [source], history)
            row = json.loads(api.call.call_args.args[2])["articles"][0]
            self.assertIn(row["reporting_passage"], text)
            self.assertIn("十项任务", row["reporting_passage"])
            self.assertLessEqual(len(row["reporting_passage"]), 1000)

    def test_resume_reuses_chronology_verdict_for_identical_material(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/new"
            source = article(url, DAY)
            checkpoint = root / "progress" / f"{DAY}.json"
            state = {"phase": "summary"}
            api = Mock()
            api.check_followup.return_value = {"verdict": "same_action"}
            prior = [{"date": "2026-11-17", "title": "旧刊", "summary": "模型已开放"}]
            with patch("ai_brief.brief.previous_coverage", return_value=prior):
                first = check_prior_story(DAY, root, "开发者接口", source, url, api, state, checkpoint)
                restored = json.loads(checkpoint.read_text(encoding="utf-8"))
                self.assertEqual(restored["phase"], "summary")
                self.assertEqual(check_prior_story(DAY, root, "开发者接口", source, url, api, restored, checkpoint), first)
                api.check_followup.assert_called_once()
                updated = {**source, "body": source["body"] + "新公开了独立测试结果。"}
                check_prior_story(DAY, root, "开发者接口", updated, url, api, restored, checkpoint)
                self.assertEqual(api.check_followup.call_count, 2)
                prior[0]["summary"] = "纠正早期报道中的开放范围"
                check_prior_story(DAY, root, "开发者接口", updated, url, api, restored, checkpoint)
                self.assertEqual(api.check_followup.call_count, 3)

    def test_followup_requires_evidence_in_current_article_and_keeps_prior_separate(self):
        prior = {"date": "2026-11-17", "title": "已发布模型", "summary": "旧版本在此前的发布说明中开放了模型权重"}
        quote = "项目团队今天公开了开发者参加的首场在线问答"
        source = {**article("https://example.org/qa", DAY), "body": quote, "previous_coverage": [prior]}
        context = {"day": str(DAY), "subject": "公开答问", "earlier_coverage": [prior],
                   "current_title": source["title"], "current_body": source["body"]}
        reply = FollowupCheck(earlier_action="开放模型", proposed_action="公开答问", verdict="new_action",
                              current_development_quote=prior["summary"])
        api = NewsAPI.__new__(NewsAPI)
        api.call = Mock(return_value=reply)
        check = api.check_followup(context)
        self.assertEqual(check, {"verdict": "unconfirmed"})
        self.assertIs(api.call.call_args.kwargs["schema"], FollowupCheck)
        self.assertEqual(json.loads(api.call.call_args.args[2])["earlier_coverage"], [prior])
        reasons = []
        self.assertIsNone(api.summarize(DAY, {**source, "followup_check": check}, "公开答问", on_rejection=reasons.append))
        self.assertEqual(reasons, ["followup_development_unverified"])
        self.assertEqual(api.call.call_count, 1)
        api.call.return_value = reply.model_copy(update={"current_development_quote": quote})
        check = api.check_followup(context)
        self.assertEqual(check, {"verdict": "new_action", "quote": quote})
        good = Digest(eligible=True, title="团队首次公开答问", summary="团队公开回答开发者问题。" * 8,
                      impact="开发者可以核对团队的正式答复。", evidence=[quote], impact_evidence=quote, impact_focus="")
        api.call.return_value = good
        self.assertEqual(api.summarize(DAY, {**source, "followup_check": check}, "公开答问")["title"], good.title)
        payload = json.loads(api.call.call_args.args[2])
        self.assertEqual(payload["verified_development_quote"], quote)
        self.assertNotIn("earlier_coverage", payload)

    def test_summary_requires_separate_verbatim_evidence_for_scope_of_impact(self):
        fact = "项目团队发布了图像检索模型的新版本"
        support = "对于已加入测试计划的团队，图像检索可以在本地运行"
        source = {**article("https://example.org/model", DAY), "body": fact + "。" + support + "。"}
        good = Digest(eligible=True, title="检索模型更新", summary="今天更新模型版本" * 12,
                      impact=support, evidence=[fact], impact_evidence=support, impact_focus="")
        wrong = good.model_copy(update={"impact_evidence": "所有团队均可下载权重并免费商用"})
        api = object.__new__(NewsAPI)
        api.call = Mock(side_effect=[wrong, good])
        result = api.summarize(DAY, source, "检索模型")
        self.assertEqual(api.call.call_count, 2)
        self.assertEqual(result["impact_evidence_excerpt"], support)
        api.call = Mock(return_value=wrong)
        self.assertIsNone(api.summarize(DAY, source, "检索模型"))

    def test_exact_copies_keep_fallbacks_and_do_not_merge_truncated_or_distinct_articles(self):
        first = article("https://example.org/article", DAY)
        copy = {**first, "url": "https://example.org/briefing"}
        other = {**first, "url": "https://another.org/news"}
        different = {**first, "url": "https://example.org/review", "body": first["body"] + "独立核验"}
        long = {**first, "url": "https://example.org/one", "body": "文" * 18000}
        long_two = {**long, "url": "https://example.org/two"}
        distinct, mirrors = distinct_articles([first, copy, other, different, long, long_two])
        self.assertEqual(distinct, [first, other, different, long, long_two])
        self.assertEqual(mirrors, {first["url"]: [copy["url"]]})
        with TemporaryDirectory() as tmp:
            api = Mock()
            api.discover.return_value = [first["url"]]
            api.find_coverage.return_value = [copy["url"]]
            api.select.return_value = Selection(events=[Event(subject="公告", origins=[Origin(ids=[0])],
                                                              primary_ids=[0], independent_reports=[], syndicated_ids=[])])
            api.summarize.side_effect = RuntimeError("interrupted before summary")
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                generate(DAY, Path(tmp), api_factory=lambda record: api,
                         loader=lambda url, day: first if url == first["url"] else copy)
            api.summarize.reset_mock(side_effect=True)
            api.summarize.return_value = {"title": "新闻", "summary": "摘要", "impact": "影响"}
            def retry(url, day):
                if url == first["url"]:
                    raise ArticleRejected("unavailable")
                return copy
            issue = generate(DAY, Path(tmp), api_factory=lambda record: api, loader=retry)
            api.select.assert_called_once_with(DAY, [first], [])
            api.summarize.assert_called_once_with(DAY, copy, "公告")
            self.assertEqual(issue["stories"][0]["source"]["url"], copy["url"])
            self.assertEqual(issue["stories"][0]["source"]["kind"], "primary")
            self.assertEqual(issue["stories"][0]["count"], 1)
            self.assertEqual(len(issue["stories"][0]["sources"]), 1)
            self.assertEqual(issue["quality"]["exact_copies"], {copy["url"]: first["url"]})
        with TemporaryDirectory() as tmp:
            api.summarize.reset_mock()
            api.summarize.return_value = None
            empty = generate(DAY, Path(tmp), api_factory=lambda record: api,
                             loader=lambda url, day: first if url == first["url"] else copy)
            self.assertEqual(empty["stories"], [])
            api.summarize.assert_called_once_with(DAY, first, "公告")
        with TemporaryDirectory() as tmp:
            api.summarize.reset_mock()
            api.summarize.side_effect = RuntimeError("pause")
            with self.assertRaisesRegex(RuntimeError, "pause"):
                generate(DAY, Path(tmp), api_factory=lambda record: api,
                         loader=lambda url, day: first if url == first["url"] else copy)
            changed = {**copy, "body": copy["body"] + "原站后来补充了现场采访。"}
            api.summarize.side_effect = [None, {"title": "更新", "summary": "补充", "impact": "影响"}]
            resumed = generate(DAY, Path(tmp), api_factory=lambda record: api,
                               loader=lambda url, day: first if url == first["url"] else changed)
            self.assertEqual(resumed["stories"][0]["source"]["url"], copy["url"])
            api.summarize.assert_called_with(DAY, changed, "公告")

    def test_focused_long_article_evidence_is_verbatim_and_specific(self):
        lead = "介绍发布会日程。" * 140
        passage = "会上介绍了人工智能数据质量过程框架的欧盟采用情况，列出标准编号 ISO/IEC 5259-4:2024。"
        text = lead + "\n" + passage + "\n另一场活动另见下页。"
        subject = "国际标准人工智能数据质量过程框架获欧盟采用"
        self.assertEqual(focused_passage(text, [subject]), {"subject": subject, "text": passage})
        self.assertIsNone(focused_passage(text, ["另一个云计算中心开工"]))
        self.assertIsNone(focused_passage(passage, ["数据质量过程框架"]))

    def test_phase_and_model_counts_measure_the_same_calls(self):
        with TemporaryDirectory() as tmp:
            def factory(record):
                api = Mock()
                def discover(day, lang):
                    response = SimpleNamespace(usage=SimpleNamespace(input_tokens=40, output_tokens=6),
                        output=[SimpleNamespace(type="web_search_call", action=SimpleNamespace(type="search"))])
                    record(response, "search-model")
                    return []
                api.discover.side_effect = discover
                return api
            issue = generate(DAY, Path(tmp), api_factory=factory)
            expected = {"requests": 2, "input_tokens": 80, "output_tokens": 12, "searches": 2}
            self.assertEqual(issue["usage"]["search-model"], expected)
            self.assertEqual(issue["usage_by_phase"], {"discovery": expected})
            self.assertEqual(issue["quality"]["after_focused_search"], issue["quality"]["before_focused_search"])

    def test_partial_token_usage_and_inclusive_cache_details_are_reported_separately(self):
        from ops.edition_report import format_usage, report
        with TemporaryDirectory() as tmp:
            measured = SimpleNamespace(input_tokens=90, output_tokens=7,
                                       input_tokens_details=SimpleNamespace(cached_tokens=30, cache_write_tokens=20),
                                       output_tokens_details=SimpleNamespace(reasoning_tokens=4))
            def factory(record):
                api = Mock()
                def discover(day, lang):
                    record(SimpleNamespace(usage=measured if lang == "中文" else None,
                                           output=[SimpleNamespace(type="web_search_call")]), "model")
                    return []
                api.discover.side_effect = discover
                return api
            issue = generate(DAY, Path(tmp), api_factory=factory)
            counts = issue["usage"]["model"]
            self.assertEqual(counts, issue["usage_by_phase"]["discovery"])
            self.assertEqual(counts["requests"], 2)
            self.assertEqual(counts["responses_without_usage"], 1)
            self.assertEqual(counts["token_details"]["cache_write_input"], {"tokens": 20, "responses": 1})
            self.assertEqual(format_usage(counts, "input_tokens"), "至少 90")
            self.assertEqual(format_usage({"requests": 1, "input_tokens": 0, "responses_without_usage": 1}, "input_tokens"), "未返回")
            self.assertIn("推理输出 4，覆盖 1 次响应", report(issue))

    def test_csv_splits_response_days_and_preserves_undated_checkpoint_totals(self):
        from datetime import datetime
        from ai_brief.brief import save
        from ai_brief.production import write_usage_export
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = {"requests": 1, "input_tokens": 17, "output_tokens": 2, "searches": 0}
            save(root / "progress" / f"{DAY}.json", {"usage": {"model": old}, "searches": {}, "summaries": {}})
            def factory(record):
                api = Mock()
                def discover(day, lang):
                    stamp = "2026-11-18T23:59:59Z" if lang == "中文" else "2026-11-19T00:00:00Z"
                    usage = SimpleNamespace(input_tokens=13, output_tokens=3) if lang == "中文" else None
                    record(SimpleNamespace(created_at=datetime.fromisoformat(stamp).timestamp(), usage=usage, output=[]), "model")
                    return []
                api.discover.side_effect = discover
                return api
            issue = generate(DAY, root, api_factory=factory)
            self.assertEqual(issue["usage_by_utc_day"]["undated"]["model"], old)
            self.assertEqual(issue["usage"]["model"]["requests"], 3)
            file = root / "usage.csv"
            write_usage_export(file, [issue])
            with file.open(encoding="utf-8-sig", newline="") as source:
                rows = {row["响应创建日（UTC）"]: row for row in csv.DictReader(source)}
            self.assertEqual({day: row["已记录输入 token"] for day, row in rows.items()},
                             {"": "17", "2026-11-18": "13", "2026-11-19": ""})
            self.assertEqual(rows["2026-11-19"]["已知未返回 token 用量的响应数"], "1")
            self.assertEqual(sum(int(row["模型响应数"]) for row in rows.values()), 3)

    def test_hong_kong_boundary(self):
        def html(stamp):
            return (f'<meta property="article:published_time" content="{stamp}">'
                    f'<article><h1>公告</h1><p>{"报道正文" * 60}</p></article>')
        self.assertIsNotNone(parse_article(html("2026-11-17T16:00:00Z"), "https://example.org", DAY))
        self.assertIsNone(parse_article(html("2026-11-18T16:00:00Z"), "https://example.org", DAY))
        self.assertIsNone(parse_article(html("2026-11-18"), "https://example.org", DAY))
        self.assertIsNone(parse_article(html("2026-11-18T12:00:00Z").replace("published_time", "modified_time"),
                                        "https://example.org", DAY))

    def test_syndication_and_primary_tie(self):
        articles = [article(f"https://example.org/{n}", DAY) for n in range(5)]
        choices = Selection(events=[
            Event(subject="甲", origins=[Origin(ids=[0])], primary_ids=[], independent_reports=[report(0)], syndicated_ids=[]),
            Event(subject="乙", origins=[Origin(ids=[1])], primary_ids=[1], independent_reports=[], syndicated_ids=[]),
            Event(subject="丙", origins=[Origin(ids=[2, 3]), Origin(ids=[4, 2, 10])],
                  primary_ids=[3], independent_reports=[report(4)], syndicated_ids=[2])])
        picked = ranked_events(choices, articles)
        self.assertEqual([len(e["sources"]) for e in picked], [2, 1, 1])
        self.assertEqual(picked[0]["candidates"][0], articles[3]["url"])
        self.assertTrue(picked[1]["has_primary"])
        self.assertEqual(picked[0]["kinds"][articles[2]["url"]], "syndicated")
        self.assertEqual(picked[0]["confirmed_origins"], 2)
        targets = coverage_targets(picked)
        self.assertEqual([t["subject"] for t in targets], ["乙", "甲"])
        self.assertEqual(targets[0]["needed"], ["另一编辑部的独立报道"])
        self.assertEqual(targets[0]["known"][0]["url"], articles[1]["url"])

    def test_independent_reporting_requires_the_actual_articles_own_excerpt(self):
        articles = [article("https://example.org/report", DAY), article("https://example.org/other", DAY)]
        articles[1]["body"] = "另一篇报道仅转述公告。" * 30
        event = Event(subject="核验", origins=[Origin(ids=[0]), Origin(ids=[1])], primary_ids=[],
                      independent_reports=[report(0), report(1), report(8)], syndicated_ids=[])
        result, = ranked_events(Selection(events=[event]), articles)
        self.assertEqual(result["confirmed_origins"], 1)
        self.assertEqual(result["sources"][0]["reporting_quote"], REPORTING)
        self.assertEqual(result["kinds"][articles[1]["url"]], "unknown")

    def test_credited_first_publication_collapses_copies_but_not_original_reporting_on_same_host(self):
        urls = ["https://example.org/first", "https://news.org/copy", "https://mirror.org/copy", "https://news.org/interview"]
        articles = [article(url, DAY) for url in urls]
        for i in (1, 2):
            articles[i]["first_published_url"] = urls[0]
        articles[3]["references"] = [urls[0]]
        split = Selection(events=[Event(subject="同一事件的独立采访与刊载",
            origins=[Origin(ids=[i]) for i in (2, 3, 1, 0)], primary_ids=[], independent_reports=[report(i) for i in range(4)], syndicated_ids=[])])
        event = ranked_events(split, articles)[0]
        self.assertEqual(event["confirmed_origins"], 2)
        self.assertEqual({s["url"] for s in event["sources"]}, {urls[0], urls[3]})
        self.assertEqual(set(event["candidates"]), set(urls))
        self.assertEqual([event["kinds"][url] for url in urls], ["independent", "syndicated", "syndicated", "independent"])

    def test_focus_prioritizes_single_source_candidates_within_the_edition(self):
        def event(subject, origins, primary=False):
            return {"subject": subject, "confirmed_origins": origins, "has_primary": primary, "sources": []}
        top = [event("已交叉核实", 2, True), event("原始公告", 1, True), event("单一报道", 1),
               event("来源未定", 0), event("转载", 0)]
        self.assertEqual([t["subject"] for t in coverage_targets(top)], ["原始公告", "单一报道", "来源未定", "转载"])
        self.assertEqual(coverage_targets([top[0]] * 15 + [top[3]]), [])

    def test_two_issuer_announcements_still_need_reporting_but_an_interview_needs_the_original(self):
        def event(subject, kinds):
            return {"subject": subject, "confirmed_origins": len(kinds), "has_primary": "primary" in kinds,
                    "sources": [{"url": f"https://example.org/{i}", "kind": kind} for i, kind in enumerate(kinds)]}
        events = [event("合作方公告", ["primary", "primary"]), event("采访", ["independent"]),
                  event("独立采写和公告", ["primary", "independent"])]
        targets = {row["subject"]: row["needed"] for row in coverage_targets(events)}
        self.assertEqual(targets, {"合作方公告": ["另一编辑部的独立报道"], "采访": ["原始发布"]})
        self.assertEqual(coverage_counts(events), {"events": 3, "primary": 2, "independent": 2,
                                                   "paired": 1, "cross_sourced": 2})

    def test_empty_issue_and_resume_search(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = Mock()
            api.discover.side_effect = [[], RuntimeError("quota")]
            with self.assertRaises(RuntimeError):
                generate(DAY, root, api_factory=lambda record: api)
            self.assertFalse((root / "editions" / f"{DAY}.json").exists())
            api.discover.reset_mock(side_effect=True)
            api.discover.return_value = []
            issue = generate(DAY, root, api_factory=lambda record: api)
            api.discover.assert_called_once_with(DAY, "英文")
            self.assertEqual(issue["stories"], [])
            render(root, root / "dist")
            self.assertIn("本期无入选资讯", (root / "dist/index.html").read_text(encoding="utf-8"))

    def test_summary_rejection_survives_redirect_interruption_and_resume(self):
        first, second = "https://example.org/one", "https://example.org/two"
        final_url = "https://example.org/redirected"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            checkpoint = root / "progress" / f"{DAY}.json"
            checkpoint.parent.mkdir()
            checkpoint.write_text(json.dumps({
                "searches": {}, "summaries": {}, "usage": {}, "quality": {"rejections": {}},
                "events": [{"candidates": [url], "sources": []} for url in (first, second)]
            }), encoding="utf-8")
            ineligible = SimpleNamespace(eligible=False)
            with patch.object(NewsAPI, "__init__", return_value=None), patch.object(
                    NewsAPI, "call", side_effect=[ineligible, RuntimeError("interrupted"), ineligible]) as call:
                def reader(url, day):
                    return article(final_url if url == first else url, day)
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    generate(DAY, root, loader=reader)
                state = json.loads(checkpoint.read_text(encoding="utf-8"))
                self.assertEqual(state["summary_rejections"], {first: "summary_ineligible"})
                self.assertEqual(state["summaries"], {first: None})
                issue = generate(DAY, root, loader=reader)
                self.assertEqual(call.call_count, 3)
            self.assertEqual(issue["quality"]["rejections"], {first: "summary_ineligible", second: "summary_ineligible"})
            self.assertEqual(issue["quality"]["rejection_counts"], {"summary_ineligible": 2})
            self.assertEqual(issue["stories"], [])

    @patch.dict("os.environ", {"BOOKMARK_SERVICE_URL": ""})
    def test_summary_checkpoint_and_latest_archive(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            urls = ["https://example.org/a", "https://example.org/b"]
            api = Mock()
            api.discover.return_value = urls
            api.find_coverage.return_value = []
            api.select.return_value = Selection(events=[
                Event(subject=str(i), origins=[Origin(ids=[i])], primary_ids=[],
                      independent_reports=[report(i)], syndicated_ids=[]) for i in range(2)])
            story = {"title": "<示例>", "summary": "摘要", "impact": "对读者的影响"}
            api.summarize.side_effect = [story.copy(), RuntimeError("interruption")]
            with self.assertRaises(RuntimeError):
                generate(DAY, root, api_factory=lambda record: api, loader=article)
            api.summarize.reset_mock(side_effect=True)
            blocked = Mock(side_effect=ArticleRejected("nonpublic_host"))
            with self.assertRaisesRegex(RuntimeError, "原文暂时无法读取"):
                generate(DAY, root, api_factory=lambda record: api, loader=blocked)
            blocked.assert_called_once_with(urls[1], DAY)
            api.summarize.assert_not_called()
            self.assertFalse((root / "editions" / f"{DAY}.json").exists())
            api.summarize.return_value = story.copy()
            issue = generate(DAY, root, api_factory=lambda record: api, loader=article)
            self.assertEqual(len(issue["stories"]), 2)
            api.summarize.assert_called_once()
            # A restored final edition can coexist with an older committed checkpoint.
            checkpoint = root / "progress" / f"{DAY}.json"
            checkpoint.write_text("{}", encoding="utf-8")
            self.assertEqual(generate(DAY, root, api_factory=self.fail), issue)
            self.assertFalse(checkpoint.exists())
            old_day = date(2026, 11, 17)
            api.discover.return_value = []
            generate(old_day, root, api_factory=lambda record: api, loader=article)
            render(root, root / "dist")
            for day in (old_day, DAY):
                self.assertTrue((root / "dist/issues" / str(day) / "index.html").exists())
            page = BeautifulSoup((root / "dist/index.html").read_text(encoding="utf-8"), "html.parser")
            self.assertEqual(len(page.select("article")), 2)
            self.assertEqual(page.select_one("article h2").text, "<示例>")
            self.assertEqual([s["src"].partition("?")[0] for s in page.select("script[src]")],
                             ["./media-preference.js", "./links.js", "./personal.js", "./catchup.js", "./dense.js"])
            self.assertIsNotNone(page.select_one('link[href^="./dense.css?v="]'))
            self.assertIsNotNone(page.select_one('#home-view[hidden][aria-controls="dense-reader"]'))
            self.assertIsNotNone(page.select_one(f'#dense-reader[hidden][data-news="{DAY}"]'))
            dated = (root / "dist/issues" / str(DAY) / "index.html").read_text(encoding="utf-8")
            self.assertNotIn('id="dense-reader"', dated)
            self.assertNotIn('dense.js?v=', dated)
            self.assertEqual(page.select_one("script:not([src])")["type"], "application/json")
            self.assertTrue(page.select_one("[data-reader]")["data-reader"].startswith("./reader-index.json?v="))
            self.assertTrue((root / "dist/following/index.html").is_file())
            self.assertIsNotNone(page.select_one(f'a[href="./issues/{DAY}/"]'))

    def test_search_uses_observed_safe_urls(self):
        items = [
            {"type": "web_search_call", "status": "completed",
             "action": {"type": "search", "sources": None}},
            {"type": "message", "content": [{"annotations": [
                {"type": "url_citation", "url": "https://example.org/x?utm_source=news"},
                {"type": "url_citation", "url": "javascript:void(0)"}]}]}]
        api = NewsAPI.__new__(NewsAPI)
        api.call = Mock(return_value=SimpleNamespace(output=[Mock(model_dump=lambda d=d: d) for d in items]))
        self.assertEqual(api.discover(DAY, "中文"), ["https://example.org/x"])
        self.assertEqual(api.find_coverage(DAY, [], exclude={"https://www.example.org/x/"}), [])
        self.assertFalse(clean_url("https://name:secret@example.org"))
