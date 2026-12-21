"""Merge immutable official notices and append-only verified follow-ups without renumbering stories."""
from datetime import date,datetime,timedelta
from pathlib import Path
from urllib.parse import urlsplit
from hashlib import sha256
from .brief import read,save,ranked_events,source_record,get_article,previous_coverage
from .api import NewsAPI
from .desk import entry,event_links,leads
from .observations import identity, recent, snapshots
from .sources import HK, read_source, DATED_OUTLETS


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
    save_notices(root,now,snap["items"],file)


def save_notices(root, now, items, file):
    if file.exists():
        return
    rows = [row for row in items if row['official'] and within(row) and row['topics']
            and datetime.fromisoformat(row['at'])>=now-timedelta(hours=48)]
    known = {r['id'] for f in (root/"bulletins").glob("*.json") if f.name[:10]>=str(now.date()-timedelta(days=3))
             for r in read(f)}
    new = [{k:r[k] for k in ('id','url','at','first','title','sources','kind','topics','date_only') if k in r}
           for r in rows if r['id'] not in known]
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
            link = identity(item["url"])
            if link in used[key]:
                for story in by_day[key]["stories"]:
                    if link in event_links([story]):
                        story.setdefault("notice_aliases",[]).append(item["id"])
                        break
                continue
            issue = by_day[key]
            used[key].add(link)
            issue["notices"].append(item)
            if item["first"]>issue["updated"]:
                issue["additions"].append(dict(title=item['title'],anchor="notice-"+item['id'],at=item['first']))
    # Earlier collectors dropped unclassified official entries before saving bulletins.
    # Recover only explicit publisher dates. The stored observation time is never a substitute.
    for item in recent(root, min(by_day)) if issues else ():
        key = item.get("at","")[:10]
        if key not in by_day or not item.get("official") or not item.get("topics"):
            continue
        if item["kind"] == "changelog":
            if not key <= item["first"][:10] <= str(date.fromisoformat(key)+timedelta(days=7)):
                continue
        elif item["kind"] != "publication" or not within(item):
            continue
        link = identity(item["url"])
        if not link or link in used[key]:
            continue
        used[key].add(link)
        issue = by_day[key]
        issue["notices"].append(dict(item, recovered=True))
        if item["first"] > issue["updated"]:
            issue["additions"].append(dict(title=item["title"], anchor="notice-"+item["id"], at=item["first"]))
    for issue in issues:
        issue["notices"].sort(key=lambda i:i["at"],reverse=True)
        full = len(issue["stories"]) >= 15
        for note in issue["notices"]:
            note["extra"] = bool(note.get("recovered") or (full and note["first"] > issue["updated"]))
        issue["additions"].sort(key=lambda i:i["at"],reverse=True)
        issue["latest_update"]=max([issue["updated"],*(r["at"] for r in issue["additions"])],
                                   key=datetime.fromisoformat)


def recoverable(original, used):
    """A newly supported byline can rehabilitate an old URL without a new feed timestamp."""
    for url,reason in original.get("quality",{}).get("rejections",{}).items():
        key = identity(url)
        if (reason=="missing_publication_time" and key and key not in used
                and urlsplit(url).hostname in DATED_OUTLETS):
            yield dict(id=key,url=url,restored=True)


def analyze(root, now, *, factory=NewsAPI, loader=read_source):
    """Limited batch of late evidence. Never run on a publish-only path."""
    remaining, repairs = 4, 6
    # On the third morning, finish candidates observed within 48h after yesterday's last analysis.
    for offset in (1,2,3):
        day = now.date()-timedelta(days=offset)
        path = root/"editions"/f"{day}.json"
        if not path.exists() or not (remaining or repairs):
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
            discovered = r.get("verified_at", r["first"])
            if key in used or not original["updated"] < discovered <= now.isoformat():
                return False
            if r["kind"]=="discussion":
                return key not in prior
            if not within(r):
                return False
            if key not in prior:
                return True
            # A new publisher timestamp or canonical entry can disambiguate a previously failed source.
            return (r["official"] and key not in old_feeds and rejected.get(key) in
                    {"summary_quote_unverified","missing_publication_time","non_html","missing_body","unavailable"})
        rows=[r for r in leads(root,day) if fresh(r)][:remaining]
        remaining -= len(rows)
        # Reserve a pass for thin editions even if yesterday's feeds filled every normal slot.
        retry=list(recoverable(original,used | {r["id"] for r in rows}))[:min(3,repairs)]
        repairs -= len(retry)
        rows.extend(retry)
        if not rows:
            continue
        articles,keys = [],{}
        for row in rows:
            evidence = None if row.get("restored") or row.get("kind")=="discussion" else entry(row)
            if row.get("verified_at") and row.get("kind") == "discussion":
                from .community import read_verified
                article, reason = get_article(row["url"], day, lambda u, d: read_verified(loader, u, d, row))
            else:
                article, reason = get_article(row["url"], day, lambda u, d: loader(u, d, feed_entry=evidence))
            if row.get("restored"):
                state.setdefault("date_retries",{})[row["id"]] = dict(
                    url=row["url"],status=reason or "readable",at=now.isoformat(timespec="seconds"))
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
        # Persist the selection independently: a deferred summary should not pay for it again.
        digest = sha256(repr([(a["url"],a.get("title"),a["body"]) for a in articles]).encode()).hexdigest()
        cache = state.get("selection",{})
        if cache.get("digest")==digest:
            events = cache["events"]
        else:
            events = rank_events(root,day,ranked_events(api.select(day,articles,earlier),articles))
            state["selection"] = dict(digest=digest,events=events)
            save(out,state)
        by_url = {a["url"]:a for a in articles}
        for event in events:
            if len(original["stories"])+len(state["stories"])>=15:
                break
            for url in event["candidates"]:
                if url not in keys:
                    continue
                a = by_url[url]
                rejected_summary = []
                item = api.summarize(day,dict(a, source_kind=event['kinds'][url]),event["subject"],
                                     on_rejection=rejected_summary.append)
                state["attempts"][keys[url]] = rejected_summary[-1] if rejected_summary else "summary_rejected"
                if item:
                    state["stories"].append(dict(**item,source=source_record(a,event["kinds"][url]),
                        references=a.get("references",[]),sources=event["sources"],count=event["confirmed_origins"],
                        added=now.isoformat(timespec='seconds'),heat=event["heat"]))
                    for u in event["candidates"]:
                        state["attempts"][keys[u]] = "published" if u==url else "same_event"
                    save(out,state)
                    break
                save(out,state)
        state.pop("selection",None)
        for key in keys.values():
            state["attempts"].setdefault(key,"not_selected")
        save(out,state)


if __name__ == "__main__":
    from .budget import enable
    enable(Path.cwd(),"supplement")
    import sys
    if "--analyze" in sys.argv:
        from .budget import BudgetLimit
        try:
            analyze(Path.cwd(),datetime.now(HK))
        except BudgetLimit as reason:
            print(reason)
    else:
        from .community import capture
        now = datetime.now(HK)
        notices(Path.cwd(), now)
        for item in capture(Path.cwd(), now):
            print("社区核验", item["id"], item["status"])
