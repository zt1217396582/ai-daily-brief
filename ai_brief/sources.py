"""读取公开网页，仅接受能在原文中验证的发布时间与正文。"""
import ipaddress
import json
import re
import socket
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from html import escape
from typing import NamedTuple
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup, Tag

from .research import ARXIV_PATH, paper_record

HK = ZoneInfo("Asia/Hong_Kong")
MAX_BYTES = 2_500_000
MAX_BODY_CHARS = 18_000
AGENT = "AI-Daily-Brief/1.0 (public article reader)"
NUMERIC_TERM = re.compile(r"[a-z]*\d+(?:\.\d+)*(?:[a-z]+|%)?")
NEWS_BYLINE_TIME = re.compile(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2}) (\d{1,2}):(\d{2})(?::(\d{2}))?")


def clean_url(url, *, keep_fragment=False):
    try:
        p = urlsplit(url)
        if p.scheme not in ("https", "http") or not p.hostname or p.username or p.password:
            return ""
        if p.port not in (None, 80, 443) or any(c.isspace() for c in url):
            return ""
        query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                 if not k.lower().startswith("utm_") and k not in ("fbclid", "gclid")]
        path = p.path or "/"
        if p.hostname == "www.info.gov.hk" and re.fullmatch(r"/gia/general/\d{6}/\d{2}/P\d+p\.htm", path):
            path = path.removesuffix("p.htm") + ".htm"
        return urlunsplit((p.scheme, p.netloc.lower(), path, urlencode(query), p.fragment if keep_fragment else ""))
    except (TypeError, ValueError):
        return ""


def article_schema(soup):
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.get_text())
        except (ValueError, RecursionError):
            continue
        queue = data if isinstance(data, list) else [data]
        for node in queue:
            if not isinstance(node, dict):
                continue
            kinds = node.get("@type", "")
            if isinstance(kinds, str):
                kinds = [kinds]
            if isinstance(kinds, list) and any(k in ("Article", "NewsArticle", "BlogPosting", "TechArticle", "Report", "ScholarlyArticle", "ReportageNewsArticle") for k in kinds):
                yield node
            for key in ("@graph", "mainEntity"):
                nested = node.get(key)
                if isinstance(nested, (list, dict)):
                    queue.extend(nested if isinstance(nested, list) else [nested])


def zoned_timestamp(value):
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            if parsed.tzinfo is not None:
                return parsed.astimezone(HK)
        except (ValueError, OverflowError):
            pass
    return None


def publication_times(soup, url=""):
    nodes = list(article_schema(soup))
    published_tags = soup.select('meta[property="article:published_time"], meta[itemprop="datePublished"], time[itemprop="datePublished"], time.published[datetime], head meta[name="DCTERMS.issued" i], head meta[name="DC.date.issued" i], head meta[name="pubdate" i], head meta[name="article:published_time"], head meta[name="datePublished" i], article header time[pubdate][datetime]')
    values = [tag.get("content") or tag.get("datetime") for tag in published_tags]
    values.extend(node.get("datePublished") for node in nodes)
    published = next((stamp for value in values if (stamp := zoned_timestamp(value))), None)
    if not url or not published:
        return published, None

    # Only use edits explicitly attached to this article. Widgets often carry unrelated dates.
    def same_page(address):
        return isinstance(address, str) and clean_url(urljoin(url, address)).rstrip("/") == clean_url(url).rstrip("/")
    edits = []
    for node in nodes:
        if zoned_timestamp(node.get("datePublished")) != published:
            continue
        page = node.get("url") or node.get("mainEntityOfPage") or node.get("@id")
        if isinstance(page, dict):
            page = page.get("@id") or page.get("url")
        if same_page(page) or (not page and len(nodes) == 1):
            edits.append(node.get("dateModified"))
    head_published = soup.select_one('head meta[property="article:published_time"]')
    if head_published and zoned_timestamp(head_published.get("content")) == published:
        edits.extend(tag.get("content") for tag in soup.select('head meta[property="article:modified_time"]'))
    stamps = {stamp for value in edits if (stamp := zoned_timestamp(value))}
    modified = stamps.pop() if len(stamps) == 1 else None
    return published, modified if modified and modified.date() > published.date() else None


def publication_time(soup):
    return publication_times(soup)[0]


class ArticleRejected(ValueError):
    """An expected, auditable exclusion of one source."""


def matching_terms(text):
    terms = set(re.findall(r"[a-z0-9][a-z0-9.-]{2,}", text.casefold()))
    for run in re.findall(r"[\u3400-\u9fff]{3,}", text):
        terms.update(run[i:i + 3] for i in range(len(run) - 2))
    return terms


def supported_excerpt(focus, quotes, body):
    """Accept a nominated short phrase only inside a supporting passage and once on the page."""
    text = focus.strip()
    if re.search(r"[\u3400-\u9fff]", text):
        length_ok = 14 <= len(text) <= 50
    else:
        length_ok = 4 <= len(text.split()) <= 8 and 14 <= len(text) <= 72
    if length_ok and any(text in passage for passage in quotes) and body.casefold().count(text.casefold()) == 1:
        return text
    return ""


def evidence_excerpt(quotes, body, claims="", *, keep_sentence=False):
    """Prefer a short, unique quotation containing a fact in the published headline or summary."""
    folded = body.casefold()
    terms = matching_terms(claims)
    numbers = set(NUMERIC_TERM.findall(claims.casefold()))
    candidates = {}
    for passage in quotes:
        clauses = re.split(r"[\r\n。！？；，]", passage)
        if keep_sentence:
            # A qualifier before a Chinese comma often limits who can use the feature.
            clauses = re.split(r"[\r\n。！？；]", passage) + clauses
        for clause in clauses:
            clause = clause.strip()
            words = list(re.finditer(r"\S+", clause))
            spans = [clause] if len(words) <= 8 else [
                clause[first.start():last.end()] for first, last in zip(words, words[7:])]
            if claims and len(words) > 8:
                # A shorter clause can retain a complete quantity or condition in the same word budget.
                for i, first in enumerate(words):
                    for last in words[i + 3:i + 8]:
                        if last.end() == len(clause) or last.group().endswith((",", ".", ":", ";", "!", "?")):
                            spans.append(clause[first.start():last.end()])
            for span in spans:
                if claims:
                    span = span.rstrip(",;:")
                if not 14 <= len(span) <= 72 or span in candidates:
                    continue
                if not claims:
                    if folded.count(span.casefold()) == 1:
                        return span
                    break
                actual = set(NUMERIC_TERM.findall(span.casefold()))
                overlap = len(terms & matching_terms(span)) + 2 * len(numbers & actual)
                following = clause.partition(span)[2]
                cut_number = bool(re.search(r"\b\d+(?:\.\d+)?$", span) and re.match(r"\s+[A-Za-z]", following))
                clause_end = not following or following.startswith((",", ":", ";")) or span.endswith((".", "!", "?"))
                head = re.match(r"[A-Za-z0-9-]+", span)
                named_start = bool(head and head.group().casefold() in terms)
                candidates[span] = (overlap, not cut_number, span == clause, clause_end, named_start)
    for span in sorted(candidates, key=candidates.get, reverse=True):
        if folded.count(span.casefold()) == 1:
            return span
    return ""


def passage_url(url, text):
    source = clean_url(url, keep_fragment=True)
    if not source or not text:
        return ""
    parts = urlsplit(source)
    fragment = parts.fragment.partition(":~:")[0] + ":~:text=" + quote(text, safe="").replace("-", "%2D")
    return urlunsplit(parts._replace(fragment=fragment))


def chinese_version(ref):
    """Return the verified publisher translation recorded for this document."""
    url = clean_url(ref.get("chinese_url"), keep_fragment=True)
    original = clean_url(ref.get("url"), keep_fragment=True)
    if (url and original and url != original and urlsplit(url).scheme == "https"
            and urlsplit(url).hostname == urlsplit(original).hostname):
        return url
    return ""


def material_url(ref):
    if ref.get("passage"):
        return passage_url(ref["url"], ref["passage"])
    return clean_url(ref["url"], keep_fragment=True)


def embedded_state(soup, name):
    for script in soup.find_all("script"):
        raw = (script.string or "").lstrip()
        if not raw.startswith(name):
            continue
        variable, sep, value = raw.partition("=")
        if variable.strip() == name and sep:
            try:
                return json.JSONDecoder().raw_decode(value.lstrip())[0]
            except (ValueError, RecursionError):
                continue
    return {}


class PublisherArticle(NamedTuple):
    published: datetime
    title: str
    root: Tag
    date_only: bool = False
    credit: str = ""
    first_published_url: str = ""


def xinhua_wire(host, path):
    return bool(re.fullmatch(r"www(?:\d*\.xinhuanet\.com|\.news\.cn)", host)
                and re.fullmatch(r"/(?:[\w-]+/)*\d{8}/[0-9a-f]{32}/c\.html", path))


