import unittest

from ai_brief.weeks import collect_weeks


class WeeklyTests(unittest.TestCase):
    def test_iso_year_rollover_empty_week_and_followup_precedence(self):
        prior = {"topic": "models", "anchor": "b", "previous": [{"href": "issues/2026-12-30/#a"}]}
        first = {"topic": "industry", "anchor": "a", "previous": []}
        newest = {"topic": "models", "anchor": "c", "previous": []}
        tool = {"topic": "open", "anchor": "d", "previous": []}
        issues = [{"date": "2026-12-30", "stories": [first]}, {"date": "2026-12-31", "stories": [prior]},
                  {"date": "2027-01-04", "stories": []},
                  {"date": "2027-01-01", "stories": [newest, tool]}]
        empty, week = collect_weeks(issues)
        self.assertEqual((empty["id"], empty["count"], empty["highlights"]), ("2027-W01", 0, []))
        self.assertEqual((week["id"], week["start"], week["end"]), ("2026-W53", "2026-12-28", "2027-01-03"))
        self.assertEqual(week["count"], 4)
        self.assertEqual(week["highlights"], [("2026-12-31", prior), ("2027-01-01", tool)])
