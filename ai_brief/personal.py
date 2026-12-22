"""Public inputs for private, in-browser reading lists. No reader state is published."""
from hashlib import sha256
from pathlib import Path
from datetime import date
import json
import re
from urllib.parse import urlsplit

from .sources import clean_url
from .project_changes import release_change
from .use_cases import JOBS, THREADS, profile, project_profile, story_profile

INTERESTS = {
    "desktop": ("电脑操作助手", "屏幕理解、语音操控、跨软件自动化", r"\b(?:skydive|computer[- ]use|(?:gui|screen|desktop)[- ](?:agents?|automation|control)|voice[- ]control)\b|桌面(?:助手|操作|自动化|智能体)|(?:操控|控制|操作)电脑|电脑操作|屏幕(?:理解|操作|控制)|语音操控|跨应用自动化"),
    "coding": ("AI 编程", "Codex、Claude Code、Cursor、MCP", r"\b(?:codex|cursor|mcp|copilot|opencode|codegen|pi extension)\b|claude[- ]?code|coding.agent|agentic.code|代码(?:助手|生成|审查)|编程(?:工具|代理|助手|智能体)|AI 辅助编程"),
    "game": ("游戏开发", "引擎插件、性能分析、角色与玩法开发", r"\b(?:unreal|unity|godot|bevy|ue[45]|gamedev|gameplay|game engine)\b|游戏(?:开发|引擎|工具|编程|性能|原型|制作|角色|美术| AI)|引擎插件|虚幻引擎"),
    "models": ("模型实用性与费用", "任务对比、订阅额度、API 价格和本地显存", r"\b(?:pricing|rate limits?|quotas?|vram|ollama|lm studio|local inference)\b|\d+\s*GB\s*(?:显存|GPU)|模型.{0,10}(?:评测|实测|对比|价格|费用)|(?:API|订阅|推理|token).{0,10}(?:定价|降价|涨价|价格|费用|额度|用量|限额|成本)|显存|本地(?:部署|推理|运行|模型)|(?:单卡|消费级).{0,8}(?:推理|运行)"),
    "creative": ("图像、影音与三维创作", "生成与编辑、角色建模、语音和视频工具", r"\b(?:text.to.(?:image|video|speech)|image.to.video|3d (?:character|editor|animation)|speech synthesis|comfyui|blender|video editor|image generation|voice cloning)\b|(?:图像|图片|视频|音频|音乐|语音|三维|3D)(?:生成|制作|合成|创作|编辑|克隆|建模|角色|工具)|生成(?:视频|图片|图像|音乐|语音)|文生图|文生视频|图生视频|角色建模|面部绑定"),
    "graphics": ("图形工程", "渲染、Shader、GPU 性能与分析", r"\b(?:gpu|vulkan|webgpu|opengl|shaders?|directx|ray.tracing|rendering|graphics|wgsl|gltf|3dgs)\b|渲染|图形|光追|着色器|图形学"),
    "ml": ("AI 工程", "推理、部署、智能体、模型与评测", r"\b(?:llms?|agents?|vllm|llama|rag|inference|transformers|pytorch|cuda|onnx|qwen|gemini)\b|推理|量化|智能体|大模型|权重|微调|多模态|训练框架"),
    "tools": ("开发效率", "IDE、调试、自动化与命令行", r"\b(?:cli|ide|workflow|tooling|debugging|vim|vscode|terminal|github actions)\b|调试|构建工具|自动化|编辑器|命令行|工作流|终端"),
    "infra": ("全栈与基础设施", "数据库、部署、后端与构建", r"\b(?:ci/cd|kubernetes|k8s|docker|backend|frontend|database|postgresql|redis|gitops|typescript|nginx|devops|react)\b|数据库|云原生|前端|后端|容器|运维|持续集成|分布式|构建系统"),
}


def interests(text, topic=""):
    matches = [key for key, (_, _, pattern) in INTERESTS.items() if re.search(pattern, text, re.I | re.ASCII)]
    if re.search(r"blender|三维资产|体素渲染", text, re.I) and "graphics" not in matches:
        matches.append("graphics")
    if ("graphics" in matches and "ml" in matches and re.search(r"vllm|inference|模型推理|解码吞吐",text,re.I)
            and not re.search(r"vulkan|render|shader|图形|渲染|着色器",text,re.I)):
        matches.remove("graphics")
        if "models" not in matches and re.search(r"gpu|显存|吞吐|硬件",text,re.I):
            matches.append("models")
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


