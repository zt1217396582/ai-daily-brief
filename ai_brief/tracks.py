"""Related product coverage. A shared track never grants source credit or implies causality."""
import re
from collections import defaultdict

# Narrow names only. A company, a generic word like "agent", or an inferred version is not a track.
NAMES = {
    "github-copilot": "GitHub Copilot", "deepseek": "DeepSeek", "claude-code": "Claude Code",
    "codex": "Codex", "cursor": "Cursor", "vllm": "vLLM", "qwen": "Qwen", "gemini": "Gemini",
    "chatgpt": "ChatGPT", "claude": "Claude", "godot": "Godot", "unity": "Unity",
    "unreal": "Unreal Engine", "bevy": "Bevy", "pytorch": "PyTorch", "llamacpp": "llama.cpp",
    "blender": "Blender", "vscode": "VS Code", "actions": "GitHub Actions", "mcp": "MCP",
}
PATTERNS = {key: re.compile(r"(?<![a-z0-9])"+re.escape(name).replace(r"\ ",r"[\s-]+")+
                              r"(?![a-z])", re.ASCII | re.I) for key,name in NAMES.items()}


def tags(text):
    found = [k for k,p in PATTERNS.items() if p.search(text)]
    if "claude-code" in found:
        found.remove("claude")
    return found


def change(title):
    for pattern, label in [(r"基准|评测|实测|跑分","测试数据"),(r"接入|集成|适配","接入与适配"),
                           (r"额度|调价|价格","用量与价格"),(r"预览|试点|公测","预览与试点"),
                           (r"正式开放|正式上线","正式开放"),(r"发布|推出|更新|开源","产品发布")]:
        if re.search(pattern, title):
            return label
    return "相关报道"


def collect(editions, projects):
    groups = defaultdict(list)
    repos = defaultdict(list)
    for project in projects:
        c = project["latest"]
        for key in tags(c["name"].split("/")[-1]):
            repos[key].append(dict(name=c["name"], path=f"developers/projects/{c['id']}/"))
    for issue in editions:
        for item in issue["stories"]:
            item["tracks"] = []
            for key in tags(item["title"]):
                groups[key].append((issue["date"], item))
    tracks = []
    for key, items in groups.items():
        if len(items) < 2 and not repos[key]:
            continue
        rows = [dict(day=d, title=s["title"], path=s["share_path"], url=s["source"]["url"],
                     action=change(s["title"]), at=s.get("added") or d)
                for d,s in sorted(items, key=lambda row:row[0], reverse=True)]
        track = dict(key=key, name=NAMES[key], reports=rows, repos=repos[key])
        tracks.append(track)
        for _, story in items:
            story["tracks"].append(track)
    return sorted(tracks,key=lambda t:t["reports"][0]["day"],reverse=True)
