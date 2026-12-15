from unittest import TestCase

from ai_brief.catchup import catalog


def edition(day, **extra):
    return {"date": day, "updated": day+"T23:00:00+08:00",
            "stories": [dict(topic="tools",share_path=f"issues/{day}/item-1/",
                             title="X",summary="过时表述",impact="旧影响",**extra)]}


class CatchupTests(TestCase):
    def test_thirty_calendar_days_and_verified_chains(self):
        chain = [{"path": "issues/2026-11-15/item-1/"}]
        rows = catalog([edition("2026-12-14", timeline=chain), edition("2026-12-04"),
                        edition("2026-11-15", timeline=chain), edition("2026-11-14")])
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["chain"],rows[2]["key"])
        self.assertNotEqual(rows[1]["chain"],rows[0]["chain"])

    def test_late_story_uses_arrival_and_fact_correction(self):
        arrival = "2026-12-15T07:00:00+08:00"
        row, = catalog([edition("2026-12-13", added=arrival, current_heat={"value": 76},
                       correction={"clarifies_original": True, "text": "更正"})])
        self.assertEqual((row["at"],row["added"],row["score"]), (arrival,True,76))
        self.assertEqual((row["summary"],row["impact"]), ("更正",""))