def xinhua_article(soup, address):
    if xinhua_wire(address.hostname or "", address.path):
        byline, title, body = (soup.select_one(s) for s in (".mheader .info", ".head-line h1 .title", "#detailContent"))
        credit = byline.select_one("span") if byline else None
    elif (address.hostname == "app.xinhuanet.com" and address.path == "/news/article.html"
          and any(k == "articleId" and re.fullmatch(r"\d{8}[a-f0-9]{32}", v) for k, v in parse_qsl(address.query))):
        byline, title, body = (soup.select_one(s) for s in (".article_auth", ".article_title", "#detail-content"))
        credit = byline.select_one(".name_nolink, .name") if byline else None
    else:
        return None
    if not byline or not title or not body:
        return None
    stamp = re.search(r"\b\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\b", byline.get_text(" ", strip=True))
    if stamp:
        try:
            published = datetime.strptime(stamp[0], "%Y-%m-%d %H:%M:%S").replace(tzinfo=HK)
            label = re.sub(r"^来源\s*[:：]\s*", "", credit.get_text(" ", strip=True)) if credit else ""
            return PublisherArticle(published, title.get_text(" ", strip=True), body, credit=label)
        except ValueError:
            pass
    return None


def beijing_article(soup, address):
    path = re.search(r"/(\d{6})/t(\d{8})_\d+\.html$", address.path)
    if not path or not path[2].startswith(path[1]):
        return None
    portal = address.hostname == "www.beijing.gov.cn"
    header = soup.select_one(".header" if portal else ".article-head")
    body = soup.select_one("#mainText .trs_editor_view" if portal else ".detailed-content .trs_editor_view")
    heading = header.select_one("h1") if header else None
    if not heading or not body:
        return None
    metadata = {tag["name"]: tag["content"].strip() for tag in soup.select("meta[name][content]")}
    title = heading.get_text(" ", strip=True)
    credit = metadata.get("ContentSource")
    stamps = {tag.get_text(" ", strip=True) for tag in header.select("#othermessage span" if portal else ".media-info span")}
    try:
        published = datetime.strptime(metadata.get("PubDate", ""), "%Y-%m-%d %H:%M").replace(tzinfo=HK)
    except ValueError:
        return None
    shown = published.strftime("%Y-%m-%d %H:%M" if portal else "%Y-%m-%d")
    if (metadata.get("ArticleTitle") == title and credit and published.strftime("%Y%m%d") == path[2]
            and "日期：" + shown in stamps and "来源：" + credit in stamps):
        return PublisherArticle(published, title, body, date_only=not portal, credit=credit)
    return None


def cna_article(soup, path):
    story_id = re.search(r"-(\d+)/?$", path)
    story = soup.select_one(f'article.node--article-content[data-node-id="{story_id[1]}"]') if story_id else None
    if not story or story.get("about") != path.rstrip("/"):
        return None
    title, byline, credit, body = (story.select_one(selector) for selector in (
        "h1", ".article-publish", ".source--with-label", ".block-field-blocknodearticlefield-content"))
    if not (title and byline and credit and body) or title.get_text(" ", strip=True) != story.get("data-node-title"):
        return None
    stamp = byline.find(string=lambda value: value and value.strip(), recursive=False)
    try:
        published = datetime.strptime((stamp or "").strip(), "%d %b %Y %I:%M%p").replace(tzinfo=HK)
    except ValueError:
        return None
    origin = re.fullmatch(r"Source:\s*(.+?)(?:/[a-z]{1,4}(?:\([a-z]{1,4}\))?)?", credit.get_text(" ", strip=True))
    if not origin:
        return None
    for game in body.select(".in-article-games"):
        game.decompose()
    original = ""
    last = body.find_all("p")
    if last and (link := last[-1].find("a", href=True)):
        name = link.get_text(" ", strip=True)
        sentence = last[-1].get_text(" ", strip=True).rstrip(". ").casefold()
        if (name.casefold().removeprefix("the ") == origin[1].casefold().removeprefix("the ")
                and sentence == "this story was first published in " + name.casefold()):
            target = clean_url(link["href"])
            if urlsplit(target).path.strip("/") and urlsplit(target).hostname != "www.channelnewsasia.com":
                original = target
    return PublisherArticle(published, title.get_text(" ", strip=True), body, credit=origin[1], first_published_url=original)


def steam_announcement(soup, announcement_id):
    store = soup.select_one("[data-partnereventstore]")
    canonical = soup.select_one('meta[property="og:url"][content]')
    published = publication_time(soup)
    if not store or not canonical or not published:
        raise ArticleRejected("unverified_announcement")
    try:
        events = json.loads(store["data-partnereventstore"])
    except (ValueError, RecursionError):
        raise ArticleRejected("unverified_announcement") from None
    if not isinstance(events, list):
        raise ArticleRejected("unverified_announcement")
    for event in events:
        if not isinstance(event, dict) or event.get("published") != 1 or event.get("hidden"):
            continue
        note = event.get("announcement_body")
        if not isinstance(note, dict) or str(note.get("gid")) != announcement_id:
            continue
        address = f"https://store.steampowered.com/news/group/{note.get('clanid')}/view/{event.get('gid')}"
        if clean_url(canonical["content"]).rstrip("/") != address or note.get("headline") != event.get("event_name"):
            continue
        if note.get("posttime") != int(published.timestamp()):
            raise ArticleRejected("conflicting_publication_time")
        if not isinstance(note.get("headline"), str) or not isinstance(note.get("body"), str):
            continue
        # Adjacent announcements share this page. Translate only the matched announcement's editorial blocks.
        blocks = []
        for _, block in re.findall(r"\[(p|h[1-6])\](.*?)\[/\1\]", escape(note["body"]), re.I | re.S):
            block = re.sub(r'\[url=&quot;(https?://[^\]]+?)&quot;\](.*?)\[/url\]', r'<a href="\1">\2</a>', block, flags=re.I | re.S)
            blocks.append("<p>" + re.sub(r"\[/?(?:b|i|u)\]", "", block, flags=re.I) + "</p>")
        body = BeautifulSoup("<article>" + "".join(blocks) + "</article>", "html.parser").article
        if soup.html and soup.html.get("lang"):
            body["lang"] = soup.html["lang"]
        return PublisherArticle(published, note["headline"], body)
    raise ArticleRejected("unverified_announcement")


def local_byline(soup, host, path):
    """Publisher-specific datelines. A URL, generic meta date or last edit is never enough."""
    def label(selector):
        node = soup.select_one(selector)
        return node.get_text(" ", strip=True) if node else ""

    og = soup.select_one('meta[property="og:title"][content]')
    title = og["content"].strip() if og else ""
    credit = ""
    date_only = False
    if host == "www.news.gov.hk" and re.fullmatch(r"/chi/\d{4}/\d{2}/\d{8}/\d{8}_\d+_\d+\.html", path):
        root = soup.select_one(".newsdetail-content")
        if not root or label("h1.news-title") != title or not label(".news-date"):
            return
        stamp = datetime.strptime(label(".news-date"), "%Y年%m月%d日").replace(tzinfo=HK)
        meta = soup.select_one('meta[name="date"][content]')
        full = zoned_timestamp(meta["content"]) if meta else None
        if (full and full.date() != stamp.date()) or stamp.strftime("/%Y/%m/%Y%m%d/%Y%m%d_") not in path:
            raise ArticleRejected("conflicting_publication_time")
        stamp, date_only = full or stamp, not full
    elif host == "www.itib.gov.hk" and re.fullmatch(r"/(?:zh-cn|zh-hk|en)/blog/\d{4}/bg_\d{8}\.html", path):
        root = soup.select_one(".blog-content")
        match = re.search(r"\((\d{1,2}/\d{1,2}/\d{4})\)$", title)
        if not match or title != label("h1.mainTitle"):
            return
        stamp = datetime.strptime(match[1], "%d/%m/%Y").replace(tzinfo=HK)
        if not path.endswith(stamp.strftime("/%Y/bg_%Y%m%d.html")):
            raise ArticleRejected("conflicting_publication_time")
        date_only = True
    elif host == "www.hkcna.hk" and re.fullmatch(r"/hk/content/s[a-f0-9]+\.html", path):
        root = soup.select_one("#story-content-id")
        stamp = datetime.strptime(label(".story-publish-time"), "%Y-%m-%d %H:%M").replace(tzinfo=HK)
    elif host == "www.donews.com" and re.fullmatch(r"/news/detail/\d+/\d+\.html", path):
        root = soup.select_one("#content.general-article")
        stamp = datetime.strptime(label(".general-content-info .general-info-left"),
                                  "%Y-%m-%d %H:%M:%S").replace(tzinfo=HK)
    elif host == "finance.eastmoney.com" and re.fullmatch(r"/a/\d{8,}\.html", path):
        root = soup.select_one("#ContentBody")
        title = label(".topbox div.title")
        stamp = datetime.strptime(label(".tipbox .infos .item:first-child"), "%Y年%m月%d日 %H:%M").replace(tzinfo=HK)
        credit = re.sub(r"^来源[：:]\s*", "", label(".tipbox .infos .item:nth-child(2)"))
        if not credit or not title or not soup.title or not soup.title.text.strip().startswith(title):
            return
    else:
        return
    if root and title:
        return PublisherArticle(stamp, title, root, date_only, credit[:100])


DATED_OUTLETS = {"www.infoq.cn", "www.geekpark.net", "www.apple.com", "openai.com",
                 "institute.anthropic.com", "news.rthk.hk", "www.solidot.org", "cloud.google.com"}


