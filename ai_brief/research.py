"""Look up the date of a paper explicitly linked by an institutional research article."""
import json
import re
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

HK = ZoneInfo("Asia/Hong_Kong")
PAPER_DATES = {"journal_online": "期刊在线发表", "preprint_v1": "预印本首版提交（香港日期）"}


def paper_record(link, reader):
    """Return an optional, independently checkable date; a paper can still be read without it."""
    address = urlsplit(link)
    nature = re.fullmatch(r"/articles/(s\d{5}-\d{3}-\d{5}-[\dx])/?", address.path, re.I)
    preprint = re.fullmatch(r"/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?/?", address.path)
    if address.hostname == "www.nature.com" and nature:
        doi = "10.1038/" + nature[1].lower()
        endpoint = "https://api.crossref.org/works/" + doi
    elif address.hostname == "arxiv.org" and preprint:
        endpoint = "https://arxiv.org/abs/" + preprint[1]
    else:
        return {}
    try:
        with reader.stream("GET", endpoint, timeout=5) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_bytes(32768):
                data.extend(chunk)
                if len(data) > 512_000:
                    return {}
        if address.hostname == "www.nature.com":
            item = json.loads(data)["message"]
            canonical = urlsplit(item["resource"]["primary"]["URL"])
            same_article = (canonical.hostname, canonical.path.rstrip("/")) == (address.hostname, address.path.rstrip("/"))
            if str(item["DOI"]).lower() != doi or not same_article:
                return {}
            parts, = item["published-online"]["date-parts"]
            stamp = date(*parts).isoformat()
            title = item.get("title", [])
            return {"date": stamp, "date_kind": "journal_online", "date_source": endpoint,
                    **({"title": title[0]} if title and isinstance(title[0], str) else {})}
        page = BeautifulSoup(bytes(data), "html.parser")
        identity = page.select_one('meta[name="citation_arxiv_id"][content]')
        history = page.select_one(".submission-history")
        if not identity or identity["content"] != preprint[1] or not history:
            return {}
        first = re.search(r"\[v1\]\s*([A-Z][a-z]{2}, \d{1,2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}:\d{2} (?:UTC|GMT))",
                          history.get_text(" ", strip=True))
        if not first:
            return {}
        stamp = parsedate_to_datetime(first[1]).astimezone(HK).date().isoformat()
        title = page.select_one('meta[name="citation_title"][content]')
        return {"date": stamp, "date_kind": "preprint_v1", "date_source": endpoint,
                **({"title": title["content"]} if title else {})}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError):
        return {}


def older_research(day, article):
    # A date-only journal record can differ by one calendar day across time zones.
    stamp = (article.get("research_paper") or {}).get("date")
    return bool(stamp and stamp < (day - timedelta(days=1)).isoformat())


def current_release_language(text, day, article):
    """Check the author's timing for a claimed release of previously documented research."""
    actions = r"releas(?:e|ed|ing)|launch(?:ed|ing)?|open[- ]sourc(?:e|ed|ing)|publish(?:ed|ing)?|unveil(?:ed|ing)?|announc(?:e|ed|ing)|availab(?:le|ility)"
    if not re.search(r"\b(?:" + actions + r")\b", text, re.I):
        return False
    now = r"\b(?:today|this morning|this afternoon|tonight|just released|now available|now publicly available|now open[- ]source)\b"
    present = r"\b(?:we(?: are|['’]re)|(?:the team|[A-Z][\w-]+) is) (?:now )?(?:releasing|launching|open[- ]sourcing|publishing|unveiling|announcing)\b"
    marks = [now, present, r"\bwe (?:hereby |now )(?:release|launch|publish|open[- ]source)\b"]
    local = "America/New_York" if urlsplit(article["url"]).hostname == "news.mit.edu" else "America/Los_Angeles"
    published = datetime.fromisoformat(article["published"])
    days = {day}
    if published.tzinfo:
        days.add(published.astimezone(ZoneInfo(local)).date())
    for candidate in days:
        month = candidate.strftime("%B")
        marks.extend([re.escape(candidate.isoformat()), rf"\b{month} {candidate.day}(?:st|nd|rd|th)?(?:,? {candidate.year})?\b(?!,?\s*\d{{4}})",
                      rf"\b{candidate.day} {month}(?: {candidate.year})?\b(?!,?\s*\d{{4}})"])
    noncurrent = r"\b(?:not|never|will|might|may|plan(?:s|ning)? to|hope(?:s)? to|expect(?:s)? to)\s+(?:be\s+|yet\s+)?(?:" + actions + r")\b"
    for clause in re.split(r"(?<=[.!?;])\s+|\bbut\b", text, flags=re.I):
        if re.search(noncurrent, clause, re.I) or not re.search(r"\b(?:" + actions + r")\b", clause, re.I):
            continue
        if any(re.search(marker, clause, re.I) for marker in marks):
            return True
    return False
