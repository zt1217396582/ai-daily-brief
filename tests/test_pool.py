import unittest
from datetime import datetime, timedelta
from ai_brief.discovery import trends
from ai_brief.pool import choose, incoming, watchlist
from ai_brief.dev_sources import subject, readme_section, supplement_queue


class PoolTests(unittest.TestCase):
    def test_intraday_peak_survives_without_hindsight_or_duplicate_credit(self):
        from ai_brief.hot_projects import intraday_leaders, daily_leaders
        from ai_brief.discovery import series_by_id
        from ai_brief.developers import prepare_watch
        t=datetime.fromisoformat("2026-12-22T08:07:00+08:00")
        def batch(hours,stars,name):
            at=(t+timedelta(hours=hours)).isoformat()
            return dict(observed=at,observations=[dict(observed=at,stars=stars,id="1",name=name,topic="ai")])
        batches=[batch(-24,100,"owner/old"),batch(-20,300,"owner/new"),batch(0,340,"owner/new"),batch(4,345,"owner/new")]
        samples=series_by_id(batches)
        self.assertFalse(daily_leaders(samples,"2026-12-22"))
        hit=intraday_leaders(samples,batches+batches,"2026-12-22")["1"]
        self.assertEqual((hit["gain"], hit["count"], hit["rank"], hit["name"]), (240,1,1,"owner/new"))
        queue=prepare_watch(batches,t+timedelta(hours=5),[])
        self.assertEqual(queue[0]["board_check"]["end"],t.isoformat())

    def test_public_burst_queue_matches_public_intervals_and_checks_all_ten(self):
        from ai_brief.developers import prepare_watch, select
        from ai_brief.hot_projects import review_board
        from ai_brief.discovery import series_by_id
        t = datetime.fromisoformat("2026-12-22T12:07:00+08:00")
        def batch(at, extra):
            return dict(observations=[dict(id=str(i), name=f"team{i}/tool", topic="ai", signals=[],
                                            description="coding assistant", stars=200+extra*(100+i),
                                            observed=at.isoformat()) for i in range(14)])
        data = [batch(t-timedelta(hours=22),0), batch(t,1)]
        watch = prepare_watch(data,t,[])
        queue = supplement_queue(watch)
        ids = [str(i) for i in range(13,3,-1)]
        self.assertEqual([r['id'] for r in queue[:10]],ids)
        self.assertEqual([r["id"] for r in review_board(series_by_id(data),[],"2026-12-22",[])],ids)
        calls=[]
        selected=select(queue,lambda r:calls.append(r["id"]) or {"ok":True})
        self.assertEqual(set(calls),set(ids))
        self.assertEqual(len(calls),10)
        self.assertLessEqual(len(selected),10)

    def test_arxiv_official_atom_fallback_for_empty_feed(self):
        from unittest.mock import patch
        from ai_brief.observations import publisher_rows
        with patch("ai_brief.observations.fetch",side_effect=[b"empty",b"atom"]) as fetch, \
                patch("ai_brief.observations.source_rows",side_effect=[([],{"valid":0}),([1],{"valid":1})]):
            items, meta = publisher_rows(None,"arXiv cs.AI",None)
            self.assertEqual(items,[1])
            self.assertIn("Atom",meta["status"])
            self.assertEqual(fetch.call_args.args[1],"https://rss.arxiv.org/atom/cs.AI")

    def test_growth_includes_editorial_samples_and_does_not_look_ahead(self):
        from ai_brief.developers import prepare_watch
        now = datetime.fromisoformat("2026-12-19T04:49:00+08:00")
        def issue(delta,stars):
            at=now-timedelta(hours=delta)
            return dict(date=str(at.date()),cards=[],observations=[dict(id="9",name="org/tools",
                        observed=at.isoformat(),stars=stars)])
        watch=prepare_watch([issue(0,1300),issue(-1,4000)],now,[issue(24,800)])
        self.assertEqual(watch[0]["surge"]["gain"],500)
        self.assertEqual(supplement_queue(watch)[0]["id"],"9")

    def test_global_board_catches_older_repositories_without_replacing_young_pool(self):
        rows={str(i):dict(id=str(i),name=f"org/r{i}",topic="ai",stars=i,fresh={"position":i}) for i in range(60)}
        rows["99"]=dict(id="99",name="org/older",topic="ai",stars=11,global_boards={"weekly":15,"monthly":5})
        choices=incoming(rows,[],[r["name"] for r in rows.values()])
        self.assertIn("99",{r["id"] for r in choices})
        self.assertIn("99",{r["id"] for r in supplement_queue(choices)})

    def test_selection_review_separates_official_picks_guides_and_unmatched_urls(self):
        from ai_brief.diagnostics import selection_review
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        def batch(day,n):
            at=day+"T12:07:00+08:00"
            return dict(date=day,observations=[dict(id=str(i),name=f"team{i}/project",
                        observed=at,stars=n*i) for i in range(1,4)],
                        cards=[{"id":"2"}])
        issue=dict(date="2026-12-17",stories=[])
        link="https://example.org/code"
        post=dict(url=link,kind="publication",official=True,title="OpenCode",first="2026-12-17",
                  discussion=dict(url="https://news.ycombinator.com/item?id=123",points=110))
        with TemporaryDirectory() as root, patch("ai_brief.observations.recent",return_value=[post,post]):
            result=selection_review(Path(root),[issue],[batch("2026-12-17",100),batch("2026-12-18",200)],
                    [dict(latest=dict(id="3"))],[dict(url=link)],[dict(id="2"),dict(id="3")])
        self.assertEqual((result["selected"],result["guides"],result["comparable"]),(1,1,3))
        self.assertEqual([r["id"] for r in result["leaders"]],["3","2","1"])
        self.assertEqual((result["matched"],len(result["community"])),(1,1))
        self.assertEqual(result["gaps"]["extra"],1)
        self.assertEqual([r["id"] for r in result["gaps"]["briefs"]],["3"])

    def test_work_topics_rotate_and_can_reach_a_full_queue(self):
        from ai_brief.dev_sources import supplement_queue
        from ai_brief.pool import WORK_TOPICS, work_topic
        t = datetime.fromisoformat("2026-12-17T00:07:00+08:00")
        self.assertEqual({work_topic(t+timedelta(hours=4*i)) for i in range(12)}, set(WORK_TOPICS))
        self.assertEqual(work_topic(t), work_topic(t+timedelta(hours=3)))
        rows = [dict(id=str(i), name=f"x/fresh{i}", stars=200+i, topic="ai", fresh=dict(position=i)) for i in range(65)]
        rows.append(dict(id="t", name="x/small", stars=50, topic="ai", work_topic="speech-recognition"))
        overflow = incoming({r["id"]:r for r in rows}, [], [r["name"] for r in rows])
        self.assertIn("t", {r["id"] for r in overflow})
        queue = supplement_queue(rows)
        self.assertEqual(len(queue), 40)
        self.assertIn("t", {r["id"] for r in queue})

    def test_author_guides_without_a_conventional_quick_start(self):
        from ai_brief.dev_sources import linked_guide, video_link
        readme = "https://github.com/team/sample/blob/main/README.md"
        repo = dict(name="team/sample",homepage="https://sample.example")
        self.assertEqual(readme_section("## Get started\n"+"a"*60)[0],"Get started")
        self.assertEqual(linked_guide('<a href="https://sample.example/docs/install"><b>Install guide</b></a>',repo,readme)[0],
                         "https://sample.example/docs/install")
        self.assertEqual(linked_guide("[User guide](docs/setup.md)",repo,readme)[0],readme.replace("README","docs/setup"))
        self.assertEqual(linked_guide("<h2>What you need</h2>",repo,readme)[0],readme)
        for link in ["https://sample.example.other.org/docs","javascript:alert","//bad.test/install","https://sample.example/app.exe"]:
            self.assertFalse(linked_guide("[Get started]("+link+")",repo,readme))
        self.assertFalse(linked_guide("~~~\n[Docs](docs/x.md)\n~~~",repo,readme))
        self.assertFalse(video_link("https://vimeo.com.bad.org/test"))
        self.assertEqual(video_link("[Video](https://youtu.be/9abc)"),"https://youtu.be/9abc")

    def test_large_growth_and_hn_survive_full_queues_without_double_counting(self):
        from ai_brief.dev_sources import supplement_queue
        now=datetime.fromisoformat("2026-12-18T12:07:00+08:00")
        at=now.isoformat()
        old=(now-timedelta(days=1)).isoformat()
        noise=[dict(id=str(i),name=f"x/n{i}",stars=500+i,topic="ai",observed=at,
                    fresh={"position":i+1}) for i in range(60)]
        hot=dict(id="100",name="x/voice",topic="ai",stars=200,observed=at,
                 discussion=dict(points=596,comments=154,sampled=at))
        fast=dict(id="101",name="x/runner",topic="ai",stars=10500,observed=at)
        batches=[dict(observations=[dict(fast,stars=10000,observed=old)]),
                 dict(observations=[*noise,hot,fast])]
        queue=supplement_queue(watchlist(batches,now))
        self.assertEqual([r["id"] for r in queue[:2]],["101","100"])
        self.assertEqual(queue[0]["surge"]["gain"],500)
        self.assertEqual(len(set(r["id"] for r in queue)),40)
        self.assertIn("100",{r["id"] for r in incoming({r["id"]:r for r in [*noise,hot]},[],[r["name"] for r in [*noise,hot]])})
        self.assertFalse(any(r.get("surge") for r in watchlist(batches,now-timedelta(minutes=5))))
        self.assertEqual(subject(dict(full_name="x/blender-skills",description="Codex asset pipeline")),"graphics")

    def test_birth_windows_and_rate_limit(self):
        from ai_brief.pool import new_repositories
        from ai_brief.dev_discovery import recent_shelves
        import httpx
        now=datetime.fromisoformat("2026-12-18T14:00:00+08:00")
        entry=dict(full_name="x/tool",description="A screen agent",private=False,
                   created_at="2026-12-17T05:59:00Z",stargazers_count=123)
        def respond(req):
            if "stars:>=100" in req.url.params["q"]:
                return httpx.Response(429)
            return httpx.Response(200,json=dict(items=[entry,dict(entry,full_name="x/.github"),
                                                       dict(entry,full_name="x/b",fork=True)]))
        health={}
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            found=new_repositories(client,now,health)
        self.assertEqual(list(found),["x/tool"])
        self.assertEqual(found["x/tool"]["hours"],72)
        self.assertEqual(health["新建仓库 168h"],"HTTPStatusError")
        card=dict(created=entry["created_at"],observed=now.isoformat(),stars=123)
        self.assertEqual(list(recent_shelves(card,"2026-12-18")),["three","seven"])
        self.assertFalse(list(recent_shelves(card,"2026-12-19")))

    def test_different_maintainers(self):
        from ai_brief.dev_discovery import pairings
        def project(name):
            return dict(day="2026-12-18",latest=dict(name=name,example=dict(url="https://example.org"),
                        topics=["computer-use"],reading=dict(purpose="demo")))
        sample=[project("same/one"),project("Same/two")]
        self.assertFalse(pairings(sample,"2026-12-18"))
        self.assertEqual(len(pairings(sample+[project("other/three")],"2026-12-18")),1)

    def test_full_pool_and_short_visit(self):
        now=datetime.fromisoformat("2026-12-18T12:00:00+08:00")
        at=(now-timedelta(hours=19)).isoformat()
        old={str(i):dict(id=str(i),first=at,observed=at,name=f"a/r{i}",stars=i) for i in range(300)}
        old["0"]["topic"]=None  # Older pools contain uncategorized repositories.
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
        self.assertEqual(readme_section("## Install\npi install\n## Use\n"+"a"*40)[0],"Use")
        self.assertEqual(readme_section("## Build, Test & Install\n"+"a"*40)[0],"Build, Test & Install")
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
