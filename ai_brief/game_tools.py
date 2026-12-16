"""Tag dated game engineering sources and practical exercises using explicit content only."""
import re

FACETS = {
    "ue": ("UE", r"\bunreal\b|\bue[45]\b|虚幻引擎"),
    "unity": ("Unity", r"\bunity(?:3d)?\b"),
    "cpp": ("C++", r"C\+\+|\b(?:cmake|clang|msvc|cpp|llvm)\b"),
    "gpu": ("GPU", r"\b(?:gpu|vulkan|optix|webgpu|directx|d3d\d+|dx12|rtx|fsr|xess|gpuopen|renderdoc|ray.tracing)\b|光线追踪|显卡|渲染后端"),
    "shader": ("Shader", r"shader(?:s|\b)|shading|\bhlsl\b|\bglsl\b|着色器"),
    "ai": ("游戏 AI", r"\b(?:ai|ml-agents|npc|agent[s]?|mcp|behavior tree)\b|智能体|行为树|强化学习"),
    "pipeline": ("制作工具", r"制作工具|美术|动画|绑定|编辑器|\b(?:maya|rigging|imgui|animation|assets?|editor|tooling|assimp)\b"),
    "research": ("图形研究", r"图形研究|论文|siggraph|\barxiv\b|splatting"),
}

# Curated, evergreen tasks stay separate from the dated publication stream.
EXERCISES = [
    ("ue ai", "UE · 行为树", "让 NPC 在巡逻和追踪间切换", "按官方示例设置黑板与行为树，改变目标是否可见，检查执行分支。",
     "https://dev.epicgames.com/documentation/en-us/unreal-engine/behavior-tree-in-unreal-engine---quick-start-guide"),
    ("ue cpp", "UE · Unreal Insights", "找到一帧里最慢的调用", "采集两次相同场景的 Trace，对照游戏线程和渲染线程的耗时。",
     "https://dev.epicgames.com/documentation/unreal-engine/trace-quick-start-guide-in-unreal-engine"),
    ("unity shader gpu", "Unity · Frame Debugger", "查出材质在哪一步变了", "逐项查看一帧中的绘制事件，定位第一次出现异常的渲染目标和着色器。",
     "https://docs.unity3d.com/6000.0/Documentation/Manual/FrameDebugger.html"),
    ("unity gpu", "Unity · GPU Profiler", "核对 GPU 帧预算", "固定相机和分辨率，对比切换一个后处理效果前后的 GPU 时间，先确认平台支持。",
     "https://docs.unity3d.com/6000.0/Documentation/Manual/ProfilerGPU.html"),
    ("unity ai", "Unity · ML-Agents", "看懂一个智能体的训练任务", "挑一个官方示例，找出输入观察、可用动作与奖励规则。",
     "https://github.com/Unity-Technologies/ml-agents/tree/main/Project/Assets/ML-Agents/Examples"),
]


def tags(text):
    return " ".join(key for key, (_, pattern) in FACETS.items() if re.search(pattern, text, re.I))


def graphics_data(groups, projects):
    for records in groups.values():
        for item in records:
            note = item.get("note") or {}
            item["filters"] = tags(" ".join([item["source"], item["title"], item["group"], note.get("problem", "")]))
        records.sort(key=lambda r: r["at"], reverse=True)
    picks = []
    for p in projects:
        c = p["latest"]
        if c["topic"] != "graphics":
            continue
        content = " ".join([c["name"], c.get("language") or "", *c.get("topics", []),
                            c["description"], c["reading"]["purpose"], c["reading"].get("first_step", "")])
        picks.append(dict(p, filters=tags(content)))
    order = ("microsoft/DirectX-Graphics-Samples", "baldurk/renderdoc", "DeGGeD/ShaderStory", "dcc-mcp/dcc-mcp-maya")
    picks.sort(key=lambda p: order.index(p["latest"]["name"]) if p["latest"]["name"] in order else len(order))
    return dict(featured=picks, exercises=EXERCISES, facets=FACETS)
