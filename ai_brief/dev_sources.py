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
SEARCH = {"ai": ("llm-inference", "developer-tools"), "graphics": ("unreal-engine", "rendering", "game-engine", "graphics-programming", "unity3d", "shader", "game-ai"),
          "infra": ("database", "build-tool")}
PATTERNS = {
    "graphics": r"\b(?:godot|unreal|unity3d|unity[- ]engine|rendering|renderer|shaders?|graphics|webgpu|vulkan|game[- ](?:engine|ai)|ray[- ]tracing)\b",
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
        self.known = {}
        self.extra_watch = {}

    def close(self):
        self.http.close()

    def sample_entries(self, name, sha):
        try:
            tree = self.github(f"/repos/{name}/git/trees/{sha}")
        except (httpx.HTTPError, ValueError):
            return None
        if not tree.get("truncated") and isinstance(tree.get("tree"), list):
            return sorted(f["path"] for f in tree["tree"] if f["type"] == "tree"
                          or f["path"].endswith((".py", ".rs", ".cpp", ".ts", ".js", ".ipynb")))
        return None

    def github(self, path, params=None):
        headers = {"Accept": "application/vnd.github+json"}
        if token := os.getenv("GH_TOKEN"):
            headers["Authorization"] = "Bearer " + token
        response = self.get("GitHub API", "https://api.github.com" + path, params=params, headers=headers)
        try:
            return response.json()
        except ValueError as exc:
            self.status["GitHub API"] = "返回内容无法解析"
            raise httpx.DecodingError("GitHub API 返回内容无法解析", request=response.request) from exc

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

        def cached(name, signal):
            old = self.known.get(name.casefold())
            if old:
                entry = candidates.setdefault(old["id"], {**old, "signals": [], "basis_date": old.get("basis_date") or old["observed"][:10]})
                if signal not in entry["signals"]:
                    entry["signals"].append(signal)

        def add(repo, hint=None, rank=None):
            topic = subject(repo, hint)
            if not topic or repo.get("archived") or repo.get("fork") or repo.get("disabled"):
                return
            key = str(repo["id"])
            if key not in candidates or candidates[key].get("basis_date"):
                signals = candidates.get(key, {}).get("signals", [])
                candidates[key] = {"id": key, "name": repo["full_name"], "url": repo["html_url"],
                    "team": str(repo["owner"]["id"]), "topic": topic, "description": repo.get("description") or "",
                    "topics": repo.get("topics", []), "branch": repo["default_branch"], "language": repo.get("language"),
                    "created": repo.get("created_at"), "owner_type": repo["owner"].get("type"),
                    "license": (repo.get("license") or {}).get("spdx_id"), "stars": repo["stargazers_count"],
                    "observed": moment(), "signals": signals}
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
                    signal = {"kind": "trending", "position": pos, "url": "https://github.com/trending", "at": observed}
                    add(self.github("/repos/" + name), rank=signal)
                except httpx.HTTPError:
                    cached(name, signal)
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
        # Recent creations supplement ranking-based discovery. A creation date alone is never
        # presented as the date that a repository went public.
        for topic, term in (("ai", "ai-agents"), ("graphics", "game-engine"), ("infra", "developer-tools")):
            query = f"topic:{term} archived:false fork:false stars:>=8 created:>={day - timedelta(days=30)}"
            try:
                items = self.github("/search/repositories", {"q": query, "sort": "stars", "per_page": 6})
                for repo in items["items"]:
                    if repo.get("private") is False and repo.get("license"):
                        add(repo, topic)
                        if row := candidates.get(str(repo["id"])):
                            row["discovery_reason"] = "近 30 天建仓"
            except (httpx.HTTPError, ValueError, KeyError):
                self.status["新仓库 · " + term] = "未取得完整结果"
        extra = sorted(getattr(self, "watchlist", []),
                       key=lambda r:(not r.get("potential"),not r.get("discussion"),not r.get("board"),not r.get("version")))
        for item in [r for r in extra if r.get("topic") and any(r.get(k) for k in ("board","discussion","version","potential"))][:30]:
            try:
                if item["id"] not in candidates:
                    repo = self.github("/repositories/"+item["id"])
                    if repo.get("private") is False and str(repo["id"])==item["id"]:
                        add(repo,item["topic"])
            except httpx.HTTPError:
                continue
            if item["id"] in candidates:
                if item.get("potential"):
                    candidates[item["id"]]["discovery_reason"] = "小型仓库近期增长"
                    candidates[item["id"]]["growth"] = item["potential"]
                signals = candidates[item["id"]]["signals"]
                if board:=item.get("board"):
                    signals.append(dict(kind="trending",position=board["rank"],lang=board["lang"],
                                        url=board["url"],at=board["at"]))
                if hn:=item.get("discussion"):
                    signals.append(dict(kind="community",**hn))
                if release:=item.get("version"):
                    signals.append({**release, "title": release["tag"]})
        external = ecosystem(self, day)
        watch = {"ggml-org/llama.cpp": "ai", "vllm-project/vllm": "ai", "godotengine/godot": "graphics",
                 "bevyengine/bevy": "graphics", "duckdb/duckdb": "infra", "astral-sh/uv": "infra",
                 "baldurk/renderdoc": "graphics", "NVIDIA-RTX/RTXGI": "graphics",
                 "microsoft/DirectX-Graphics-Samples": "graphics", "intel/xess": "graphics"}
        # Follow recently featured repositories independently of their ranking.
        # The public watch list is the same for every reader.
        if os.getenv("GH_TOKEN"):
            watch.update(self.extra_watch)
            for old in sorted(self.known.values(), key=lambda c: c["observed"], reverse=True)[:60]:
                watch.setdefault(old["name"], old["topic"])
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
                    cached(name, signal)
                    continue
                add(repo, watch.get(name))
                known = candidates.get(str(repo["id"]))
                if known:
                    by_name[name.casefold()] = known
            if known and signal not in known["signals"]:
                known["signals"].append(signal)
        return list(candidates.values())

    def material(self, repo):
        if repo.get("basis_date"):
            return {k:repo[k] for k in ("example","readme","reading","visual_candidates") if k in repo}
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
            entries = self.sample_entries(repo["name"], folder["sha"])
            if entries is not None:
                example["entries"] = entries
        elif heading:
            slug = re.sub(r"[^\w -]", "", re.sub(r"<[^>]*>", "", heading).lower()).replace(" ", "-")
            if not slug:
                return None
            example = {"url": info["html_url"] + "#" + quote(slug), "label": "官方上手指南", "path": info["path"] + "#" + slug}
        else:
            return None
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", " ", doc)
        from .visual_candidates import readme
        return {"readme": info["html_url"], "example": example, "section": section, "excerpt": text[:5800],
                **readme(doc, info.get("download_url") or info["html_url"])}
