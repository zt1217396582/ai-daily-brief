"""Choose a small number of independent queries from recent diagnostic evidence."""
from collections import Counter, defaultdict
import re
from urllib.parse import urlsplit

from .budget import call_usage
from .observations import identity
from .sources import clean_url, context_only


def domain(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")


def sources_by_host(issues):
    counts = defaultdict(Counter)
    for issue in issues:
        q = issue.get("quality", {})
        rejected = {identity(u):v for u,v in q.get("rejections",{}).items()}
        readable = {identity(r["url"]) for r in q.get("evidence_queue", [])}
        final, independent, primary = set(), set(), set()
        for s in issue["stories"]:
            if s.get("added"):
                continue
            for r in [s["source"], *s.get("sources",[])]:
                if r.get("added_at"):
                    continue
                key = identity(r["url"])
                final.add(key)
                if r.get("kind") == "independent":
                    independent.add(key)
                if r.get("kind") == "primary":
                    primary.add(key)
        if "inspected_urls" in q:
            links = q["inspected_urls"]
        elif q.get("inspected") and issue.get("search_sources"):
            from ops.coverage_replay import candidates
            links = list(candidates(issue))
        else:
            links = [*q.get("rejections",{}), *(r["url"] for s in issue["stories"] if not s.get("added")
                     for r in [s["source"],*s.get("sources",[])] if not r.get("added_at"))]
        for key,u in {identity(u):u for u in links if clean_url(u)}.items():
            row = counts[domain(u)]
            reason = rejected.get(key, "")
            row["inspected"] += 1
            row["blocked"] += reason in {"http_401","http_403","http_429","http_451"}
            row["undated"] += reason == "missing_publication_time"
            row["readable"] += key in readable or key in final or reason in ("not_selected","same_editorial_origin") or reason.startswith("summary_")
            row["used"] += key in final
            row["independent"] += key in independent
            row["primary"] += key in primary
    return counts


def avoid_hosts(root, day):
    from .brief import read
    paths = [p for p in sorted((root/"editions").glob("*.json")) if p.stem < str(day)]
    stats = sources_by_host([read(p) for p in paths[-7:]])
    return [host for host,c in sorted(stats.items(), key=lambda x:-x[1]["blocked"])
            if c["blocked"]>=3 and not c["readable"] and c["blocked"]>=.8*c["inspected"]][:8]


MAX_LINKS = 60


def queries(targets):
    """One request per event in desk order. A broad query cannot consume an entire slot."""
    result = []
    for target in targets[:10]:
        subject = target["subject"]
        kind = "official" if "原始发布" in target["needed"] else (
            "test" if re.search("模型|跑分|推理|性能|延迟|硬件|芯片|测试|基准|编程工具|Copilot|benchmark", subject, re.I)
            else "report")
        known = target["known"]
        result.append((kind,[dict(subject=subject,
            headlines=[r["title"] for r in known if r.get("title")][:2],
            existing=sorted({domain(r["url"]) for r in known}))]))
    return result


def targeted(api, root, day, targets, excluded, state, checkpoint):
    from .brief import save
    from .budget import BudgetLimit
    from openai import APIError
    batches = state.setdefault("evidence_searches",[])
    avoid = avoid_hosts(root,day)
    collected = []
    for number, (goal, items) in enumerate(queries(targets)):
        if number < len(batches):
            collected.extend(batches[number]["urls"])
            if batches[number].get("deferred") or len(collected)>=MAX_LINKS:
                break
            continue
        row = dict(goal=goal,subjects=[r["subject"] for r in items],avoid=avoid,urls=[])
        try:
            urls = api.find_gap(day,goal,items,avoid,exclude=excluded | set(collected))
            row.update(call_usage(api))
            seen = {identity(u) for u in (*excluded,*collected)}
            for u in urls:
                key = identity(u)
                if not key or key in seen or context_only(u):
                    continue
                row["urls"].append(u)
                seen.add(key)
                if len(row["urls"])==6:
                    break
        except BudgetLimit:
            row["deferred"] = True
        except (RuntimeError, APIError) as exc:
            row["error"] = type(exc).__name__
        batches.append(row)
        save(checkpoint,state)
        collected.extend(row["urls"])
        if row.get("deferred") or len(collected)>=MAX_LINKS:
            break
    return collected[:MAX_LINKS]

def review_candidates(events,cache,state):
    """One candidate per event before the second round. A search hit is not a verified fact."""
    from .evidence import affinity, conflicting, distinct, origin
    from .brief import same_copy
    from .api import reporting_passage
    taken = {u for e in events for u in e.get("candidates",[])}
    taken.update(r["url"] for e in events for r in e["sources"])
    routed = defaultdict(set)
    for batch in state.get("evidence_searches",[]):
        if len(batch.get("subjects",[]))!=1:
            continue
        for u in batch["urls"]:
            routed[batch["subjects"][0]].add(identity(u))
    by_subject = {t["subject"]:{identity(r["url"]) for r in t["known"]}
                  for t in state.get("focused_targets",[])}
    for index,event in enumerate(events[:15]):
        refs = event["sources"]
        event["confirmed_origins"] = distinct(refs)
        if event["confirmed_origins"]>=2 or not refs:
            continue
        own = {r["url"]:r for r in refs}
        members = set(event.get("candidates",[])) | set(own)
        confirmed = {origin(r) for r in refs if distinct([r])}
        story = dict(title=event["subject"],summary=event["subject"],source=refs[0],sources=refs)
        directed = set(routed[event["subject"]])
        for subject,keys in by_subject.items():
            if keys & {identity(url) for url in members}:
                directed.update(routed[subject])
        matches = []
        for url,article in cache.items():
            ref = own.get(url)
            kind = (ref or {}).get("kind") or event.get("kinds",{}).get(url,"unknown")
            if (kind!="unknown" or (url in taken and url not in members)
                    or origin(article) in confirmed or article.get("first_published_url")
                    or article.get("updated_after_issue") or len(article.get("body",""))<180
                    or conflicting(story["title"],article["title"])):
                continue
            if url in members:
                if len(members)==1:
                    continue
                priority,route = (55 if ref else 36),"grouped"
            elif identity(url) in directed:
                priority,route = 46,"targeted"
            else:
                priority = affinity(story,dict(id=identity(url),title=article["title"]))
                if priority<9:
                    continue
                route = "related"
            if any((origin(r)==origin(article) or (r["url"] in cache and same_copy(article,cache[r["url"]])))
                   for r in refs if r["url"]!=url):
                continue
            if reporting_passage(article["body"]):
                priority += 18
            matches.append((priority,url,route))
        for turn,(priority,url,route) in enumerate(sorted(matches, key=lambda x:(-x[0],x[1]))[:3]):
            yield (turn,not bool(confirmed),-priority,index),event,url,route


def recheck(day, api, events, cache, state, checkpoint):
    """Recheck full articles independently of the shortlist excerpt. Never bill a URL twice."""
    from .brief import save
    from .budget import BudgetLimit
    from .evidence import distinct, judge, validate
    from .sources import HK
    from datetime import datetime
    from openai import APIError
    attempts = state.setdefault("full_checks",{})
    queue = sorted(review_candidates(events,cache,state),key=lambda row:row[0])
    for _,event,url,route in queue:
        refs = event["sources"]
        if event["confirmed_origins"]>=2:
            continue
        if url in attempts and attempts[url].get("subject") != event["subject"]:
            continue
        if url not in attempts:
            if len(attempts)>=10:
                break
            story = dict(title=event["subject"],summary=event["subject"],
                         source=next((r for r in refs if r["url"]!=url),refs[0]),sources=refs)
            state["phase"]="focused_search"
            try:
                verdict = judge(api,story,str(day),cache[url])
                result,reason = validate(story,cache[url],verdict,datetime.now(HK))
                accepted = dict(result["ref"], credited_publisher=result["publisher"],
                                verification_basis=result["basis"]) if result else None
                attempts[url] = dict(subject=event["subject"],status=reason,route=route,ref=accepted,
                                     **call_usage(api))
            except BudgetLimit:
                state.setdefault("deferred",[]).append("全文核验达到预算预留")
                save(checkpoint,state)
                break
            except (APIError,RuntimeError,ValueError) as exc:
                attempts[url] = dict(subject=event["subject"],status=type(exc).__name__,route=route)
            save(checkpoint,state)
        if accepted := attempts[url].get("ref"):
            if any(accepted["url"]==r["url"] and distinct([r]) for r in refs):
                continue
            ref=next((r for r in refs if r["url"]==url),None)
            if ref is None:
                ref={}
                refs.append(ref)
            ref.update(accepted)
            if url not in event.setdefault("candidates",[]):
                event["candidates"].append(url)
            event.setdefault("kinds",{})[url]=accepted["kind"]
            event["has_primary"] |= accepted["kind"]=="primary"
            event["confirmed_origins"]=distinct(refs)


def performance(issues):
    counts = sources_by_host(issues)
    rows = sorted(counts.items(),key=lambda item:(-item[1]["inspected"],item[0]))
    return dict(original=sum(i.get("quality",{}).get("inspected",0) for i in issues),domains=len(rows), inspected=sum(r["inspected"] for _,r in rows),
                blocked=sum(r["blocked"] for _,r in rows), top=rows[:15],
                avoid=[host for host,c in rows if c["blocked"]>=3 and not c["readable"]
                       and c["blocked"]>=.8*c["inspected"]][:8])
