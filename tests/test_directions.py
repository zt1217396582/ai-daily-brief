from unittest import TestCase

from ai_brief.directions import weekly


def project(owner, team, name="x", day="2026-12-16", first=True):
    card = dict(id=name, name=owner+"/"+name, team=team, first_pick=first,
                reading={"purpose":"用编程代理拆分任务"})
    return dict(day=day,latest=card,cards=[dict(day=day,card=card)])


class DirectionTests(TestCase):
    def test_same_maintainer_rename_and_repetition_do_not_form_trend(self):
        pool = [project("a",1), project("a",2,"next"), project("renamed",1),
                project("b",3,first=False), project("c",4,day="2026-12-09")]
        self.assertEqual(weekly(pool,"2026-12-16"), [])
        group, = weekly([*pool,project("d",5)],"2026-12-16")
        self.assertEqual(len(group["items"]),2)
        self.assertEqual(group["updates"],0)

    def test_complete_windows_only_and_unique_updates(self):
        from datetime import date
        from ai_brief.directions import update_counts
        item=project("a",1)
        item["latest"]["developments"] = [{"label":"v2"}]
        item["cards"].append(dict(item["cards"][0],day="2026-12-15"))
        days = {f"2026-12-{i}" for i in range(10,17)}
        end = date(2026,12,16)
        self.assertEqual(update_counts([item],end,days)["agents"],1)
        self.assertIsNone(update_counts([item],end,days-{"2026-12-15"}))
