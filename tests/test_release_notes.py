import unittest
from datetime import datetime

from ai_brief.observations import classify, source_rows, merge


class ReleaseNotes(unittest.TestCase):
    now = datetime.fromisoformat("2026-12-21T12:07:00+08:00")

    def test_dates_and_independent_entries_on_one_page(self):
        raw = b"## December, 2026\n### Dec 15\nFeature\n\nFirst addition\n### Dec 15\nUpdate\n\nSecond item\n### Dec 23\nFeature\n\nFuture"
        items, _ = source_rows("OpenAI API", raw, self.now)
        self.assertEqual(len(merge(items+items, [], self.now)), 2)
        self.assertTrue(all(r["at"]=="2026-12-15" and r["date_only"] for r in items))

    def test_log_parsers_and_unknown_official_products(self):
        for name, raw in [("Gemini API", b"## December 16, 2026 {#id}\n*   **New feature**"),
                          ("Perplexity API", b"**New tool**\n\nAs of December 16, 2026, activate it")]:
            items, _ = source_rows(name, raw, self.now)
            self.assertEqual(items[0]["at"], "2026-12-16")
        row = dict(title="Foo: text-to-speech in the browser", topics=[], official=True, kind="publication")
        self.assertEqual(classify(row)["topics"], ["AI 工程"])
        self.assertFalse(classify(dict(row, topics=[], official=False))["topics"])
        self.assertFalse(source_rows("Codex CLI",b'{"draft":true}', self.now)[0])
