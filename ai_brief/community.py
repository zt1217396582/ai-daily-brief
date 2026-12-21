"""Review a small rolling queue of public, hands-on links without model calls.

Discussion scores only decide what to inspect. Titles, dates and interactive
controls must come from the publisher. No page body is kept in the archive.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from functools import partial
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import httpx

from .brief import read, save
from .desk import community_lead, entry
from .dev_sources import hot_discussion
from .observations import identity, snapshots, slot, UNSUITABLE, release_link
from .sources import ArticleRejected, HK, clean_url, inspect_article, matching_terms, read_source
from .use_cases import classify, technical_lead

DAILY = 4
LOOKBACK = timedelta(hours=48)
EXCLUDED = {"github.com", "news.ycombinator.com", "twitter.com", "x.com"}
ACCEPTED = {"article", "tool"}
REASONS = {
    "article": "已核对文章与日期", "tool": "已核对工具入口", "unavailable": "暂时无法读取",
    "missing_publication_time": "缺少可靠发布日期", "missing_body": "未取得足够正文",
    "unrelated": "原文与讨论主题未对上", "outside_date": "不在回查范围",
    "conflicting_canonical": "原文地址不一致", "size_limit": "超出正文读取上限",
    "conflicting_publication_time": "发布时间冲突", "nonpublic_host": "地址不可公开访问",
    "http_302": "跳转地址未确认", "http_403": "原站限制访问", "http_404": "原文不存在",
    "unrecognized": "无法解析", "unverified_announcement": "公告条目不明确",
    "non_html": "无网页正文", "invalid_url": "无有效原文链接",
}


def channel(row):
    """Keep the old review cohort measurable while admitting more kinds of work."""
    if not hot_discussion(row) or not row.get("first") or UNSUITABLE.search(row["title"]):
        return ""
    address = urlsplit(clean_url(row["url"]))
    if address.scheme != "https" or address.hostname in EXCLUDED:
        return ""
    if community_lead(dict(row, kind="discussion"), date.fromisoformat(row["first"][:10])):
        return "core"
    if release_link(row["url"]):
        return "release"
    if address.path in ("", "/") and not re.search(
            r"webgl|webgpu|interactive|calculator|simulation|playground|visuali[sz]|demo\b|演示|计算器", row["title"], re.I):
        return ""
    if technical_lead(row["title"]):
        return "practice"
    if row["discussion"].get("route")=="watch" and address.path not in ("","/"):
        return "watch"
    return ""


def openings(history, now):
    """Replay the first qualifying snapshot, retaining later evidence, never future scores."""
    active = {}
    for snap in sorted(history, key=lambda s: s["observed"]):
        if datetime.fromisoformat(snap["observed"]) > now:
            continue
        for item in snap["items"]:
            if not item.get("discussion") or not hot_discussion(item):
                continue
            stamp = item["discussion"].get("sampled", snap["observed"])
            if datetime.fromisoformat(stamp) > now:
                continue
            category = channel(item)
            if not category:
                continue
            key = identity(item["url"])
            if not key:
                continue
            prior = active.get(key)
            row = dict(item, id=key, route=category, qualified=stamp)
            if prior:
                row["qualified"] = prior["qualified"]
                row["first"] = min(prior["first"], row["first"])
                if prior.get("official") and not row.get("official"):
                    row.update({k: prior[k] for k in ("title", "kind", "official", "sources", "at")})
                if prior["route"] == "core":
                    row["route"] = "core"
            active[key] = row
    return active


def records(root, since=None, until=None):
    folder = root / "observations" / "community"
    files = [*folder.glob("????-??-??/????.json"), *folder.glob("????-??-??/review.json")]
    for path in sorted(files, reverse=True):
        if since and path.parent.name < str(since)[:10]:
            break
        if until and path.parent.name > str(until)[:10]:
            continue
        for record in read(path)["checks"]:
            if not until or record["checked"][:10] <= str(until)[:10]:
                yield record


def due(candidates, history, now):
    """Four checks per Hong Kong day across all slots. Retries use spare slots only."""
    day = str(now.date())
    history = [r for r in history if datetime.fromisoformat(r["checked"]) <= now]
    remaining = DAILY - sum(r["checked"][:10] == day and not r.get("recovery") for r in history)
    if remaining <= 0:
        return []
    counts = Counter(r["id"] for r in history if not r.get("recovery"))
    completed = {r["id"] for r in history if r["status"] in ACCEPTED or
                 (not r.get("recovery") and (r["status"] != "unavailable" or r["checked"][:10] == day))}
    rows = [r for key, r in candidates.items() if key not in completed and counts[key] < 2 and
            timedelta() <= now - datetime.fromisoformat(r["qualified"]) <= LOOKBACK]
    rows.sort(key=lambda r: (counts[r["id"]], r["route"]=="watch", r["qualified"], not r.get("official"),
                             -r["discussion"].get("points", 0), r["id"]))
    return rows[:remaining]


def release_section(soup, day, end, topic):
    """Match a specific change, not the most recent entry on a rolling changelog."""
    candidates = []
    skip = {"chatgpt", "openai", "the", "and", "with", "you", "for", "now", "from", "access", "new"}
    wanted = matching_terms(topic) - skip
    if len(wanted) < 2:
        raise ArticleRejected("unrelated")
    for heading in soup.select("article .article-content h2"):
        stamp = heading.find_previous("h1")
        if stamp is None:
            continue
        try:
            published = datetime.strptime(stamp.get_text(" ", strip=True), "%B %d, %Y").date()
        except ValueError:
            continue
        if not day <= published <= end:
            continue
        paragraphs = []
        for node in heading.find_next_siblings():
            if node.name in ("h1", "h2") or node.select_one("h1,h2"):
                break
            if node.name in ("p", "ul", "ol"):
                paragraphs.append(node.get_text(" ", strip=True))
        title = heading.get_text(" ", strip=True)
        text = " ".join(paragraphs)
        overlap = wanted & matching_terms(title + " " + text)
        if len(overlap) >= 2 and len(text) >= 180:
            candidates.append((len(overlap), {"title": "ChatGPT · " + title, "published": str(published), "body": text}))
    candidates.sort(key=lambda x: -x[0])
    if not candidates or (len(candidates) > 1 and candidates[0][0] == candidates[1][0]):
        raise ArticleRejected("unrelated")
    return candidates[0][1]


def read_verified(loader, url, day, lead):
    """Re-fetch a matching entry on a live changelog before a full summary."""
    if lead.get("verified_at") and urlsplit(url).hostname == "help.openai.com":
        article = loader(url, day, not_after=day, html_parser=partial(inspect_link, lead=lead))
        if not article or article.get("tool") or article.get("published", "")[:10] != str(day):
            raise ArticleRejected("missing_publication_time")
        return article
    return loader(url, day)


def inspect_link(html, url, day, *, feed_entry, not_after, lead):
    """Classify only accessible pages. Undated interactive demos are never news."""
    address = urlsplit(clean_url(url))
    if address.scheme != "https" or address.hostname != urlsplit(lead["url"]).hostname:
        raise ArticleRejected("conflicting_canonical")
    soup = BeautifulSoup(html, "html.parser")
    canonical = soup.select_one('link[rel~="canonical"][href]')
    if canonical and clean_url(urljoin(url, canonical["href"])).rstrip("/") != clean_url(url).rstrip("/"):
        raise ArticleRejected("conflicting_canonical")
    if address.hostname == "help.openai.com" and address.path.rstrip("/").endswith("-chatgpt-release-notes"):
        return dict(release_section(soup, day, not_after, lead["title"]), url=url, language="en",
                    references=[], publisher_citations=[], publication_metadata=url)
    if address.hostname == "api-docs.deepseek.com" and address.path.rstrip("/") in ("/updates", "/zh-cn/updates"):
        from .sources import changelog_section
        for heading in soup.find_all("h2", id=re.compile(r"^(?:时间|date)-\d{4}-\d\d-\d\d$")):
            published = date.fromisoformat(heading["id"][-10:])
            if day <= published <= not_after:
                article = changelog_section(soup, url, published)
                if article and matching_terms(lead["title"]) & matching_terms(article["title"]):
                    return article
        raise ArticleRejected("unrelated")
    try:
        article = inspect_article(html, url, day, feed_entry=feed_entry, not_after=not_after)
    except ArticleRejected as error:
        if str(error) not in {"missing_publication_time", "missing_body"}:
            raise
        # An email form, a site landing page, or a marketing claim is not a verified demo.
        for element in soup.select("script,style,template,nav,footer,noscript"):
            element.decompose()
        heading = soup.select_one("main h1,article h1,h1") or soup.title
        title = heading.get_text(" ", strip=True) if heading else ""
        visible = soup.get_text(" ", strip=True)[:5000]
        controls = soup.select('input[type=range], input[type=number], select')
        visual = soup.find("canvas") and re.search(r"\b(?:webgl|webgpu|shader|rendering|3d)\b", visible, re.I)
        calculator = re.search(r"calculator|计算器|估算", title, re.I) and len(controls) >= 2
        if not title or not (visual or calculator) or not matching_terms(lead["title"]) & matching_terms(visible):
            raise
        return dict(url=url, title=title, tool=True, body=visible)
    title_words = matching_terms(lead["title"]) - {"the", "and", "for", "with", "new", "now", "this", "from"}
    if not title_words.intersection(matching_terms(article["title"] + " " + article["body"][:2000])):
        raise ArticleRejected("unrelated")
    return article


def practice_hint(title, body, tool=False):
    """Return an editorial check to try, never generated facts or executable instructions."""
    text = title + " " + body[:1800]

    def has(pattern):
        return bool(re.search(pattern, text, re.I | re.ASCII))

    if tool:
        if has(r"calculator|计算器") and has(r"\b(?:vram|llms?|model memory)\b|显存"):
            return "local", "选定模型和硬件，只改上下文长度，比较两次显存估算。"
        if has(r"\b(?:webgl|webgpu|shader)\b"):
            return "engine", "在同一台设备上打开演示，检查画面、交互流畅度和浏览器兼容性。"
        return None
    if has(r"\bopen[- ]weights?\b|开放权重") and has(r"\b(?:gpu|inference|deployment|self[- ]host|quantization)\b|显存"):
        return "local", "先核对权重许可与硬件要求，再判断能否用自己的设备跑一个小样本。"
    if has(r"\b(?:conjectures?|hypotheses|theorems?)\b|研究假设") and has(r"\b(?:research|proofs?|science|scientific)\b|科研"):
        return "research", "挑一个研究问题，沿引用回看证据，分清已有结论和仍待验证的假设。"
    if has(r"\b(?:benchmarks?|evals?|evaluations?)\b|评测|基准") and has(r"\b(?:models?|llms?|coding|tokens?)\b|推理|模型"):
        return "compare", "挑出与你工作相似的任务，先核对输入、评分和用量，再决定是否换模型。"
    if has(r"\bsdks?\b") and has(r"\bbinar(?:y|ies)\b|二进制"):
        return "connect", "用小项目对照接入前后的构建体积，检查新增依赖。"
    if has(r"\b(?:real[- ]time|conversation|voice)\b") and has(r"\b(?:audio|speech)\b"):
        return "automate", "先查可用平台和权限，再用一段自有录音检查响应速度与打断效果。"
    if has(r"video (?:creation|editing|generation)|视频(?:生成|制作)"):
        return "create", "选择一段自有素材，检查成片中哪些部分能单独修改。"
    if has(r"\b(?:opencode|copilot|claude code|codex)\b") and has(r"\b(?:plugins?|editor|integrations?)\b"):
        return "build", "先核对插件与客户端的版本要求，再用测试项目检查原有配置能否复用。"
    return None


def verify(lead, now, loader=read_source):
    first = datetime.fromisoformat(lead["qualified"])
    lower = first.date() - timedelta(days=3)
    record = {k: lead[k] for k in ("id", "url", "first", "qualified", "route")}
    record.update(checked=now.isoformat(timespec="seconds"), thread=lead["discussion"]["url"],
                  points=lead["discussion"].get("points", 0), comments=lead["discussion"].get("comments", 0))
    try:
        feed = entry(lead) if lead.get("official") and lead["kind"] == "publication" else None
        article = loader(lead["url"], lower, feed_entry=feed, not_after=now.date(),
                         html_parser=partial(inspect_link, lead=lead))
        if not article:
            raise ArticleRejected("missing_body")
        title = " ".join(article["title"].split())[:190]
        if not title or UNSUITABLE.search(title):
            raise ArticleRejected("unrelated")
        if not article.get("tool"):
            stamp = article["published"]
            if not str(lower) <= stamp[:10] <= str(now.date()) or (
                    len(stamp) > 10 and datetime.fromisoformat(stamp) > now):
                raise ArticleRejected("outside_date")
            record["published"] = stamp
        tasks = classify(title + " " + article["body"][:1800])
        if lead["route"]=="watch" and not technical_lead(title+" "+article["body"][:800]):
            raise ArticleRejected("unrelated")
        hint = practice_hint(title, article["body"], bool(article.get("tool")))
        if hint:
            task, advice = hint
            tasks = [task, *(t for t in tasks if t != task)]
            record["advice"] = advice
        record.update(title=title, target=article["url"], tasks=tasks[:4],
                      status="tool" if article.get("tool") else "article")
    except ArticleRejected as exc:
        record["status"] = str(exc)
    except (httpx.HTTPError, OSError, TimeoutError):
        record["status"] = "unavailable"
    except (TypeError, ValueError, KeyError, IndexError, RecursionError):
        record["status"] = "unrecognized"
    return record


def capture(root, now, loader=read_source):
    """Run as part of the existing public collection, even if the daily issue is full."""
    now = now.astimezone(HK).replace(microsecond=0)
    path = root/"observations"/"community"/slot(now).strftime("%Y-%m-%d/%H%M.json")
    if path.exists():
        return read(path)["checks"]
    since = now.date() - timedelta(days=6)
    candidates = openings(snapshots(root, since), now)
    batch = due(candidates, records(root, since, now.date()), now)
    if not batch:
        return []
    with ThreadPoolExecutor(max_workers=3) as executor:
        checks = list(executor.map(lambda lead: verify(lead, now, loader), batch))
    save(path, dict(observed=now.isoformat(), checks=checks))
    return checks
