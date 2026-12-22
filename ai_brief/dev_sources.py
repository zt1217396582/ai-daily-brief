"""Public evidence for the developer edition. GitHub credentials stay on its API host."""
import base64
import os
import re
from datetime import datetime, timedelta
from urllib.parse import quote, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from .dev_signals import ecosystem, releases
from .sources import HK, clean_url

TOPICS = {"ai": "AI 工程与开发工具", "graphics": "游戏与图形工程", "infra": "全栈与基础设施"}
SEARCH = {"ai": ("llm-inference", "developer-tools"), "graphics": ("unreal-engine", "rendering", "game-engine", "graphics-programming", "unity3d", "shader", "game-ai"),
          "infra": ("database", "build-tool")}
PATTERNS = {
    "graphics": r"\b(?:godot|unreal|unity3d|unity[- ]engine|blender|rendering|renderer|shaders?|graphics|webgpu|webgl2?|gamedev|gameplay|ue[45]|directx|gpui|hlsl|glsl|pixel[- ]art|3d (?:character|editor|sculpting|animation|orthographic)|vulkan|game[- ](?:engine|ai)|ray[- ]tracing)\b|着色器|渲染器|游戏引擎",
    "ai": r"\b(?:llms?|inference|machine learning|coding agents?|agentic|agent[- ](?:memory|orchestration|framework|toolkit|workspace|skills?)|(?:voice|research|document|multimodal|workflow)[- ](?:assistant|agent)|(?:local|open)[- ](?:models?|weights?)|ai[- ](?:workflow|automation|video|image|transcription|search)|claude|developer[- ]tools|developer productivity|ai[- ]agents?|computer[- ]use|(?:gui|screen|desktop)[- ](?:agents?|automation)|mcp|codex|skydive|opencode|browser[- ]agent|ai[- ]assistant|thinking[- ]model|llm[- ]tools|ai[- ]tools|local[- ]ai|prompt[- ]engineering|text[- ]to[- ](?:video|speech|image)|speech[- ]to[- ]text|comfyui|multimodal|rag|ocr|image[- ]generation|gpu[- ]inference|ollama)\b|电脑操作助手|桌面智能体|桌面自动化",
    "infra": r"\b(?:database|postgres|sql|build tool|compiler|infrastructure|web server|containers?|kubernetes|deployment|storage engine)\b",
}
REPO = re.compile(r"^[\w.-]+/[\w.-]+$", re.ASCII)
TRY_HEADING = re.compile(r"quick[\s-]*start|get(?:ting)?[\s-]+started|first steps|basic usage|usage|tutorial|examples?|demos?|run locally|^use$|^use the renderer|^try .{0,32}today|try it|入门|快速开始|示例|上手指南", re.I)
SETUP_HEADING = re.compile(r"^(install(?:ation)?|download|from source|build.{0,18}install|安装|下载)\b", re.I)
EXAMPLE_DIRS = ("examples", "demos", "samples", "tutorials", "demo", "example")
UNSUITABLE = re.compile(r"bughunter|exploit framework|penetration test|pentest|offensive security|weaponiz|ransomware|\b(?:keygen|nsfw|waifu|futa|adult characters|uncensored generator)\b", re.I)


def moment():
    return datetime.now(HK).isoformat(timespec="seconds")


def readme_section(doc):
    """Keep subheadings inside a quick start. Ignore headings in fenced code."""
    headings = []
    fence = None
    for line in re.finditer(r"(?m)^(.*)$", doc):
        marker = re.match(r" {0,3}(\x60{3,}|~{3,})", line[1])
        if fence:
            if marker and marker[1].startswith(fence) and not line[1][marker.end():].strip():
                fence = None
        elif marker:
            fence = marker[1]
        elif h := re.match(r" {0,3}(#{1,6})[ \t]+(.+)", line[1]):
            headings.append((len(h[1]), h[2].strip(), line.start(), line.end()))
    for pattern in (TRY_HEADING, SETUP_HEADING):
        for i, (level, title, _, start) in enumerate(headings):
            if not pattern.search(title):
                continue
            end = next((pos for size, _, pos, _ in headings[i+1:] if size <= level), len(doc))
            section = doc[start:end].strip()[:1800]
            if len(re.sub(r"(?m)^#{1,6}[ \t]+.*$|!\[.*?\]\(.*?\)|<[^>]*>", "", section).strip()) >= 40:
                return title, section
    return None, ""


