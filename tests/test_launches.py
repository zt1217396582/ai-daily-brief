import unittest

from ai_brief.launches import publisher_launches, add_launches


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.item = dict(official=True, kind="publication", url="https://www.anthropic.com/launch",
                         title="Introducing Claude Opus 5.6", at="2026-12-21", first="2026-12-22T04:07:00+08:00",
                         topics=["模型与产品"], sources=["Anthropic"],
                         discussion=dict(url="https://news.ycombinator.com/item?id=42", points=125))

    def test_arrival_and_article_dates_are_separate(self):
        alert, = publisher_launches([self.item])
        self.assertEqual((alert["day"],alert["publishedDay"]), ("2026-12-22","2026-12-21"))
        self.assertNotIn("proof", alert)
        self.assertEqual(alert["channels"], [])
        rows = {"already":dict(kind="报道",original=self.item["url"]+"/",proof=1)}
        add_launches(rows,[alert],lambda *a: [])
        self.assertEqual(len(rows),1)

    def test_untrusted_or_undated_never_leads(self):
        for changes in (dict(at=""), dict(official=False), dict(at="2026-12-01"),dict(discussion={}),
                        dict(url="https://anthropic.com.example.com/mirror"),dict(title="A review of Claude Opus 5.6")):
            self.assertFalse(list(publisher_launches([dict(self.item, **changes)])))

    def test_platforms_match_version_and_distinct_hosts(self):
        start = dict(self.item, discussion={})
        a = dict(start,url="https://aws.amazon.com/post",title="Claude Opus 5.6 on AWS", sources=["AWS"])
        b = dict(a,url="https://github.blog/copilot",title="Claude Opus 5.6 in Copilot",sources=["GitHub"])
        self.assertFalse(list(publisher_launches([start,a,a,dict(b,title="Claude Opus 5.5 in Copilot")])))
        alert, = publisher_launches([start,a,b])
        self.assertEqual(len(alert["channels"]),2)
        rows = {}
        add_launches(rows,[alert],lambda text: ["coding"] if "Copilot" in text else [])
        self.assertEqual(next(iter(rows.values()))["topics"],["coding","models"])
