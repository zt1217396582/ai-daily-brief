"""Related product coverage. A shared track never grants source credit or implies causality."""
import re
from collections import defaultdict

from .evidence import credited, refs_for
from .sources import clean_url, zoned_timestamp

# Narrow names only. A company, a generic word like "agent", or an inferred version is not a track.
NAMES = {
    "skydive": "Skydive",
    "github-copilot": "GitHub Copilot", "deepseek": "DeepSeek", "claude-code": "Claude Code",
    "codex": "Codex", "cursor": "Cursor", "vllm": "vLLM", "qwen": "Qwen", "gemini": "Gemini",
    "chatgpt": "ChatGPT", "claude": "Claude", "godot": "Godot", "unity": "Unity",
    "unreal": "Unreal Engine", "bevy": "Bevy", "pytorch": "PyTorch", "llamacpp": "llama.cpp",
    "blender": "Blender", "vscode": "VS Code", "actions": "GitHub Actions", "mcp": "MCP",
}
PATTERNS = {key: re.compile(r"(?<![a-z0-9])"+re.escape(name).replace(r"\ ",r"[\s-]+")+
                              r"(?![a-z])", re.ASCII | re.I) for key,name in NAMES.items()}
ALTERNATIVE = re.compile(r"\balternative to (?:OpenAI(?:'s)? |Google |Anthropic |Microsoft )?(.+)", re.I)
SUFFIX = re.compile(r"[\s-]+alternative\b(?!\s+to\b)", re.I)


def tags(text):
    found = [k for k,p in PATTERNS.items() if p.search(text)]
    if "claude-code" in found:
        found.remove("claude")
    return found


def change(title):
    if re.search(r"开放至|登陆|推送", title):
        for system in ("Windows", "macOS", "Linux", "Android", "iOS"):
            if system in title:
                return system + " 版开放"
    for pattern, label in [(r"基准|评测|实测|跑分","测试数据"),(r"接入|集成|适配","接入与适配"),
                           (r"额度|调价|价格","用量与价格"),(r"预览|试点|公测","预览与试点"),
                           (r"正式开放|正式上线","正式开放"),(r"发布|推出|更新|开源","产品发布")]:
        if re.search(pattern, title):
            return label
    return "相关报道"


def hands_on(story):
    """A dated independent test belongs only next to the report it supports."""
    links = {}
    for ref in refs_for(story):
        method = ref.get("review", {}).get("method", ref.get("method"))
        if credited(ref) != "independent" or method != "test" or ref.get("first_published_url"):
            continue
        stamp = zoned_timestamp(ref.get("published"))
        url = clean_url(ref.get("url", ""))
        if stamp and url:
            links[url] = dict(day=str(stamp.date()), url=url)
            if publisher := ref.get("review", {}).get("publisher"):
                links[url]["publisher"] = publisher
    return sorted(links.values(), key=lambda link: link["day"])


def alternatives(projects):
    # Use an explicit declaration in the repository's archived description. A similar
    # project name, a keyword in a README or a mention of the same company won't do.
    matches = defaultdict(dict)
    for project in projects:
        card = project["latest"]
        rid = str(card["id"])
        if not rid.isdecimal() or not project.get("cards"):
            continue
        description = card.get("description") or ""
        target = ALTERNATIVE.search(description)
        if not target and not SUFFIX.search(description):
            continue
        for key, pattern in PATTERNS.items():
            direct = target and pattern.match(target[1])
            if direct and key == "claude" and PATTERNS["claude-code"].match(target[1]):
                continue
            if not direct and not any(SUFFIX.match(description, m.end()) for m in pattern.finditer(description)):
                continue
            matches[key][rid] = dict(id=rid, name=card["name"], path=f"developers/projects/{rid}/",
                first=min(c["day"] for c in project["cards"]), purpose=card["reading"]["purpose"],
                license=card.get("license"), picks=len({c["day"] for c in project["cards"]}),
                stars=card.get("stars") or 0)
    return {key: sorted(items.values(), key=lambda c: (-c["picks"], -c["stars"], c["name"]))
            for key, items in matches.items()}


def collect(editions, projects):
    groups = defaultdict(list)
    repos = defaultdict(list)
    options = alternatives(projects)
    for project in projects:
        c = project["latest"]
        for key in tags(c["name"].split("/")[-1]):
            repos[key].append(dict(name=c["name"], path=f"developers/projects/{c['id']}/"))
    for issue in editions:
        for item in issue["stories"]:
            item["tracks"] = []
            item.pop("timeline_track", None)
            for key in tags(item["title"]):
                groups[key].append((issue["date"], item))
    tracks = []
    for key, items in groups.items():
        if len(items) < 2 and not repos[key] and key not in options:
            continue
        rows = [dict(day=d, title=s["title"], path=s["share_path"], url=s["source"]["url"],
                     action=change(s["title"]), at=s.get("added") or d)
                for d,s in sorted(items, key=lambda row:row[0], reverse=True)]
        tests = {s["share_path"]: hands_on(s) for _, s in items}
        track = dict(key=key, name=NAMES[key], reports=rows, repos=repos[key],
                     tests=tests, alternatives=options.get(key, []))
        tracks.append(track)
        for _, story in items:
            # An event link still requires a direct citation in archive.index_editions.
            paths = {row["path"] for row in story.get("timeline", [])}
            if paths == tests.keys() and not story.get("timeline_track") and not repos[key]:
                story["timeline_track"] = track
            else:
                story["tracks"].append(track)
    return sorted(tracks,key=lambda t:t["reports"][0]["day"],reverse=True)