def linked_guide(doc, repo, readme):
    """Inspect explicit author links, without fetching arbitrary README targets."""
    text = re.sub(r"(?ms)^ {0,3}(\x60{3,}|~{3,}).*?^\s*\1\s*$", "", doc)
    soup = BeautifulSoup(text, "html.parser")
    for tag in soup.select("pre,code,script,style,template"):
        tag.decompose()
    links = [(a.get_text(" ",strip=True), a["href"]) for a in soup.select("a[href]")]
    links.extend(re.findall(r"(?<!!)\[([^\]\n]{1,80})\]\(([^)\s]+)\)", soup.get_text(" ")))
    host = urlsplit(clean_url(repo.get("homepage") or "")).hostname
    root = f'https://github.com/{repo["name"]}/'
    for label, href in links:
        if not re.search(r"\b(?:install(?:ation)? guide|getting started|get started|quick ?start|tutorial|user guide|interactive demo|documentation|docs)\b|安装指南|快速上手|使用教程|使用指南|在线演示", label,re.I):
            continue
        url = clean_url(urljoin(readme,href),keep_fragment=True)
        dest = urlsplit(url)
        if dest.scheme!="https" or "\\" in href or re.search(r"\.(exe|msi|apk|dmg|sh|zip)$",dest.path,re.I):
            continue
        if url.startswith(root) and dest.path.split("/")[3:4] in (["blob"],["tree"],["wiki"]):
            return url, label
        if host and host not in ("github.com","github.io") and dest.hostname==host:
            return url, label
    # HTML documents without a trustworthy deep link stay on the repository page.
    for heading in soup.select("h1,h2,h3,h4"):
        title=heading.get_text(" ", strip=True)
        if TRY_HEADING.search(title) or SETUP_HEADING.search(title) or re.fullmatch("What you need",title,re.I):
            return readme, title
    return None


def video_link(doc):
    for line in doc.splitlines():
        if not re.search(r"\b(?:demo|walkthrough|video|screencast)\b|演示|视频", line, re.I):
            continue
        match = re.search(r'https://(?:www\.)?(?:youtu\.be/|youtube\.com/watch\?v=|vimeo\.com/|github\.com/user-attachments/assets/)[\w-]+',line)
        if match:
            return clean_url(match[0])
    return None


def subject(repo, hint=None):
    words = " ".join([repo["full_name"], repo.get("description") or "", *repo.get("topics", [])])
    if UNSUITABLE.search(words):
        return None
    if re.search(r"claude[- ]code|agentic|ai.memory|coding.agents?|fleet of bots|ai.assisted|agent.skills|proof assistant|dependently.typed", words, re.I):
        return "ai"
    if re.search(r"\b(?:voice[- ]assistant|coding[- ]workflow|agent[- ]work|ai[- ]coding|pi[- ]extension|desktop[- ]assistant|local[- ]models?|cuda[- ]compatible|vscode|code[- ]editor)\b", words, re.I):
        return "ai"
    return next((topic for topic, pattern in PATTERNS.items() if re.search(pattern, words, re.I)), hint)


def hot_discussion(row):
    hn = row.get("discussion") or {}
    return hn.get("points", 0) >= 100 or hn.get("comments", 0) >= 50


