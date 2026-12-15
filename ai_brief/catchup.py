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
            rows.append(dict(key=key,day=day,title=story["title"],summary=summary,
                impact=note.get("impact") or ("" if note.get("clarifies_original") else story.get("impact","")),
                chain=chain,score=story.get("current_heat",story.get("heat",{})).get("value",50),
                topic=story["topic"],visual=story.get("visual"),photo=story.get("photo"),
                at=story.get("added") or issue["updated"], added=bool(story.get("added"))))
    return rows


def publish(output,env,editions):
    rows=catalog(editions)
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
        base="../",queue=rows,last=last,contains_reading=True),encoding="utf8")
