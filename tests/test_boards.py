from datetime import date,datetime
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from ai_brief.brief import read
from ai_brief.desk import intake,gaps
from ai_brief.budget import Charge,BudgetLimit
from ai_brief.sources import HK
from ai_brief.boards import discussions,refresh,lists
from unittest.mock import patch
from ai_brief.archive import index_editions
from ai_brief.supplements import merge_issues
from ai_brief.event_links import attach

ROOT=Path(__file__).resolve().parents[1]


class Boards(TestCase):
    def test_domain_count_cannot_suppress_all_discovery(self):
        desk=intake(ROOT,date(2026,12,14),None)
        self.assertTrue(all(n>=3 for n in desk["coverage"].values()))
        self.assertIn("开源与研究",gaps(desk))
        self.assertGreaterEqual(len(gaps(dict(desk,qualified={k:8 for k in desk["coverage"]}))),2)

    def test_budget_borrows_once_and_keeps_supplement_headroom(self):
        with TemporaryDirectory() as tmp:
            def request(stage="coverage",lane="news"):
                return Charge(Path(tmp),lane,stage,"gpt-6.2-astra","test",datetime.now(HK))
            first=request()
            first.check(.15)
            first.write(status="ok",usd=.137)
            second=request()
            second.check(.16)
            second.write(status="ok",usd=.65)
            with self.assertRaises(BudgetLimit):
                request("discovery").check(.9)
            with self.assertRaises(BudgetLimit):
                request().check(.18)
            request(lane="supplement").check(.11)

    def test_discussions_match_thread_and_keep_only_latest_snapshot_entries(self):
        def item(num, hour, count, topic="AI 工程"):
            return {"title":"Same title","topics":[topic],"discussion":{
                "url":f"https://news.ycombinator.com/item?id={num}", "points":count+10,
                "comments":count,"sampled":f"2026-12-14T{hour:02d}:00:00+08:00"}}
        old={"items":[item(1,4,4),item(2,4,20),item(3,4,100)]}
        new={"items":[item(1,8,5),item(1,8,5),item(2,8,21),item(4,8,99,"其他")]}
        with patch("ai_brief.observations.snapshots",return_value=iter([new,old])):
            rows=discussions(ROOT,{"date":"2026-12-14","stories":[]})
        self.assertEqual([r["comments"] for r in rows],[21,5])
        self.assertEqual([r["stars"] for r in rows[1]["trace"]],[4,5])

    def test_edition_order_does_not_change_with_live_ranking(self):
        issue=read(ROOT/"editions/2026-12-14.json")
        merge_issues(ROOT,[issue])
        index_editions([issue])
        attach(ROOT,[issue])
        dev=read(ROOT/"developer-editions/2026-12-15.json")
        # Replay the paired morning snapshot. Later samples can legitimately empty the rising board.
        with patch("ai_brief.boards.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(dev["observed"])
            view=refresh(ROOT,issue)
        self.assertIn("同德",issue["stories"][0]["title"])
        self.assertTrue(view["stories"][0]["title"].startswith("DeepSeek"))
        groups=lists(view,dev)
        self.assertEqual(len(groups),4)
        self.assertTrue(all(group[-1] for group in groups))
        self.assertTrue(all(row["url"].startswith("https://") for row in groups[-1][-1]))
        self.assertEqual(view["stories"][0]["count"],0)
