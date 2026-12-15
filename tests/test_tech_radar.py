from datetime import date
from unittest import TestCase

from ai_brief.tech_radar import week, trial, lane


END = date(2026, 12, 15)


def sample(day, stars, hour=10):
    return {"observed": f"2026-12-{day}T{hour:02d}:00:00+08:00", "stars": stars}


class TechRadarTests(TestCase):
    def test_daily_closing_sample_uses_hong_kong_and_velocity(self):
        rows=[sample(14,120), sample(14,118,8), sample(15,135,18),
              {"observed":"2026-12-12T23:00:00Z","stars":110}]
        track = week(rows, END)
        self.assertEqual(track["count"],3)
        self.assertEqual(track["label"],"增长加快")
        self.assertEqual(track["points"][-1]["minutes"],32*60)
        self.assertEqual(track["points"][-1]["gain"],15)
        rows[-1]["stars"]=100
        self.assertEqual(week(rows, END)["label"],"连续增长")

    def test_outages_and_uncomparable_intervals(self):
        for rows in ([sample(13,20),sample(15,200)],
                     [sample(14,20,1),sample(15,120,23)], []):
            track=week(rows, END)
            self.assertEqual(track["segments"],[])
            self.assertEqual(track["label"],"观察不足")
        self.assertEqual(week([sample(12,1),sample(13,9),sample(14,50)], END)["streak"],0)

    def test_preview_and_archive_do_not_receive_stable_recommendation(self):
        card={**sample(15,90), "name":"org/test", "topic":"ai",
              "reading":{"purpose":"给编程助手使用", "first_step":"从示例开始"},
              "versions":[dict(at=sample(14,1)["observed"],kind="preview")],
              "example":{"url":"https://example.com/demo"}}
        self.assertEqual(lane(card),"coding")
        self.assertEqual(lane({**card,"topic":"graphics"}),"graphics")
        self.assertEqual(trial(card,END)["verdict"],"先观察")
        self.assertEqual(trial(card,date(2026,12,22))["verdict"],"先看更新")
        card["reading"]["purpose"]="将不同环境的密钥和配置集中管理，关联代码仓库"
        self.assertEqual(lane(card),"infra")
