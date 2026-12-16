from unittest import TestCase

from ai_brief.dev_discovery import gems
from ai_brief.trials import release_profile


class DiscoverySignalTests(TestCase):
    day = "2026-12-16"

    def test_need_two_intervals_material_license_and_fresh_sample(self):
        card = dict(id="a",name="sample/x",reading={"purpose":"A"},example={"url":"https://example.org"},license="MIT")
        project = dict(day=self.day,latest=card)
        samples = [dict(name=card["name"],day=day,stars=n,observed=day+f"T{hour}:00:00+08:00")
                   for day,hour,n in [("2026-12-15",15,9),(self.day,"08",13),(self.day,"16",16)]]
        self.assertIn("a",gems([project],{"a":samples},self.day))
        self.assertFalse(gems([project],{"a":samples},"2026-12-17"))
        self.assertFalse(gems([project],{"a":samples[::2]},self.day))
        card["license"]="NOASSERTION"
        self.assertFalse(gems([project],{"a":samples},self.day))

    def test_repeated_release_is_one_and_preview_separate(self):
        stable = dict(url="https://example.org/v1",kind="stable",at="2026-12-15T18:00:00Z")
        project = dict(day=self.day, latest={"versions":[stable]}, cards=[], releases=[stable,
                       dict(stable,kind="preview",url="https://example.org/v2")])
        result = release_profile(project,self.day)
        self.assertEqual((len(result["recent"]),len(result["preview"])),(1,1))
        self.assertEqual(result["recent"][0]["day"],self.day)
