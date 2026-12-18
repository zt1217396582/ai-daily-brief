import unittest
from datetime import datetime, timedelta
from ai_brief.discovery import trends
from ai_brief.pool import choose, incoming, watchlist
from ai_brief.dev_sources import subject, readme_section


class PoolTests(unittest.TestCase):
    def test_full_pool_and_short_visit(self):
        now=datetime.fromisoformat("2026-12-18T12:00:00+08:00")
        at=(now-timedelta(hours=19)).isoformat()
        old={str(i):dict(id=str(i),first=at,observed=at,name=f"a/r{i}",stars=i) for i in range(300)}
        data={**old,"42a":dict(id="42a",first=at,observed=at,name="x/tool",stars=102)}
        fixed=choose(data,old,now)
        self.assertEqual({r["id"] for r in fixed},set(old))
        extra=incoming(data,fixed,["x/Tool"])
        visits=watchlist([{"observations":fixed},{"observations":extra+extra}],now)
        self.assertEqual([r["name"] for r in visits if r.get("intake")],["x/tool"])
        self.assertFalse(watchlist([{"observations":extra}],now+timedelta(days=1)))

    def test_topics_and_nested_readme(self):
        for phrase in ["desktop-agent","stdio MCP","voice + screen agent"]:
            self.assertEqual(subject(dict(full_name="x/demo",topics=[phrase])),"ai")
        doc="## Download\n"+"a"*65+"\n## Quick start\n### No key\n~~~\n# comment\n"+"b"*60+"\n~~~\n## Costs\npaid"
        title, section=readme_section(doc)
        self.assertEqual(title,"Quick start")
        self.assertIn("b"*60,section)
        self.assertNotIn("paid",section)
        self.assertEqual(readme_section("## Install\n"+"a"*40)[0],"Install")
        self.assertEqual(readme_section("## Install\n## Other\n"+"a"*60)[0],None)

    def test_intervals_rename_and_identity(self):
        def at(day,hour,stars,key="1",name="x/a"):
            return dict(date=day,observations=[dict(observed=f"{day}T{hour}:00:00+08:00",id=key,name=name,stars=stars)])
        rows=[at("2026-12-10","04",100),at("2026-12-11","04",110),at("2026-12-11","08",120,name="x/new")]
        results=trends(rows,[])
        self.assertEqual(results["newcomer"][0]["name"],"x/new")
        self.assertEqual(results["acceleration"][0]["after"],2.5)
        self.assertAlmostEqual(results["acceleration"][0]["before"],10/24)
        self.assertEqual(results["rising"],[])
        self.assertEqual(trends([rows[0],at("2026-12-11","04",500,key="2")],[])["burst"],[])
        self.assertEqual(trends([rows[0],at("2026-12-11","04",104)],[])["newcomer"],[])

    def test_hold_a_week(self):
        now=datetime.fromisoformat("2026-12-14T13:00:00+08:00")
        old={"held":{"id":"held","first":(now-timedelta(days=6)).isoformat()}}
        new={str(i):dict(id=str(i),first=now.isoformat(),board=True) for i in range(310)}
        chosen=choose({**old,**new},old,now)
        self.assertEqual(len(chosen),300)
        self.assertIn("held",[r["id"] for r in chosen])
