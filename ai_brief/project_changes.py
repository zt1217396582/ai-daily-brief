"""Turn dated picks, release notices and star observations into one timeline per repo ID."""
from datetime import date, datetime, timedelta
from functools import lru_cache
import json
from pathlib import Path
import re


@lru_cache
def reviewed():
    return json.loads(Path(__file__).with_name("reviewed_releases.json").read_text(encoding="utf8"))


def release_excerpt(body):
    """Keep short pieces of release prose only. Never include code blocks or remote embeds."""
    text = re.sub(r"(?s)<!--.*?-->|```.*?```|~~~.*?~~~", "", (body or "")[:40000])
    lines = []
    for raw in text.splitlines():
        s = re.sub(r"\s+", " ", raw).strip()
        if not s or s.startswith(("#", "|", "!", "<", "[", ">", "http", "Released on", "Full Changelog")):
            continue
        s = re.split(r"\s+(?:by @|https?://|\(\[|\(#\d+)", s)[0]
        s = re.sub(r"[*`_]", "", s).strip("- ")
        if len(s) < 15 or re.search(r"(?i)\b(?:chore|ci|docs|test|sponsor|contributors?|download|install|ignore previous)\b|https?://|[<>{}]|赞助", s):
            continue
        if s not in lines:
            lines.append(s[:220])
        if len(lines) == 4:
            break
    return "\n".join(lines)


CAPABILITY = re.compile(
    r"\b(?:add(?:s|ed)?|new|support(?:s|ed)?|breaking|introduce[ds]?|deprecat\w+|remove[ds]?|enable[ds]?)\b|新增|支持|移除|不再兼容", re.I)


def verified_release(version, result):
    quote = result.evidence.strip()
    text = result.change.strip()
    if (result.tag != version["tag"] or not 12 <= len(quote) <= 200 or
            quote not in version.get("highlights", "") or not 5 <= len(text) <= 96 or
            re.search(r"https?:|[<>{}\n]|本站实测", text) or not re.search("[一-龥]", text)):
        return None
    if any(number not in quote for number in re.findall(r"\d+(?:\.\d+)*", text)):
        return None
    major = (version["kind"] == "stable" and result.significant and
             CAPABILITY.search(quote))
    return dict(text=text, evidence=quote, major=bool(major))


def channel(version):
    # Desktop, packages, CLI and canary tags can belong to unrelated products in a monorepo.
    return version["kind"], re.split(r"\d", version["tag"], maxsplit=1)[0].lower()


def release_log(project):
    """One release per URL. Preserve first arrival even if the release is picked later."""
    from .sources import HK, clean_url

    def stamp(value):
        dt = datetime.fromisoformat(value)
        return (dt if dt.tzinfo else dt.replace(tzinfo=HK)).astimezone(HK).isoformat()

    versions = [(v, entry.get("received") or entry["day"]) for entry in project.get("cards", [])
                for v in entry["card"].get("versions", [])]
    versions.extend((v, v.get("received")) for v in project.get("releases", []))
    log = {}
    for v, received in versions:
        url = clean_url(v.get("url", ""))
        if not url or not received or not v.get("tag") or v.get("kind") not in ("stable", "preview"):
            continue
        try:
            at, published = stamp(received), stamp(v.get("at"))
        except (TypeError, ValueError, OverflowError):
            continue
        if published > at and published[:10] != at[:10]:
            continue
        note = reviewed().get(url) or v.get("note") or {}
        text = note.get("text")
        quotes = release_excerpt(v.get("highlights")).splitlines()
        quote = next((s for s in quotes if not re.search(
            r"(?i)sha256|checksums?|prebuilt archives?|verify your download|full changelog|^what.s new|^[^:]{1,90}:$", s)), "")
        row = log.setdefault(url, dict(url=url, at=at, published=published, tag=v["tag"],
            stable=v["kind"] == "stable", line=channel(v)[1]))
        row["at"] = min(row["at"], at)
        if text:
            row["text"] = text
            row.pop("quote", None)
        elif quote and "text" not in row:
            row.setdefault("quote", quote)
    return sorted(log.values(), key=lambda v: (v["at"], v["published"]), reverse=True)


