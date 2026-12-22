from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

from ai_brief.brief import save
from ai_brief.render import bookmark_origin, render


class WebsiteTests(unittest.TestCase):
    def test_reject_credentials_and_non_service_urls(self):
        for value in ("http://not-secure.example", "https://name:pass@sync.example",
                      "https://sync.example/?token=no", "https://sync.example/session",
                      "javascript:alert(1)", "https://[", "https://example.test:bad"):
            self.assertEqual(bookmark_origin(value), "")

    def test_home_and_saved_share_an_origin_without_embedding_private_data(self):
        with TemporaryDirectory() as tmp, patch.dict("os.environ", {
            "BOOKMARK_SERVICE_URL": "https://sync.example/",
            "CLIENT_SECRET": "never-copy-this-secret"
        }):
            root = Path(tmp)
            site = root / "site"
            day = "2026-12-12"
            save(root / "editions" / (day + ".json"),
                 dict(date=day, updated=day + "T23:00:00+08:00", stories=[]))
            render(root, site)
            for file, selector in [("index.html", "#web-strip"), ("saved/index.html", "#websites")]:
                markup = (site / file).read_text(encoding="utf-8")
                page = BeautifulSoup(markup, "html.parser")
                self.assertTrue(page.select_one(selector).has_attr("hidden"))
                self.assertEqual(page.select_one("script[data-service]")["data-service"], "https://sync.example")
                self.assertEqual(page.select_one("script[data-endpoint]")["data-endpoint"], "https://sync.example")
                self.assertEqual(len(page.select("#web-editor")), 1)
                self.assertNotIn("never-copy-this-secret", markup)
            self.assertNotIn("bookmarks.js", (site / "issues" / day / "index.html").read_text(encoding="utf-8"))
            self.assertFalse((site / "bookmarks.json").exists())
            saved = BeautifulSoup((site / "saved/index.html").read_text(encoding="utf-8"), "html.parser")
            self.assertEqual(saved.select_one('meta[name="referrer"]')["content"], "no-referrer")
            self.assertTrue(saved.select_one("#web-library").has_attr("hidden"))
            self.assertIsNotNone(saved.select_one("#saved-sections"))
            self.assertFalse(saved.select_one("#web-trust input").has_attr("checked"))
            self.assertFalse(saved.select_one("#web-icons").has_attr("checked"))
            self.assertTrue(saved.select_one("#sync-consent [data-enable]").has_attr("disabled"))
            self.assertTrue(saved.select_one("#progress-sync [data-start-progress]").has_attr("hidden"))
            self.assertFalse((site / "reading-progress.json").exists())

    def test_static_reader_without_github_has_no_connection_or_cloud_controls(self):
        with TemporaryDirectory() as tmp, patch.dict("os.environ", {"BOOKMARK_SERVICE_URL": ""}):
            root = Path(tmp)
            site = root / "site"
            day = "2026-12-12"
            save(root / "editions" / (day + ".json"),
                 dict(date=day, updated=day + "T23:00:00+08:00", stories=[]))
            render(root, site)
            for path, selector in [("index.html", "#desk-open"), ("saved/index.html", "#library-controls"),
                                   ("following/index.html", "#my-week")]:
                page = BeautifulSoup((site / path).read_text(encoding="utf-8"), "html.parser")
                self.assertIsNotNone(page.select_one(selector))
                self.assertFalse(page.select("script[data-endpoint], #library-sync, #progress-sync, #web-strip"))
