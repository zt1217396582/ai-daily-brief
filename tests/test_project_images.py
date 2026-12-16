import unittest
from unittest.mock import patch

from ai_brief import project_images, visuals
from ai_brief.visual_candidates import readme


class ProjectImages(unittest.TestCase):
    card = {"id":"42", "name":"owner/tool", "readme":"https://github.com/owner/tool/blob/main/README.md"}
    raw = "https://raw.githubusercontent.com/owner/tool/main/"

    def test_readme_root_relative_and_multiline_screenshots_beat_logos(self):
        doc = """![logo](assets/logo.png) ![architecture](docs/diagram.png)
            ![stars](https://img.shields.io/star.png)
            <img alt="a dashboard preview" width="600"
                 src="/img/live.png"><img src="/img/live.png">"""
        result = readme(doc, self.raw+"docs/README.md")
        self.assertEqual([c["url"] for c in result["visual_candidates"]],
                         [self.raw+"img/live.png", self.raw+"docs/docs/diagram.png"])
        item = project_images.preview({**self.card, **result}, {})
        self.assertEqual(item["url"], self.raw+"img/live.png")
        self.assertEqual(item["source"], self.card["readme"])
        self.assertNotIn("a dashboard", str(item))

    def test_only_trusted_candidates_or_a_matching_editorial_entry_are_shown(self):
        def candidate(url):
            card = dict(self.card, visual_candidates=[dict(role="preview", url=url)])
            return project_images.preview(card, {})
        for url in ("https://external.example/demo.png", "https://raw.githubusercontent.com/owner/tool2/main/demo.png",
                    self.raw+"screenshot.svg", self.raw+"../logo.png", self.raw+"logo.png",
                    self.raw+"demo.png?secret=t", "data:image/png;base64,xxx", "javascript:alert(1)"):
            self.assertIsNone(candidate(url), url)
        self.assertIsNotNone(candidate(self.raw+"terminal.webp"))
        index = project_images.load_index()
        for key, record in index.items():
            self.assertIsNotNone(project_images.preview({"id":key,"name":record["repo"]}, index), key)
            self.assertIsNone(project_images.preview({"id":key,"name":"other/tool"}, index))

    def test_same_project_can_reuse_a_verified_preview_without_generic_fallback(self):
        old = dict(self.card, **readme("![demo](./screenshots/demo.png)", self.card["readme"]))
        current = dict(self.card)
        unrelated = dict(self.card,id="43",name="other/tool")
        with patch.object(project_images, "load_index", return_value={}):
            visuals.projects([{"cards":[current,unrelated]},{"cards":[old]}], {}, {})
        self.assertEqual(current["project_photo"], old["project_photo"])
        self.assertNotIn("project_photo", unrelated)
        self.assertNotIn("visual", unrelated)
        self.assertEqual(current["project_photo"]["url"],self.raw+"screenshots/demo.png")
