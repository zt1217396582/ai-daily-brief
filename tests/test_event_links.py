from datetime import date,datetime
from pathlib import Path
from unittest import TestCase

from ai_brief.brief import read
from ai_brief.archive import index_editions
from ai_brief.event_links import attach,event_key,links_for,signature
from ai_brief.ranking import score,signals
from ai_brief.sources import ArticleRejected,inspect_article,HK
from ai_brief.supplements import merge_issues

ROOT=Path(__file__).resolve().parents[1]
DAY=date(2026,12,14)


class EventTests(TestCase):
    def test_actions_not_vendor_or_version_alone(self):
        key=event_key("DeepSeek 发布 V4.1-Flash-1214",DAY)
        self.assertTrue(key)
        self.assertEqual(key,event_key("DeepSeek-v4.1-Flash-1214",DAY))
        for text in ["DeepSeek v4.1 Flash 1017","vLLM 实测 DeepSeek V4.1 Flash 1214",
                     "DeepSeek V4.1 Flash 1214 after an hour of use",
                     "某平台接入 DeepSeek V4.1 Flash 1214","DeepSeek 调整价格",
                     "传闻 DeepSeek 发布 V4.1 Flash 1214"]:
            self.assertNotEqual(key,event_key(text,DAY))
        self.assertNotEqual(key,event_key("DeepSeek-v4.1-Flash-1214",date(2026,12,15)))
        self.assertFalse(event_key("GitHub Copilot 正式上线 GPT-6.3 Astra",DAY))

    def test_window_aliases_use_only_the_available_snapshot(self):
        issue=read(ROOT/"editions/2026-12-14.json")
        story=issue["stories"][1]
        snap=read(ROOT/"observations/2026-12-15/0007.json")
        threads,official=links_for(story["title"],DAY,story["sources"],snap["items"])
        self.assertEqual([(t["points"],t["comments"]) for t in threads],[(894,455)])
        self.assertTrue(any("api-docs.deepseek.com" in r["url"] for r in official))
        signals_at_open=signals(ROOT,DAY,"2026-12-15T00:17:00+08:00")
        result=score(story["sources"],story["title"],DAY,signals_at_open,discussion_ids=[threads[0]["id"]])
        self.assertEqual(result["signals"]["hn"]["points"],894)
        self.assertGreater(result["dimensions"]["社区"],.9)
        self.assertIsNone(result["dimensions"]["传播"])
        merge_issues(ROOT,[issue])
        index_editions([issue])
        attach(ROOT,[issue])
        self.assertEqual(story["count"],0)
        self.assertIn("vLLM",story["context"]["related"][0]["title"])
        self.assertIsNone(issue["stories"][-1]["context"]["thread"])
        self.assertTrue(any(m["label"]=="模型页" for m in story["context"]["materials"]))

    def test_release_sections_do_not_mix_versions(self):
        doc=('<h2 id="date-2026-12-14">Date: 2026-12-14</h2><h3>Flash update</h3><p>'+
             "A release of our model. "*20+'</p><h2 id="date-2026-10-17">Date: 2026-10-17</h2><h3>older</h3>')
        url="https://api-docs.deepseek.com/updates/"
        row=inspect_article(doc,url,DAY)
        self.assertEqual(row["published"],str(DAY))
        self.assertNotIn("older",row["body"])
        with self.assertRaises(ArticleRejected):
            inspect_article(doc,url+"#date-2026-10-17",DAY)
        with self.assertRaises(ArticleRejected):
            inspect_article(doc.replace("Flash update","Flash update</h3><h3>Another"),url,DAY)
