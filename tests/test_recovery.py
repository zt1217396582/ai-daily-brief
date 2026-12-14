from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from ai_brief.brief import read, save
from ai_brief.render import render
from ops.delivery import planned_archive, timer_slot
from ops.morning import HK, due_jobs, mark_dispatch, probe
from ops.punctuality import morning_records
from ops.rescue import stage

ROOT = Path(__file__).resolve().parents[1]
DAY = date(2026,12,13)
NOW = datetime(2026,12,14,7,40,tzinfo=HK)


class RecoveryTests(TestCase):
    def test_dispatch_knows_deadline_and_rejects_mismatched_issue(self):
        for h,m in ((0,17),(5,43),(6,0),(7,15),(7,40),(8,0)):
            target=NOW.replace(hour=h,minute=m)
            with patch("ops.morning.dispatch") as out:
                mark_dispatch({"daily.yml":{"date":str(DAY)}},target,target+timedelta(seconds=4))
                args=out.call_args.args[1]
                self.assertEqual(timer_slot(args["planned_at"],DAY,target+timedelta(hours=4)),target)
            with self.assertRaises(ValueError):
                timer_slot(target.isoformat(),DAY-timedelta(days=1),target)
        with self.assertRaises(ValueError):
            timer_slot("2026-12-14T07:40:00",DAY,NOW)

    def test_public_probe_requires_home_and_issue_not_just_manifest(self):
        marker=b'<div data-brief-date="2026-12-13">'
        audit=NOW.replace(hour=8,minute=0)
        self.assertFalse(probe(NOW.date(),audit,{"date":str(DAY)},lambda path:b"" if path else marker)["readable"])
        self.assertFalse(probe(NOW.date(),audit,{"date":str(DAY)},Mock(side_effect=TimeoutError))["readable"])
        self.assertTrue(probe(NOW.date(),audit,{"date":str(DAY)},lambda path:marker)["readable"])
        rows=morning_records([NOW.date()],[dict(issue_date=str(DAY),verified_public=NOW.isoformat(),
                                              provisional=True)],audit)
        self.assertEqual(rows[0]["status"],"缺少核验记录")

    def test_emergency_preserves_verified_progress_until_full_recovery(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            base=read(ROOT/"editions/2026-12-12.json")
            save(root/"editions/2026-12-12.json", base)
            jobs=due_jobs(NOW,NOW,{},root)
            self.assertEqual(jobs,{"daily.yml":dict(date=str(DAY),publish_only=True,emergency=True)})
            self.assertEqual(planned_archive(DAY,True,NOW,root),(DAY-timedelta(days=1),False))
            full=read(ROOT/"editions/2026-12-13.json")
            story=full["stories"][0]
            url=story["source"]["url"]
            state=dict(events=[dict(candidates=[url],sources=story["sources"],confirmed_origins=story["count"]),
                               dict(candidates=["failed"])],summaries={url:story,"failed":None})
            path=root/"progress/2026-12-13.json"
            save(path,state)
            self.assertEqual(planned_archive(DAY,True,NOW,root),(DAY,True))
            draft=root/"provisional/2026-12-13.json"
            before=draft.read_bytes()
            self.assertEqual(planned_archive(DAY,True,NOW+timedelta(minutes=1),root),(DAY,True))
            self.assertEqual(before,draft.read_bytes())
            self.assertEqual(read(path),state)
            self.assertEqual(len(read(draft)["stories"]),1)
            render(root,root/"dist")
            self.assertTrue(read(root/"dist/latest.json")["provisional"])
            self.assertIn("先行版",(root/"dist/index.html").read_text(encoding="utf8"))
            save(root/"editions/2026-12-13.json", full)
            self.assertEqual(planned_archive(DAY,True,NOW,root),(DAY,False))
            render(root,root/"dist")
            self.assertNotIn("provisional",read(root/"dist/latest.json"))
            self.assertNotIn("先行版",(root/"dist/index.html").read_text(encoding="utf8"))

    def test_official_only_fallback_excludes_other_days(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            save(root/"editions/2026-12-12.json",read(ROOT/"editions/2026-12-12.json"))
            rows=read(ROOT/"bulletins/2026-12-14-16.json")
            earlier=[r for r in rows if r["at"][:10]==str(DAY)]
            self.assertTrue(earlier)
            then=datetime.fromisoformat(earlier[0]["first"])+timedelta(minutes=2)
            save(root/"bulletins/observed.json",earlier)
            self.assertFalse(stage(root,DAY,NOW))
            self.assertTrue(stage(root,DAY,then))
            render(root,root/"dist")
            doc=(root/"dist/index.html").read_text(encoding="utf8")
            self.assertIn("官方动态先读",doc)
            self.assertIn(earlier[0]["url"],doc)
