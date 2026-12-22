"""Publisher-dated changelog entries. Never give a collection page a publication time."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
from urllib.parse import quote

from bs4 import BeautifulSoup

from .sources import zoned_timestamp

DOCS = {
    "OpenAI API": "https://developers.openai.com/api/docs/changelog",
    "Gemini API": "https://aistudio.google.com/docs/changelog",
    "Perplexity API": "https://docs.perplexity.ai/changelog",
}
REPOS = {"Codex CLI": "openai/codex", "Claude Code": "anthropics/claude-code"}
LOGS = {**{k: ("开发日志", url+".md") for k,url in DOCS.items()},
        **{k: ("开发日志", f"https://api.github.com/repos/{repo}/releases/latest") for k,repo in REPOS.items()}}


def reviewed():
    return json.loads(Path(__file__).with_name("verified_changes.json").read_text(encoding="utf8"))


def plain(text):
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return " ".join(text.replace("**","").replace(chr(96),"").split()).strip(" -#*")


def sections(name, raw):
    if name in REPOS:
        rel = json.loads(raw)
        url = rel.get("html_url", "")
        if rel.get("draft") or rel.get("prerelease") or not url.startswith(f"https://github.com/{REPOS[name]}/releases/tag/"):
            return
        stamp = zoned_timestamp(rel.get("published_at"))
        if stamp:
            intro = next((plain(x) for x in (rel.get("body") or "").splitlines()
                          if len(plain(x)) > 18 and not x.startswith(("#", "!["))), "")
            yield stamp.isoformat(), url, rel["tag_name"]+" "+intro
        return
    text = raw.decode("utf8").replace("\r","")
    if name == "OpenAI API":
        year = None
        # Full changelog moved one level down. Ignore undated highlights.
        for part in re.split(r"(?m)(?=^#{2,4} )", text):
            if m := re.match(r"#{2,3} ([A-Za-z]+),? (20\d\d)\s", part):
                month, year = m.groups()
                continue
            if not year or not (m := re.match(r"#{3,4} ([A-Za-z]{3} \d{1,2})\s*\n+([^\n]+)\n+([^\n]+)", part)):
                continue
            if month[:3].casefold() != m[1][:3].casefold():
                continue
            try:
                day = str(datetime.strptime(f"{m[1]} {year}", "%b %d %Y").date())
            except ValueError:
                continue
            yield day, "", plain(m[3])
        return
    if name == "Gemini API":
        pairs = ((m[1], plain(item.split("\n\n")[0])) for m in re.finditer(
            r"(?ms)^## ([A-Za-z]+ \d{1,2}, 20\d\d)[^\n]*\n(.*?)(?=^## |\Z)", text)
            for item in re.split(r"(?m)^\* +", m[2]) if item.strip())
    else:
        pairs = ((m[2], plain(m[1])) for m in re.finditer(
            r"(?m)^\*\*([^\n]+?)\*\*\n+(?:As of |Starting |On )([A-Za-z]+ \d{1,2}, 20\d\d)", text))
    for label,title in pairs:
        try:
            yield str(datetime.strptime(label,"%B %d, %Y").date()), "", title
        except ValueError:
            continue


def html_log(raw):
    """Use only dates and body text from the same official changelog row."""
    soup = BeautifulSoup(raw, "html.parser")
    for heading in soup.select("main h3"):
        month = heading.get_text(" ", strip=True)
        if not re.fullmatch(r"[A-Za-z]+,? 20\d\d", month):
            continue
        yield "### " + month
        for label in heading.parent.select('div[data-variant="outline"]'):
            day = label.get_text(" ", strip=True)
            if re.fullmatch(r"[A-Za-z]{3} \d{1,2}", day):
                body = label.parent.find_next_sibling("div")
                intro = body.find("p") if body else None
                if intro:
                    yield f"#### {day}\nChange\n{intro.get_text(' ', strip=True)}"


def parse_log(name, raw, now):
    from .observations import identity
    unique = {}
    count = 0
    for at, url, title in sections(name, raw):
        if not title or at > now.isoformat():
            continue
        count += 1
        if at[:10] < str(now.date()-timedelta(days=7)):
            continue
        # A publisher can announce several distinct changes on the same day.
        if not url:
            url = DOCS[name] + "#:~:text=" + quote(title[:82].strip(),safe="")
        key = identity(url)
        unique[key] = dict(id=key, url=url, at=at, title=f"{name} · {title[:175]}", kind="changelog",
                           group="开发日志", sources=[name], topics=["AI 编程"], official=True,
                           date_only=len(at)==10)
    return list(unique.values()), dict(read=count, valid=count, eligible=len(unique), status="已解析" if count else "未识别条目")