def article_by_day(soup, address):
    """Read the date attached to the headline, never a footer, recommendation or fetch date."""
    host, path = address.hostname, address.path
    canonical = soup.select_one('head link[rel~="canonical"][href]')
    if not canonical:
        return
    target = urlsplit(urljoin(address.geturl(), canonical["href"]))
    if target.hostname != host or target.path.rstrip("/") != path.rstrip("/"):
        return
    if host == "www.solidot.org" and path=="/story" and re.fullmatch(r"sid=\d+",address.query):
        if target.query!=address.query:
            return
        heading=soup.select_one(".articles .ct_tittle h2")
        root=soup.select_one(".articles .p_mainnew")
        label=soup.select_one(".articles .talk_time")
        stamp=re.search(r"发表于\s*(\d{4}年\d{1,2}月\d{1,2}日\s+\d{1,2}时\d{1,2}分)",label.get_text(" ",strip=True)) if label else None
        if not stamp or len(soup.select(".articles .talk_time"))!=1:
            return
        stamp,pattern=stamp[1],"%Y年%m月%d日 %H时%M分"
    elif host=="news.rthk.hk" and re.fullmatch(r"/rthk/(ch|en)/component/k2/\d+-\d{8}\.htm",path):
        heading=soup.select_one("h1")
        root=soup.select_one(".items_content .itemFullText")
        label=soup.select_one(".items_content .createddate")
        stamp,pattern=label.get_text(strip=True) if label else "","%Y-%m-%d HKT %H:%M"
    elif host=="cloud.google.com" and path.startswith("/blog/"):
        label=soup.select_one('head meta[name="published_time"][content]')
        heading=soup.select_one("article h1")
        root=soup.select_one("article")
        stamp=zoned_timestamp(label["content"]) if label else None
        if stamp and heading and root:
            return PublisherArticle(stamp,heading.get_text(" ",strip=True),root)
        return
    elif host == "www.infoq.cn" and re.fullmatch(r"/article/[\w-]+/?", path):
        heading = soup.select_one(".article-widget-head h1.article-title")
        label = soup.select_one(".date-channel-detail .read-time > li:first-child")
        root = soup.select_one("article .ProseMirror")
        stamp = label.find(string=True, recursive=False) if label else ""
        pattern = "%Y-%m-%d"
    elif host == "www.geekpark.net" and re.fullmatch(r"/news/\d+/?", path):
        heading = soup.select_one("h1.topic-title")
        label = soup.select_one("article .release-date")
        root = soup.select_one("article .article-content")
        stamp, pattern = label.get_text(strip=True) if label else "", "%Y/%m/%d"
    elif host == "www.apple.com" and re.fullmatch(r"/hk/(?:en/)?newsroom/\d{4}/\d{2}/[\w-]+/?", path):
        heading = soup.select_one("article h1.hero-headline")
        label = soup.select_one("article .category-eyebrow__date")
        # Apple's own text copy excludes the image gallery, navigation and press contacts.
        root = soup.select_one("article .docsanddownloads__link .visuallyhidden")
        stamp, pattern = label.get_text(strip=True) if label else "", "%d %B %Y"
        if path.startswith("/hk/newsroom/"):
            stamp,pattern=re.sub(r"\s+","",stamp),"%Y年%m月%d日"
    elif host == "openai.com" and re.fullmatch(r"/index/[\w-]+/?", path):
        heading = soup.select_one("main article h1")
        label = heading.find_previous_sibling("p") if heading else None
        root = soup.select_one("main article")
        stamp, pattern = label.get_text(strip=True) if label else "", "%B %d, %Y"
    elif host == "institute.anthropic.com" and path.endswith("/analysis/"):
        heading = soup.select_one("main section.intro h1")
        label = soup.select_one("main section.intro .date")
        root = soup.select_one(".story main")
        fields = label.get_text(" ", strip=True).split("·") if label else []
        stamp, pattern = fields[1] if len(fields) >= 2 else "", "%b %d, %Y"
    else:
        return
    if not stamp or not root or not heading:
        return
    date_value = datetime.strptime(" ".join(stamp.split()), pattern).replace(tzinfo=HK)
    if host == "www.apple.com" and date_value.strftime("/%Y/%m/") not in path:
        return
    if host=="news.rthk.hk" and not path.endswith(date_value.strftime("-%Y%m%d.htm")):
        return
    return PublisherArticle(date_value, heading.get_text(" ",strip=True), root, date_only="%H" not in pattern)


