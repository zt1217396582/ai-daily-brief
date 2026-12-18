from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

import httpx

from ai_brief.brief import save
from ai_brief.dev_signals import releases, repo_name
from ai_brief.dev_sources import Sources
from ai_brief.dev_history import chronicle, star_pattern
from ai_brief.developers import fresh_projects, generate, select, Reading
from ai_brief.sources import HK


class DeveloperTests(unittest.TestCase):
    def test_hot_picks_check_material_and_keep_topic_seats(self):
        rows = [dict(id=str(i), name=f"x/p{i}", topic=("ai","graphics","infra")[i%3],
                     signals=[], stars=10000-i) for i in range(14)]
        rows[11].update(surge=dict(gain=2900))
        rows[12].update(surge=dict(gain=2500))
        rows[13].update(hot_hn=True)
        picked = select(rows, lambda r: None if r["id"]=="11" else {"example":"docs"})
        self.assertEqual(len(picked),10)
        self.assertEqual({r["topic"] for r in picked},{"ai","graphics","infra"})
        self.assertEqual({r["id"] for r in picked} & {"11","12","13"},{"12","13"})

    def test_fresh_reserve_keeps_category_seats_and_rejects_weak_sources(self):
        rows = [dict(id=str(i), name=f"team/r{i}", topic=("ai", "graphics", "infra")[i % 3],
                     signals=[dict(kind="stable")] if i < 10 else [], stars=500-i)
                for i in range(17)]
        recent = {str(i) for i in range(10)}
        choices = select(rows, lambda r: None if r["id"] == "10" else {"ok": True}, recent=recent)
        self.assertEqual(len(choices), 10)
        self.assertEqual(len({r["id"] for r in choices}-recent), 5)
        self.assertEqual({r["topic"] for r in choices}, {"ai","graphics","infra"})
        self.assertNotIn("10", {r["id"] for r in choices})
        self.assertEqual(select(rows, lambda r: None, recent=recent), [])

    def test_category_seats_and_backfill_require_an_example(self):
        rows = [{"id": str(i), "name": f"org/c{i}", "topic": topic, "stars": 50-i, "signals": []}
                for i, topic in enumerate(["ai", "ai", "ai", "ai", "graphics", "infra", "graphics"])]
        picked = select(rows, lambda r: {"example": "docs"} if r["id"] not in ("0", "4") else None)
        self.assertEqual([r["id"] for r in picked], ["1", "2", "6", "5", "3"])
        self.assertEqual(select(rows, lambda _: None), [])

    def test_weekly_cooldown_yields_to_new_evidence_and_backfills(self):
        old = {"id": "1", "stars": 5500, "name": "a/game", "topic": "graphics", "signals": [],
               "example": {"path": "demo"}, "observed": "2026-12-07T05:00:00+08:00"}
        rows = [old, {**old, "id": "2", "name": "b/game", "stars": 90}]
        past = [{"date": "2026-12-07", "cards": [old]}]
        source = Mock()
        source.material.return_value = {"example": old["example"]}
        with patch("ai_brief.developers.enrich", return_value=[]) as enrich:
            result = fresh_projects(rows, past, date(2026, 12, 14), source)
            self.assertEqual([c["id"] for c in result], ["2"])
            self.assertEqual(len(fresh_projects(rows, past, date(2026, 12, 15), source)), 2)
            enrich.return_value = [{"tag":"v2", "kind":"stable", "at":"2026-12-13", "url":"https://github.com/a/game"}]
            # A new tag by itself must not displace a project this week.
            self.assertEqual([c["id"] for c in fresh_projects(rows, past, date(2026, 12, 14), source)], ["2"])
            enrich.return_value[0]["note"] = {"major": True, "text": "新增离线模式", "evidence": "Adds offline mode"}
            self.assertEqual(len(fresh_projects(rows, past, date(2026, 12, 14), source)), 2)

    def test_source_failure_preserves_existing_issue_and_replay_uses_no_api(self):
        today = datetime.now(HK).date()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            yesterday = {"date": "2000-01-01", "cards": []}
            save(root / "developer-editions/2000-01-01.json", yesterday)
            src, api = Mock(), Mock()
            self.assertEqual(generate(root, date(2000, 1, 1), src, api), yesterday)
            src.discover.return_value = []
            with self.assertRaises(RuntimeError):
                generate(root, today, src, api)
            self.assertEqual(sorted(p.stem for p in (root / "developer-editions").iterdir()), ["2000-01-01"])
            api.assert_not_called()

    def test_two_growth_seats_use_ordered_eligible_ids_then_cover_jobs(self):
        rows = [dict(id=str(i), name=f"o/{i}", stars=100-i, signals=[],
                     topic=("ai", "infra", "graphics")[i % 3]) for i in range(20)]
        for idx, gain in ((0, 6000), (5, 7000), (16, 5000), (12, 4800), (2, 900)):
            rows[idx]["surge"] = dict(gain=gain)
        rows[13].update(hot_hn=True, signals=[dict(kind="community", points=170)])
        rows[15].update(description="OCR research assistant")
        rows[18].update(description="local LLM inference")
        calls = []
        def read(row):
            calls.append(row["id"])
            return None if row["id"] == "5" else {"ok": True}
        picks = select(rows, read, recent={"0"})
        self.assertEqual(calls[:3], ["5", "16", "12"])
        self.assertEqual([c["id"] for c in picks[:3]], ["16", "12", "13"])
        self.assertEqual(len(calls), len(set(calls)))
        self.assertEqual(len(picks), 10)
        self.assertEqual({r["topic"] for r in picks}, {"ai", "infra", "graphics"})
        self.assertTrue({"15", "18"} <= {r["id"] for r in picks})

    def test_fading_surge_gets_one_carry_seat_without_replacing_fastest_two(self):
        from ai_brief.dev_sources import subject
        self.assertEqual(subject({"full_name":"a/box", "description":"Agent memory for research assistants"}), "ai")
        rows = [dict(id=str(i), name=f"team/tool{i}", stars=20, signals=[], topic="ai",
                     surge=dict(gain=1000-10*i)) for i in range(16)]
        rows[8]["retry_gain"] = 2030
        rows[9]["retry_gain"] = 2000
        picks = select(rows, lambda r: {"ok": True})
        self.assertEqual([c["id"] for c in picks[:3]], ["0", "1", "8"])
        self.assertEqual(picks[2]["selection_reason"], "近两日增长候选复核")
        self.assertEqual(len(picks), 10)
        picks = select(rows, lambda r: None if r["id"] == "8" else {"ok": True})
        self.assertEqual([c["id"] for c in picks[:3]], ["0", "1", "9"])

    def test_weekly_cooldown_needs_major_evidence_and_keeps_release_tracking(self):
        from ai_brief.developers import repeat_status, observed_releases
        old = dict(id="1", versions=[], signals=[], observed="2026-12-12T00:00:00+08:00",
                   example=dict(path="examples", entries=["a"]))
        v = dict(url="https://github.com/x/a/releases/tag/v2", tag="v2", kind="stable",
                 at="2026-12-12T04:00:00+08:00")
        card = dict(old, versions=[v])
        self.assertIn("普通", repeat_status(card, old))
        self.assertEqual(observed_releases([dict(old, observed_versions=[v])], [dict(cards=[old])])[0]["tag"], "v2")
        self.assertEqual(repeat_status(dict(old, example=dict(path="examples", url="https://github.com/o/p/tree/main/examples", entries=["a","b"])), old), "")
        v["highlights"] = "Adds support for offline transcription"
        self.assertEqual(repeat_status(card, old), "需核实重要更新")
        v["kind"] = "preview"
        self.assertIn("普通", repeat_status(card, old))
        self.assertTrue(repeat_status(dict(old, signals=[dict(v, kind="engine", title="Alpha", preview=True)]), old))

    def test_release_only_upgrades_need_verified_results_before_publication(self):
        day = date(2026, 12, 18)
        v = dict(url="https://github.com/x/tool/releases/tag/v2", tag="v2", kind="stable",
                 at="2026-12-18T01:00:00+08:00", highlights="Added a new offline mode")
        old = dict(id="1", versions=[], signals=[], observed="2026-12-17T00:00:00+08:00",
                   example=dict(path="demo"))
        for valid in (True, False):
            with self.subTest(valid=valid), TemporaryDirectory() as temp:
                root = Path(temp)
                version = dict(v, note={"major":valid, "text":"增加离线模式","evidence":v["highlights"]})
                card = dict(old, reading={"purpose":"演示"}, verify_change=True, versions=[version])
                save(root/"developer-editions/2026-12-17.json", dict(date="2026-12-17", cards=[old]))
                save(root/"developer-progress/2026-12-18.json",
                     dict(date=str(day), cards=[card,dict(old,id="2",reading={"purpose":"其他"})],
                          discovery={"outcomes":{}}, usage={}, sources={}))
                result = generate(root, day, Mock())
                self.assertEqual([c["id"] for c in result["cards"]], ["1","2"] if valid else ["2"])
                self.assertNotIn("verify_change", result["cards"][0])

    def test_versions_and_source_identity(self):
        def version(tag, stamp, draft=False):
            return {"name": tag, "tag_name": tag, "html_url": "https://github.com/a/b/releases/tag/" + tag,
                    "published_at": stamp, "draft": draft, "prerelease": False}
        source = Mock()
        source.github.return_value = [version("v3", "2026-12-01T16:00:00Z"), version("v2-rc2", "2026-12-01T15:59:00Z"),
                                      version("v1", "2026-11-28T10:00:00Z"), version("draft", "2026-12-01T10:00:00Z", True)]
        result = releases(source, "a/b", date(2026, 12, 1))
        self.assertEqual([(r["tag"], r["kind"]) for r in result], [("v2-rc2", "preview"), ("v1", "stable")])
        self.assertIn("23:59", result[0]["at"])
        self.assertEqual(repo_name("https://github.com/abc/xyz/tree/main"), "abc/xyz")
        self.assertIsNone(repo_name("https://other.example/abc/xyz"))
        self.assertIsNone(repo_name("https://github.com/topics/xyz"))

    def test_replay_counts_real_star_intervals_and_only_features_verified_changes(self):
        def edition(day, stars, tag=None, examples=()):
            stamp = day + "T07:00:00+08:00"
            sample = {"id": "42", "name": "team/tool", "stars": stars, "observed": stamp}
            card = {**sample, "team": "t1", "description": "local inference", "reading": {"purpose": "本地推理"},
                    "example": {"path": "examples", "url": "https://github.com/team/tool/tree/main/examples", "entries": list(examples)},
                    "signals": [], "versions": []}
            if tag:
                card["versions"].append({"tag": tag, "kind": "stable", "url": "https://github.com/team/tool/releases",
                                         "at": "2026-12-02T06:00:00+08:00"})
            return {"date": day, "observations": [sample], "cards": [card]}
        days = [edition("2026-11-30", 10), edition("2026-12-01", 110), edition("2026-12-02", 111, "v2"),
                edition("2026-12-03", 111, "v2", ["demo"])]
        projects, weeks = chronicle(days)
        self.assertEqual([bool(e["featured"]) for e in days], [True, False, True, True])
        self.assertEqual(days[1]["cards"][0]["gain"], 100)
        self.assertNotIn("gain", days[0]["cards"][0])
        self.assertEqual(len(weeks["2026-W49"]["returning"]), 2)
        samples = projects["42"]["samples"]
        self.assertIn("均有净增", star_pattern(samples[:3]))
        self.assertIn("持平", star_pattern(samples))
        self.assertEqual(star_pattern([samples[0], samples[2], samples[3]]), "")

    def test_shared_name_or_owner_is_insufficient_to_merge_or_declare_a_trend(self):
        from copy import deepcopy
        first = {"id": "1", "team": "owner", "name": "org/tool", "description": "shader debugging",
                 "reading": {"purpose": "着色器调试"}, "signals": [], "stars": 1, "observed": "2026-12-01T06:00:00+08:00",
                 "example": {"path": "examples"}}
        second = {**deepcopy(first), "id": "2", "name": "different/tool"}
        ed = {"date": "2026-12-01", "cards": [first, second], "observations": []}
        projects, weeks = chronicle([deepcopy(ed)])
        self.assertEqual(set(projects), {"1", "2"})
        self.assertFalse(weeks["2026-W49"]["themes"])
        second["team"] = "another-owner"
        self.assertEqual(len(chronicle([ed])[1]["2026-W49"]["themes"]["GPU 着色器调试"]), 2)

    def test_partial_run_resumes_and_reuses_successful_reading_and_usage(self):
        day = datetime.now(HK).date()
        rows = [{"id": str(i), "name": f"org/repo{i}", "topic": "ai", "stars": 20-i, "signals": [],
                 "observed": f"{day}T06:00:00+08:00", "language": "Python", "description": "Example data reader",
                 "team": "org", "license": "MIT"} for i in (1,2)]
        source = Mock(status={})
        source.discover.return_value = rows
        source.material.return_value = {"example": {"url": "https://github.com/org/repo/tree/main/examples",
            "path": "examples", "entries": ["demo.py"]}, "section": "Read an example data file.", "excerpt": "",
            "readme": "https://github.com/org/repo"}
        calls = []
        def factory(record):
            def call(model, instruction, payload, schema):
                calls.append(payload)
                if len(calls) == 2:
                    raise RuntimeError("network failure")
                record(SimpleNamespace(usage=SimpleNamespace(input_tokens=2, output_tokens=3)), model)
                return Reading(purpose="读文件", audience="开发者", first_step="打开 demo.py", entry="demo.py",
                               caveat="", evidence=["Read an example data file."], releases=[])
            return SimpleNamespace(call=call)
        with TemporaryDirectory() as temp, patch("ai_brief.developers.enrich", return_value=[]):
            root = Path(temp)
            with self.assertRaisesRegex(RuntimeError, "network failure"):
                generate(root, day, source, factory)
            edition = generate(root, day, source, factory)
            self.assertEqual(edition["usage"]["requests"], 2)
            self.assertEqual(edition["usage"]["input_tokens"], 4)
            self.assertTrue(edition["cards"][0]["example"]["entry_url"].endswith("/blob/main/examples/demo.py"))
            self.assertEqual(generate(root, day, source, factory), edition)
            source.discover.assert_called_once()
            self.assertEqual(len(calls), 3)

    def test_github_api_failure_can_publish_current_trending_with_dated_cached_material(self):
        source = Sources()
        self.addCleanup(source.close)
        old = {"id": "42", "name": "team/tool", "stars": 20, "signals": [], "observed": "2026-11-30T05:00:00+08:00",
               "readme": "https://github.com/team/tool", "example": {"path": "examples"}, "reading": {"purpose":"阅读数据"}}
        source.known["team/tool"] = old
        response = Mock(content=b'<article class="Box-row"><h2><a href="/team/tool">tool</a></h2></article>')
        with patch.object(source, "get", return_value=response), patch.object(source, "github", side_effect=httpx.RequestError("offline")), \
             patch("ai_brief.dev_sources.ecosystem", return_value=[]), patch("ai_brief.dev_sources.releases", return_value=[]):
            item, = source.discover(date(2026, 12, 1))
        self.assertEqual((item["basis_date"], item["stars"], item["signals"][0]["position"]), ("2026-11-30", 20, 1))
        self.assertEqual(source.material(item)["reading"], old["reading"])

    def test_redesigned_developer_pages_render_bento_controls_catalog_filters_and_sparkline(self):
        from bs4 import BeautifulSoup
        from ai_brief.render import render
        with TemporaryDirectory() as temp:
            root = Path(temp)
            save(root / "editions/2026-12-01.json", {
                "date": "2026-12-01", "updated": "2026-12-02T06:00:00+08:00",
                "stories": [{"title": "测试头条", "summary": "摘要", "impact": "影响", "count": 1,
                             "source": {"url": "https://example.org/story"}, "sources": []}],
            })
            def make_issue(day, base_stars):
                cards = []
                observations = []
                for idx, (topic, lang) in enumerate([("ai", "Python"), ("ai", "TypeScript"),
                                                     ("graphics", "C++"), ("infra", "Rust"), ("ai", "Go")]):
                    cid = str(100 + idx)
                    stars = base_stars + idx * 1000
                    stamp = f"{day}T06:00:00+08:00"
                    observations.append({"id": cid, "name": f"org/repo-{idx}", "stars": stars, "observed": stamp})
                    cards.append({
                        "id": cid, "name": f"org/repo-{idx}", "url": f"https://github.com/org/repo-{idx}",
                        "team": f"team-{idx}", "topic": topic, "description": "fast engine",
                        "topics": ["llm", "inference"], "language": lang, "license": "Apache-2.0",
                        "stars": stars, "observed": stamp, "signals": [],
                        "readme": f"https://github.com/org/repo-{idx}/blob/main/README.md",
                        "example": {"url": f"https://github.com/org/repo-{idx}/tree/main/examples",
                                    "label": "官方示例目录", "path": "examples"},
                        "reading": {"purpose": "推理加速", "audience": "工程师", "first_step": "运行示例",
                                    "caveat": "", "evidence": ["fast engine"]},
                        "versions": [{"kind": "stable", "tag": "v1.2.0",
                                      "url": f"https://github.com/org/repo-{idx}/releases/tag/v1.2.0", "at": stamp}],
                    })
                return {"date": day, "observed": f"{day}T06:00:00+08:00", "updated": f"{day}T06:05:00+08:00",
                        "sources": {"GitHub Trending": "已采集"}, "cards": cards, "observations": observations,
                        "usage": {"model": "gpt-6.2-sol", "requests": 5, "input_tokens": 100, "output_tokens": 50}}
            save(root / "developer-editions/2026-12-01.json", make_issue("2026-12-01", 12000))
            save(root / "developer-editions/2026-12-02.json", make_issue("2026-12-02", 12500))
            site = root / "dist"
            render(root, site)

            dev_page = BeautifulSoup((site / "developers/index.html").read_bytes(), "html.parser")
            self.assertIsNotNone(dev_page.select_one(".dev-cards.bento-five"))
            self.assertIsNotNone(dev_page.select_one(".spotlight-badge"))
            self.assertIsNotNone(dev_page.select_one("#dev-issue-toolbar [data-expand-all]"))
            self.assertIsNotNone(dev_page.select_one(".theme-toggle"))
            self.assertEqual(len(dev_page.select(".dev-card .star-chip")), 5)

            catalog = BeautifulSoup((site / "developers/projects/index.html").read_bytes(), "html.parser")
            self.assertIsNotNone(catalog.select_one('#dev-filter select[name="lang"]'))
            self.assertIsNotNone(catalog.select_one('#dev-filter select[name="sort"]'))
            self.assertEqual(len(catalog.select(".dev-catalog-grid article")), 5)

            detail = BeautifulSoup((site / "developers/projects/100/index.html").read_bytes(), "html.parser")
            self.assertIsNotNone(detail.select_one(".star-chart-card svg.sparkline-svg"))