def project_growth(card):
    """Use only measured intervals. One sample and a star total imply no speed."""
    step=card.get("measured_growth") or card.get("growth") or {}
    if not (1080 <= step.get("minutes",0) <= 1800 and step.get("before",0)>0):
        return None
    return round(min(100,max(0,50 + 250*step["gain"]*1440/step["minutes"]/step["before"])),2)


def flash_category(item, tutorial):
    """The radar also contains discussions, popular models and paper leads."""
    if item["group"] not in {"工具更新", "工程实践", "C++ 工程", "制作工具", "渲染", "引擎", "游戏实践"}:
        return ""
    if re.search(r"call for (?:papers|speakers|proposals)|save the date|报名|征稿", item["title"], re.I):
        return ""
    if tutorial:
        return "实践指南"
    if item.get("time_label") in {"更新", "发布"}:
        return item["group"]
    return ""


CAPTIONS = json.loads(Path(__file__).with_name("flash_captions.json").read_text(encoding="utf8"))


def flash_caption(title):
    """Short list labels. The full publisher headline stays in the reader."""
    if title in CAPTIONS:
        return CAPTIONS[title]
    rules = [
        (r"^Unity ([0-9.]+f\d+)$", r"Unity \1 更新", "查看该版本的修复清单"),
        (r"^Announcing rustup ([0-9.]+)$", r"rustup \1 发布", "Rust 工具链管理器更新"),
        (r"^(.{2,45}) now available on AI Gateway$", r"AI Gateway 接入 \1", "查看模型网关的使用说明"),
        (r"^These are the Copilot skills GitHub employees use every day", "GitHub 团队怎样用 Copilot 技能", "把常用步骤做成技能"),
        (r"^Claude Code · v[\d.]+ Skills from MCP servers are now generally available", "Claude Code 正式支持 MCP 技能", "直接使用 MCP 服务器提供的技能"),
        (r"^Codex CLI [\d.]+ 可固定云端任务、展开命令和快速切换侧栏", "Codex CLI 支持固定云端任务", "展开命令，快捷切换侧栏"),
        (r"^Gemini API · Automatic \(AUTO\) video processing mode", "Gemini API 自动处理视频", "可在请求中选择 AUTO 模式"),
        (r"^Customize GitHub Copilot in the cloud with dotfiles", "用 dotfiles 配置云端 Copilot", "自定义云端开发环境"),
        (r"^How GitHub Copilot Fusion picks a model", "Copilot Fusion 怎样选择模型", "GitHub 解答模型选择问题"),
        (r"^OpenAI API · (GPT-Live-[\d.]+) accepts live video input", r"\1 支持实时视频输入", "语音会话可以接收摄像头画面"),
        (r"^Gemini API · (Gemini [\w .-]+) \([^)]+\) generally available", r"\1 正式开放", "在 Gemini API 中调用"),
        (r"^Perplexity API · (.+?) on the Agent API and Orchestrator API", r"Perplexity 接入 \1", "支持 Agent 和 Orchestrator API"),
        (r"^Perplexity API · Orchestrator API: none turns off reasoning on (.+)", r"\1 可关闭推理", "Perplexity Orchestrator API"),
        (r"^Gemini API · Live Interactions API \(WebRTC and WebSocket\)", "Gemini 实时交互接口更新", "接入 WebRTC 或 WebSocket"),
        (r"^Rerun checks and manage reviews from pull request Overview", "在 PR 总览中管理评审", "无需切换页面即可重新运行检查"),
    ]
    for pattern, heading, note in rules:
        match = re.search(pattern, title, re.I)
        if match:
            return [match.expand(heading), note]


