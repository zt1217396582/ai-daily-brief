import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ai_brief import visuals


class VisualsTests(unittest.TestCase):
    def test_twelve_responsive_sets_and_no_invented_assets(self):
        with TemporaryDirectory() as tmp:
            output=Path(tmp)
            library=visuals.install(output)
            self.assertEqual(len(library),12)
            for media in library.values():
                for role,limit in (("thumb",15000),("medium",44000),("path",190000)):
                    self.assertLessEqual((output/media[role]).stat().st_size,limit)
            self.assertIsNone(visuals.export(output,"../invalid"))

    def test_missing_art_and_changed_front_order(self):
        with TemporaryDirectory() as tmp:
            a={"title":"并行工具调用","topic":"products","summary":"大模型","share_path":"a"}
            b={"title":"RTX 显卡","topic":"industry","summary":"芯片","share_path":"b"}
            issue={"stories":[a,b]}
            front={"stories":[dict(b),dict(a)]}
            gallery=visuals.assign([issue],front,{k:{"theme":k} for k in visuals.TOPICS})
            self.assertEqual(list(gallery),["a","b"])
            self.assertEqual(issue["stories"][0]["visual"]["theme"],"agents")
            self.assertEqual(front["stories"][0]["visual"]["theme"],"chip")
            self.assertEqual(visuals.assign([issue],front,{}),{})
            self.assertFalse(front["stories"][0]["visual"])
            with patch.object(visuals,"export",side_effect=OSError), self.assertLogs(visuals.LOG,level="WARNING"):
                self.assertEqual(visuals.install(Path(tmp)),{})

    def test_only_reviewed_assets_and_escaped_project_labels(self):
        import json
        import xml.etree.ElementTree as ET
        with TemporaryDirectory() as tmp:
            output=Path(tmp)
            self.assertEqual(len(visuals.reviewed(output)),7)
            self.assertIn("Thesys Inc.", (output/"media/project-credits.txt").read_text(encoding="utf8"))
            row=json.loads((visuals.ART/"approved.json").read_text(encoding="utf8"))[0]
            (output/"approved.json").write_text(json.dumps([dict(row,rights="")]),encoding="utf8")
            self.assertFalse(visuals.reviewed(output,output))
            c=dict(id="6789",name="org/<script>",reading={"entry":"basic"},
                   example={"url":"https://github.com/org/test","entries":["../bad",'<image>','basic','_index']})
            v=visuals.example(output,c)
            self.assertIn("basic",v["alt"])
            self.assertNotIn("bad",v["alt"])
            tree=ET.parse(output/v["path"])
            self.assertFalse(any(e.tag.endswith("script") for e in tree.iter()))
            c["example"]["entries"]=[]
            self.assertIsNone(visuals.example(output,c))

class SourceReviewTests(unittest.TestCase):
    def test_candidate_is_not_permission_or_an_image_download(self):
        from bs4 import BeautifulSoup
        from ai_brief.visual_candidates import article,readme
        base="https://example.com/blog/"
        soup=BeautifulSoup('<link rel="license" href="/legal/"><meta property="og:image" content="/pic.jpg?secret=1">'
                           '<article><img src="/pic.jpg"><img src="javascript:ignored"><img src="/badge.png"></article>',"html.parser")
        self.assertEqual(article(soup,soup.article,base),{"visual_candidates":[
            dict(url="https://example.com/pic.jpg",review="pending",license_hint="https://example.com/legal/")]})
        self.assertEqual(readme('![instructions](demo.png) <img src="https://user:pass@evil.example/private.png">',base),
                         {"visual_candidates":[dict(url=base+"demo.png",review="pending")]})

    def test_cover_can_follow_new_live_lead_without_mutating_archive(self):
        a={"title":"并行工具调用","topic":"products","summary":"大模型","share_path":"a"}
        b={"title":"RTX 显卡","topic":"industry","summary":"芯片","share_path":"b"}
        issue={"stories":[a,b]}
        front={"stories":[dict(b),dict(a)]}
        lib={k:{"theme":k} for k in visuals.TOPICS}
        visuals.assign([issue],front,lib)
        front["stories"][0]["visual"]={"kind":"chart"}
        visuals.covers([issue],front,lib)
        self.assertNotEqual(front["mast_art"],issue["mast_art"])
        self.assertEqual(front["mast_art"]["theme"],"chip")
        self.assertEqual(issue["stories"][0]["share_path"],"a")