def publisher_article(soup, url):
    address = urlsplit(url)
    host = address.hostname or ""
    try:
        if host in DATED_OUTLETS and (item := article_by_day(soup, address)):
            return item
        if byline := local_byline(soup, host, address.path):
            return byline
    except ArticleRejected:
        raise
    except ValueError:
        pass
    if host == "www.atyun.com" and re.fullmatch(r"/[0-9]+\.html", address.path):
        container = soup.select_one(".article_cont")
        if container and soup.title:
            title = container.select_one(":scope > .article_tit > h2")
            byline = container.select_one(":scope > .article_tit .article_tit_info > span:first-child")
            body = container.select_one(":scope > .article_details")
            label = title.get_text(" ", strip=True) if title else ""
            stamp = re.fullmatch(r"(\d{4}年\d{1,2}月\d{1,2}日)\s+由 .{1,60} 发表",
                                 byline.get_text(" ", strip=True)) if byline else None
            if body and stamp and label and soup.title.get_text(strip=True).split("|")[0].strip() == label:
                try:
                    published = datetime.strptime(stamp[1], "%Y年%m月%d日").replace(tzinfo=HK)
                except ValueError:
                    return None
                attribution = body.find(recursive=False, name="div", string=re.compile(r"^文章来源[：:]"))
                credit = re.sub(r"^文章来源[：:]\s*", "", attribution.get_text(strip=True)) if attribution else ""
                return PublisherArticle(published, label, body, date_only=True, credit=credit)
    if host == "epaper.qlwb.com.cn" and (edition := re.fullmatch(r"/qlwb/content/(\d{8})/Articel([A-Z]\d{2})\d{3}SA\.htm", address.path)):
        heading, body, byline = soup.select_one("h2"), soup.select_one("#contenttext"), soup.select_one(".shijian")
        masthead = soup.title.get_text(" ", strip=True) if soup.title else ""
        stamp = re.fullmatch(r"齐鲁晚报\s+(\d{4}年\d{1,2}月\d{1,2}日)", byline.get_text(" ", strip=True)) if byline else None
        if stamp and heading and body and (edition[2] + "版") in masthead and stamp[1] in masthead:
            try:
                published = datetime.strptime(stamp[1], "%Y年%m月%d日").replace(tzinfo=HK)
            except ValueError:
                return None
            if published.strftime("%Y%m%d") == edition[1]:
                return PublisherArticle(published, heading.get_text(" ", strip=True), body, date_only=True)
    if host == "news.mit.edu" and re.fullmatch(r"/\d{4}/[a-z0-9-]+/?", address.path):
        canonical = soup.select_one('link[rel~="canonical"][href]')
        heading = soup.select_one("main h1")
        byline = soup.select_one("article .news-article--publication-date time[datetime]")
        body = soup.select_one("article .news-article--content--body--inner")
        if heading and byline and body and canonical and clean_url(canonical["href"]) == clean_url(url):
            try:
                stamp = datetime.fromisoformat(byline["datetime"].replace("Z", "+00:00"))
            except ValueError:
                return None
            if stamp.tzinfo:
                return PublisherArticle(stamp.astimezone(HK), heading.get_text(" ", strip=True), body)
    if host == "steamcommunity.com" and (match := re.fullmatch(r"/groups/[\w-]+/announcements/detail/(\d+)/?", address.path)):
        return steam_announcement(soup, match[1])
    if host == "www.mofcom.gov.cn" and re.fullmatch(r"/[\w/-]+/art/\d{4}/art_[\da-f]{32}\.html", address.path):
        meta = {tag["name"]: tag["content"].strip() for tag in soup.select("meta[name][content]")}
        heading = soup.select_one(".jgLBox > .art-title")
        body = heading.parent if heading else None
        title = heading.get_text(" ", strip=True) if heading else ""
        if (title and body and meta.get("Url") == address.path and meta.get("ArticleTitle") == title
                and meta.get("SiteDomain") == host):
            try:
                stamp = datetime.strptime(meta.get("PubDate", ""), "%Y-%m-%d %H:%M").replace(tzinfo=HK)
            except ValueError:
                return None
            return PublisherArticle(stamp, title, body, credit=meta.get("ContentSource", ""))
    if host == "www.channelnewsasia.com":
        return cna_article(soup, address.path)
    if host in ("www.beijing.gov.cn", "kw.beijing.gov.cn"):
        return beijing_article(soup, address)
    if host == "www.news.cn" or host.endswith(".xinhuanet.com"):
        return xinhua_article(soup, address)
    if host == "m.sohu.com" and (story_id := re.fullmatch(r"/a/(\d+_(\d+))/?", address.path)):
        story = soup.find(id="article-" + story_id[1])
        if story:
            heading = story.select_one("h1.title-info")
            body = story.select_one("article section#articleContent")
            byline = story.select_one(f'.info-box a.info[href="/media/{story_id[2]}"] .info-footer .time')
            tag = soup.select_one('meta[itemprop="datePublished"][content]')
            if heading and body and byline and tag:
                try:
                    stamp = datetime.strptime(tag["content"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=HK)
                except ValueError:
                    return None
                if stamp.strftime("%Y-%m-%d %H:%M") == byline.get_text(strip=True):
                    first = body.select_one(".display-content p")
                    credit = re.fullmatch(r"[（(]?来源\s*[：:]\s*([^()（）]{1,80})[）)]?",
                                          first.get_text(strip=True)) if first else None
                    return PublisherArticle(stamp, heading.get_text(strip=True), body,
                                            credit=credit[1].strip() if credit else "")
    if host in ("www.jiemian.com", "www.ithome.com", "m.ithome.com", "www.leiphone.com",
                "news.sciencenet.cn", "www.hkong.cn"):
        return tech_news_article(soup, host, address.path)
    if host == "seed.bytedance.com" and re.fullmatch(r"/(?:zh|en)/blog/[\w-]+/?", address.path):
        heading = soup.select_one("main .mw-container > h1")
        section = heading.parent.select_one("section:has(.markdown-body)") if heading else None
        if section:
            label = next((p for p in section.select(".sticky p") if p.get_text(strip=True) in ("日期", "Date")), None)
            value = label.find_next_sibling("p") if label else None
            stamp = value.get_text(strip=True) if value else ""
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp):
                try:
                    published = datetime.strptime(stamp, "%Y-%m-%d").replace(tzinfo=HK)
                    return PublisherArticle(published, heading.get_text(" ", strip=True),
                                            section.select_one(".markdown-body"), date_only=True)
                except ValueError:
                    pass
    if host.endswith(".edu.cn") and re.fullmatch(r"/(?:[\w-]+/)*\d{4}/\d{4}/c\d+a\d+/page\.htm", address.path):
        heading = soup.select_one(".article > h1.arti_title, .single > h1.single_title")
        if heading:
            container = heading.parent
            byline = container.select_one(".arti_metas .arti_update, .metas")
            body = container.select_one(".wp_articlecontent")
            stamp = re.fullmatch(r"发布时间\s*[:：]\s*(\d{4}-\d{2}-\d{2})", byline.get_text(strip=True)) if byline else None
            if stamp and body:
                try:
                    published = datetime.strptime(stamp[1], "%Y-%m-%d").replace(tzinfo=HK)
                    source = container.select_one(".arti_metas .arti_from")
                    credit = re.match(r"文章来源\s*[:：]\s*(.+)", source.get_text(" ", strip=True)) if source else None
                    return PublisherArticle(published, heading.get_text(" ", strip=True), body, date_only=True,
                                            credit=credit[1] if credit else "")
                except ValueError:
                    pass
    if host == "res.hndaily.cn" and re.fullmatch(r"/file/news/\d{8}/cid_\d+_\d+\.html", address.path):
        heading, byline, body = (soup.select_one(s) for s in ("#title h1", ".page-info #time", "#content.page-content"))
        if heading and byline and body:
            try:
                published = datetime.strptime(byline.get_text(strip=True), "%Y-%m-%d %H:%M:%S").replace(tzinfo=HK)
                source = soup.select_one(".page-info #source")
                return PublisherArticle(published, heading.get_text(" ", strip=True), body,
                                        credit=source.get_text(" ", strip=True) if source else "")
            except ValueError:
                pass
    if host == "www.samr.gov.cn" and re.fullmatch(r"/(?:[\w-]+/)+art/\d{4}/art_[a-f0-9]{32}\.html", address.path):
        heading, byline, root = (soup.select_one(selector) for selector in (".Three_xilan_03", ".Three_xilan_04", "#zoom"))
        if heading and byline and root:
            stamp = re.search(r"发布时间\s*[：:]\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\b", byline.get_text(" ", strip=True))
            if stamp:
                try:
                    published = datetime.strptime(stamp[1], "%Y-%m-%d %H:%M").replace(tzinfo=HK)
                    credit = soup.select_one('meta[name="ContentSource"]')
                    return PublisherArticle(published, heading.get_text(" ", strip=True), root,
                                            credit=credit.get("content", "").strip() if credit else "")
                except ValueError:
                    pass
    if host == "www.cac.gov.cn" and re.fullmatch(r"/\d{4}-\d{2}/\d{2}/c_\d+\.htm", address.path):
        heading, byline, root = (soup.select_one(selector) for selector in (".main-title h1.title", ".main-title #pubtime", ".main-content #BodyLabel"))
        if heading and byline and root:
            try:
                published = datetime.strptime(byline.get_text(strip=True), "%Y年%m月%d日 %H:%M").replace(tzinfo=HK)
                source = soup.select_one(".main-title #source")
                credit = re.sub(r"^来源\s*[:：]\s*", "", source.get_text(" ", strip=True)) if source else ""
                return PublisherArticle(published, heading.get_text(" ", strip=True), root, credit=credit)
            except ValueError:
                pass
    if host == "www.info.gov.hk" and re.fullmatch(r"/gia/general/\d{6}/\d{2}/P\d+\.htm", address.path):
        root, heading = soup.select_one("span#pressrelease"), soup.select_one("#PRHeadlineSpan")
        if not root or not heading:
            return None
        footers = root.select(".mB15.f15")
        for footer in footers:
            stamp = footer.get_text(" ", strip=True)
            en = re.fullmatch(r"Ends/(\w+, \w+ \d{1,2}, \d{4})\s+Issued at HKT (\d\d:\d\d)", stamp)
            zh = re.fullmatch(r"(\d{4})年(\d{1,2})月(\d{1,2})日（星期[一二三四五六日]）\s*香港時間(\d{1,2})時(\d{2})分", stamp)
            try:
                if en:
                    published = parsedate_to_datetime(f"{en[1]} {en[2]} +0800")
                elif zh:
                    published = datetime(*map(int, zh.groups()), tzinfo=HK)
                else:
                    continue
            except (ValueError, OverflowError):
                continue
            for node in list(footers[0].next_siblings):
                node.extract()
            footers[0].decompose()
            return PublisherArticle(published, heading.get_text(" ", strip=True), root)
    if host == "36kr.com" or host.endswith(".36kr.com"):
        match = re.fullmatch(r"/(?:[a-z]{2}/)?p/(\d+)/?", address.path)
        if not match:
            return None
        try:
            data = embedded_state(soup, "window.initialState")["articleDetailData"]
            if str(data["itemId"]) != match[1] or not isinstance(data["publishTime"], int):
                return None
            published = datetime.fromtimestamp(data["publishTime"] / 1000, HK)
            title, html = data["widgetTitle"], data["widgetContent"]
            if isinstance(title, str) and isinstance(html, str):
                return PublisherArticle(published, title, BeautifulSoup(html, "html.parser"))
        except (ValueError, KeyError, OSError, OverflowError, TypeError):
            return None
    if host == "seed.bytedance.com":
        match = re.fullmatch(r"/(en|zh)/blog/([^/]+)/?", unquote(address.path))
        if not match:
            return None
        try:
            routes = embedded_state(soup, "window._ROUTER_DATA")["loaderData"]
            article = routes["(locale$)/blog/(id)/page"]["data"]["article"]["SubArticle"]
            zh, en = article["ArticleSubContentZh"], article["ArticleSubContentEn"]
            if match[2] not in (zh["TitleKey"], en["TitleKey"]):
                return None
            title = (zh if match[1] == "zh" else en)["Title"]
            root, heading = soup.select_one(".markdown-body"), soup.select_one("h1")
            stamp = article["ArticleMeta"]["PublishDate"]
            if root and heading and heading.get_text(strip=True) == title and isinstance(stamp, int):
                # The publisher calls this a calendar date, so retain only that precision.
                return PublisherArticle(datetime.fromtimestamp(stamp / 1000, HK), title, root, date_only=True)
        except (ValueError, KeyError, OSError, OverflowError, TypeError):
            return None
    return None


def article_title(soup, root):
    heading = root.select_one("h1") or soup.select_one("h1") or soup.title
    fallback = heading.get_text(" ", strip=True) if heading else ""
    headings = soup.select("h1")
    if len(headings) > 1:
        # A masthead or a section inside a public document may also be an h1.
        og = soup.select_one('meta[property="og:title"]')
        metadata = [og.get("content", "") if og else "", soup.title.get_text(" ", strip=True) if soup.title else ""]
        for tag in headings:
            visible = tag.get_text(" ", strip=True)
            if visible and any(re.match(re.escape(visible) + r"(?:$|\s+[|·–—-]\s+)", value.strip(), re.I)
                               for value in metadata):
                return visible
    return fallback


