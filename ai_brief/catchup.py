"""A portable reading queue. All personal state lives in the reader's browser."""
from datetime import date, timedelta


def catalog(editions):
    last=date.fromisoformat(editions[0]["date"])
    rows=[]
    for issue in editions:
        if issue.get("provisional") and not issue.get("stories"):
            continue
        day=issue["date"]
        if date.fromisoformat(day)<last-timedelta(days=29):
            continue
        for story in issue["stories"]:
            note=story.get("correction") or {}
            key=story["share_path"]
            timeline=story.get("timeline") or []
            chain=timeline[0]["path"] if timeline else key
            summary=note["text"] if note.get("clarifies_original") else story["summary"]
            growth=story.get("current_heat",story.get("heat",{})).get("dimensions",{}).get("增长")
            rows.append(dict(key=key,proof=story.get("proof_count"),day=day,title=story["title"],summary=summary,
                growth=100*growth if growth is not None else "",milestone=story.get("milestone"),
                impact=note.get("impact") or ("" if note.get("clarifies_original") else story.get("impact","")),
                tracks=story.get("tracks", []),chain=chain,score=story.get("current_heat",story.get("heat",{})).get("value",50),
                topic=story["topic"],visual=story.get("visual"),photo=story.get("photo"),
                at=story.get("added") or issue["updated"], added=bool(story.get("added"))))
    return rows


def publish(output,env,editions,developer_editions=(),projects=()):
    from .personal import INTERESTS, interests, project_growth
    from .use_cases import story_profile, project_profile, JOBS
    from .project_changes import project_queue
    changes = project_queue(developer_editions, projects)
    env.globals["project_last"] = max((e["date"] for e in developer_editions), default="")
    env.globals["project_digest"] = [[r["card"]["id"], e["day"], e["at"], e["level"]]
                                     for r in changes for e in r["events"]]
    rows=catalog(editions)
    for r in rows:
        r.update(story_profile(r["title"], r["summary"], r["impact"]))
        r["interests"]=interests(" ".join((r["title"],r["summary"],r["impact"])))
    for r in changes:
        c=r["card"]
        r.update(project_profile(c))
        r["growth"]=project_growth(c)
        r["focus"] = interests(c["reading"]["purpose"],c["topic"])
        r["interests"]=interests(" ".join([c["name"],*c.get("topics",[]),c.get("description",""),
                                            c["reading"]["purpose"]]),c["topic"])
    folder=output/"catchup"
    folder.mkdir(exist_ok=True)
    last=editions[0]["date"]
    # Keep the initial card as compact as its personalized version, even on slow networks.
    cutoff=(date.fromisoformat(last)-timedelta(days=6)).isoformat()
    recent=[r for r in rows if r["day"]>=cutoff]
    focus=recent or rows
    env.globals["catch_totals"]=dict(days=7 if recent else 30, count=len(focus),
                                      groups=len({r["chain"] for r in focus}))
    env.globals["read_queue"]=[{k:r[k] for k in ("key","day","chain","at","added")} for r in rows]
    (folder/"index.html").write_text(env.get_template("catchup.html").render(
        base="../",job_names={k:v[0] for k,v in JOBS.items()},interest_names={k:v[0] for k,v in INTERESTS.items()},queue=rows,last=last,projects_queue=changes,contains_reading=True),encoding="utf8")
