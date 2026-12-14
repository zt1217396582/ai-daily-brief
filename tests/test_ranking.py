import unittest
from datetime import date
from ai_brief.ranking import score,percentile,identity,WEIGHTS


class PublicRanking(unittest.TestCase):
    def test_neutral_when_unobserved(self):
        self.assertEqual(sum(WEIGHTS.values()),100)
        self.assertIsNone(percentile(1,[1,1,1]))
        self.assertEqual(percentile(2,[1,2,3]),.5)
        result=score([],"事项",date.today(),{})
        self.assertEqual(result["value"],50)
        self.assertEqual(len(result["missing"]),5)

    def test_mirrors_and_discussion_do_not_become_reporting(self):
        url="https://news.example/item"
        ref=dict(url=url,kind="primary")
        repost=dict(url="https://news2.example/post",kind="syndicated")
        def check(refs,evidence={}):
            return score(refs,"SDK 发布",date.today(),evidence)
        initial=check([ref])
        self.assertEqual(initial,check([ref,repost,ref]))
        evidence={identity(url):dict(community=.9,hn=dict(points=300,comments=10))}
        got=check([ref],evidence)
        self.assertGreater(got["value"],initial["value"])
        self.assertEqual(got["badge"],"原始发布")
        self.assertIn("增长",got["missing"])