def tech_news_article(soup, host, path):
    credit = ""
    if host == "news.sciencenet.cn" and (dated := re.fullmatch(r"/htmlnews/(\d{4})/(\d{1,2})/\d+\.shtm", path)):
        table = soup.select_one("table#content")
        body = table.select_one("#content1") if table else None
        first_row = table.find("tr") if table else None
        masthead = soup.title.get_text(strip=True).partition("—新闻—科学网")[0] if soup.title else ""
        heading = next((td for td in body.select(":scope > table td.style1")
                        if td.get_text(strip=True) == masthead and masthead), None) if body else None
        byline = first_row.find("div") if first_row else None
        match = re.fullmatch(r"作者[：:]\s*.{1,80}?\s+来源[：:]\s*(.{1,80}?)\s+发布时间[：:]\s*(.+)",
                             byline.get_text(" ", strip=True)) if byline else None
        if not match or not heading or not body:
            return None
        credit, stamp = match.groups()
        month = int(dated[2])
        if not stamp.startswith((f"{dated[1]}/{month}/", f"{dated[1]}/{month:02d}/")):
            return None
        for footer in body.select(":scope > .bq"):
            footer.decompose()
    elif host == "www.hkong.cn" and (dated := re.fullmatch(r"/(\d{4})/(\d{2})(\d{2})/\d+\.shtml", path)):
        heading = soup.select_one(".a > .hd > h1")
        section = heading.parent if heading else None
        body = section.parent.select_one(":scope > .bd") if section else None
        byline = section.select_one(":scope > .flex1.hidden-xs") if section else None
        parts = [node.get_text(strip=True) for node in byline.find_all("div", recursive=False)] if byline else []
        masthead = soup.title.get_text(strip=True).rsplit("_", 1)[0] if soup.title else ""
        mobile = section.select_one(".visible-xs .datetime") if section else None
        if (len(parts) != 2 or not parts[0].startswith("来源：") or not heading
                or heading.get_text(strip=True) != masthead or (mobile and mobile.get_text(strip=True) != parts[1])):
            return None
        credit = parts[0].removeprefix("来源：").strip()
        stamp = parts[1].replace("年", "-").replace("月", "-").replace("日", "")
        if not stamp.startswith("-".join(dated.groups()) + " "):
            return None
    elif host == "www.jiemian.com" and re.fullmatch(r"/article/\d+\.html", path):
        heading = soup.select_one(".article-view .article-header h1")
        body = soup.select_one(".article-view .article-main .article-content")
        byline_fields = [s.get_text(strip=True) for s in soup.select(".article-view .article-info .info-s > span")]
        stamp = next((field for field in byline_fields if NEWS_BYLINE_TIME.fullmatch(field)), "")
        credit = next((field.removeprefix("来源：").strip() for field in byline_fields if field.startswith("来源：")), "")
    elif host == "www.ithome.com" and re.fullmatch(r"/\d+/\d{3}/\d{3}\.htm", path):
        heading, body = soup.select_one("#dt .content > h1"), soup.select_one("#dt #paragraph.post_content")
        byline = soup.select_one("#dt .content .info #pubtime_baidu")
        stamp = byline.get_text(strip=True) if byline else ""
        source = soup.select_one("#dt .content .info #source_baidu")
        credit = re.sub(r"^来源\s*[:：]\s*", "", source.get_text(strip=True)) if source else ""
    elif host == "m.ithome.com" and re.fullmatch(r"/html/\d+\.htm", path):
        heading, body = soup.select_one("main > h1.title"), soup.select_one("main .news-content")
        byline = soup.select_one("main .news-mes .news-time")
        stamp = byline.get_text(strip=True) if byline else ""
    elif host == "www.leiphone.com" and re.fullmatch(r"/category/[\w-]+/[A-Za-z0-9]+\.html", path):
        heading = soup.select_one(".lphArticle-detail .article-title h1.headTit")
        byline = soup.select_one(".lphArticle-detail .article-title .msg td.time")
        body = soup.select_one(".lphArticle-detail .article-left .lph-article-comView")
        stamp = byline.get_text(strip=True) if byline else ""
        signature = body.select_one(":scope > p:last-child") if body else None
        if signature and re.sub(r"\s+", "", signature.get_text()) in (
                "雷峰网(公众号：雷峰网)雷峰网", "雷峰网原创文章，未经授权禁止转载。详情见转载须知。"):
            signature.decompose()
        if body:
            for span in body.select("p span[style]"):
                if span.get_text(strip=True) == "(公众号：雷峰网)":
                    parent = span.parent
                    span.decompose()
                    parent.smooth()
    else:
        return None
    match = NEWS_BYLINE_TIME.fullmatch(stamp)
    if not heading or not body or not match:
        return None
    try:
        published = datetime(*map(int, match.groups(default="0")), tzinfo=HK)
    except ValueError:
        return None
    return PublisherArticle(published, heading.get_text(" ", strip=True), body, credit=credit)