def attach_updates(rows):
    # Only a publisher launch and its own API entry can share a list position.
    # Partner rollouts, benchmarks and later releases have independent read states.
    stories = []
    for key, row in rows.items():
        if row["kind"] != "报道" or not row.get("proof"):
            continue
        title = row["title"].replace("‑", "-")
        match = re.match(r"^(OpenAI|谷歌|Google)\s*发布\s+((?:Gemini\s+|GPT-)[\w.-]+)(?=[：，、:])", title, re.ASCII)
        if match:
            stories.append((key, row, "OpenAI" if match[1] == "OpenAI" else "Gemini", match[2]))
    for row in rows.values():
        if not row.get("flash"):
            continue
        if caption := flash_caption(row["title"]):
            row["caption"] = caption
        elif not re.search("[一-龥]",row["title"]) and row.get("tutorial"):
            # Reuse an evidence-checked takeaway. Never turn the publisher name into a translation.
            line = re.split("[。！？]",row.get("summary",""))[0]
            if 8<=len(line)<=48 and " · " not in line and re.search("[一-龥]",line):
                row["caption"] = [line,row.get("publisher","")+" · 实践指南"]
        if row["flash"] != "开发日志":
            continue
        for key, story, vendor, model in stories:
            if not row["title"].startswith(f"{vendor} API · {model} "):
                continue
            if not re.search(r"generally available|released |accepts live video input", row["title"], re.I):
                continue
            if abs((date.fromisoformat(row["day"]) - date.fromisoformat(story["day"])).days) <= 1:
                row["reportKey"] = key
                break


def release_hint(title):
    """Label the task, never infer eligibility or a performance claim from a headline."""
    categories = (
        (r"shutdown|shut down|deprecat|no longer available|下线|弃用", "兼容性检查",
         "先在项目里搜索旧接口或模型名，对照公告里的停用时间和替代方案。"),
        (r"prices?|pricing|quotas?|output limit|计费|限额", "用量与费用",
         "按你常用的模型和套餐核对计费单位、请求上限与生效时间。"),
        (r"\bmcp\b|agent skills?|工具调用", "代理与工具",
         "核对客户端版本和工具权限，再在测试项目中验证一项常用操作。"),
        (r"video|audio|voice|webrtc|websocket|real[- ]?time|duplex", "音视频接入",
         "用一小段测试素材核对输入格式、首包延迟和计费，再决定是否接入。"),
        (r"\b(?:codex|copilot|claude code|cursor|opencode)\b", "编程工作流",
         "对照当前版本的变更说明，用一个小改动检查原有工作流是否受影响。"),
        (r"\b(?:api|sdk|ga)\b|generally available", "接口接入",
         "先核对开放范围和请求参数，用开发环境中的一条样例请求验证。"),
    )
    return next(((label, tip) for pattern, label, tip in categories if re.search(pattern, title, re.I)), None)