def release_change(version, previous):
    note = reviewed().get(version["url"]) or version.get("note") or {}
    prior = next((v for v in previous if channel(v) == channel(version) and v["at"] < version["at"]), None)
    tag = version["tag"]
    before = prior["tag"] if prior and prior["tag"] != tag else ""
    kind = "正式版" if version["kind"] == "stable" else "预览版"
    return dict(label=kind + " " + tag, before=before, text=note.get("text", ""),
                major=bool(note.get("major") and version["kind"] == "stable"),
                url=version["url"], published=version["at"], tag=tag, channel=channel(version))


def project_queue(editions, projects, *, read_dates=None):
    """One row per known project. Use first observation of an update, not the tag's release day."""
    if not editions:
        return []
    end = max(e["date"] for e in editions)
    cutoff = str(date.fromisoformat(end) - timedelta(days=29))
    timelines = {p["latest"]["id"]: [] for p in projects}
    latest, known, last_star, last_change = {}, {}, {}, {}
    for issue in sorted(editions, key=lambda e: e["date"]):
        day = issue["date"]
        at = issue.get("updated") or issue.get("observed") or day + "T00:00:00+08:00"
        by_id = {c["id"]: c for c in issue["cards"]}
        events = {}
        for key, card in by_id.items():
            first = key not in latest
            latest[key] = card
            releases = known.setdefault(key, {})
            changes = [d for d in card.get("developments", []) if d["url"] not in releases]
            for v in card.get("versions", []):
                releases.setdefault(v["url"], v)
            if first or changes:
                events[key] = dict(first=first, changes=changes, picked=True)
        for v in issue.get("release_notices", []):
            key = v["id"]
            if key not in latest or v["url"] in known[key]:
                continue
            prior = sorted(known[key].values(), key=lambda x: x["at"], reverse=True)
            delta = release_change(v, prior)
            known[key][v["url"]] = v
            event = events.setdefault(key, dict(first=False, changes=[], picked=key in by_id))
            if not any(d["url"] == v["url"] for d in event["changes"]):
                event["changes"].append(delta)
        for row in issue.get("observations", []):
            key = row["id"]
            if key not in latest:
                continue
            prior = last_star.get(key)
            if prior and prior["observed"] >= row["observed"]:
                continue
            last_star[key] = row
            if prior and key not in events and prior["stars"] != row["stars"]:
                events[key] = dict(first=False, changes=[], picked=key in by_id,
                    heat=dict(before=prior["observed"], after=row["observed"],
                              gain=row["stars"]-prior["stars"], stars=row["stars"]))
        if read_dates is not None:
            for key, event in events.items():
                if event["first"] or event["changes"]:
                    last_change[key] = at
            for key in by_id:
                read_dates[key, day] = last_change[key]
        for key, event in events.items():
            if day < cutoff:
                continue
            level = ("new" if event["first"] else "major" if any(c.get("major") for c in event["changes"])
                     else "update" if event["changes"] else "heat")
            timelines[key].append(dict(day=day, at=at, level=level, **event))
    return [dict(card=latest[key], events=events[::-1]) for key, events in timelines.items() if events]


def reading_dates(editions, projects):
    """An identical re-pick should not become unread just because the star count changed."""
    changes = {}
    events = project_queue(editions, projects, read_dates=changes)
    as_of = max((e["date"] for e in editions), default="")
    if not as_of:
        return {}
    cutoff = str(date.fromisoformat(as_of) - timedelta(days=6))
    recent = {}
    for row in events:
        key = row["card"]["id"]
        for event in row["events"]:
            if event["level"] == "heat":
                continue
            if event["day"] >= cutoff:
                recent.setdefault(key, event["at"])
    for edition in editions:
        for card in edition["cards"]:
            card["read_at"] = changes[card["id"], edition["date"]]
    for project in projects:
        card = project["latest"]
        latest = card.get("read_at") or card.get("observed") or ""
        project["read_at"] = max([latest, *(v["received"] for v in project.get("since_pick", []))])
        card["release_log"] = release_log(project)
    return recent
