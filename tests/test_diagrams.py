from pathlib import Path
from tempfile import TemporaryDirectory
import json
from unittest import TestCase
from xml.etree import ElementTree as ET

from ai_brief import diagrams


class ChartTests(TestCase):
    def test_current_tables_and_nonadditive_percentages(self):
        data=json.loads((diagrams.ART/"charts.json").read_text(encoding="utf8"))
        for spec in data.values():
            if spec["type"]!="bars":
                continue
            svg,_,alt=diagrams.bars(spec)
            self.assertNotIn("script",svg)
            if spec.get("metric")=="未命中率":
                self.assertIn("约 70%",alt)
                self.assertIn("18.4%",alt)
                self.assertNotIn("受访者占比",svg)
                self.assertIn('width="255.50"',svg)  # 70% of the fixed 365px range
            elif spec["unit"]=="%":
                self.assertEqual(len(spec["rows"]),7)
                self.assertIn("2.8%",alt)
                self.assertIn("100%",spec["caption"])
            else:
                values=[v for name,v in spec["rows"]]
                self.assertEqual(values,[3409.63,4738.41,5988.60,6604.65])
                self.assertEqual(round(100*(values[-1]/values[0]-1),1),93.7)
            with self.assertRaises(ValueError):
                diagrams.bars(dict(spec,baseline=1))
            with self.assertRaises(ValueError):
                diagrams.bars(dict(spec,rows=[["bad",float("nan")],["n",1]]))

    def test_pulse_excerpts_keep_qualifiers(self):
        from ai_brief.render import pulse_line
        self.assertEqual(pulse_line("Freefall 用于存储备份。", "other/Freefall"), "Freefall 用于存储备份")
        self.assertEqual(pulse_line("Freefall 现在专用于备份数据。", "walidboulanouar/Freefall"),
                         "Freefall 现在专用于备份数据")
        self.assertEqual(pulse_line("Example 用于在本机试用模型，仅适用于 Linux。第二句。", "org/Example"),
                         "在本机试用模型，仅适用于 Linux")

    def test_trend_timing_and_fallback(self):
        series=[{"observed":f"2026-12-15T{h:02d}:00:00+08:00","stars":n} for h,n in ((0,4),(1,5),(4,18))]
        story=dict(share_path="x/",heat=dict(signals=dict(url="https://example.com/",series=series,unit="星")))
        with TemporaryDirectory() as folder:
            output=Path(folder)
            chart=diagrams.trend(output,story)
            drawing=ET.parse(output/chart["path"])
            line=drawing.find(".//{*}polyline")
            self.assertEqual(line.attrib["points"].split()[1].split(",")[0],"248")
            series[0]["observed"]=series[1]["observed"]
            self.assertIsNone(diagrams.trend(output,story))
            issue=dict(stories=[dict(story,visual={"kind":"illustration"})])
            diagrams.attach(output,[issue],issue,{},output/"no-chart.json")
            self.assertEqual(issue["stories"][0]["visual"]["kind"],"illustration")
