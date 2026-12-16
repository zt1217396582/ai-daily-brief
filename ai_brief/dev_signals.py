"""Attach releases, official engine announcements and discussions to an identified repository."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
import re
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree as ET

import httpx

from .sources import HK

HN = "https://hacker-news.firebaseio.com/v0"
ENGINE_RSS = "https://godotengine.org/rss.xml"


def repo_name(url):
    try:
        parts = urlsplit(url or "")
    except ValueError:
        return None
    if parts.hostname != "github.com" or parts.scheme != "https":
        return None
    fields = parts.path.strip("/").split("/")
    if len(fields) < 2 or fields[0] in ("orgs", "users", "topics", "sponsors", "marketplace", "features"):
        return None
    name = fields[0] + "/" + fields[1].removesuffix(".git")
    return name if re.fullmatch(r"[\w.-]+/[\w.-]+", name, re.ASCII) else None


def ecosystem(source, day):
    """Keep native event times and the sampling time distinct. Never merge on a title alone."""
    signals = []
    now = datetime.now(HK)
    try:
        xml = source.get("Godot 官方公告", ENGINE_RSS).content
        for item in ET.fromstring(xml).findall(".//item"):
            title, url = item.findtext("title") or "", item.findtext("link") or ""
            if not re.search(r"\b(?:release|RC\s*\d|beta|dev snapshot|Godot [\d.]+(?:\s+is)?\s+(?:out|stable))\b", title, re.I):
                continue
            if not url.startswith("https://godotengine.org/article/"):
                continue
            stamp = parsedate_to_datetime(item.findtext("pubDate")).astimezone(HK)
            if day - timedelta(days=7) <= stamp.date() <= day and stamp <= now:
                signals.append(("godotengine/godot", {"kind": "engine", "title": title, "url": url,
                    "at": stamp.isoformat(), "preview": bool(re.search(r"candidate|beta|alpha|snapshot|\bRC\b", title, re.I))}))
    except (httpx.HTTPError, ET.ParseError, ValueError, TypeError):
        source.status["Godot 官方公告"] = "读取不完整"
    try:
        ids = source.get("Show HN", HN + "/showstories.json").json()[:40]
        def fetch(key):
            try:
                return source.get("Show HN", f"{HN}/item/{int(key)}.json").json() or {}
            except (httpx.HTTPError, ValueError):
                return {}
        with ThreadPoolExecutor(max_workers=5) as pool:
            for post in pool.map(fetch, ids):
                if post.get("type") != "story" or post.get("deleted") or post.get("dead") or not post.get("time"):
                    continue
                name = repo_name(post.get("url"))
                stamp = datetime.fromtimestamp(post["time"], HK)
                if name and day - timedelta(days=2) <= stamp.date() <= day and stamp <= now:
                    signals.append((name, {"kind": "show", "title": post["title"],
                        "url": f"https://news.ycombinator.com/item?id={post['id']}", "at": stamp.isoformat(),
                        "sampled": now.isoformat(timespec="seconds"), "points": post.get("score", 0),
                        "comments": post.get("descendants", 0)}))
    except (httpx.HTTPError, ValueError, TypeError):
        source.status["Show HN"] = "读取不完整"
    return signals


def releases(source, name, day):
    from .project_changes import release_excerpt
    prefix = "/repos/" + name + "/releases"
    try:
        entries = source.github(prefix, {"per_page": 20})
    except (httpx.HTTPError, ValueError):
        return []
    def usable(r):
        return not r["draft"] and r.get("published_at") and datetime.fromisoformat(r["published_at"]).astimezone(HK).date() <= day
    def preview(r):
        return r["prerelease"] or re.search(r"(?:^|[.\s_-])(?:alpha|beta|rc|preview|nightly)(?:\d|[.\s_-]|$)", r["tag_name"], re.I)
    records = sorted((r for r in entries if usable(r)), key=lambda r: r["published_at"], reverse=True)
    if records and not any(not preview(r) for r in records):
        try:
            official = source.github(prefix + "/latest")
            if usable(official):
                records.append(official)
        except httpx.HTTPError:
            pass
    chosen = []
    for r in records:
        kind = "preview" if preview(r) else "stable"
        if any(s["kind"] == kind for s in chosen):
            continue
        if kind == "preview" and any(s["kind"] == "stable" for s in chosen):
            continue
        chosen.append({"kind": kind, "tag": r["tag_name"], "title": r["name"] or r["tag_name"], "url": r["html_url"],
                       "at": datetime.fromisoformat(r["published_at"]).astimezone(HK).isoformat()})
        if highlights := release_excerpt(r.get("body")):
            chosen[-1]["highlights"] = highlights
    return chosen


def version_sample(source, card, release):
    """Verify the example exists at this tag before offering a version-specific entry point."""
    path, _, fragment = card["example"]["path"].partition("#")
    try:
        data = source.github("/repos/" + card["name"] + "/contents/" + quote(path, safe="/"), {"ref": release["tag"]})
    except (httpx.HTTPError, ValueError):
        return None
    tag = quote(release["tag"], safe="")
    if isinstance(data, list) and data:
        return card["url"] + "/tree/" + tag + "/" + quote(path, safe="/")
    if fragment and isinstance(data, dict) and data.get("encoding") == "base64":
        doc = base64.b64decode(data.get("content", "")).decode("utf8", "replace")
        for line in re.findall(r"(?m)^#{1,6}\s+([^\n]+)", doc):
            anchor = re.sub(r"[^\w -]", "", re.sub(r"<[^>]*>", "", line).lower().strip()).replace(" ", "-")
            if anchor == unquote(fragment):
                return card["url"] + "/blob/" + tag + "/" + quote(path, safe="/") + "#" + quote(anchor)
    return None


def enrich(source, card, day):
    versions = releases(source, card["name"], day)
    for version in versions:
        if example := version_sample(source, card, version):
            version["example"] = example
    return versions
