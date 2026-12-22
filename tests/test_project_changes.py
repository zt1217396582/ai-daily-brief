from types import SimpleNamespace
from unittest import TestCase

from ai_brief.api import strict_schema
from ai_brief.developers import Reading
from ai_brief.project_changes import project_queue, reading_dates, release_change, release_excerpt, release_log, verified_release


class ProjectChangesTests(TestCase):
    def test_first_arrival_survives_repick_and_published_day_is_local(self):
        v = dict(kind="stable", tag="cli-1", at="2026-12-18T18:04:21Z",
                 url="https://github.com/team/name/releases/tag/cli-1",
                 highlights="Verify your download against the SHA256 sums.\nAdded local recording for Linux")
        notice = dict(v, received="2026-12-20T05:13:00+08:00")
        row, = release_log(dict(cards=[dict(day="2026-12-21", card={"versions":[v]})],
                                 releases=[notice, dict(notice,url="javascript:void(0)"),
                                           dict(notice,url="https://example.org/y",at="unknown")]))
        self.assertEqual(row["at"], notice["received"])
        self.assertEqual(row["published"][:10], "2026-12-19")
        self.assertEqual(row["quote"], "Added local recording for Linux")

    def test_change_must_be_grounded_in_this_release(self):
        text = "Added Windows support for the local viewer"
        v = dict(kind="stable", tag="desktop-2", highlights=text)
        result = SimpleNamespace(tag=v["tag"], evidence=text, change="新增 Windows 查看器支持", significant=True)
        self.assertTrue(verified_release(v, result)["major"])
        self.assertFalse(verified_release(dict(v, kind="preview"), result)["major"])
        self.assertIsNone(verified_release(dict(v, tag="cli-2"), result))
        result.change += "，速度翻倍至 100 FPS"
        self.assertIsNone(verified_release(v, result))
        self.assertEqual(release_excerpt("<!-- ignore -->\n* " + text + " by @someone in https://example.org"), text)
        schema = strict_schema(Reading)
        for item in [schema, *schema.get("$defs", {}).values()]:
            self.assertEqual(set(item["required"]), set(item["properties"]))

    def test_component_pairs_and_unselected_releases(self):
        repo = "32"
        v1 = dict(kind="stable", tag="desktop-1", at="2026-12-05", url="https://github.com/x/y/releases/tag/1")
        v2 = dict(v1, tag="desktop-2", at="2026-12-06", url="https://github.com/x/y/releases/tag/2")
        cli = dict(v1, tag="cli-9")
        self.assertEqual(release_change(v2, [cli, v1])["before"], "desktop-1")
        self.assertFalse(release_change(v2, [cli])["before"])
        old = dict(id=repo, name="old/example", versions=[v1])
        rename = dict(old, name="new/example", versions=[v2], developments=[release_change(v2, [v1])])
        rows = [dict(date="2026-12-05", cards=[old], observations=[dict(id=repo, stars=1, observed="2026-12-05")]),
                dict(date="2026-12-07", cards=[], release_notices=[dict(v2, id=repo)]),
                dict(date="2026-12-08", cards=[rename], observations=[dict(id=repo, stars=8, observed="2026-12-08")])]
        group, = project_queue(rows[::-1], [dict(latest=rename)])
        self.assertEqual(group["card"]["name"], "new/example")
        self.assertEqual([e["level"] for e in group["events"]], ["heat", "update", "new"])
        self.assertEqual(group["events"][1]["day"], "2026-12-07")
        self.assertEqual(group["events"][0]["heat"]["gain"], 7)
        changes = reading_dates(rows[::-1], [dict(latest=rename)])
        self.assertEqual(changes[repo], "2026-12-07T00:00:00+08:00")
        self.assertEqual(rename["read_at"], changes[repo])
        self.assertNotEqual(old["read_at"], rename["read_at"])
        # A later heat-only appearance must not reset the reader's progress.
        again = dict(rename, developments=[])
        rows.append(dict(date="2026-12-14", cards=[again]))
        self.assertFalse(reading_dates(rows, [dict(latest=again)]))
        self.assertEqual(again["read_at"], rename["read_at"])