def reader_records(index, projects, radar, practical=()):
    rows = {}
    for item in index:
        text = " ".join((item["title"], item.get("note", ""), item["summary"], item["impact"]))
        rows[item["href"]] = {
            "title": item["title"], "url": item["story_href"], "day": item["date"], "kind": "报道", "late":item.get("added",""), "industry":item.get("industry",50),
            "proof":item.get("proof_count"), "growth":item.get("growth_score"),
            "summary": item.get("note") if item.get("clarified") else item["summary"],
            "impact": "" if item.get("clarified") else item.get("impact", ""),
            "topics": interests(text), "updates": [], "original": clean_url(item["original"])}
        row = rows[item["href"]]
        if item.get("milestone"):
            row["milestone"] = item["milestone"]
            row["impact"] = item.get("reviewed_impact") or row["impact"]
            if item.get("timeline_href"):
                row["timeline"] = item["timeline_href"]
        row.update(story_profile(row["title"], row["summary"], row["impact"]))
        if item.get("note_checked"):
            rows[item["href"]]["updates"].append([item["note_checked"][:10], "刊后核对", item["note_href"]])
    for item in index:
        for parent in item.get("previous_hrefs", []):
            if parent in rows:
                rows[parent]["updates"].append([item["date"], item["title"], item["story_href"]])
    for project in projects:
        c = project["latest"]
        tags = " ".join([c["name"], *c.get("topics", []), c.get("language") or ""])
        text = " ".join([tags, c["description"], c["reading"]["purpose"],c["reading"].get("audience","")])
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
            "growth": project_growth(c), "created":c.get("created"),
            "interval":c.get("measured_growth") or c.get("growth"),
            "audience":c["reading"].get("audience",""),
            "compareWith":c.get("compare_with"),
            "firstPick":bool(c.get("first_pick")),
            "major":any(d.get("major") for d in c.get("developments",[])),
            "version":next((v["tag"] for v in c.get("versions",[]) if v.get("kind")=="stable"),""),
            "releases": c.get("release_log", []),
            "step": (c.get("trial") or {}).get("task") or c["reading"].get("first_step", ""),
            "trial": clean_url((c.get("example") or {}).get("entry_url") or (c.get("example") or {}).get("url", ""), keep_fragment=True),
            "caveat": c["reading"].get("caveat", ""),
            "repoId": c["id"], "readAt": project.get("read_at") or c.get("observed"),
            "topics": interests(text, c["topic"]), "updates": events, "watch": watch_changes(project),
            "original": clean_url(c["url"]), "guide": bool(c.get("guide")),
            "team": str(c.get("team") or ""), **project_profile(c)}
    from .observations import identity
    covered = {identity(r["original"]) for r in rows.values() if r.get("original")}
    covered.update(identity(u["url"]) for r in rows.values() for u in r.get("watch", []))
    published = set(covered)
    for item in radar.get("items", []):
        url = clean_url(item["url"])
        if not url:
            continue
        note = item.get("note", {})
        text = " ".join([item["source"], item["title"], note.get("problem", ""), note.get("audience","")])
        tutorial = bool(note.get("quote") and note.get("trial") and note.get("problem")
                        and item["group"] in ("制作工具","渲染","引擎","工程实践","工具更新","C++ 工程"))
        key = "references/" + sha256(url.encode()).hexdigest()[:18]
        category = flash_category(item, tutorial)
        if key in rows and (rows[key].get("tutorial") or not tutorial and rows[key].get("flash")):
            continue
        rows[key] = {"title": item["title"], "url": url, "day": item["at"][:10], "kind": "材料",
                     "summary": note.get("problem", item["source"] + " · " + item["group"]),
                     "tutorial": tutorial, "step":note.get("trial",""), "audience":note.get("audience",""),
                     "tags": item["source"], "topics": interests(text), "updates": [],
                     **profile(item["title"], note.get("problem", ""), item["source"])}
        if category and url.startswith("https://") and identity(url) not in covered:
            rows[key].update(flash=category, publisher=item["source"], timing=item.get("time_label", "收录"))
    # Only publisher checks and curated links enter the private desk. A headline
    # by itself stays in the public supplement, never a hands-on tutorial.
    for link in practical:
        url = clean_url(link["url"], keep_fragment=True)
        if not url or identity(url) in published or link["origin"] not in ("automatic", "recovery", "editorial", "log"):
            continue
        title, step = link["title"], link.get("use", "")
        raw = link.get("source_title", title)
        # A site suggestion cannot be the evidence for an AI topic.
        evidence = "" if link["origin"] == "automatic" else step
        label = link["label"]
        tool = link["kind"] == "tool"
        key = "references/" + sha256(url.encode()).hexdigest()[:18]
        if key in rows and rows[key].get("practice"):
            continue
        rows[key] = dict(title=title, url=url, original=url, day=link["date"], kind="材料",
                         practice=label, tool=tool, step=step, tags=raw, tutorial=False,
                         summary=step or label, topics=interests(" ".join((title, raw, evidence))),
                         thread=clean_url(link.get("thread", "")), checked=link.get("checked", ""),
                         updates=[], **profile(title, raw, evidence, link.get("tasks", ())))
        if link.get("checked") and url.startswith("https://"):
            rows[key].update(flash=label, publisher=urlsplit(url).hostname.removeprefix("www."),
                             timing="首次观察" if tool else "发布")
            if link["origin"] == "log" and not step and (hint := release_hint(title)):
                rows[key].update(context=hint[0], suggestion=hint[1])
    # Keep the curated version when a publisher URL also came in through the radar.
    for row in sorted(rows.values(), key=lambda r: not r.get("practice")):
        if row.get("flash"):
            uri = identity(row["url"])
            if uri in covered:
                row.pop("flash")
            covered.add(uri)
    attach_updates(rows)
    from .launches import add_launches
    add_launches(rows, radar.get("launches", ()), interests)
    return rows


