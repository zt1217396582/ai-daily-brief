import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from openai import APIError

from .budget import BudgetLimit
from .costs import request_stats, track_request
from .api import NewsAPI, focused_passage, locate_quote
from .archive import edition_note, product_names, review_time, verified_citation_targets
from .sources import ArticleRejected, HK, MAX_BODY_CHARS, clean_url, read_source, xinhua_wire


RETRYABLE_READ_ERRORS = {"unavailable", "nonpublic_host"}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as f:
        name = f.name
        try:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        except BaseException:
            f.close()
            Path(name).unlink(missing_ok=True)
            raise
    os.replace(name, path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def source_record(article, kind, reporting_quote=""):
    source = {key: article[key] for key in ("url", "title", "published")}
    source["kind"] = kind
    if kind == "independent" and reporting_quote and reporting_quote in article["body"]:
        source["reporting_quote"] = reporting_quote
    for field in ("credited_publisher", "first_published_url", "publication_feed", "publication_metadata", "language", "research_paper", "project_links", "updated_after_issue", "visual_candidates"):
        if article.get(field):
            source[field] = article[field]
    return source


def same_copy(a,b):
    import re
    import unicodedata
    if any(x.get("body_truncated") or len(x.get("body",""))<450 for x in (a,b)):
        return False
    x,y = [re.sub(r"\s+","",unicodedata.normalize("NFKC",row["body"])).casefold() for row in (a,b)]
    if min(len(x),len(y))<.9*max(len(x),len(y)) or re.findall(r"\d+",x)!=re.findall(r"\d+",y):
        return False
    u,v = [{t[i:i+8] for i in range(len(t)-7)} for t in (x,y)]
    return bool(u and len(u&v)>=.93*len(u|v))


def combine_reprints(origins, articles):
    """Honor an explicit first-publication link even when selection split the copies."""
    merged = []
    for members in origins:
        addresses = {clean_url(articles[i].get("first_published_url") or articles[i]["url"]) for i in members}
        addresses.discard("")
        distinct = []
        for seen, earlier in merged:
            if addresses & seen or any(same_copy(articles[i],articles[j]) for i in earlier for j in members):
                addresses.update(seen)
                members = earlier + members
            else:
                distinct.append((seen, earlier))
        merged = [*distinct, (addresses, members)]
    return [members for _, members in merged]


def ranked_events(selection, articles):
    events, assigned = [], set()
    for event in selection.events:
        origins = []
        for origin in event.origins:
            members = []
            for index in origin.ids:
                if index not in assigned and 0 <= index < len(articles):
                    assigned.add(index)
                    members.append(index)
            if members:
                origins.append(members)
        if not origins:
            continue
        origins = combine_reprints(origins, articles)
        evidence = {}
        for report in event.independent_reports:
            if not 0 <= report.id < len(articles):
                continue
            quote = locate_quote(report.quote, articles[report.id]["body"])
            if (0 <= report.id < len(articles) and 12 <= len(quote) <= 180 and len(quote.split()) <= 25
                    and "\n" not in quote and quote in articles[report.id]["body"]):
                evidence[report.id] = quote
        kinds = [(set(event.primary_ids), "primary"), (evidence.keys(), "independent"),
                 (set(event.syndicated_ids), "syndicated")]
        def kind(i):
            if articles[i].get("first_published_url"):
                return "syndicated"
            matches = [label for ids, label in kinds if i in ids]
            return matches[0] if len(matches) == 1 else "unknown"

        candidates = [i for origin in origins for i in origin]
        priority = {"primary": 0, "independent": 1, "unknown": 2, "syndicated": 3}
        def source_priority(i):
            return priority[kind(i)], bool(articles[i].get("updated_after_issue"))

        candidates.sort(key=source_priority)
        leads = [min(group, key=source_priority) for group in origins]
        # Mirrors may supply a readable alternative, but count only once.
        events.append({"subject": event.subject, "candidates": [articles[i]["url"] for i in candidates],
                       "sources": [source_record(articles[i], kind(i), evidence.get(i, "")) for i in leads],
                       "kinds": {articles[i]["url"]: kind(i) for i in candidates},
                       "confirmed_origins": sum(kind(i) in ("primary", "independent") for i in leads),
                       "has_primary": any(kind(i) == "primary" for i in candidates)})
    return sorted(events, key=lambda event: (-event["confirmed_origins"], not event["has_primary"]))


def distinct_articles(articles):
    """Send exact same-publisher copies once while retaining their URLs for summary retries."""
    distinct, originals, mirrors = [], {}, {}
    for article in articles:
        address = urlsplit(article["url"])
        publisher = ("Xinhua", address.path) if xinhua_wire(address.hostname or "", address.path) else address.hostname
        key = (publisher, article.get("credited_publisher"), article["published"], article.get("updated_after_issue"), article["title"], article["body"])
        original = originals.get(key)
        if original:
            mirrors.setdefault(original, []).append(article["url"])
        else:
            distinct.append(article)
            # Two truncated articles can have a common prefix but different reporting below it.
            if not article.get("body_truncated") and len(article["body"]) < MAX_BODY_CHARS:
                originals[key] = article["url"]
    return distinct, mirrors


def coverage_counts(events):
    reporting = [event for event in events if any(ref.get("kind") == "independent" for ref in event["sources"])]
    return {"events": len(events), "primary": sum(e["has_primary"] for e in events),
            "independent": len(reporting), "paired": sum(e["has_primary"] for e in reporting),
            "cross_sourced": sum(e["confirmed_origins"] >= 2 for e in events)}


def coverage_targets(events):
    """Focus first on publication candidates one independent team away from corroboration."""
    single, missing, extra = [], [], []
    seen = set()
    for event in events[:15]:
        refs = event["sources"]
        subject = event["subject"]
        if subject in seen:
            continue
        seen.add(subject)
        classified = {ref.get("kind") for ref in refs}
        needed = []
        if not event["has_primary"]:
            needed.append("原始发布")
        if "independent" not in classified and (event["confirmed_origins"] < 2 or "primary" in classified):
            needed.append("另一编辑部的独立报道")
        if not needed:
            continue
        # Prefer the original-language title for version names and technical abbreviations.
        target = dict(subject=subject, needed=needed, confirmed=event["confirmed_origins"],
                      known=[{"url": r["url"],"kind": r.get("kind","unknown"),
                              "title": r.get("title","")[:180]} for r in refs[:4]])
        (single if target["confirmed"]==1 else missing if not target["confirmed"] else extra).append(target)
    ordered = []
    while single or missing:
        ordered.extend(single[:3])
        del single[:3]
        if missing:
            ordered.append(missing.pop(0))
    return (ordered+extra)[:10]


def get_article(url, day, loader):
    try:
        article = loader(url, day)
        return article, None if article else "missing_body"
    except ArticleRejected as error:
        return None, str(error)
    except (httpx.HTTPError, OSError, TimeoutError):
        print(f"原文暂时无法读取：{urlsplit(url).hostname}", flush=True)
        return None, "unavailable"


def reference_candidates(articles, seen, limit=24):
    """Give each source a first reference before spending the budget on its later links."""
    links = [article.get("references", []) for article in articles]
    result = {}
    for group in zip_longest(*links):
        for link in group:
            if link and link not in seen:
                result[link] = None
                if len(result) == limit:
                    return list(result)
    return list(result)


def previous_coverage(day, editions, articles):
    """Find comparable earlier reporting for selection; a match alone never links two stories."""
    cutoff = day.isoformat()

    def usable_review(review):
        if not review.get("clarifies_original"):
            return False
        dates = [mark["date"] for mark in review.get("related_dates", [])]
        if review.get("event_date"):
            dates.append(review["event_date"])
        if dates and max(dates) >= cutoff:
            return False
        # A later review without a dated development cannot establish what was known before this issue.
        return bool(dates) or review_time(review).date() < day

    leads, cited = [], set()
    for article in articles:
        leads.append(article["title"] + " " + article["body"][:900])
        cited.update(article.get("references", []))
        cited.update(article.get("publisher_citations", []))
        cited.add(article["url"])
    names = "\n".join(leads)
    mentioned = product_names(names)
    aliases = verified_citation_targets()
    confirmed = {aliases[clean] for url in cited if (clean := clean_url(url)) in aliases}
    matches = []
    for offset in range(1, 8):
        prior_day = day - timedelta(days=offset)
        path = editions / f"{prior_day}.json"
        if not path.exists():
            continue
        older = read(path)["stories"]
        supplemental = editions.parent / "supplements" / path.name
        if supplemental.exists():
            older.extend(read(supplemental)["stories"])
        for story in older:
            url = story["source"]["url"]
            record = edition_note(url, str(prior_day))
            reviews = [*record.get("prior_revisions", []), record.get("correction", {})]
            correction = max(filter(usable_review, reviews), key=review_time, default={})
            title = correction.get("headline") or story["title"]
            if url in cited or (url, str(prior_day)) in confirmed:
                priority = 0
            elif record.get("product_names") and product_names(names, record["product_names"]):
                priority = 1
            elif mentioned & product_names(title):
                priority = 2
            else:
                continue
            summary = correction.get("text", story["summary"])
            prior = {"date": str(prior_day), "title": title, "summary": summary}
            if correction.get("date"):
                prior["checked_on"] = correction["date"]
            if correction.get("event_date"):
                prior["event_date"] = correction["event_date"]
            dated = [{"date": mark["date"], "label": mark["label"]} for mark in
                     (record.get("correction") or {}).get("related_dates", [])
                     if mark.get("url") and mark["date"] < cutoff]
            if dated:
                prior["earlier_materials"] = dated
            matches.append((priority, prior))
    return [prior for _, prior in sorted(matches, key=lambda pair: pair[0])[:6]]


def gather_events(day, state, cache, loader, api, checkpoint, editions, publisher_discovery):
    """Check dates and text locally; prioritize up to ten events for additional reporting."""
    from .sources import context_only
    context_links = set()
    reasons = {}
    seen = set()
    duplicate_links = 0

    def collect(urls, pool):
        nonlocal duplicate_links
        pending = []
        for url in urls:
            if context_only(url):
                context_links.add(url)
                continue
            if url in seen:
                duplicate_links += 1
            else:
                seen.add(url)
                pending.append(url)
        for url, (article, reason) in zip(pending, pool.map(lambda u: get_article(u, day, loader), pending)):
            if reason:
                reasons[url] = reason
            elif article["url"] in cache:
                reasons[url] = "duplicate_article"
            else:
                cache[article["url"]] = article

    def select(articles):
        if not articles:
            return []
        earlier = previous_coverage(day, editions, cache.values())
        state["phase"] = "selection"
        choices = ranked_events(api.select(day, articles, earlier), articles)
        if callable(getattr(type(api),"discover_topic",None)):
            from .ranking import rank_events
            choices = rank_events(editions.parent,day,choices)
        return choices

    from .desk import intake, gaps
    thematic = callable(getattr(type(api),"discover_topic",None))
    if (publisher_discovery or thematic) and "publisher_feeds" not in state and "base_events" not in state:
        state["publisher_feeds"] = intake(editions.parent, day, publisher_discovery)
        save(checkpoint, state)
    feeds = state.get("publisher_feeds",{})
    sections = gaps(feeds) if thematic else ("中文", "英文")
    for section in sections if "base_events" not in state else ():
        if section not in state["searches"]:
            state["phase"] = "discovery"
            try:
                state["searches"][section] = (api.discover_topic(day,section,feeds.get("entries",{})) if thematic
                                               else api.discover(day,section))
            except BudgetLimit as exc:
                state.setdefault("deferred",[]).append(str(exc))
                if not state["searches"] and not feeds.get("entries"):
                    raise
                break
            except (RuntimeError, httpx.HTTPError) as exc:
                if not thematic:
                    raise
                state.setdefault("failed_sections",{})[section]=type(exc).__name__
            save(checkpoint, state)
    feed_entries = state.get("publisher_feeds", {}).get("entries", {})
    if state.get("failed_sections") and not state["searches"] and not feed_entries:
        raise RuntimeError("所有检索均未成功，保留原刊。")
    with ThreadPoolExecutor(max_workers=6) as pool:
        collect([u for k,urls in state["searches"].items() if k!="定向核查" for u in urls], pool)
        collect(reference_candidates(cache.values(), seen), pool)
        earlier_urls = {clean_url(url).rstrip("/") for url in seen | set(cache)}
        extra = [entry["url"] for key, entry in feed_entries.items() if key not in earlier_urls]
        before_feeds = set(cache)
        collect(extra, pool)
        checked = {clean_url(url).rstrip("/") for url in seen | set(cache)}
        feed_references = []
        for url, article in cache.items():
            if url in before_feeds:
                continue
            for link in article.get("references", []):
                key = clean_url(link).rstrip("/")
                if key and key not in checked:
                    feed_references.append(link)
                    checked.add(key)
                    break
        before_references = len(cache)
        collect(feed_references, pool)
        readable_references = len(cache) - before_references
        distinct, mirrors = distinct_articles(cache.values())
        recovery = "低收录补查"
        # Multiple outlets can resolve to a single event. A 21-article Sunday yielded only five.
        if (len(distinct) < 24 and "base_events" not in state and recovery not in state["searches"]
                and callable(getattr(type(api), "recover_thin_issue", None))):
            try:
                urls = api.recover_thin_issue(day, seen | set(cache))
            except BudgetLimit as exc:
                state.setdefault("deferred", []).append(str(exc))
            except (APIError, RuntimeError, httpx.HTTPError) as exc:
                state.setdefault("failed_sections", {})[recovery] = type(exc).__name__
            else:
                state["searches"][recovery] = urls
                save(checkpoint, state)
                collect(urls, pool)
                distinct, mirrors = distinct_articles(cache.values())
        if not cache and RETRYABLE_READ_ERRORS.intersection(reasons.values()):
            raise RuntimeError("原文读取有暂时性错误，未能核实任何文章，请补跑。")
        if "base_events" not in state:
            try:
                state["base_events"] = select(distinct)
            except BudgetLimit as exc:
                state.setdefault("deferred",[]).append(str(exc))
                save(checkpoint,state)
                raise
            save(checkpoint, state)
        events = state["base_events"]
        base_counts = coverage_counts(events)
        targets = coverage_targets(events)
        if targets:
            if "定向核查" not in state["searches"]:
                state["phase"] = "focused_search"
                targets = state.setdefault("focused_targets",targets)
                try:
                    if callable(getattr(type(api),"find_gap",None)):
                        from .coverage_search import targeted
                        urls = targeted(api,editions.parent,day,targets,seen | set(cache),state,checkpoint)
                    else:
                        urls = api.find_coverage(day, targets, exclude=seen | set(cache))
                    state["searches"]["定向核查"] = urls
                except (BudgetLimit,RuntimeError) as exc:
                    if not thematic:
                        raise
                    state.setdefault("deferred",[]).append(type(exc).__name__)
                    state["searches"]["定向核查"]=[]
                save(checkpoint, state)
            before = set(cache)
            collect(state["searches"]["定向核查"], pool)
            if len(cache) > len(before):
                expanded, mirrors = distinct_articles(cache.values())
                if len(expanded) > len(distinct):
                    subjects = [target["subject"] for target in state.get("focused_targets", targets)]
                    for article in expanded:
                        if article["url"] not in before:
                            article["matched_passage"] = focused_passage(article["body"], subjects)
                    try:
                        events = select(expanded)
                    except BudgetLimit as exc:
                        state.setdefault("deferred",[]).append(str(exc))
    if callable(getattr(type(api),"find_gap",None)):
        from .coverage_search import recheck
        recheck(day,api,events,cache,state,checkpoint)
        # Allocate limited summaries independently of the public heat score.
        from .desk import practical
        from .use_cases import milestone
        def priority(event):
            value = event.get("heat",{}).get("value",50) + 6*int(event["confirmed_origins"]>=2)
            if event["confirmed_origins"]:
                value += 2*practical(event["subject"])
                change = milestone(event["subject"], proof=event["confirmed_origins"],
                                   primary="primary" in event.get("kinds",{}).values())
                if change:
                    value += 3*change["weight"]
            return -value
        events = sorted(events,key=priority)
    for event in events:
        for original in event["candidates"].copy():
            for mirror in mirrors.get(original, ()):
                if mirror not in event["candidates"]:
                    event["candidates"].append(mirror)
                    kinds = event.setdefault("kinds", {})
                    kinds[mirror] = kinds.get(original, "unknown")
    used = {url for event in events for url in event["candidates"]}
    reasons.update({url: "not_selected" for url in cache if url not in used})
    for event in events:
        representatives = {s["url"] for s in event["sources"]}
        for url in event["candidates"]:
            if url not in representatives:
                reasons[url] = "same_editorial_origin"
    state["quality"] = {"inspected": len(seen), "inspected_urls": sorted(seen), "context_links": sorted(context_links), "readable_in_window": len(cache),
                        "repeated_urls": duplicate_links, "rejections": reasons,
                        "rejection_counts": dict(Counter(reasons.values())),
                        "exact_copies": {copy: original for original, copies in mirrors.items() for copy in copies},
                        "focused_passages": sum(bool(a.get("matched_passage")) for a in cache.values()),
                        "focused_subjects": [target["subject"] for target in targets],
                        "before_focused_search": base_counts, "after_focused_search": coverage_counts(events)}
    from .observations import identity
    # Keep only metadata for subsequent checks, including unresolved links. No article bodies.
    observed = datetime.now(HK).isoformat(timespec="seconds")
    state["quality"]["evidence_queue"] = [
        dict(id=identity(a["url"]), url=a["url"], title=a["title"], first=observed, at=a["published"],
             sources=[], official=False, kind="publication")
        for a in cache.values() if len(a["published"])>10 and not a.get("first_published_url")
        and reasons.get(a["url"])!="same_editorial_origin"]
    from .evidence import profile
    state["quality"]["events"]=[{"subject":event["subject"], "profile":profile(event["subject"],str(day)),"id":identity(event["candidates"][0]),
                                  "members":[identity(u) for u in event["candidates"]]} for event in events if event["candidates"]]
    state["quality"]["review_pairs"] = [dict(url=url,**{k:v[k] for k in ("subject","status","route","usd") if k in v})
                                        for url,v in state.get("full_checks",{}).items()]
    state["quality"]["full_checks"] = {url:v["status"] for url,v in state.get("full_checks",{}).items()}
    state["quality"]["evidence_searches"] = [
        {**batch, "readable":sum(u in cache for u in batch["urls"])}
        for batch in state.get("evidence_searches",[])]
    if state.get("failed_sections"):
        state["quality"]["failed_sections"]=state["failed_sections"]
    if "focused_targets" in state:
        state["quality"]["focused_targets"] = state["focused_targets"]
    if "publisher_feeds" in state:
        available = {clean_url(url).rstrip("/") for url in cache}
        discovery = state["publisher_feeds"]
        additional = {url.rstrip("/") for url in extra}
        breakdown = {}
        for feed in discovery.get("checked", []):
            keys = {key for key, entry in feed_entries.items() if entry["feed"] == feed}
            breakdown[feed] = {"matched": len(keys), "additional": len(keys & additional),
                               "readable": len(keys & available)}
        state["quality"]["qualified_domains"] = discovery.get("qualified",{})
        state["quality"]["publisher_feeds"] = {
            "matched": len(feed_entries), "additional": len(extra),
            "readable": len(available.intersection(feed_entries)),
            "unavailable": discovery["unavailable"], "by_feed": breakdown,
        }
        if any(discovery.get("coverage",{}).values()):
            state["quality"]["domain_coverage"] = discovery["coverage"]
        if feed_references:
            state["quality"]["publisher_feeds"].update(cited_checked=len(feed_references), cited_added=readable_references)
    state["events"] = events
    state.pop("base_events", None)
    save(checkpoint, state)


def check_prior_story(day, editions, subject, article, url, api, state, checkpoint):
    # Roundups contain unrelated releases. Match just the chosen subject and the source's title.
    lead = {"url": article["url"], "title": subject, "body": article["title"]}
    earlier = previous_coverage(day, editions, [lead])
    if not earlier:
        return None
    context = {"day": str(day), "subject": subject, "earlier_coverage": earlier[:3],
               "current_title": article["title"], "current_body": article["body"]}
    signature = sha256(json.dumps(context, ensure_ascii=False).encode("utf-8")).hexdigest()
    checks = state.setdefault("followup_checks", {})
    if checks.get(url, {}).get("signature") != signature:
        state["phase"] = "followup_check"
        checks[url] = {**api.check_followup(context), "signature": signature}
        state["phase"] = "summary"
        save(checkpoint, state)
    return checks[url]


def generate(day, root, *, api_factory=NewsAPI, loader=read_source, publisher_discovery=None):
    final = root / "editions" / f"{day}.json"
    checkpoint = root / "progress" / f"{day}.json"
    if final.exists():
        edition = read(final)
        checkpoint.unlink(missing_ok=True)
        return edition
    state = read(checkpoint) if checkpoint.exists() else {"searches": {}, "summaries": {}, "usage": {}}

    from .desk import entry as dated_entry
    from .observations import recent
    # A feed can supply a publication timestamp even when the feed's intake quota was full.
    known_dates = {clean_url(r["url"]).rstrip("/"):dated_entry(r) for r in recent(root,day)
                   if r["kind"]=="publication" and r["at"][:10]==str(day)
                   and len(r["at"])>10} if loader is read_source else {}

    def read_candidate(url, target_day):
        entries = state.get("publisher_feeds", {}).get("entries", {})
        entry = (entries.get(url.rstrip("/")) or entries.get(clean_url(url).rstrip("/"))) if entries else None
        if entry and entry.get("kind")=="discussion":
            from .community import read_verified
            return read_verified(loader, url, target_day, entry)
        if not entry:
            entry = known_dates.get(clean_url(url).rstrip("/"))
        return loader(url, target_day, feed_entry=entry) if entry else loader(url, target_day)

    def record(response, model):
        track_request(state, getattr(api, "request_digest", None))
        usage = response.usage
        counts = {"requests": 1, "input_tokens": usage.input_tokens if usage else 0,
                  "output_tokens": usage.output_tokens if usage else 0,
                  "searches": sum(item.type == "web_search_call" and getattr(getattr(item, "action", None), "type", None) == "search"
                                  for item in response.output)}
        if usage is None:
            counts["responses_without_usage"] = 1
        inputs = getattr(usage, "input_tokens_details", None)
        outputs = getattr(usage, "output_tokens_details", None)
        details = {"cached_input": getattr(inputs, "cached_tokens", None),
                   "cache_write_input": getattr(inputs, "cache_write_tokens", None),
                   "reasoning_output": getattr(outputs, "reasoning_tokens", None)}
        if "usage_by_utc_day" not in state:
            # An older interrupted run can have valid totals without any response timestamps.
            state["usage_by_utc_day"] = {"undated": deepcopy(state["usage"])} if state["usage"] else {}
        try:
            utc_day = datetime.fromtimestamp(response.created_at, timezone.utc).date().isoformat()
        except (AttributeError, TypeError, ValueError, OverflowError, OSError):
            utc_day = "undated"
        daily = state["usage_by_utc_day"].setdefault(utc_day, {}).setdefault(model, {})
        phase = state.setdefault("usage_by_phase", {}).setdefault(state.get("phase", "other"), {})
        for bucket in (state["usage"].setdefault(model, {}), phase, daily):
            for name, value in counts.items():
                bucket[name] = bucket.get(name, 0) + value
            for name, value in details.items():
                if isinstance(value, int):
                    field = bucket.setdefault("token_details", {}).setdefault(name, {"tokens": 0, "responses": 0})
                    field["tokens"] += value
                    field["responses"] += 1
        save(checkpoint, state)

    def reject_summary(url, reason):
        state.setdefault("summary_rejections", {})[url] = reason

    api = api_factory(record)
    cache = {}
    if "events" not in state:
        gather_events(day, state, cache, read_candidate, api, checkpoint, final.parent, publisher_discovery)
    copies = state.get("quality", {}).get("exact_copies", {})
    copy_groups = set(copies.values())
    stories = []
    state["phase"] = "summary"
    try:
        for event in state["events"]:
            for url in event["candidates"]:
                if url not in state["summaries"]:
                    article = cache.get(url)
                    if not article:
                        article, reason = get_article(url, day, read_candidate)
                        if reason in RETRYABLE_READ_ERRORS:
                            # Allow another source for this event, retry later if none can be read.
                            continue
                        if reason:
                            reject_summary(url, reason)
                    item = None
                    if article:
                        subject = event.get("subject", article["title"])
                        original = copies.get(url, url)
                        fingerprint = None
                        if original in copy_groups and not article.get("body_truncated") and len(article["body"]) < MAX_BODY_CHARS:
                            contents = [subject, article["title"], article["published"], article["body"]]
                            if revised := article.get("updated_after_issue"):
                                contents.append(revised)
                            fingerprint = sha256(json.dumps(contents, ensure_ascii=False).encode("utf-8")).hexdigest()
                        declined = state.get("declined_copies", {}).get(original, [])
                        if fingerprint not in declined:
                            material = {**article, "source_kind": "syndicated"} if event.get("kinds", {}).get(url) == "syndicated" else article
                            if api_factory is NewsAPI:
                                check = check_prior_story(day, final.parent, subject, article, url, api, state, checkpoint)
                                if check:
                                    material = {**material, "followup_check": check}
                            # Readers may follow a redirect. Checkpoints are keyed by the candidate URL.
                            options = {"on_rejection": lambda reason: reject_summary(url, reason)} if api_factory is NewsAPI else {}
                            item = api.summarize(day, material, subject, **options)
                            if not item and fingerprint:
                                state.setdefault("declined_copies", {}).setdefault(original, []).append(fingerprint)
                        else:
                            reject_summary(url, "same_declined_summary")
                    if item:
                        quote = next((ref["reporting_quote"] for ref in event["sources"]
                                      if ref["url"] == article["url"] and ref.get("reporting_quote")), "")
                        item["source"] = source_record(article, event.get("kinds", {}).get(url, "unknown"), quote)
                        item["references"] = article.get("references", []) + article.get("publisher_citations", [])
                    state["summaries"][url] = item
                    save(checkpoint, state)
                item = state["summaries"][url]
                if item:
                    stories.append({**item, "sources": event["sources"],
                                    **({"heat":event["heat"]} if "heat" in event else {}),
                                    "count": event.get("confirmed_origins", len(event["sources"]))})
                    break
            else:
                if any(url not in state["summaries"] for url in event["candidates"]):
                    raise RuntimeError("入选事件的原文暂时无法读取，请补跑。")
            if len(stories) == 15:
                break
    except BudgetLimit as exc:
        state.setdefault("deferred",[]).append(str(exc))
        save(checkpoint,state)
        if not stories:
            raise
    edition = {"date": day.isoformat(), "updated": datetime.now(HK).isoformat(timespec="minutes"),
               "stories": stories, "usage": state["usage"],
               "search_sources": state["searches"], "request_stats": request_stats(state)}
    if "quality" in state:
        quality = state["quality"]
        for url, result in state["summaries"].items():
            if result is None:
                if reason := state.get("summary_rejections", {}).get(url):
                    quality["rejections"][url] = reason
                else:
                    quality["rejections"].setdefault(url, "unverified_summary_or_body")
        for story in stories:
            quality["rejections"].pop(story["source"]["url"], None)
        quality["rejection_counts"] = dict(Counter(quality["rejections"].values()))
        if checks := state.get("followup_checks"):
            quality["followup_checks"] = dict(Counter(check["verdict"] for check in checks.values()))
        edition["quality"] = quality
    if state.get("deferred"):
        edition.setdefault("quality",{})["deferred"]=state["deferred"]
    if "usage_by_phase" in state:
        edition["usage_by_phase"] = state["usage_by_phase"]
    if "usage_by_utc_day" in state:
        edition["usage_by_utc_day"] = state["usage_by_utc_day"]
    if "publisher_feeds" in state:
        edition["publisher_feeds"] = state["publisher_feeds"]
    save(final, edition)
    checkpoint.unlink(missing_ok=True)
    return edition
