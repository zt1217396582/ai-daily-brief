"""Public evidence for the developer edition. GitHub credentials stay on its API host."""
import base64
import os
import re
from datetime import datetime, timedelta
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup

from .dev_signals import ecosystem, releases
from .sources import HK

TOPICS = {"ai": "AI 工程与开发工具", "graphics": "游戏与图形工程", "infra": "全栈与基础设施"}
SEARCH = {"ai": ("llm-inference", "developer-tools"), "graphics": ("rendering", "game-engine"),
          "infra": ("database", "build-tool")}
PATTERNS = {
    "graphics": r"\b(?:godot|unreal|rendering|renderer|shaders?|graphics|webgpu|vulkan|game[- ]engine|ray[- ]tracing)\b",
    "ai": r"\b(?:llms?|inference|machine learning|coding agents?|agentic|claude|developer[- ]tools|developer productivity|ai[- ]agents?)\b",
    "infra": r"\b(?:database|postgres|sql|build tool|compiler|infrastructure|web server|containers?|kubernetes|deployment|storage engine)\b",
}
REPO = re.compile(r"^[\w.-]+/[\w.-]+$", re.ASCII)
TRY_HEADING = re.compile(r"quick\s*start|getting started|first steps|basic usage|usage|tutorial|examples?|demos?|入门|快速开始|示例", re.I)
EXAMPLE_DIRS = ("examples", "demos", "samples", "tutorials", "demo", "example")
UNSUITABLE = re.compile(r"bughunter|exploit framework|penetration test|pentest|offensive security|weaponiz|ransomware", re.I)


def moment():
    return datetime.now(HK).isoformat(timespec="seconds")


def subject(repo, hint=None):
    words = " ".join([repo["full_name"], repo.get("description") or "", *repo.get("topics", [])])
    if UNSUITABLE.search(words):
        return None
    return next((topic for topic, pattern in PATTERNS.items() if re.search(pattern, words, re.I)), hint)


class Sources:
    def __init__(self):
        self.http = httpx.Client(timeout=12, follow_redirects=True, headers={"User-Agent": "ai-daily-brief/developers"})
        self.status = {}

    def close(self):
        self.http.close()

    def github(self, path, params=None):
        headers = {"Accept": "application/vnd.github+json"}
        if token := os.getenv("GH_TOKEN"):
            headers["Authorization"] = "Bearer " + token
        return self.get("GitHub API", "https://api.github.com" + path, params=params, headers=headers).json()

    def get(self, source, url, **options):
        try:
            response = self.http.get(url, **options)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            self.status[source] = f"部分请求失败（{status or '网络连接'}）"
            raise
        self.status.setdefault(source, "已采集")
        return response

    def discover(self, day):
        candidates = {}

        def add(repo, hint=None, rank=None):
            topic = subject(repo, hint)
            if not topic or repo.get("archived") or repo.get("fork") or repo.get("disabled"):
                return
            key = str(repo["id"])
            if key not in candidates:
                candidates[key] = {"id": key, "name": repo["full_name"], "url": repo["html_url"],
                    "team": str(repo["owner"]["id"]), "topic": topic, "description": repo.get("description") or "",
                    "topics": repo.get("topics", []), "branch": repo["default_branch"], "language": repo.get("language"),
                    "license": (repo.get("license") or {}).get("spdx_id"), "stars": repo["stargazers_count"],
                    "observed": moment(), "signals": []}
            if rank and rank not in candidates[key]["signals"]:
                candidates[key]["signals"].append(rank)

        try:
            soup = BeautifulSoup(self.get("GitHub Trending", "https://github.com/trending").content, "html.parser")
            observed = moment()
            links = soup.select("article.Box-row h2 a[href]")
            if not links:
                self.status["GitHub Trending"] = "未识别到榜单"
            for pos, link in enumerate(links[:15], 1):
                name = link["href"].strip("/")
                if not REPO.fullmatch(name) or UNSUITABLE.search(name):
                    continue
                try:
                    add(self.github("/repos/" + name), rank={"kind": "trending", "position": pos,
                        "url": "https://github.com/trending", "at": observed})
                except httpx.HTTPError:
                    continue
        except httpx.HTTPError:
            pass
        for topic, tags in SEARCH.items():
            for tag in tags:
                query = f"topic:{tag} archived:false fork:false stars:>=30 pushed:>={day - timedelta(days=7)}"
                try:
                    items = self.github("/search/repositories", {"q": query, "sort": "updated", "order": "desc", "per_page": 8})
                except httpx.HTTPError:
                    continue
                for repo in items["items"]:
                    add(repo, topic)
        external = ecosystem(self, day)
        watch = {"ggml-org/llama.cpp": "ai", "vllm-project/vllm": "ai", "godotengine/godot": "graphics",
                 "bevyengine/bevy": "graphics", "duckdb/duckdb": "infra", "astral-sh/uv": "infra"}
        for name, topic in watch.items():
            for version in releases(self, name, day):
                if version["at"][:10] >= str(day - timedelta(days=6)):
                    external.append((name, version))
        by_name = {r["name"].casefold(): r for r in candidates.values()}
        for name, signal in external:
            known = by_name.get(name.casefold())
            if known is None:
                try:
                    repo = self.github("/repos/" + name)
                except httpx.HTTPError:
                    continue
                add(repo, watch.get(name))
                known = candidates.get(str(repo["id"]))
                if known:
                    by_name[name.casefold()] = known
            if known and signal not in known["signals"]:
                known["signals"].append(signal)
        return list(candidates.values())

    def material(self, repo):
        path = "/repos/" + repo["name"]
        info = self.github(path + "/readme")
        if info.get("encoding") != "base64" or not info.get("content"):
            return None
        doc = base64.b64decode(info["content"]).decode("utf-8", "replace")[:90000]
        nodes = self.github(path + "/contents", {"ref": repo["branch"]})
        folders = {n["name"].lower(): n for n in nodes if n["type"] == "dir"}
        folder = next((folders[n] for n in EXAMPLE_DIRS if n in folders), None)
        section = ""
        heading = None
        for match in re.finditer(r"(?m)^#{1,4}\s+([^\n]+)", doc):
            if TRY_HEADING.search(match[1]):
                section = re.split(r"\n#{1,4}\s+", doc[match.end():], maxsplit=1)[0].strip()[:1800]
                if len(section) >= 40:
                    heading = match[1].strip()
                    break
        if folder:
            example = {"url": folder["html_url"], "label": "官方示例目录", "path": folder["path"], "ref": folder["sha"]}
        elif heading:
            slug = re.sub(r"[^\w -]", "", re.sub(r"<[^>]*>", "", heading).lower()).replace(" ", "-")
            if not slug:
                return None
            example = {"url": info["html_url"] + "#" + quote(slug), "label": "官方上手指南", "path": info["path"] + "#" + slug}
        else:
            return None
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", " ", doc)
        return {"readme": info["html_url"], "example": example, "section": section, "excerpt": text[:5800]}
