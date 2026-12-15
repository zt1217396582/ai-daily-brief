from datetime import date,datetime
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from ai_brief.brief import read
from ai_brief.desk import intake,gaps
from ai_brief.budget import Charge,BudgetLimit
from ai_brief.sources import HK
from ai_brief.boards import refresh,lists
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

    def test_edition_order_does_not_change_with_live_ranking(self):
        issue=read(ROOT/"editions/2026-12-14.json")
        merge_issues(ROOT,[issue])
        index_editions([issue])
        attach(ROOT,[issue])
        view=refresh(ROOT,issue)
        self.assertIn("同德",issue["stories"][0]["title"])
        self.assertTrue(view["stories"][0]["title"].startswith("DeepSeek"))
        groups=lists(view,read(ROOT/"developer-editions/2026-12-15.json"))
        self.assertEqual(len(groups),4)
        self.assertTrue(all(group[-1] for group in groups))
        self.assertTrue(all(row["url"].startswith("https://") for row in groups[-1][-1]))
        self.assertEqual(view["stories"][0]["count"],0)
