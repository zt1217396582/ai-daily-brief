"""Public inputs for private, in-browser reading lists. No reader state is published."""
from hashlib import sha256
import json
import re

from .sources import clean_url
from .project_changes import release_change

INTERESTS = {
    "coding": ("AI 编程", "Codex、Claude Code、Cursor、MCP", r"\b(?:codex|cursor|mcp|copilot|opencode|codegen)\b|claude[- ]?code|coding.agent|agentic.code|代码(?:助手|生成|审查)|编程(?:工具|代理|助手|智能体)|AI 辅助编程"),
    "game": ("游戏开发", "Unreal、Unity、Godot、Bevy、游戏 AI", r"\b(?:unreal|unity|godot|bevy|ue[45]|gamedev|gameplay|game engine)\b|游戏|引擎插件"),
    "graphics": ("图形工程", "渲染、Shader、GPU 性能与分析", r"\b(?:gpu|vulkan|webgpu|opengl|shaders?|directx|ray.tracing|rendering|graphics|wgsl|gltf|3dgs)\b|渲染|图形|光追|着色器|图形学"),
    "ml": ("AI 工程", "推理、部署、智能体、模型与评测", r"\b(?:llms?|agents?|vllm|llama|rag|inference|transformers|pytorch|cuda|onnx|qwen|gemini)\b|推理|量化|智能体|大模型|权重|微调|多模态|训练框架"),
    "tools": ("开发效率", "IDE、调试、自动化与命令行", r"\b(?:cli|ide|workflow|tooling|debugging|vim|vscode|terminal|github actions)\b|调试|构建工具|自动化|编辑器|命令行|工作流|终端"),
    "infra": ("全栈与基础设施", "数据库、部署、后端与构建", r"\b(?:ci/cd|kubernetes|k8s|docker|backend|frontend|database|postgresql|redis|gitops|typescript|nginx|devops|react)\b|数据库|云原生|前端|后端|容器|运维|持续集成|分布式|构建系统"),
}


def interests(text, topic=""):
    matches = [key for key, (_, _, pattern) in INTERESTS.items() if re.search(pattern, text, re.I | re.ASCII)]
    default = {"ai": "ml", "infra": "infra", "graphics": "graphics"}.get(topic)
    if not matches and default:
        matches.append(default)
    return matches


def watch_changes(project):
    """Attach dates and explicit release evidence without losing the old export format."""
    by_url = {}
    for entry in project["cards"]:
        card = entry["card"]
        versions = {v["url"]: v for v in card.get("versions", [])}
        for change in card["developments"]:
            url = clean_url(change["url"])
            if not url:
                continue
            version = versions.get(change["url"], {})
            evidence = version.get("note", {}).get("evidence", "")
            by_url.setdefault(url, dict(at=entry.get("received") or entry["day"], url=url, label=change["label"],
                stable=version.get("kind") == "stable", text=change.get("text", ""),
                evidence=evidence, major=bool(change.get("major"))))
    for notice in project.get("releases", []):
        url = clean_url(notice["url"])
        if not url:
            continue
        change = release_change(notice, [])
        at = notice.get("received") or notice["at"]
        row = by_url.setdefault(url, dict(at=at, url=url, label=change["label"], text=change["text"],
                                         stable=notice["kind"]=="stable", major=change["major"], evidence=""))
        row["at"] = min(row["at"], at)
        if not row["evidence"]:
            row["evidence"] = notice.get("highlights", "")[:650]
    return sorted(by_url.values(), key=lambda x: x["at"], reverse=True)


def reader_records(index, projects, radar):
    rows = {}
    for item in index:
        text = " ".join((item["title"], item.get("note", ""), item["summary"], item["impact"]))
        rows[item["href"]] = {
            "title": item["title"], "url": item["story_href"], "day": item["date"], "kind": "报道", "late":item.get("added",""), "industry":item.get("industry",50),
            "proof":item.get("proof_count"),
            "summary": item.get("note") if item.get("clarified") else item["summary"],
            "impact": "" if item.get("clarified") else item.get("impact", ""),
            "topics": interests(text), "updates": [], "original": clean_url(item["original"])}
        if item.get("note_checked"):
            rows[item["href"]]["updates"].append([item["note_checked"][:10], "刊后核对", item["note_href"]])
    for item in index:
        for parent in item.get("previous_hrefs", []):
            if parent in rows:
                rows[parent]["updates"].append([item["date"], item["title"], item["story_href"]])
    for project in projects:
        c = project["latest"]
        tags = " ".join([c["name"], *c.get("topics", []), c.get("language") or ""])
        text = " ".join([tags, c["description"], c["reading"]["purpose"]])
        events = [[p["day"], d["label"], clean_url(d["url"])] for p in project["cards"]
                  for d in p["card"]["developments"] if clean_url(d["url"])]
        for notice in project.get("releases", []):
            url = clean_url(notice["url"])
            if url and all(event[2] != url for event in events):
                label = "正式版 " if notice["kind"] == "stable" else "预览版 "
                events.append([notice["at"][:10], label + notice["tag"], url])
        rows["developers/#saved:" + c["id"]] = {
            "title": c["name"], "url": f"developers/projects/{c['id']}/", "day": project["day"],
            "kind": "项目", "summary": c["reading"]["purpose"], "tags": tags,
            "step": (c.get("trial") or {}).get("task") or c["reading"].get("first_step", ""),
            "trial": clean_url((c.get("example") or {}).get("entry_url") or (c.get("example") or {}).get("url", ""), keep_fragment=True),
            "caveat": c["reading"].get("caveat", ""),
            "repoId": c["id"], "readAt": project.get("read_at") or c.get("observed"),
            "topics": interests(text, c["topic"]), "updates": events, "watch": watch_changes(project),
            "original": clean_url(c["url"])}
    for item in radar.get("items", []):
        url = clean_url(item["url"])
        if not url:
            continue
        note = item.get("note", {})
        text = " ".join([item["source"], item["group"], item["title"], note.get("problem", "")])
        key = "references/" + sha256(url.encode()).hexdigest()[:18]
        rows[key] = {"title": item["title"], "url": url, "day": item["at"][:10], "kind": "材料",
                     "summary": note.get("problem", item["source"] + " · " + item["group"]),
                     "tags": item["source"], "topics": interests(text), "updates": []}
    return rows


def write_reading_lists(env, output, index, projects, radar, gallery=None):
    reader_index = {"interests": {k: v[0] for k, v in INTERESTS.items()}, "rows": reader_records(index, projects, radar)}
    from .directions import subjects
    live = {t["key"]:t["label"] for t in env.globals.get("cross_paths",())}
    for row in reader_index["rows"].values():
        text = row["title"] + " " + row["summary"]
        row["areas"] = {k:live[k] for k in subjects(text) if k in live}
        if v:=(gallery or {}).get(row["url"]):
            row["thumb"]=v["thumb"]
    payload = json.dumps(reader_index, ensure_ascii=False, separators=(",", ":")).encode("utf8")
    (output / "reader-index.json").write_bytes(payload)
    env.globals["reader_version"] = sha256(payload).hexdigest()[:12]
    folder = output / "following"
    folder.mkdir(exist_ok=True)
    (folder / "index.html").write_text(env.get_template("following.html").render(
        base="../", interests=INTERESTS), encoding="utf8")
