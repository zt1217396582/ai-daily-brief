"""Late first-party launches. Discovery time never substitutes for publication time."""
from datetime import date, datetime
from hashlib import sha256
import re
from urllib.parse import urlsplit

from .observations import identity
from .sources import clean_url
from .use_cases import profile


VENDORS = {"anthropic.com": "Anthropic", "openai.com": "OpenAI", "blog.google": "Google",
           "deepmind.google": "Google DeepMind", "mistral.ai": "Mistral", "api-docs.deepseek.com": "DeepSeek",
           "qwenlm.github.io": "Qwen", "x.ai": "xAI", "github.blog": "GitHub"}
PRODUCT = re.compile(r"\b(Claude(?: Opus| Sonnet| Haiku| Code)?|GPT(?:-Live)?|Gemini|DeepSeek|Qwen|Grok|Mistral|Codex|Copilot)[ -]?(v?\d+(?:\.\d+)+)\b", re.I)
START = re.compile(r"^(?:Introducing|Announcing|Launching|Meet|Releasing)\s+(.{2,100})$", re.I)


def versions(title):
    return {f"{name.lower()} {v.lower()}" for name,v in PRODUCT.findall(title)}


def publisher_launches(items):
    pool = []
    for r in items:
        if not r.get("official") or r.get("kind") not in {"publication", "changelog"}:
            continue
        url = clean_url(r.get("url", ""), keep_fragment=True)
        if not url.startswith("https://"):
            continue
        host = urlsplit(url).hostname.removeprefix("www.")
        try:
            day = date.fromisoformat(r["at"][:10])
            first = datetime.fromisoformat(r["first"])
        except (ValueError, TypeError, KeyError):
            continue
        if first.tzinfo is None or not 0 <= (first.date() - day).days <= 2:
            continue
        title = " ".join(r["title"].split())
        pool.append((r, title, versions(title), host, url, first, day))
    for r, title, models, host, url, first, day in pool:
        if host not in VENDORS or r["kind"] != "publication" or not r.get("topics"):
            continue
        launch = START.fullmatch(title)
        if not launch and not (models and re.search(r"发布|now available|is here|released", title, re.I)):
            continue
        if not models and not re.search(r"Claude|ChatGPT|OpenAI|GPT-|Gemini|Codex|Copilot|Mistral|DeepSeek|Qwen|Grok", title, re.I):
            continue
        related = {}
        for other, headline, ids, site, link, _, stamp in pool:
            if site == host or abs((stamp - day).days) > 2 or not models.intersection(ids):
                continue
            if not re.search(r" on | in |available|added|支持|上线|接入|新增", headline, re.I):
                continue
            label = next((s for s in other["sources"] if not s.startswith("HN ")), site)
            related.setdefault(site, dict(label=label, url=link, title=headline))
        discussion = r.get("discussion", {})
        thread = clean_url(discussion.get("url", ""))
        popular = thread.startswith("https://news.ycombinator.com/item?") and discussion.get("points", 0) >= 100
        if not popular and len(related) < 2:
            continue
        vendor = VENDORS[host]
        headline = (vendor+" 发布 "+launch[1].removeprefix(vendor+" ").replace(" and ", " 与 ")) if launch else title
        note = f"官方原文日期 {day} · 本站首次发现 {first:%m-%d %H:%M}（香港时间）"
        if related:
            note += "。相关平台说明见 " + "、".join(x["label"] for x in related.values())
        yield dict(title=headline, tags=title, original=url, url=url, day=str(first.date()), timing="首次发现",
                   publisher=vendor, kind="材料", flash="官方首发", launch=True, summary=note, updates=[],
                   publishedDay=str(day), first=r["first"], channels=list(related.values())[:6],
                   milestone=dict(label="官方首发", weight=5, source=url), thread=thread if popular else "",
                   **profile(title, vendor))


def add_launches(rows, alerts, interests):
    published = {identity(r.get("original") or r["url"]) for r in rows.values()
                 if r.get("flash") or r["kind"] == "报道" and r.get("proof")}
    for alert in alerts:
        url = alert["url"]
        if identity(url) in published:
            continue
        models = versions(alert["tags"])
        if models and any(r["kind"] == "报道" and r.get("proof") and models <= versions(r["title"])
                          and re.search("发布|推出|上线", r["title"]) for r in rows.values()):
            continue
        key = "references/" + sha256(url.encode()).hexdigest()[:18]
        topics = interests(" ".join([alert["title"], *(c["title"] for c in alert["channels"])]))
        if models and "models" not in topics:
            topics.append("models")
        rows[key] = dict(alert, topics=topics)
        published.add(identity(url))
