"""Merge immutable official notices and append-only verified follow-ups without renumbering stories."""
from datetime import date,datetime,timedelta
from pathlib import Path
from .brief import read,save,ranked_events,source_record,get_article,previous_coverage
from .api import NewsAPI
from .desk import entry,event_links,leads
from .observations import identity, snapshots
from .sources import HK, read_source


def within(row):
    if row['kind'] not in ('publication','announcement') or len(row['at'])<=10:
        return False
    elapsed = datetime.fromisoformat(row['first']) - datetime.fromisoformat(row['at'])
    return timedelta()<=elapsed<=timedelta(hours=48)


def notices(root, now):
    """One small public bulletin per collection slot. Immutable even if a feed later drops a title."""
    snap = next(snapshots(root),None)
    if not snap:
        return
    file = root/"bulletins"/(snap["slot"][:10]+"-"+snap["slot"][11:13]+".json")
    if file.exists():
        return
    rows = [row for row in snap['items'] if row['official'] and within(row) and row['topics']
            and datetime.fromisoformat(row['at'])>=now-timedelta(hours=48)]
    known = {r['id'] for f in (root/"bulletins").glob("*.json") if f.name[:10]>=str(now.date()-timedelta(days=3))
             for r in read(f)}
    new = [{k:r[k] for k in ('id','url','at','first','title','sources','kind','topics')} for r in rows if r['id'] not in known]
    if new:
        save(file,new)


def merge_issues(root,issues):
    by_day = {issue["date"]:issue for issue in issues}
    for issue in issues:
        issue["notices"] = []
        issue["additions"] = []
        path = root/"supplements"/(issue["date"]+".json")
        if path.exists():
            extra = read(path)
            issue["supplement"] = extra
            for story in extra["stories"]:
                issue["stories"].append(story)
                issue["additions"].append(dict(title=story['title'],anchor=f"story-{len(issue['stories'])}",
                                               at=story["added"]))
        evidence = root / "evidence" / (issue["date"] + ".json")
        if evidence.exists():
            issue["evidence"] = read(evidence)
            by_url = {s["source"]["url"]: s for s in issue["stories"]}
            for result in issue["evidence"]["items"]:
                story = by_url.get(result["original"])
                if story is None:
                    continue
                new = result["ref"]
                refs = story.setdefault("sources", [])
                found = [r for r in [story["source"], *refs] if r["url"] == new["url"]]
                if not found and new.get("title"):
                    found = [dict(new, added_at=result["checked_at"])]
                    refs.extend(found)
                for ref in found:
                    ref["review"] = dict(kind=new["kind"], method=result.get("method"), publisher=result["publisher"], basis=result["basis"],
                                         reporting_quote=new.get("reporting_quote", ""),
                                         checked=result["checked_at"][:10], checked_at=result["checked_at"])
                if found:
                    story["evidence_at"] = max(story.get("evidence_at",""), result["checked_at"])
    used = {k:event_links(issue['stories']) for k, issue in by_day.items()}
    for f in sorted((root/"bulletins").glob("*.json")):
        for item in read(f):
            key = item["at"][:10]
            if key not in by_day:
                continue
            if item['id'] in used[key]:
                for story in by_day[key]["stories"]:
                    if item["id"] in event_links([story]):
                        story.setdefault("notice_aliases",[]).append(item["id"])
                        break
                continue
            issue = by_day[key]
            used[key].add(item['id'])
            issue["notices"].append(item)
            if item["first"]>issue["updated"]:
                issue["additions"].append(dict(title=item['title'],anchor="notice-"+item['id'],at=item['first']))
    for issue in issues:
        issue["notices"].sort(key=lambda i:i["at"],reverse=True)
        issue["additions"].sort(key=lambda i:i["at"],reverse=True)
        issue["latest_update"]=max([issue["updated"],*(r["at"] for r in issue["additions"])],
                                   key=datetime.fromisoformat)


