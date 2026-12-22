"""Dated public leads shared by the editorial desk, the project pool and the technical feed."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup
import httpx

from .brief import read, save
from .publisher_feeds import FEEDS as PUBLISHERS
from .radar import FEEDS, MATCH, UNSUITABLE, feed_rows, stamp
from .sources import HK, clean_url, zoned_timestamp
from .use_cases import technical_lead
from .release_notes import DOCS, LOGS, parse_log, html_log

CATEGORIES = {
    "模型与产品": r"\b(?:llm|openai|ai|claude|gemini|gpt|deepseek|mistral|qwen|grok)|模型|智能助手|多模态",
    "AI 编程": r"copilot|codex|claude code|cursor|mcp\b|coding agent|编程|智能体|developer tools|jetbrains ai|zed editor|visual studio|agent framework|computer[- ]use|desktop[- ]agent|skydive|桌面助手|电脑操作助手",
    "AI 工程": r"inference|pytorch|onnx|vllm|llama\.cpp|rag\b|推理|部署|训练|量化|agent|microsoft foundry",
    "开源与研究": r"arxiv|paper|research|evaluation|open.source|论文|评测|研究|开源",
    "游戏与图形": r"game|unreal|godot|unity|bevy|vulkan|render|gpu|shader|graphics|direct3d|图形研究|游戏 AI|渲染|游戏|图形",
    "产业与政策": r"policy|legislation|regulat|funding|antitrust|法案|政策|产业|监管|融资|芯片|数据中心",
}
CHANNELS = {
    "Google DeepMind": ("研究", "https://deepmind.google/blog/rss.xml"),
    "Anthropic": ("模型", "https://www.anthropic.com/news"),
    "DeepSeek": ("模型", "https://api-docs.deepseek.com/updates/"),
    "Mistral": ("模型", "https://mistral.ai/news/rss"),
    "vLLM": ("推理", "https://vllm.ai/blog/rss.xml"),
    "PyTorch": ("推理", "https://pytorch.org/blog/feed/"),
    "VS Code": ("工具更新", "https://code.visualstudio.com/feed.xml"),
    "Cursor": ("工具更新", "https://cursor.com/changelog/rss.xml"),
    "JetBrains": ("工具更新", "https://blog.jetbrains.com/feed/"),
    "AWS ML": ("AI 工程", "https://aws.amazon.com/blogs/machine-learning/feed/"),
    "Apple Developer": ("工具更新", "https://developer.apple.com/news/rss/news.rss"),
    "Cloudflare": ("工程实践", "https://blog.cloudflare.com/rss/"),
    ".NET": ("工程实践", "https://devblogs.microsoft.com/dotnet/feed/"),
    "The Verge": ("媒体", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
    "Wired": ("媒体", "https://www.wired.com/feed/tag/ai/latest/rss"),
    "InfoQ 中文": ("媒体", "https://www.infoq.cn/feed"),
    "极客公园": ("媒体", "https://www.geekpark.net/rss"),
    "Solidot": ("媒体", "https://www.solidot.org/index.rss"),
    "V2EX": ("社区", "https://www.v2ex.com/index.xml"),
    "开源中国": ("媒体", "https://www.oschina.net/news/rss"),
    "掘金": ("社区", "https://juejin.cn/rss"),
    "机器之心": ("媒体", "https://www.jiqizhixin.com/rss"),
    **{"arXiv " + code: ("图形研究" if code == "cs.CV" else "AI 论文", "https://rss.arxiv.org/rss/" + code)
       for code in ("cs.CV", "cs.LG", "cs.SE")},
    **{repo: ("正式与预览版本", "https://github.com/" + repo + "/releases.atom")
       for repo in ("ggml-org/llama.cpp", "QwenLM/Qwen-Agent", "xai-org/xai-sdk-python",
                    "meta-llama/llama-cookbook", "microsoft/onnxruntime", "langchain-ai/langchain",
                    "modelcontextprotocol/python-sdk", "openai/codex", "anthropics/claude-code",
                    "bevyengine/bevy", "godotengine/godot", "vllm-project/vllm", "microsoft/vscode")},
    **FEEDS, **LOGS,
}
for _url in PUBLISHERS:
    if _url not in {url for _, url in CHANNELS.values()}:
        _host = urlsplit(_url).hostname
        CHANNELS[_host] = ("媒体" if _host in ("www.ithome.com","arstechnica.com","www.leiphone.com","techcrunch.com")
                            else "官方发布", _url)
HN = "https://hacker-news.firebaseio.com/v0/"
UNTRUSTED = {"社区", "社区问答", "社区讨论", "媒体", "模型热榜", "游戏实践"}
NEWS = re.compile("|".join(CATEGORIES.values()) + r"|machine learning|人工智能|大语言|机器学习|视觉|机器人|算法|人工智慧|AI\b", re.I)


def identity(url):
    url = clean_url(url, keep_fragment=url.startswith(("https://api-docs.deepseek.com/updates/",
                                                          "https://api-docs.deepseek.com/zh-cn/updates/")) or
                    url.partition("#")[0] in DOCS.values())
    if match:=re.fullmatch(r"https://arxiv.org/(?:pdf|abs)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?/?",url):
        url="https://arxiv.org/abs/"+match[1]
    if url.startswith("https://blog.github.com/changelog/"):
        url = url.replace("blog.github.com", "github.blog", 1)
    # OpenAI announcements share the English slug across supported locales.
    url = re.sub(r"^https://openai\.com/[a-z]{2}(?:-[a-zA-Z]{2,4}){0,2}/index/", "https://openai.com/index/", url)
    return sha256(url.rstrip("/").encode()).hexdigest()[:20] if url else ""


def slot(now):
    local = now.astimezone(HK)
    candidate = local.replace(hour=local.hour // 4 * 4, minute=7, second=0, microsecond=0)
    return candidate if candidate <= local else candidate - timedelta(hours=4)


def path_for(root, now):
    return root / "observations" / slot(now).strftime("%Y-%m-%d/%H%M.json")


def snapshots(root, since=None):
    for f in sorted((root / "observations").glob("????-??-??/????.json"), reverse=True):
        if since and f.parent.name < str(since)[:10]:
            break
        yield read(f)


def classify(row):
    """Second pass for previously unknown tools. No source credit is inferred from a keyword."""
    if row.get("official") and not row["topics"] and row["kind"] == "publication":
        if re.search(r"webgpu|text.to.speech|speech.to.text|diffusion|diffusers|(?:image|video|music) generation|voice cloning|on.device|agentic|self.distillation|model handoff|tokenizer|自动验收|语音合成|离线推理|图像生成", row["title"], re.I):
            row["topics"] = ["AI 工程"]
        elif re.search(r"\b(?:workflow sdk|webmcp|agents? sdk|hooks? for agents|AI assistant|computer use)\b", row["title"], re.I):
            row["topics"] = ["AI 编程"]
        elif row.get("group") in ("模型", "推理", "AI 工程") or "huggingface.co" in row.get("sources", []):
            row["topics"] = ["开源与研究"]
    return row


def recent(root, since=None, *, until=None):
    unique = {}
    for snapshot in snapshots(root, since):
        if until and snapshot["observed"][:10] > str(until):
            continue
        for item in snapshot["items"]:
            if ("Anthropic" in item.get("sources",[]) and
                    urlsplit(item["url"]).path in ("/news/announcements","/search","/news/policy","/news/security")):
                continue  # Legacy listing links pointed to categories, sometimes carrying a different headline.
            existing = unique.setdefault(item["id"], item)
            if existing is not item:
                if item["official"] and not existing["official"]:
                    existing.update({k:item[k] for k in ("at","title","kind","official","group","url")})
                existing["topics"] = sorted(set(existing["topics"] + item["topics"]))
                existing["first"] = min(item["first"], existing["first"])
                existing["sources"] = sorted(set(existing["sources"]) | set(item["sources"]))
                if "discussion" not in existing and item.get("discussion"):
                    existing["discussion"] = item["discussion"]
    return [classify(r) for r in unique.values()]


def fetch(client, url):
    with client.stream("GET", url) as r:
        r.raise_for_status()
        data = bytearray()
        for chunk in r.iter_bytes(65536):
            data.extend(chunk)
            if len(data) > 6_000_000:
                raise ValueError("feed too large")
    return bytes(data)


def entries(name, raw, now):
    if name in ("Anthropic", "DeepSeek"):
        soup = BeautifulSoup(raw, "html.parser")
        url = CHANNELS[name][1]
        if name == "DeepSeek":
            for h in soup.select("h2[id]"):
                day = re.search(r"\d{4}-\d\d-\d\d", h.get_text())
                title = h.find_next_sibling("h3")
                if day and title:
                    yield title.get_text(strip=True).strip("\u200b"), url + "#" + h["id"], day[0], "", ""
        else:
            for time in soup.select("main time"):
                # A category link often comes first. Never pair a row with the enclosing page's lead.
                box = time.find_parent(["a","li","article"])
                if not box or len(box.find_all("time",limit=2))!=1:
                    continue
                title = box.select_one("h2,h3,h4")
                if not title:
                    continue
                link = title.find_parent("a",href=True) or title.select_one("a[href]")
                if not link:
                    continue
                address = urljoin(url,link["href"])
                if not re.fullmatch(r"https://www\.anthropic\.com/(?:[\w-]+/)*[\w-]+/?",address):
                    continue
                try:
                    dt = time.get("datetime") or datetime.strptime(time.get_text(strip=True), "%b %d, %Y").date().isoformat()
                except ValueError:
                    continue
                yield title.get_text(" ",strip=True),address,dt,"",""
        return
    yield from feed_rows(name, raw, now)


def source_rows(name, raw, now):
    if name in LOGS:
        return parse_log(name, raw, now)
    group, feed = CHANNELS[name]
    total = valid = 0
    rows = []
    for title, link, value, _, _ in entries(name, raw, now):
        total += 1
        address = clean_url(link, keep_fragment=name == "DeepSeek")
        if not title or not address or not value or UNSUITABLE.search(title):
            continue
        try:
            at = str(datetime.strptime(value, "%Y-%m-%d").date()) if len(value) == 10 else stamp(value).isoformat(timespec="seconds")
        except (TypeError, ValueError, OverflowError):
            continue
        if at > now.isoformat():
            continue
        valid += 1
        if at[:10] < str(now.date() - timedelta(days=7)):
            continue
        if group in ("社区", "媒体") and not NEWS.search(title):
            continue
        if name in MATCH and not re.search(MATCH[name], title, re.I):
            continue
        host = urlsplit(address).hostname
        same = host == urlsplit(feed).hostname or (host == "blog.github.com" and name == "GitHub Changelog")
        kind = ("discussion" if group.startswith("社区") else "observation" if group=="模型热榜"
                else "updated" if feed.endswith(".atom") else "publication")
        official = same and group not in UNTRUSTED and kind == "publication"
        if name == "GitHub Changelog":
            official = official and urlsplit(address).path.startswith("/changelog/")
        if name=="huggingface.co" and not address.startswith("https://huggingface.co/blog/"):
            official = False
        if name.startswith("arXiv"):
            official = same and "/abs/" in address
            kind = "announcement"
        topic_text = " ".join((name, group, title))
        rows.append(dict(id=identity(address), title=title[:230], url=address, at=at,
                         group=group, sources=[name], kind=kind, official=official,
                         topics=[k for k,p in CATEGORIES.items() if re.search(p, topic_text, re.I)]))
        classify(rows[-1])
        if (not official or kind=="announcement") and len(rows) >= (40 if group=="媒体" else 6 if group in ("AI 论文", "图形研究") else 10):
            break
    return rows, {"read": total, "valid": valid, "eligible": len(rows),
                  "status": "已解析" if valid else "无可核验日期" if total else "未识别条目"}


def reason(exc):
    return "HTTP " + str(exc.response.status_code) if isinstance(exc,httpx.HTTPStatusError) else type(exc).__name__

RELEASE_PATHS = {
    "openai.com": ("/index/",), "help.openai.com": ("/en/articles/",),
    "anthropic.com": ("/news/", "/engineering/"), "www.anthropic.com": ("/news/", "/engineering/"),
    "blog.google": ("/products/", "/technology/", "/innovation-and-ai/"),
    "deepmind.google": ("/blog/",), "mistral.ai": ("/news/",), "huggingface.co": ("/blog/",),
    "github.blog": ("/changelog/",), "x.ai": ("/news/",),
}


def release_link(url):
    # A publisher path is a discovery signal only. Never infer a date or source credit here.
    parsed = urlsplit(clean_url(url))
    return parsed.scheme == "https" and any(parsed.path.startswith(p) and parsed.path[len(p):].strip("/")
                                             for p in RELEASE_PATHS.get(parsed.hostname, ()))


def discussion_route(row):
    from .dev_sources import hot_discussion
    if release_link(row["url"]):
        return "release"
    if (NEWS.search(row["title"]) or re.search(MATCH["Hacker News"],row["title"],re.I)
            or technical_lead(row["title"]) or urlsplit(row["url"]).hostname=="github.com"):
        return "topic"
    # Keep the canonical URL even if the entire title is one unknown product name.
    return "watch" if hot_discussion(row) else ""


def discussions(client, now):
    signals, status, positions = [], {}, {}
    for key in ("top", "best", "show"):
        name = "HN " + key
        try:
            ids = json.loads(fetch(client, HN + key + "stories.json"))[:45]
            for pos, item in enumerate(ids, 1):
                positions.setdefault(int(item), {})[key] = pos
            status[name] = dict(read=len(ids), valid=0, eligible=0, status="已解析")
        except Exception as exc:
            status[name] = {"status": reason(exc)}

    def get(item):
        try:
            post = json.loads(fetch(client, HN + f"item/{item}.json"))
            if not post or post.get("type") != "story" or post.get("deleted") or post.get("dead"):
                return
            title = str(post["title"])
            at = datetime.fromtimestamp(post["time"],HK)
            address = clean_url(post.get("url") or "")
            if not address or not now - timedelta(days=3) <= at <= now or UNSUITABLE.search(title):
                return
            return dict(id=identity(address), title=title[:230], url=address, at=at.isoformat(),
                        sources=["HN " + k for k in positions[item]], group="社区讨论", kind="discussion",
                        topics=[k for k,p in CATEGORIES.items() if re.search(p,title,re.I)], official=False,
                        discussion=dict(url=f"https://news.ycombinator.com/item?id={item}", rank=positions[item],
                                        points=int(post.get("score",0)), comments=int(post.get("descendants",0)),
                                        sampled=now.isoformat(timespec="seconds")))
        except Exception:
            return
    with ThreadPoolExecutor(8) as pool:
        for row in pool.map(get, positions):
            if not row:
                continue
            for name in row["sources"]:
                status[name]["valid"] += 1
            route = discussion_route(row)
            if not route:
                continue
            row["discussion"]["route"] = route
            if route=="release" and not row["topics"]:
                row["topics"] = ["模型与产品"]
            signals.append(row)
            for name in row["sources"]:
                status[name]["eligible"] += 1
    for entry in status.values():
        if not entry.get("valid") and "read" in entry:
            entry["status"] = "未取得有效讨论"
    return signals, status


def merge(items, history, now):
    previous = {r["id"]: r["first"] for r in history}
    unique = {}
    observed = now.isoformat(timespec="seconds")
    for item in items:
        key = item["id"]
        old = unique.get(key)
        if "discussion" in item:
            item["discussion"]["posted"] = item["at"]
        if old:
            # Keep publication and community clocks separate.
            if item["kind"] == "changelog" or (item["official"], item["kind"]=="publication") > (old["official"], old["kind"]=="publication"):
                item, old = old, item
            old["sources"] = sorted(set(old["sources"]+item["sources"]))
            old["topics"] = sorted(set(old["topics"]+item["topics"]))
            if item.get("discussion") and item["discussion"]["points"] >= old.get("discussion",{}).get("points",-1):
                old["discussion"] = item["discussion"]
            item = old
        unique[key] = {**item, "first":previous.get(key,observed), "observed":observed}
    return list(unique.values())


def confirm_announcements(client, rows, now):
    """Only a matching headline, canonical link and publication date qualify for a bulletin."""
    for row in rows:
        if len(row["at"])!=10 or row["at"]<str(now.date()-timedelta(days=2)):
            continue
        url = row["url"]
        if not re.fullmatch(r"https://www\.anthropic\.com/(?:[\w-]+/)*[\w-]+/?",url):
            continue
        try:
            with client.stream("GET",url,follow_redirects=False) as page:
                if page.status_code!=200 or "html" not in page.headers.get("content-type","").lower():
                    continue
                data=bytearray()
                for chunk in page.iter_bytes(65536):
                    data.extend(chunk)
                    if len(data)>2_500_000:
                        raise ValueError("page too large")
            doc=BeautifulSoup(bytes(data),"html.parser")
            canonical=doc.select_one('head link[rel~="canonical"][href]')
            title=doc.select_one("main article h1")
            label=doc.select_one("main article time[datetime]")
            tag=doc.select_one('head meta[property="article:published_time"]')
            at=zoned_timestamp(tag.get("content")) if tag else None
            if (not canonical or identity(canonical["href"])!=row["id"] or not title or
                    " ".join(title.get_text(" ",strip=True).split())!=" ".join(row["title"].split()) or
                    not label or label["datetime"][:10]!=row["at"] or not at or at>now or
                    str(at.date())!=row["at"]):
                continue
            # Keep the publisher's machine timestamp for the cutoff and show its day-level label.
            row.update(at=at.isoformat(timespec="seconds"),date_only=True)
        except (httpx.HTTPError,ValueError,OSError):
            continue


def publisher_rows(client, name, now):
    arxiv = name.startswith("arXiv ")
    try:
        url = CHANNELS[name][1]
        raw = fetch(client, url)
        if url.endswith(("/rss", ".xml", ".atom")) and re.match(br"\s*(?:<!doctype html|<html)",raw,re.I):
            return [], {"status":"订阅地址返回网页，需更新来源"}
        result = source_rows(name, raw, now)
    except (httpx.HTTPError, ValueError, OSError, ET.ParseError) as exc:
        if (not arxiv and name != "OpenAI API") or (isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (401,403,429)):
            raise
        result = [], {"status":reason(exc)}
    if arxiv and not result[1].get("valid"):
        items, status = source_rows(name,fetch(client,url.replace("/rss/", "/atom/")),now)
        if status.get("valid"):
            status["status"] = "已解析 · 官方 Atom 补采"
            return items, status
        return result
    if name != "OpenAI API" or result[1].get("valid"):
        return result
    raw = "\n".join(html_log(fetch(client, DOCS[name]))).encode()
    items, status = parse_log(name, raw, now)
    if status["valid"]:
        status["status"] = "已解析 · 官网 HTML 补采"
        return items, status
    return result


def collect(now):
    with httpx.Client(timeout=10,follow_redirects=True,
                      headers={"User-Agent":"AI-Daily-Brief/1.1 (+https://github.com/zt1217396582/ai-daily-brief)"}) as client:
        def load(name):
            try:
                items,health = publisher_rows(client,name,now)
                if name=="Anthropic":
                    confirm_announcements(client,items,now)
                return items,health
            except Exception as exc:
                return [], {"status":reason(exc)}
        rows, report = [], {}
        with ThreadPoolExecutor(8) as pool:
            for name,(items,health) in zip(CHANNELS,pool.map(load,CHANNELS)):
                rows.extend(items)
                report[name] = health
        community, status = discussions(client,now)
    return rows+community, {**report,**status}


def generate(root, now):
    dest = path_for(root, now)
    if dest.exists():
        return read(dest)
    raw, status = collect(now)
    items = merge(raw, recent(root,now.date()-timedelta(days=7)),now)
    if not items:
        raise RuntimeError("本轮未取得候选，保留上轮观察。")
    record = {"slot":slot(now).isoformat(), "observed":now.isoformat(timespec="seconds"),
              "sources":status, "items":items}
    save(dest,record)
    return record


def health(root):
    records = snapshots(root)
    latest = next(records,None)
    if not latest:
        return None
    sources = latest["sources"]
    previous = next(records, None)
    for name in sources:
        entry = sources.get(name)
        earlier = (previous or {}).get("sources", {}).get(name)
        if entry and earlier and not entry.get("valid") and not earlier.get("valid"):
            entry["status"] += " · 连续两次未取得有效条目"
        elif entry and entry.get("valid") and earlier and not earlier.get("valid"):
            entry["status"] += " · 已恢复，回查近七日"
    return {"at":latest["observed"], "slot":latest["slot"], "total":len(sources),
            "valid":sum(bool(s.get("valid")) for s in sources.values()),
            "active":sum(bool(s.get("eligible")) for s in sources.values()),
            "count":len(latest["items"]), "sources":sources,
            "today":sum(1 for _ in (root/"observations"/latest["slot"][:10]).glob("????.json"))}


def review_day(root, now):
    # The observation clock and cron can land in the same slot. Only a new capture may dispatch.
    if slot(now).hour not in (8,16) or path_for(root,now).exists():
        return
    day = slot(now).date()-timedelta(days=1)
    if (root/"editions"/f"{day}.json").is_file():
        return str(day)


if __name__ == "__main__":
    import os
    current=datetime.now(HK)
    day=review_day(Path.cwd(),current)
    result = generate(Path.cwd(),current)
    if day and os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf8") as output:
            print("review_day="+day,file=output)
    print(result["slot"], len(result["items"]), "条候选")
    print({name: info["status"] for name,info in result["sources"].items() if not info.get("valid")})
