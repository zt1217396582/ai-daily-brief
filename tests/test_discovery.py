import unittest
from datetime import datetime

from ai_brief.discovery import trends
from ai_brief.radar import HK, parse


class DiscoveryTests(unittest.TestCase):
    def test_graphics_tags_and_unrelated_ide_updates(self):
        from ai_brief.game_tools import tags
        from ai_brief.radar import GRAPHICS_TERMS
        self.assertEqual(set(tags("Unity · GPU Shader C++").split()), {"unity","gpu","shader","cpp"})
        self.assertIn("ue", tags("Unreal Engine"))
        self.assertNotIn("ue", tags("queue tools"))
        self.assertFalse(GRAPHICS_TERMS.search("Compose Multiplatform turns five"))
        self.assertTrue(GRAPHICS_TERMS.search("GPU 帧数据"))

    def test_three_daily_readings_and_gaps_are_not_conflated(self):
        def edition(day, stars, second):
            stamp = f"2026-12-{day:02d}"
            return {"date": stamp, "observations": [
                {"observed": stamp + "T07:00:00+08:00", "id": str(i), "name": f"org{i}/tool", "stars": value}
                for i, value in enumerate([stars, second])]}
        rows = [edition(7, 5, 150), edition(8, 17, 120), edition(9, 117, 118)]
        groups = trends(rows, [])
        self.assertEqual([r["name"] for r in groups["burst"]], ["org0/tool"])
        self.assertEqual([r["minutes"] for r in groups["rising"]], [2880])
        rows.append(edition(12, 2000, 9000))
        self.assertFalse(any(trends(rows, []).values()))

    def test_epic_sanitizes_rich_text_and_records_the_local_date(self):
        xml = b"""<feed><entry><title>&lt;p&gt;UE tools&lt;/p&gt;</title><published>Wed, 09 Dec 2026 21:35:00 GMT</published>
        <link href="https://www.unrealengine.com/news/tool"/></entry></feed><script>footer</script>"""
        row, = parse("Unreal Engine", xml, datetime(2026, 12, 11, tzinfo=HK))
        self.assertEqual(row["title"], "UE tools")
        self.assertEqual(row["at"][:10], "2026-12-10")
