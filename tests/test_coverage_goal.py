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