def release_article(soup, url):
    """A single published GitHub release, never a tag list, a commit time or the README."""
    if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/releases/tag/[^?#]+", url):
        return None
    canonical = soup.select_one('meta[property="og:url"][content]')
    stamps = soup.select("main relative-time[datetime]")
    bodies = soup.select('main .markdown-body[data-test-selector="body-content"]')
    heading = soup.select_one("main h1")
    if (not canonical or urljoin(url, canonical["content"]).rstrip("/") != url.rstrip("/")
            or not heading or len(stamps) != 1 or len(bodies) != 1
            or "released this" not in stamps[0].parent.parent.get_text(" ", strip=True).lower()):
        return None
    try:
        stamp = datetime.fromisoformat(stamps[0]["datetime"])
    except ValueError:
        return None
    if stamp.tzinfo:
        return PublisherArticle(stamp.astimezone(HK), heading.get_text(" ", strip=True), bodies[0])


def headline_key(value):
    from unicodedata import normalize
    value = re.sub("[\u200b\ufeff]", "", normalize("NFKC", value))
    return " ".join(re.sub("[‐‑–—]", "-", value).split()).casefold()


def feed_article(soup, url, entry):
    """Use the publisher's feed only when the final URL, canonical and page headline agree."""
    host = urlsplit(url).hostname
    scopes = {"huggingface.co": ("main h1", "main .blog-content > .overflow-clip"),
              "www.infoq.cn": ("h1.article-title, article h1", "article"),
              "www.geekpark.net": ("article h1.topic-title", "article .article-content"),
              "blog.jetbrains.com": ("section.article-section h1", "section.article-section .js-toc-content"),
              "code.visualstudio.com": ("main h1", "main.docs-main-content"),
              "research.google": ("main h1", "main .blog-detail-page"),
              "openai.com": ("main h1", "main article"), "blog.google": ("main h1", "main article"),
              "nvidianews.nvidia.com": (".article h1.article-title", ".article .article-body")}
    # A newsroom can date its own article without being the issuer of the reported product.
    newsroom = entry.get("publisher_date") and entry.get("kind") == "publication"
    if entry.get("observed") and not (entry.get("trusted") or newsroom):
        return None
    if (entry.get("trusted") or newsroom) and entry.get("kind")=="publication":
        scopes.setdefault(host, ("article h1, main h1", "main article, article, main .entry-content"))
    if host not in scopes or urlsplit(entry["feed"]).hostname != host:
        return None
    canonical = soup.select_one('link[rel~="canonical"][href]')
    if not canonical and host in {"www.infoq.cn","www.geekpark.net","blog.jetbrains.com","code.visualstudio.com"}:
        canonical = soup.select_one('meta[property="og:url"][content]')
    heading, body = (soup.select_one(selector) for selector in scopes[host])
    address = clean_url(entry["url"]).rstrip("/")
    if not canonical or not heading or not body or not address:
        return None
    target = canonical.get("href") or canonical.get("content")
    if not target or clean_url(url).rstrip("/") != address or clean_url(urljoin(url, target)).rstrip("/") != address:
        return None
    title = heading.get_text(" ", strip=True)
    if not headline_key(title) or headline_key(title) != headline_key(entry["title"]):
        return None
    stamp = datetime.fromisoformat(entry["published"])
    if stamp.tzinfo is None:
        return None
    # Feeds commonly use midnight for date-only entries. Keep that lower precision on the page.
    date_only = not any((stamp.hour, stamp.minute, stamp.second, stamp.microsecond))
    return PublisherArticle(stamp.astimezone(HK), title, body, date_only=date_only)


ACCESS_HEADING = re.compile(r"(?:try .{1,80} today|get(?:ting)? started(?: with .{1,60})?|"
                            r"(?:pricing and )?availability(?: and pricing)?|how to (?:get access|try .{1,60})|"
                            r"开放范围|如何体验|开放时间与范围|定价与可用性|获取方式|使用条件)[.!！。]?", re.I)


def bounded_article_body(body, root):
    if len(body) <= MAX_BODY_CHARS:
        return body
    lead = body[:MAX_BODY_CHARS]
    if root.name in {"body", "main"}:
        return lead
    # In long announcements, access conditions can follow several pages of benchmarks.
    # Retain complete original paragraphs so links and supporting quotes can still be checked.
    def access_paragraphs():
        for heading in root.select("h2,h3"):
            if not ACCESS_HEADING.fullmatch(heading.get_text(" ", strip=True)):
                continue
            for block in heading.find_next_siblings():
                if block.name in {"h2", "h3"} or block.select_one("h2,h3"):
                    break
                paragraphs = [block] if block.name == "p" else block.select("p")
                for paragraph in paragraphs:
                    text = " ".join(paragraph.stripped_strings)
                    if 12 <= len(text) <= 1000 and text in body and text not in lead:
                        yield text

    picked = []
    for paragraph in access_paragraphs():
        if paragraph not in picked:
            picked.append(paragraph)
            if len(picked) == 2:
                break
    if not picked:
        return lead
    tail = "\n".join(picked)
    prefix = lead[:MAX_BODY_CHARS - len(tail) - 2]
    boundary = prefix.rfind("\n")
    if boundary >= len(prefix) - 650:
        prefix = prefix[:boundary]
    return prefix + "\n\n" + tail


def project_links(root, url):
    """Read explicitly labelled links from the body of a Hugging Face project post."""
    result = {}
    for a in root.select("a[href]"):
        if "sponsored" in a.get("rel", []):
            continue
        href = clean_url(urljoin(url, a["href"]))
        target = urlsplit(href)
        if target.scheme != "https" or target.query:
            continue
        name = " ".join(a.stripped_strings)
        label = name.casefold().strip()
        path = target.path.strip("/")
        parts = path.split("/")
        if target.hostname == "github.com" and len(parts) == 2 and label in {"code", "source code", "training code"}:
            title = "代码 · " + path
        elif target.hostname == "huggingface.co" and len(parts) == 2 and label in {"models", "model", "model card", "weights"}:
            if parts[0] in {"datasets", "spaces", "collections", "blog", "papers", "docs"}:
                continue
            title = "模型 · " + path
        elif (target.hostname == "huggingface.co" and len(parts) == 3 and parts[0] in {"datasets", "collections"}
              and label in {"data", "dataset", "datasets", "collection"}):
            title = ("数据集" if parts[0] == "datasets" else "项目合集") + " · " + "/".join(parts[1:])
        elif target.hostname == "arxiv.org" and re.fullmatch(r"abs/\d{4}\.\d{4,5}(?:v\d+)?", path) and "paper" in label:
            title = "论文 · " + (name.partition(":")[2].strip() or (name[:-6].strip() if label.endswith(" paper") else parts[-1]))
        elif (target.hostname == "allenai.org" and path.startswith("papers/") and label in {"tech report", "technical report"}):
            title = "技术报告 · " + parts[-1]
        else:
            continue
        result.setdefault(href, {"label": title, "href": href})
        if len(result) == 8:
            break
    return list(result.values())


def footnote_sources(soup, root, url):
    """Resolve numbered citations from the selected article, ignoring uncited index entries."""
    found = {}
    for ref in root.select('sup a[href^="#"], a[role="doc-noteref"][href^="#"]'):
        fragment = unquote(ref["href"][1:])
        if not fragment or len(fragment) > 240:
            continue
        note = soup.find(id=fragment)
        if not note or (note.name != "li" and note.get("role") != "doc-endnote"):
            continue
        links = {}
        for link in note.select("a[href]"):
            href = link["href"]
            if href.startswith("#") or "sponsored" in link.get("rel", []):
                continue
            address = clean_url(urljoin(url, href))
            if address and address != clean_url(url):
                links[address] = link
        if len(links) == 1:
            found.update(links)
    return list(found.values())


def changelog_section(soup, url, day, entry=None):
    """Only accept the requested entry, never the first or most recent one on the page."""
    parts = urlsplit(url)
    if parts.hostname!="api-docs.deepseek.com" or parts.path.rstrip("/") not in ("/updates","/zh-cn/updates"):
        return
    chinese = parts.path.startswith("/zh-cn/")
    marker = ("时间-" if chinese else "date-")+str(day)
    if parts.fragment and unquote(parts.fragment)!=marker:
        raise ArticleRejected("outside_date")
    headings = soup.find_all("h2", id=marker)
    if len(headings)!=1 or str(day) not in headings[0].get_text(strip=True):
        raise ArticleRejected("missing_publication_time")
    nodes = []
    for node in headings[0].find_next_siblings():
        if node.name in ("h1","h2"):
            break
        nodes.append(node)
    titles = [n for n in nodes if n.name=="h3"]
    if len(titles)!=1:
        raise ArticleRejected("unverified_announcement")
    title = titles[0].get_text(" ",strip=True).replace("\u200b","").strip()
    if entry and entry.get("trusted") and entry.get("published","")[:10]!=str(day):
        raise ArticleRejected("conflicting_publication_time")
    for node in nodes:
        for spam in node.select("script, style, nav, aside, noscript"):
            spam.decompose()
    text = "\n".join(n.get_text(" ",strip=True) for n in nodes if n.name in ("p","ul","ol","blockquote"))
    if not title or len(text)<180:
        raise ArticleRejected("missing_body")
    address = clean_url(url)+"#"+quote(marker)
    links = list(dict.fromkeys(link for n in nodes for a in n.select("a[href]")
                              if (link:=clean_url(urljoin(url,a["href"]))) and urlsplit(link).hostname!=parts.hostname))
    return dict(url=address, title=title[:250], published=str(day), language="zh" if chinese else "en",
                body=text[:MAX_BODY_CHARS], body_truncated=len(text)>MAX_BODY_CHARS,
                references=links[:12], publisher_citations=[], publication_metadata=address)


def technical_byline(soup, url):
    """Read a date only from the article's own byline, never a sidebar or an edited timestamp."""
    address = urlsplit(url)
    host, path = address.hostname, address.path
    if host not in {"opencode.ai", "gravitylinux.org", "simonwillison.net", "www.anthropic.com"}:
        return None
    canonical = soup.select_one('link[rel~=canonical][href]')
    if canonical and clean_url(urljoin(url, canonical["href"])).rstrip("/") != clean_url(url).rstrip("/"):
        raise ArticleRejected("conflicting_canonical")
    if host == "simonwillison.net":
        body = soup.select_one(".entryPage")
        if not canonical or not body:
            return None
        heading = body.select_one("h2")
        byline = body.select_one(".mobile-date")
        footer = body.select_one(".entryFooter a[href]")
        if not heading or not byline or not footer or not path.startswith(footer["href"]):
            return None
        raw = byline.get_text(" ", strip=True)
        if not raw or raw != footer.get_text(" ", strip=True):
            return None
        try:
            stamp = datetime.strptime(re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", raw), "%d %B %Y")
        except ValueError:
            return None
        if footer["href"] != stamp.strftime("/%Y/%b/") + str(stamp.day) + "/":
            return None
    else:
        if host == "opencode.ai" and re.fullmatch(r"/changelog/v[\w.-]+/?", path) and canonical:
            body = soup.find("li", id=path.strip("/").split("/")[-1])
            if not body:
                return None
            heading = body.find("h1")
            bylines = body.select("header time[datetime]")
        elif host == "gravitylinux.org" and path.startswith("/blog/"):
            heading = soup.select_one("main .page-head h1")
            body = soup.select_one("main article")
            bylines = soup.select("main .page-head .page-meta time[datetime]")
        elif host == "www.anthropic.com" and canonical:
            heading = soup.select_one("main article h1")
            body = soup.select_one("main article")
            bylines = [time for time in soup.select("main article dl dd time[datetime]")
                       if (label := time.find_previous("dt")) and label.get_text(strip=True) == "Published"]
        else:
            return None
        if not heading or not body or len(bylines) != 1:
            return None
        byline = bylines[0]
        try:
            stamp = datetime.strptime(byline["datetime"], "%Y-%m-%d")
        except ValueError:
            return None
        visible = byline.get_text(" ", strip=True).replace(".", "")
        if visible not in (stamp.strftime("%b %d, %Y").replace(" 0", " "),
                            stamp.strftime("%B %d, %Y").replace(" 0", " "), byline["datetime"]):
            raise ArticleRejected("conflicting_publication_time")
    return PublisherArticle(stamp.replace(tzinfo=HK), heading.get_text(" ", strip=True), body, date_only=True)


UPDATE_LINE = re.compile(
    r"^(?:update(?:d)?(?:\s+on)?|更新(?:于)?)\s*[:：]?\s*[(（]?\s*"
    r"(?P<date>[a-z]{3,9}\s+\d{1,2},\s+\d{4}|\d{4}-\d{2}-\d{2}|\d{4}年\d{1,2}月\d{1,2}日)"
    r"\s*[)）]?\s*[:：–—-]\s*(?P<text>.+)$", re.I)


def inspect_update(html, url, day, *, feed_entry=None, not_after=None):
    """A dated issuer paragraph can corroborate an already dated report, never redate the old page."""
    from .observations import release_link
    if not release_link(url):
        raise ArticleRejected("unrelated")
    soup = BeautifulSoup(html, "html.parser")
    canonical = soup.select_one('link[rel~="canonical"][href]')
    if canonical and clean_url(urljoin(url,canonical["href"])).rstrip("/") != clean_url(url).rstrip("/"):
        raise ArticleRejected("conflicting_canonical")
    for el in soup.select('script,style,template,noscript,nav,aside,footer,form,[hidden],[aria-hidden="true"]'):
        el.decompose()
    root = soup.select_one("article") or soup.select_one("main")
    if not root:
        raise ArticleRejected("missing_body")
    candidates = {}
    for block in root.select("p,li,blockquote"):
        line = " ".join(block.stripped_strings)
        m = UPDATE_LINE.fullmatch(" ".join(line.split()))
        if not m or not 24 <= len(m["text"]) <= 1200:
            continue
        for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d", "%Y年%m月%d日"):
            try:
                stamp = datetime.strptime(m["date"], fmt).date()
            except ValueError:
                continue
            # A date-only US notice can precede the HK report by one calendar day.
            if 0 <= (day-stamp).days <= 1:
                candidates[line] = stamp
            break
    if len(candidates) != 1:
        raise ArticleRejected("conflicting_publication_time" if candidates else "missing_publication_time")
    body, stamp = next(iter(candidates.items()))
    return dict(url=url, title=body[:160], body=body, published=str(stamp), issuer_update=True,
                publication_metadata=url, references=[], publisher_citations=[])


def inspect_article(html, url, day: date, *, feed_entry=None, not_after=None):
    soup = BeautifulSoup(html, "html.parser")
    host = urlsplit(url).hostname or ""
    if section := changelog_section(soup,url,day,feed_entry):
        return section
    payload = release_article(soup, url) if host == "github.com" else publisher_article(soup, url)
    published, revised = publication_times(soup, url)
    if (payload and published and host in DATED_OUTLETS | {"github.com", "www.news.gov.hk", "www.itib.gov.hk", "www.hkcna.hk",
                                           "www.donews.com", "finance.eastmoney.com"}
            and payload.published.date() != published.date()):
        raise ArticleRejected("conflicting_publication_time")
    if host == "www.channelnewsasia.com" and payload and published and published.replace(second=0, microsecond=0) != payload.published:
        raise ArticleRejected("conflicting_publication_time")
    if not payload and not published:
        payload = technical_byline(soup, url)
    feed_stamp = False
    if feed_entry and not payload:
        payload = feed_article(soup, url, feed_entry)
        if payload and published and day <= published.date() <= (not_after or day) and payload.published.date()!=published.date():
            raise ArticleRejected("conflicting_publication_time")
        feed_stamp = bool(payload and not published)
    date_only = False
    if not published and payload:
        published, date_only = payload.published, payload.date_only
    if not published and host in ("www.jiemian.com", "jiemian.com") and re.fullmatch(r"/article/\d+\.html", urlsplit(url).path):
        byline = soup.select_one(".article-info [data-article-publish-time]")
        if byline and re.fullmatch(r"[1-9][0-9]{9}", byline["data-article-publish-time"]):
            published = datetime.fromtimestamp(int(byline["data-article-publish-time"]), HK)
    if not published:
        raise ArticleRejected("missing_publication_time")
    if not day <= published.date() <= (not_after or day):
        raise ArticleRejected("outside_date")
    boilerplate = ("script, style, nav, footer, aside, form, noscript, [role=navigation], [role=contentinfo], "
                   ".footer-wrap, [itemprop~=comment], [itemtype$='/Comment'], .wp-block-comments")
    nine_to_five = host.removeprefix("www.") in ("9to5google.com", "9to5mac.com")
    if nine_to_five:
        boilerplate += ", .top-comment, .ad-disclaimer-container"
    for tag in soup.select(boilerplate):
        tag.decompose()
    selectors = ['[itemprop="articleBody"]', "#artibody", "article", ".article-content"]
    if nine_to_five:
        selectors.insert(0, ".post-content")
    if host == "www.microsoft.com" and urlsplit(url).path.startswith("/en-us/research/blog/"):
        selectors.insert(0, ".single-post__content")
    if host == "techcrunch.com":
        selectors.insert(0, ".entry-content.wp-block-post-content")
    if host == "cnmo.com" or host.endswith(".cnmo.com"):
        selectors.append(".ctext")
    root, paragraph_selector = None, "p"
    if payload:
        root = payload.root
        if host == "github.com":
            paragraph_selector = ":is(p, h2, h3, li):not(li *)"
    else:
        for selector in (*selectors, "main", "body"):
            tag = soup.select_one(selector)
            if tag and tag.find("p"):
                root = tag
                break
            if tag and selector == '[itemprop="articleBody"]' and tag.select_one(".paragraph"):
                root, paragraph_selector = tag, ".paragraph"
                break
    if not root:
        raise ArticleRejected("missing_body")
    attribution_links = []
    paper_links = []
    if host == "research.google" and "blog-detail-page" in root.get("class", ()):
        paragraph_selector = ":is(.blog-summary__summary p, .component-as-block .rich-text :is(p,h2,h3,li)):not(li *)"
        # The two responsive quick-link menus point to the same paper. Ignore sharing and unrelated cards.
        paper_links = [a for a in root.select(".quicklinks__list a[href]")
                             if a.get_text(" ", strip=True).casefold() == "paper"]
    if host == "news.mit.edu" and "news-article--content--body--inner" in root.get("class", ()):
        paper_links = soup.select("article .news-article--paper-link--url a[href]")
    if host == "www.microsoft.com" and "single-post__content" in root.get("class", ()):
        paper_links = [a for a in root.select("p a[href]") if urljoin(url, a["href"]).startswith(
            "https://www.microsoft.com/en-us/research/publication/")]
        paragraph_selector = ":is(p.wp-block-paragraph, .wp-block-heading, .wp-block-list li):not(li *)"
    if host == "www.mofcom.gov.cn" and payload and "jgLBox" in root.get("class", ()):
        paragraph_selector = ":scope > .art-con p"
    if host == "arstechnica.com" and root.select_one(".post-content p"):
        paragraph_selector = ".post-content :is(p, h2, h3, li):not(li *)"
    if host == "techcrunch.com" and "wp-block-post-content" in root.get("class", ()):
        paragraph_selector = ":is(p, h2, h3, li):not(li *)"
    if nine_to_five and "post-content" in root.get("class", ()):
        for heading in root.select(".wp-block-heading"):
            if heading.get_text(" ", strip=True).casefold() == "worth checking out on amazon":
                shopping = heading.find_next_sibling()
                if shopping and "wp-block-list" in shopping.get("class", ()):
                    shopping.decompose()
                heading.decompose()
        paragraph_selector = ":is(p, h2.wp-block-heading, h3.wp-block-heading, .wp-block-list li):not(li *)"
    if host.removeprefix("www.") == "the-decoder.com":
        editorial = root.select_one(".entry-content .content-wrapper")
        if editorial and editorial.find("p"):
            article = editorial.find_parent("article")
            if article:
                for link in article.select("a.button[href]"):
                    if link.parent.get_text(" ", strip=True) == "Source: " + link.get_text(" ", strip=True):
                        attribution_links.append(link)
            root = editorial
            paragraph_selector = ":is(p, h2, h3, li):not(li *)"
    if host == "blog.google":
        # The same article wrapper also contains generated recaps, a player and newsletter forms.
        editorial = root.select_one(".uni-content.uni-blog-article-container")
        if editorial and editorial.select_one(".rich-text :is(p, li)"):
            root = editorial
            paragraph_selector = ".rich-text :is(p, h2, h3, li):not(li *)"
    line_break_body = payload and (host in {"www.solidot.org","news.rthk.hk"} or (host, root.get("id")) in {
        ("www.info.gov.hk", "pressrelease"), ("epaper.qlwb.com.cn", "contenttext")})
    if line_break_body:
        # These publishers separate editorial paragraphs with line breaks.
        for br in root.select("br"):
            br.replace_with("\n")
        paragraphs = [" ".join(line.split()) for line in root.get_text().splitlines()]
    else:
        paragraphs = [" ".join(tag.stripped_strings) for tag in root.select(paragraph_selector)]
    body = "\n".join(dict.fromkeys(p for p in paragraphs if len(p) >= 12))
    title = payload.title if payload else article_title(soup, root)
    if not title.strip() or len(body) < 180:
        raise ArticleRejected("missing_body")
    declaration = root if root.has_attr("lang") else root.find_parent(lang=True)
    language = str(declaration.get("lang", "")).strip().lower().split("-")[0] if declaration else ""
    # Some Chinese articles inherit an English site shell. Leave conflicting metadata unlabelled.
    sample = body[:3000]
    han = len(re.findall(r"[\u3400-\u9fff]", sample))
    latin = len(re.findall(r"[A-Za-z]", sample))
    if not ((language == "zh" and han >= 12) or (language == "en" and latin > 4 * han and latin >= 40)):
        language = ""
    references, publisher_citations = [], []
    current_url = clean_url(url)
    footnotes = footnote_sources(soup, root, url)
    for a in [*paper_links, *attribution_links, *footnotes, *root.select("a[href]" if line_break_body else f"{paragraph_selector} a[href]")]:
        if "sponsored" in a.get("rel", []):
            continue
        link = clean_url(urljoin(url, a["href"]))
        dest = urlsplit(link)
        if not link or link == current_url or not dest.path.strip("/") or dest.hostname in ("x.com", "twitter.com", "t.co"):
            continue
        if dest.hostname == host:
            publisher_citations.append(link)
        else:
            references.append(link)
    projects = []
    if host == "huggingface.co" and re.fullmatch(r"/blog/[\w.-]+/[\w.-]+/?", urlsplit(url).path):
        project_body = soup.select_one("main .blog-content > .overflow-clip")
        if project_body:
            projects = project_links(project_body, url)
    papers = {clean_url(urljoin(url, a["href"])): a.get_text(" ", strip=True) for a in paper_links}
    papers.pop("", None)
    paper = {}
    if len(papers) == 1:
        target, label = next(iter(papers.items()))
        paper = {"url": target}
        if label.casefold() != "paper" and label:
            paper["title"] = label.removeprefix("Paper:").strip(' “”"')[:250]
    from .visual_candidates import article as image_candidates
    return {"url": url, "title": title.strip()[:250], **({"research_paper": paper} if paper else {}),
            **image_candidates(soup,root,url),
            **({"language": language} if language else {}), **({"project_links": projects} if projects else {}),
            **({"publication_feed": feed_entry["feed"]} if feed_stamp else {}),
            **({"credited_publisher": payload.credit[:140]} if payload and payload.credit else {}),
            **({"first_published_url": payload.first_published_url} if payload and payload.first_published_url else {}),
            "published": published.date().isoformat() if date_only else published.isoformat(),
            **({"updated_after_issue": revised.isoformat()} if revised else {}),
            **({"body_truncated": True} if len(body) > MAX_BODY_CHARS else {}),
            "body": bounded_article_body(body, root),
            "references": list(dict.fromkeys(references))[:12],
            "publisher_citations": list(dict.fromkeys(publisher_citations))[:12]}


def parse_article(html, url, day):
    try:
        return inspect_article(html, url, day)
    except ArticleRejected:
        return None


def context_only(url):
    """Project homepages remain project material. They cannot date a news event."""
    addr = urlsplit(url)
    host, path = addr.hostname, addr.path.rstrip("/")
    return bool(host in {"quote.eastmoney.com","r.xiumi.us","www.youtube.com","youtu.be"}
                or (host=="github.com" and re.fullmatch(r"/[\w.-]+/[\w.-]+",path))
                or (host=="huggingface.co" and re.fullmatch(r"/(?!blog/|papers/)[\w.-]+/[\w.-]+",path))
                or (host=="m.thepaper.cn" and path=="/expressNews")
                or (host=="modelpick.dev" and path.startswith("/news/archive/"))
                or (host=="ai-opensource.com" and path=="/news")
                or (host=="cloud.google.com" and path=="/ai")
                or (host=="www.anthropic.com" and path in ("/news/announcements","/news/policy","/news/security"))
                or re.search(r"\.(png|webp|jpg|gif|zip|mp4|woff2)$",path,re.I))


def published_pdf(html,url,day):
    """Only a publisher-declared alternate edition, never a generic in-text PDF or URL date."""
    page = BeautifulSoup(html,"html.parser")
    stamp, revised = publication_times(page,url)
    if not stamp:
        issued={t["content"] for t in page.select('head meta[name="citation_publication_date"][content], head meta[name="prism.publicationDate"][content]')}
        if len(issued)==1:
            stamp=zoned_timestamp(issued.pop())
    canonical = page.select_one('link[rel~="canonical"][href]')
    title = page.select_one('meta[name="citation_title"][content],meta[property="og:title"][content]')
    heading = page.select_one('article h1,main h1')
    if (not stamp or stamp.date()!=day or revised or not canonical or not heading or not title
            or clean_url(urljoin(url,canonical["href"])).rstrip("/")!=clean_url(url).rstrip("/")):
        return
    label = " ".join(title["content"].split())
    if len(label)<8 or label.casefold()!=" ".join(heading.stripped_strings).casefold():
        return
    pdfs = {clean_url(urljoin(url, tag.get("href") or tag.get("content"))) for tag in
            page.select('link[rel~="alternate"][type="application/pdf"][href],meta[name="citation_pdf_url"][content]')}
    if len(pdfs)!=1:
        return
    pdf = pdfs.pop()
    if not pdf or pdf==url or urlsplit(pdf).hostname!=urlsplit(url).hostname or urlsplit(pdf).scheme!="https":
        return
    return dict(feed=url,url=pdf,title=label,trusted=True,kind="publication",published=stamp.isoformat(),
                metadata=True)


def pdf_article(content, url, day, entry, not_after=None):
    """Only a publisher timestamp, never PDF creation time, can qualify an article."""
    from io import BytesIO
    from pypdf import PdfReader
    if (not entry or not entry.get("trusted") or urlsplit(entry["feed"]).hostname!=urlsplit(url).hostname
            or clean_url(entry["url"])!=clean_url(url) or entry["kind"]!="publication"):
        raise ArticleRejected("missing_publication_time")
    try:
        stamp = datetime.fromisoformat(entry["published"])
        if not stamp.tzinfo or not day<=stamp.astimezone(HK).date()<=(not_after or day):
            raise ArticleRejected("outside_window")
        doc = PdfReader(BytesIO(content),strict=True)
        if doc.is_encrypted:
            raise ArticleRejected("pdf_encrypted")
        parts = []
        for index in range(min(12,len(doc.pages))):
            parts.append(doc.pages[index].extract_text()[:MAX_BODY_CHARS])
            if sum(map(len,parts))>MAX_BODY_CHARS:
                break
        text = "\n\n".join(" ".join(p.split()) for p in parts).strip()
    except ArticleRejected:
        raise
    except Exception as exc:
        raise ArticleRejected("pdf_unreadable") from exc
    title_terms=matching_terms(entry["title"])-{"the","and","with","for","from"}
    if (len(text)<400 or not title_terms
            or len(title_terms & matching_terms(text[:1000])) < min(3,len(title_terms))):
        raise ArticleRejected("missing_body")
    return dict(url=url,title=entry["title"],body=text[:MAX_BODY_CHARS],published=stamp.astimezone(HK).isoformat(),
                body_truncated=True, references=[],
                **{"publication_metadata" if entry.get("metadata") else "publication_feed":entry["feed"]})


def preprint_source(raw,identifier,day,not_after=None):
    soup=BeautifulSoup(raw,"html.parser")
    arxiv=soup.select_one('meta[name="citation_arxiv_id"][content]')
    heading=soup.select_one('meta[name="citation_title"][content]')
    history=soup.select_one(".submission-history")
    if not arxiv or arxiv["content"]!=identifier or not heading or not history:
        raise ArticleRejected("missing_publication_time")
    submitted=re.search(r"\[v1\]\s*([A-Z][a-z]{2}, \d{1,2} [A-Z][a-z]{2} \d{4} \d\d:\d\d:\d\d (?:UTC|GMT))",
                        history.get_text(" ",strip=True))
    if not submitted:
        raise ArticleRejected("missing_publication_time")
    stamp=parsedate_to_datetime(submitted[1]).astimezone(HK)
    if not day<=stamp.date()<=(not_after or day):
        raise ArticleRejected("outside_date")
    return dict(feed="https://arxiv.org/abs/"+identifier,url="https://arxiv.org/pdf/"+identifier+"v1",
                title=heading["content"],trusted=True,kind="publication",published=stamp.isoformat(),metadata=True)


def read_source(url, day, *, feed_entry=None, not_after=None, html_parser=None):
    # The reader is independent from the authenticated API client.
    with httpx.Client(timeout=12, headers={"User-Agent": AGENT}, trust_env=False) as reader:
        for _ in range(5):
            url = clean_url(url, keep_fragment=url.startswith("https://api-docs.deepseek.com/"))
            if not url:
                raise ArticleRejected("invalid_url")
            host = urlsplit(url).hostname
            paper_id = ARXIV_PATH.fullmatch(urlsplit(url).path) if host=="arxiv.org" else None
            if paper_id and not (feed_entry and feed_entry.get("trusted") and feed_entry.get("kind")=="publication"
                                 and feed_entry["url"]==url and url.endswith("v1")):
                url="https://arxiv.org/abs/"+paper_id[1]
            addresses = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
                raise ArticleRejected("nonpublic_host")
            # Pin the connection to the checked address, preserving the HTTP host and TLS SNI.
            ip = addresses[0][4][0]
            target = httpx.URL(url).copy_with(host=ip)
            with reader.stream("GET", target, headers={"Host": urlsplit(url).netloc},
                               extensions={"sni_hostname": host}) as response:
                if response.is_redirect and response.headers.get("location"):
                    url = urljoin(url, response.headers["location"])
                    continue
                if response.status_code in (408, 429) or response.status_code >= 500:
                    response.raise_for_status()
                if response.status_code != 200:
                    raise ArticleRejected(f"http_{response.status_code}")
                mime = response.headers.get("content-type","").lower()
                if "html" not in mime and not mime.startswith("application/pdf"):
                    raise ArticleRejected("non_html")
                content = bytearray()
                for chunk in response.iter_bytes(chunk_size=65536):
                    content.extend(chunk)
                    if len(content) > (8_000_000 if mime.startswith("application/pdf") else MAX_BYTES):
                        raise ArticleRejected("size_limit")
                if paper_id and "/abs/" in url:
                    feed_entry=preprint_source(bytes(content),paper_id[1],day,not_after)
                    url=feed_entry["url"]
                    continue
                if html_parser:
                    if "html" not in mime:
                        raise ArticleRejected("non_html")
                    return html_parser(bytes(content), url, day, feed_entry=feed_entry, not_after=not_after)
                if mime.startswith("application/pdf"):
                    return pdf_article(bytes(content),url,day,feed_entry,not_after)
                try:
                    article = inspect_article(bytes(content), url, day, feed_entry=feed_entry, not_after=not_after)
                except ArticleRejected as exc:
                    if str(exc)!="missing_body" or (feed_entry or {}).get("metadata"):
                        raise
                    alternate = published_pdf(bytes(content),url,day)
                    if not alternate:
                        raise
                    feed_entry,url = alternate,alternate["url"]
                    continue
            if paper := article.get("research_paper"):
                paper.update(paper_record(paper["url"], reader))
            return article
    raise ArticleRejected("redirect_limit")


def fetch(url, day):
    try:
        return read_source(url, day)
    except ArticleRejected:
        return None