def analyze(root, now, *, factory=NewsAPI, loader=read_source):
    """Limited batch of late evidence. Never run on a publish-only path."""
    remaining = 4
    # On the third morning, finish candidates observed within 48h after yesterday's last analysis.
    for offset in (1,2,3):
        day = now.date()-timedelta(days=offset)
        path = root/"editions"/f"{day}.json"
        if not path.exists() or not remaining:
            continue
        original = read(path)
        out = root/"supplements"/path.name
        state = read(out) if out.exists() else dict(stories=[],attempts={},usage={})
        stories = original["stories"] + state["stories"]
        if len(stories)>=15:
            continue
        used = event_links(stories) | set(state['attempts'])
        prior={identity(u) for urls in original.get("search_sources",{}).values() for u in urls}
        rejected={identity(u):reason for u,reason in original.get('quality',{}).get('rejections',{}).items()}
        prior.update(rejected)
        old_feeds={identity(r["url"]) for r in original.get("publisher_feeds",{}).get("entries",{}).values()}
        def fresh(r):
            key=r["id"]
            if key in used or not within(r) or not original["updated"]<r["first"]<=now.isoformat():
                return False
            if key not in prior:
                return True
            # A new publisher timestamp or canonical entry can disambiguate a previously failed source.
            return (r["official"] and key not in old_feeds and rejected.get(key) in
                    {"summary_quote_unverified","missing_publication_time","non_html","missing_body","unavailable"})
        rows=[r for r in leads(root,day) if fresh(r)][:remaining]
        if not rows:
            continue
        remaining -= len(rows)
        articles,keys = [],{}
        for row in rows:
            article,reason = get_article(row["url"],day,lambda u,d:loader(u,d,feed_entry=entry(row)))
            if not article or identity(article["url"]) in used:
                state["attempts"][row["id"]] = reason or "same_article"
            else:
                articles.append(article)
                keys[article["url"]] = row["id"]
        if not articles:
            save(out,state)
            continue


        def record(response, model):
            bucket = state["usage"].setdefault(model,dict(requests=0,input_tokens=0,output_tokens=0,searches=0))
            bucket["requests"]+=1
            if response.usage:
                for key in ("input_tokens","output_tokens"):
                    bucket[key]+=getattr(response.usage,key)
            else:
                bucket["responses_without_usage"]=1
            save(out,state)

        api = factory(record)
        earlier = previous_coverage(day, path.parent, articles)
        earlier += [dict(event_date=str(day),title=s["title"],summary=s["summary"]) for s in stories]
        from .ranking import rank_events
        events = rank_events(root,day,ranked_events(api.select(day,articles,earlier),articles))
        by_url = {a["url"]:a for a in articles}
        for event in events:
            if len(original["stories"])+len(state["stories"])>=15:
                break
            for url in event["candidates"]:
                if url not in keys:
                    continue
                a = by_url[url]
                item = api.summarize(day,dict(a, source_kind=event['kinds'][url]),event["subject"])
                state["attempts"][keys[url]] = "summary_rejected"
                if item:
                    state["stories"].append(dict(**item,source=source_record(a,event["kinds"][url]),
                        references=a.get("references",[]),sources=event["sources"],count=event["confirmed_origins"],
                        added=now.isoformat(timespec='seconds'),heat=event["heat"]))
                    for u in event["candidates"]:
                        state["attempts"][keys[u]] = "published" if u==url else "same_event"
                    save(out,state)
                    break
                save(out,state)
        for key in keys.values():
            state["attempts"].setdefault(key,"not_selected")
        save(out,state)


if __name__ == "__main__":
    from .budget import enable
    enable(Path.cwd(),"supplement")
    import sys
    if "--analyze" in sys.argv:
        analyze(Path.cwd(),datetime.now(HK))
    else:
        notices(Path.cwd(),datetime.now(HK))
