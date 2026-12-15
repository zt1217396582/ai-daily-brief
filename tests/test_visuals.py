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
