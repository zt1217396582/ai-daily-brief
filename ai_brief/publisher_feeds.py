"""Read a small set of dated publisher leads before editorial selection."""
import re
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

import httpx

from .sources import AGENT, HK, clean_url


FEEDS = {
    "https://openai.com/news/rss.xml": "/index/",
    "https://github.blog/changelog/feed/": "/changelog/",
    "https://engineering.fb.com/feed/": "/",
    "https://huggingface.co/blog/feed.xml": "/blog/",
    "https://blog.google/innovation-and-ai/technology/ai/rss/": "/",
    "https://nvidianews.nvidia.com/rss.xml": "/news/",
    "https://www.ithome.com/rss/": "/",
    "https://techcrunch.com/category/artificial-intelligence/feed/": "/",
    "https://arstechnica.com/ai/feed/": "/",
    "https://www.leiphone.com/feed": "/category/",
    "https://news.mit.edu/rss/topic/artificial-intelligence2": "/",
    "https://research.google/blog/rss/": "/blog/",
    "https://www.microsoft.com/en-us/research/feed/": "/en-us/research/blog/",
}
MAX_FEED_BYTES = 2_500_000
AI_HEADLINE = re.compile(r"(?<![a-z])ai(?![a-z])|人工智能|大模型|语言模型|智能体|机器学习|"
                         r"深度学习|生成式|算力|英伟达|英偉達|openai|chatgpt|gemini|claude|deepseek|qwen", re.I)


def feed_candidates(xml, feed, day, limit=2):
    channel = ET.fromstring(xml).find("channel")
    if channel is None:
        raise ValueError("Missing RSS channel")
    entries = {}
    host, path = urlsplit(feed).hostname, FEEDS[feed]
    for item in channel.findall("item"):
        target = clean_url((item.findtext("link") or item.findtext("guid") or "").strip())
        address = urlsplit(target)
        title = (item.findtext("title") or "").strip()
        if (not title or address.scheme != "https" or address.hostname != host
                or not address.path.startswith(path) or address.path.rstrip("/") == path.rstrip("/")):
            continue
        if host in ("github.blog", "engineering.fb.com") and not re.search(
                r"copilot|agent|llm|model|inference|machine learning|\bai\b", title, re.I):
            continue
        if host == "www.ithome.com" and (not re.fullmatch(r"/\d+/\d+/\d+\.htm", address.path)
                                          or not AI_HEADLINE.search(title)):
            continue
        if host == "www.leiphone.com" and (not re.fullmatch(r"/category/[\w-]+/[A-Za-z0-9]+\.html", address.path)
                                           or not AI_HEADLINE.search(title)):
            continue
        if host == "news.mit.edu" and not re.fullmatch(r"/\d{4}/[a-z0-9-]+/?", address.path):
            continue
        if host == "techcrunch.com" and not re.fullmatch(r"/\d{4}/\d{2}/\d{2}/[^/]+/?", address.path):
            continue
        if host == "arstechnica.com" and not re.fullmatch(r"/[\w-]+/\d{4}/\d{2}/[^/]+/?", address.path):
            continue
        try:
            stamp = parsedate_to_datetime(item.findtext("pubDate") or "")
            if stamp.tzinfo is None or stamp.astimezone(HK).date() != day:
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        entries.setdefault(target.rstrip("/"), {"url": target, "title": title, "published": stamp.isoformat(), "feed": feed})
        if len(entries) >= limit:
            break
    return entries


def fetch_feed(url):
    with httpx.stream("GET", url, headers={"User-Agent": AGENT}, timeout=10) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_bytes(65536):
            data.extend(chunk)
            if len(data) > MAX_FEED_BYTES:
                raise ValueError("Publisher feed exceeds size limit")
    return bytes(data)


def discover_feeds(day, fetch=fetch_feed):
    def inspect(feed):
        try:
            return feed_candidates(fetch(feed), feed, day)
        except (httpx.HTTPError, OSError, ValueError, ET.ParseError):
            return None

    entries, unavailable = {}, []
    with ThreadPoolExecutor(max_workers=min(8, len(FEEDS))) as pool:
        for url, found in zip(FEEDS, pool.map(inspect, FEEDS)):
            if found is None:
                unavailable.append(url)
            else:
                entries.update(found)
    return {"entries": entries, "checked": list(FEEDS), "unavailable": unavailable}
