from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from datetime import datetime, timedelta
from ai_brief import observations as obs


class Observations(TestCase):
    now = datetime.fromisoformat('2026-12-14T00:07:00+08:00')
    rss = b"""<rss><channel><item><title>New AI model</title><link>https://github.blog/changelog/item/</link>
    <pubDate>Sat, 12 Dec 2026 20:15:00 GMT</pubDate></item></channel></rss>"""

    def test_news_and_collection_have_separate_clocks(self):
        from ops.morning import editorial_jobs,NEWS_SLOTS,COLLECT_SLOTS,HK
        self.assertEqual(len(COLLECT_SLOTS),6)
        self.assertFalse(set(NEWS_SLOTS)&set(COLLECT_SLOTS))
        self.assertEqual(editorial_jobs(self.now,self.now),{"observe.yml":{}})
        for slot in NEWS_SLOTS:
            t=datetime.combine(self.now.date(),slot,HK)
            self.assertEqual(editorial_jobs(t,t),{"daily.yml":{"date":"2026-12-13"}})
        self.assertIn("daily.yml",editorial_jobs(self.now,self.now+timedelta(minutes=15)))

    def test_clock(self):
        self.assertEqual(obs.slot(self.now), self.now)
        self.assertEqual(obs.slot(self.now-timedelta(seconds=1)), self.now-timedelta(hours=4))

    def test_social_not_official_and_idempotence(self):
        (item,), status = obs.source_rows("GitHub Changelog", self.rss, self.now)
        self.assertTrue(item["official"])
        self.assertEqual(item["at"][:10], "2026-12-13")
        post = dict(item, sources=["HN best"], at=self.now.isoformat(), kind="discussion",
                    discussion={"points":8}, official=False)
        with TemporaryDirectory() as tmp, patch.object(obs,"collect",return_value=([post,item],
                {"broken":{"status":"HTTP 403"},"good":status})) as get:
            a = obs.generate(Path(tmp),self.now)
            self.assertEqual(a,obs.generate(Path(tmp),self.now+timedelta(hours=2)))
            self.assertEqual(get.call_count,1)
            self.assertEqual(obs.health(Path(tmp))["valid"],1)
            (merged,) = a["items"]
            self.assertEqual(merged["at"],item["at"])
            self.assertEqual(merged["discussion"]["posted"],post["at"])
            self.assertEqual(len(merged["sources"]),2)

    def test_foreign_host(self):
        (item,), _ = obs.source_rows("GitHub Changelog",self.rss.replace(b"github.blog",b"other.org"),self.now)
        self.assertFalse(item["official"])
