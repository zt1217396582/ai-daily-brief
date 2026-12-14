"""Replay dated public links without an API key. Keep original outcomes separate."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from time import sleep
from urllib.parse import urlsplit

from ai_brief.brief import get_article, read, save
from ai_brief.sources import HK, clean_url, read_source

ACCEPTED = {"not_selected", "same_editorial_origin", "published", "unclassified", "revision_cutoff_unverified",
            "followup_development_unverified", "summary_quote_unverified", "summary_ineligible", "summary_format"}
BLOCKED = {"nonpublic_host", "invalid_url", "http_401", "http_403", "http_429", "http_451"}


def candidates(issue):
    quality = issue["quality"]
    known = dict(quality["rejections"])
    for story in issue["stories"]:
        for ref in [story["source"], *story.get("sources", [])]:
            known.setdefault(ref["url"], "published")
    if quality.get("inspected_urls"):
        return {u: known.get(u, "unclassified") for u in quality["inspected_urls"]}
    # Older archives saved final URLs on redirects, but no queue. Fill only a unique match.
    options = {u for batch in issue["search_sources"].values() for u in batch}
    options.update(issue.get("publisher_feeds", {}).get("entries", {}))
    done = {u.rstrip("/") for u in known}
    extras = {u for u in options if u.rstrip("/") not in done}
    if len(known) + len(extras) == quality["inspected"]:
        known.update(dict.fromkeys(sorted(extras), "unclassified"))
    return known


def replay(issues, loader=read_source):
    hosts = defaultdict(list)
    for issue in issues:
        for url, old in candidates(issue).items():
            hosts[urlsplit(url).hostname].append((issue, url, old))

    def inspect(batch):
        items = []
        for issue, url, old in batch:
            entry = issue.get("publisher_feeds", {}).get("entries", {}).get(url.rstrip("/"))
            status = "skipped"
            if old not in BLOCKED and clean_url(url):
                try:
                    article, error = get_article(url, date.fromisoformat(issue["date"]),
                                                 lambda u, d: loader(u, d, feed_entry=entry))
                    status = error or "readable"
                except Exception as exc:
                    status = type(exc).__name__
                sleep(.35)
            items.append(dict(day=issue["date"], url=url, before=old, after=status))
        return items

    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = [r for batch in pool.map(inspect, sorted(hosts.values(), key=len, reverse=True)) for r in batch]
    counts = Counter(r["after"] for r in rows)
    gains = Counter(r["before"] for r in rows if r["after"] == "readable" and r["before"] not in ACCEPTED)
    return {"at": datetime.now(HK).isoformat(timespec="seconds"),
            "original": sum(i["quality"]["inspected"] for i in issues),
            "original_readable": sum(i["quality"]["readable_in_window"] for i in issues),
            "mapped": len(rows), "current": dict(counts), "recovered_from": dict(gains), "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", type=date.fromisoformat, default=datetime.now(HK).date())
    args = parser.parse_args()
    paths = [p for p in sorted(Path("editions").glob("*.json")) if date.fromisoformat(p.stem) <= args.end]
    result = replay([read(p) for p in paths[-7:]])
    save(Path("build/coverage-replay.json"), result)
    result.pop("rows")
    print("COVERAGE REPLAY", result)