def reference_archive(root, issues, radar):
    """Keep bookmarks addressable when a link rolls out of the seven-day feed."""
    from .desk import reading_links
    from .brief import read
    from datetime import date, timedelta
    start = str(date.fromisoformat(issues[0]["date"]) - timedelta(days=6))
    current = list(radar.get("items", []))
    historical = []
    for path in sorted((root / "radar-editions").glob("????-??-??.json"), reverse=True):
        if path.stem >= radar.get("observed", "")[:10]:
            continue
        for item in read(path).get("items", []):
            historical.append(item)
            if item["at"][:10] >= start:
                current.append(item)
    from .launches import publisher_launches
    from .observations import recent
    launches = list(publisher_launches(recent(root, issues[-1]["date"])))
    full = reader_records([], [], {"items": current + historical, "launches": launches}, reading_links(root, issues, archive=True))
    catalog = {key: row for key, row in full.items() if row.get("flash")}
    return dict(radar, items=current, launches=[r for r in launches if r["day"] >= start]), catalog


def write_reading_lists(env, output, index, projects, radar, gallery=None, *, checks=None, photos=None):
    reader_index = {"interests": {k: v[0] for k, v in INTERESTS.items()},
                    "jobs": {k: v[0] for k, v in JOBS.items()},
                    "paths": {k: dict(job=j, title=t, action=a) for k, (j, t, _, a) in THREADS.items()},
                    "rows": reader_records(index, projects, radar, env.globals.get("practical_links", ()))}
    from .directions import subjects
    live = {t["key"]:t["label"] for t in env.globals.get("cross_paths",())}
    review = env.globals.get("selection_review") or {}
    for hit in [*env.globals.get("burst_review", ()), *env.globals.get("intraday_review", ())]:
        key = "developers/#saved:" + hit["id"]
        row = reader_index["rows"].get(key)
        if not row and hit.get("summary"):
            # No synthetic project page, trial, review, release or recommendation.
            url = "https://github.com/" + hit["name"]
            row = dict(title=hit["name"], repoId=hit["id"], day=hit["first"][:10],
                       kind="项目", url=url, original=url, tags=hit["name"], summary=hit["summary"],
                       readAt=hit["first"], signalOnly=True, topics=interests(hit["name"]+" "+hit["summary"], hit["topic"]),
                       updates=[], releases=[], watch=[], jobs=[], ai=False, central=False, paths=[])
            reader_index["rows"][key] = row
        if row:
            row["burst"] = {k:hit[k] for k in ("rank","start","end","gain","minutes","status")}
            if hit.get("batch"):
                row["burst"]["batch"] = hit["batch"]
    for rank, result in enumerate(review.get("leaders", ()), start=1):
        row = reader_index["rows"].get("developers/#saved:" + result["id"])
        if row:
            row["surge"] = dict(rank=rank, start=result["start"], end=result["end"], gain=result["gain"],
                                picked=result["status"] == "本周精选")
    pictures = dict(photos or {})
    for project in projects:
        card = project["latest"]
        if card.get("project_photo"):
            pictures[f"developers/projects/{card['id']}/"] = card["project_photo"]
    for row in reader_index["rows"].values():
        if row["kind"] == "报道" and row.get("proof") and (check := (checks or {}).get(row["url"])):
            href = clean_url(check["href"], keep_fragment=True)
            if href:
                row["check"] = dict(text=check["check"], href=href, caption=check["caption"])
        text = row["title"] + " " + row["summary"]
        row["areas"] = {k:live[k] for k in subjects(text) if k in live}
        if pic := pictures.get(row["url"]):
            row["photo"] = {k: pic[k] for k in ("url","source","preview","credit","alt","backup","detailOnly") if pic.get(k)}
        elif v:=(gallery or {}).get(row["url"]):
            row["thumb"]=v["thumb"]
    payload = json.dumps(reader_index, ensure_ascii=False, separators=(",", ":")).encode("utf8")
    (output / "reader-index.json").write_bytes(payload)
    env.globals["reader_version"] = sha256(payload).hexdigest()[:12]
    folder = output / "following"
    folder.mkdir(exist_ok=True)
    (folder / "index.html").write_text(env.get_template("following.html").render(
        base="../", interests=INTERESTS, jobs=reader_index["jobs"]), encoding="utf8")
    return {key: row for key, row in reader_index["rows"].items() if row.get("flash")}
