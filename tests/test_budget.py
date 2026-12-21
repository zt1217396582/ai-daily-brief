from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from ai_brief.budget import LIMITS,Charge,read_day,BudgetLimit,report


class BudgetTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.now=datetime.fromisoformat("2026-12-13T15:59:00+00:00")

    def request(self,stage="discovery",lane="news",offset=0):
        return Charge(self.root,lane,stage,"gpt-6.2-astra","same",self.now+timedelta(minutes=offset))

    def test_budget_uses_hk_day_and_keeps_summary(self):
        self.assertAlmostEqual(sum(LIMITS.values()),3.)
        r=self.request()
        r.check(.12)
        r.record(NS(usage=NS(input_tokens=140000,output_tokens=1000),output=[NS(type='web_search_call',action=NS(type='search'))]))
        with self.assertRaises(BudgetLimit):
            self.request().check(.16)
        again=self.request("summary")
        again.check(.02)
        self.assertTrue(again.row["repeat"])
        stored=read_day(self.root,"2026-12-13")
        self.assertAlmostEqual(stored[0]["usd"],1.17)
        self.assertEqual(stored[0]["searches"],1)
        next_day=self.request(offset=1)
        next_day.check(.12)
        self.assertFalse(next_day.row["repeat"])

    def test_hold_one_lookup_for_a_thin_issue(self):
        self.request().write(status="ok", usd=.58)
        with self.assertRaises(BudgetLimit):
            self.request().check(.09, search=True)
        self.request().check(.10, search=True, recovery=True)
        self.assertTrue(read_day(self.root, "2026-12-13")[-1]["recovery"])
        with self.assertRaises(BudgetLimit):
            self.request().check(.03, search=True, recovery=True)

    def test_missing_cost_and_quota(self):
        a=self.request()
        a.check(.12)
        a.record(NS(usage=None,output=[]))
        with self.assertRaises(BudgetLimit):
            self.request().check(.12)
        b=self.request("summary")
        b.check(.02)
        b.write(status="quota")
        with self.assertRaises(BudgetLimit):
            self.request("projects","radar").check(.02)

    def test_pooled_project_allowance(self):
        a=self.request("projects","radar")
        with self.assertRaises(BudgetLimit):
            a.check(.08)
        self.request("projects","projects").check(.09)

    def test_separate_first_and_late_allowances_with_protected_checks(self):
        from ai_brief.budget import phase
        self.assertEqual(phase("news",None,True,4),"first")
        self.assertEqual(phase("weekly",None,False,0),"projects")
        first=self.request("coverage")
        self.assertEqual(first.stage,"first")
        first.check(.70,search=True)
        first.write(status="ok",usd=.70)
        with self.assertRaises(BudgetLimit):
            self.request("coverage").check(.05,search=True)
        self.request("first").check(.10)
        late=self.request("coverage","supplement")
        late.check(.52,search=True)
        late.write(status="ok",usd=.52)
        with self.assertRaises(BudgetLimit):
            self.request("coverage","supplement").check(.13,search=True)
        final=self.request("coverage","supplement")
        final.check(.15,search=True,final=True)
        final.write(status="ok",usd=.15)
        with self.assertRaises(BudgetLimit):
            self.request("coverage","supplement").check(.04)
        self.request("coverage","supplement").check(.03)

    def test_old_combined_ledger_is_not_rewritten_or_charged_twice(self):
        from ai_brief.brief import save
        path=self.root/"usage-ledger"/"2026-12-13"/"news.json"
        save(path,[dict(stage="coverage",status="ok",lane="news",usd=.78,digest="prev")])
        original=path.read_bytes()
        self.request("coverage","supplement").check(.4)
        self.assertEqual(original,path.read_bytes())
        with self.assertRaises(BudgetLimit):
            self.request("first").check(.03)
        self.assertEqual(read_day(self.root,"2026-12-13")[0]["stage"],"first")
