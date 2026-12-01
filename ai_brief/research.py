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
PAPER_DATES = {"journal_online": "期刊在线发表", "publication_online": "论文在线发表",
               "online_month": "在线发表月份（出版方未列日）", "preprint_v1": "预印本首版提交（香港日期）"}
ARXIV_PATH = re.compile(r"/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?/?")


def read_record(reader, url):
    with reader.stream("GET", url, timeout=5) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_bytes(32768):
            data.extend(chunk)
            if len(data) > 512_000:
                raise ValueError("oversized paper record")
        return bytes(data)


def crossref_record(reader, address, doi, kind):
    endpoint = "https://api.crossref.org/works/" + doi
    item = json.loads(read_record(reader, endpoint))["message"]
    canonical = urlsplit(item["resource"]["primary"]["URL"])
    same_article = (canonical.hostname, canonical.path.rstrip("/")) == (address.hostname, address.path.rstrip("/"))
    if str(item["DOI"]).lower() != doi or not same_article:
        return {}
    parts, = item["published-online"]["date-parts"]
    if len(parts) == 2:
        year, month = parts
        record = {"period": date(year, month, 1).isoformat()[:7], "date_kind": "online_month"}
    else:
        record = {"date": date(*parts).isoformat(), "date_kind": kind}
    record["date_source"] = endpoint
    title = item.get("title")
    if isinstance(title, list) and title and isinstance(title[0], str):
        record["title"] = title[0]
    return record


def preprint_record(reader, identifier):
    endpoint = "https://arxiv.org/abs/" + identifier
    page = BeautifulSoup(read_record(reader, endpoint), "html.parser")
    identity = page.select_one('meta[name="citation_arxiv_id"][content]')
    history = page.select_one(".submission-history")
    if not identity or identity["content"] != identifier or not history:
        return {}
    first = re.search(r"\[v1\]\s*([A-Z][a-z]{2}, \d{1,2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}:\d{2} (?:UTC|GMT))",
                      history.get_text(" ", strip=True))
    if not first:
        return {}
    stamp = parsedate_to_datetime(first[1]).astimezone(HK).date().isoformat()
    title = page.select_one('meta[name="citation_title"][content]')
    return {"date": stamp, "date_kind": "preprint_v1", "date_source": endpoint,
            **({"title": title["content"]} if title else {})}


def institutional_preprint(reader, link):
    page = BeautifulSoup(read_record(reader, link), "html.parser")
    canonical = page.select_one('link[rel~="canonical"][href]')
    body = page.select_one("main.single-publication")
    if not canonical or canonical["href"].rstrip("/") != link.rstrip("/") or not body:
        return {}
    heading = body.select_one("h1")
    ids = set()
    for ref in body.select("aside a[href]"):
        url = urlsplit(ref["href"])
        if url.hostname == "arxiv.org" and (match := ARXIV_PATH.fullmatch(url.path)):
            if ref.get_text(" ", strip=True).casefold() in {"publication", "preprint"}:
                ids.add(match[1])
    if len(ids) != 1 or not heading:
        return {}
    record = preprint_record(reader, ids.pop())
    title = " ".join(record.get("title", "").split()).casefold()
    return record if title and title == heading.get_text(" ", strip=True).casefold() else {}


def paper_record(link, reader):
    """Bind scholarly dates to the specific linked paper; a missing date still leaves a readable link."""
    try:
        address = urlsplit(link)
        if address.hostname == "www.nature.com" and (match := re.fullmatch(r"/articles/(s\d{5}-\d{3}-\d{5}-[\dx])/?", address.path, re.I)):
            return crossref_record(reader, address, "10.1038/" + match[1].lower(), "journal_online")
        if address.hostname == "dl.acm.org" and (match := re.fullmatch(r"/doi/(10\.1145/\d+\.\d+)/?", address.path)):
            return crossref_record(reader, address, match[1], "publication_online")
        if address.hostname == "arxiv.org" and (match := ARXIV_PATH.fullmatch(address.path)):
            return preprint_record(reader, match[1])
        if address.hostname == "www.microsoft.com" and re.fullmatch(r"/en-us/research/publication/[a-z0-9-]+/?", address.path):
            return institutional_preprint(reader, "https://www.microsoft.com" + address.path)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError):
        pass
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