def supplement_queue(watch):
    """Use at most 40 lookups. Growth, HN and ordinary picks share the same ID."""
    rows = [r for r in watch if r.get("topic") or r.get("surge") or r.get("board_check")]
    leaders = sorted((r for r in rows if r.get("board_check")), key=lambda r:(
        bool(r.get("cooling")), r["board_check"]["rank"], -r["board_check"].get("gain",0)))
    fast = sorted((r for r in rows if r.get("surge")), key=lambda r: (
        bool(r.get("cooling")), -r["surge"]["gain"], r["id"]))[:10]
    retry = sorted((r for r in rows if r.get("retry")), key=lambda r: (
        -r.get("retry_gain", 0), r["id"]))[:3]
    active = sorted((r for r in rows if hot_discussion(r)), key=lambda r: (
        -r["discussion"].get("points", 0), -r["discussion"].get("comments", 0)))[:4]
    other = sorted((r for r in rows if any(r.get(k) for k in
                    ("board","discussion","version","potential","intake","fresh"))),
                   key=lambda r:(not r.get("potential"),r.get("fresh",{}).get("position",999),
                                 not r.get("discussion"),not r.get("board"),not r.get("intake"),
                                 not r.get("version"),-r["stars"]))
    queue = {}
    tasks = sorted((r for r in rows if r.get("work_topic") and not r.get("cooling")),
                   key=lambda r: (not r.get("fresh"), -r["stars"], r["id"]))[:3]
    global_hits=sorted((r for r in rows if r.get("global_boards") and not r.get("cooling")),
                       key=lambda r:(-len(r["global_boards"]),min(r["global_boards"].values()),-r["stars"]))[:8]
    for row in leaders[:18] + fast + active + retry + tasks + global_hits + leaders[18:] + other:
        queue.setdefault(row["id"], row)
    return list(queue.values())[:40]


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
                    "homepage": clean_url(repo.get("homepage") or ""),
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
        for item in supplement_queue(getattr(self, "watchlist", [])):
            try:
                if item["id"] not in candidates:
                    repo = self.github("/repositories/"+item["id"])
                    if repo.get("private") is False and str(repo["id"])==item["id"]:
                        add(repo,item["topic"])
            except httpx.HTTPError:
                continue
            if item["id"] in candidates:
                if item.get("board_check"):
                    candidates[item["id"]]["board_check"] = item["board_check"]
                if item.get("work_topic"):
                    candidates[item["id"]]["work_topic"] = item["work_topic"]
                if item.get("retry"):
                    candidates[item["id"]].update(retry_gain=item["retry_gain"], discovery_reason="近两日增长候选复核")
                if item.get("intake"):
                    candidates[item["id"]]["discovery_reason"] = "近期观察补充"
                if new := item.get("fresh"):
                    candidates[item["id"]]["fresh"] = new
                    candidates[item["id"]]["discovery_reason"] = f"近 {new['hours']} 小时建仓 · 按总星数发现"
                if item.get("potential"):
                    candidates[item["id"]]["discovery_reason"] = "小型仓库近期增长"
                    candidates[item["id"]]["growth"] = item["potential"]
                if hot_discussion(item):
                    candidates[item["id"]]["hot_hn"] = True
                    candidates[item["id"]]["discovery_reason"] = "Hacker News 热议"
                if item.get("surge"):
                    candidates[item["id"]]["surge"] = item["surge"]
                    candidates[item["id"]]["growth"] = item["surge"]
                    candidates[item["id"]]["discovery_reason"] = "近 24 小时 Star 快速增长"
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
        heading, section = readme_section(doc)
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
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", " ", doc)
        if not (folder or heading):
            guide = linked_guide(doc,repo,info["html_url"])
            if not guide or len(" ".join(text.split())) < 120:
                return None
            url, title=guide
            example = {"url":url,"label":"项目上手资料","path":info["path"]+" · "+title[:80]}
            section = text[:1800]
        from .visual_candidates import readme
        return {"readme": info["html_url"], "example": example, "section": section, "excerpt": text[:5800],
                "demo": video_link(doc),
                **readme(doc, info.get("download_url") or info["html_url"])}
