"""Short, editorial trial tasks. These are prompts for an experiment, never benchmark results."""
import re


TASKS = {
    "jingyaogong/minimind": "用一小份样本走完一个训练批次，记录峰值显存和每步耗时。",
    "firecrawl/firecrawl": "选一页公开文档，比较解析结果是否保留标题、表格与代码。",
    "openvinotoolkit/openvino": "在同一台 CPU 上运行原模型与转换版，核对输出差异和预热后延迟。",
    "getpaseo/paseo": "给两个代理各派一项只读任务，切到另一台设备查看进度和输出。",
    "heygen-com/hyperframes": "把一段带字幕的网页动画导出为视频，逐帧检查文字与音频是否同步。",
    "t8y2/dbx": "接入两种本地测试库，比较切换连接和读取同一张表所需的步骤。",
    "qwenlm/qwen-code": "在示例仓库里让它找出一条请求的调用链，逐个核对路径和行号。",
    "godotengine/godot": "给示例角色增加一个动画状态，确认运行时能进入并退出该状态。",
    "dellarb/registreasy": "在隔离环境推送并拉取一个小镜像，核对摘要，再检查只读账号权限。",
    "ggml-org/llama.cpp": "固定模型和提示词，切换量化版本，对比首字延迟、内存和答案差异。",
    "thesysdev/openui": "用相同输入生成一张天气卡，检查流式更新时布局是否稳定。",
    "infisical/infisical": "给两个测试环境设置不同的虚构配置值，检查更新是否只影响目标环境。",
    "chromedevtools/chrome-devtools-mcp": "在本地示例页复现布局错位，对照开发者工具确认代理找到的元素。",
    "supabase/supabase": "用待办示例写入一项任务，刷新页面，再验证第二个测试用户的可见范围。",
    "contrastdata/lakeserve": "对同一个 Parquet 文件做聚合查询，与现有工具核对行数和耗时。",
    "neoground/pqcheck": "先用项目文档核对本机客户端要求，列出当前环境尚不支持的能力。",
    "jesdga95/basalt": "在符合要求的显卡上加载一个小模型，记录显存占用和首个响应时间。",
    "youknowme19/autotune-the-phase-ordering-cli-doctor": "用 simple_loop 对照常用编译优化等级，先核对输出，再比较运行时间。",
    "samyfodil/musql": "对同一份测试库执行一条聚合查询，先核对结果，再分开记录冷启动和重复查询耗时。",
    "fluxcd/flux2": "在测试集群提交一次配置变更再还原，分别记录同步和恢复时间。",
    "rancher/rancher": "在一次性环境中查看测试工作负载的资源图，核对异常时段是否容易定位。",
    "vllm-project/vllm": "用 basic 示例跑同一批提示词，逐步增加并发，比较吞吐与首个词元延迟。",
    "langbot-app/langbot": "让两个测试会话提出不同问题，检查答案和历史消息是否互相隔离。",
    "nousresearch/hermes-agent": "在两次对话里跟进一个虚构任务，检查助手能否找回之前的约束。",
    "mervinpraison/praisonai": "让一个代理整理示例数据、另一个检查遗漏，记录交接中丢失了哪些字段。",
    "dietrichgebert/ponytail": "让同一个助手完成相同小改动，对比启用前后的改动行数和测试结果。",
    "slatedb/slatedb-etcd": "用临时数据在两个测试客户端间写入和读取，检查更新通知是否到达。",
    "copilotkit/openbot": "创建一个测试工作区，切换两种模型完成相同任务，核对上下文和调用量。",
    "cilesizemre/ai-orchestrator": "在空白测试仓库并行分配两个小改动，检查分支和修改范围是否隔离。",
    "huggingface/transformers": "用同一模型处理两条固定输入，核对批处理与单条推理的输出和占用。",
}


def profile(card):
    reading = card["reading"]
    audience = reading.get("audience", "")
    info = " ".join([reading["purpose"], audience, reading.get("caveat", "")])
    sample = card.get("example") or {}
    if card.get("demo"):
        step = "官方演示"
    elif sample.get("entry_url"):
        step = "具体示例"
    elif sample.get("entries") or "目录" in sample.get("label", ""):
        step = "示例目录"
    else:
        step = "上手指南"
    # Keep phrases in context. A platform that is mentioned in a warning is not a supported OS.
    env = re.split(r"[；：]|，(?=需要|运行环境|使用前|文档|本地演示|快速入门|可使用|安装说明)", audience, 1)
    setup = env[-1].rstrip("。") if audience else "请查阅项目文档"
    if re.search(r"模型|代理|智能体|编程助手|API 密钥|muse\.ai", info, re.I) and not re.search(r"推理|显存|预训练|微调|训练小型", info):
        cost = "核对模型调用或账号订阅费用"
    elif re.search(r"推理|训练|微调|显存|CUDA|大语言模型", info, re.I):
        cost = "核对模型存储、算力和运行时长"
    elif re.search(r"容器|自托管|服务器|集群|云端|Kubernetes|Docker", info, re.I):
        cost = "核对托管、存储和网络用量"
    elif re.search(r"Maya", info):
        cost = "核对 Maya 使用许可和工作站要求"
    elif card.get("topic") == "graphics":
        cost = "核对显卡、引擎和依赖软件要求"
    else:
        cost = "材料未列明费用，先核对依赖和服务条款"
    task = TASKS.get(card["name"].casefold())
    if not task and card.get("guide"):
        task = reading.get("first_step")
    return dict(step=step, setup=setup, cost=cost, task=task, audience=env[0].rstrip("。"),
                demo=card.get("demo"))


def release_profile(project, day):
    """Only count releases present in our archive, not a project's actual release frequency."""
    from datetime import date, timedelta
    from .sources import zoned_timestamp
    card = project["latest"]
    since = str(date.fromisoformat(day)-timedelta(days=29))
    entries = [*project.get("releases", []), *card.get("versions", [])]
    for entry in project["cards"]:
        entries.extend(entry["card"].get("versions", []))
    observed = {}
    for version in entries:
        when = zoned_timestamp(version.get("at"))
        if not when or not version.get("url") or str(when.date())>day:
            continue
        observed[version["url"]] = dict(version, day=str(when.date()))
    history = sorted(observed.values(), key=lambda v:v["at"], reverse=True)
    stable = [v for v in history if v["kind"]=="stable"]
    preview = [v for v in history if v["kind"]=="preview"]
    recent = [v for v in stable if v["day"]>=since]
    state = "收录正式版" if stable else "仅收录预览版" if preview else "版本待核对"
    license_id = card.get("license")
    issues = []
    if license_id in (None, "", "NOASSERTION", "OTHER"):
        issues.append("许可待核对")
    if not stable:
        issues.append("先在隔离环境验证接口与数据兼容性")
    if project["day"] < since:
        issues.append("试用材料已超过 30 天，先核对当前文档")
    desc = card.get("description","")
    alternative = re.search(r"(?:alternative to|replacement for|开源替代)\s*([^.,，。;\n]{2,64})",desc,re.I)
    return dict(state=state, day=day, stable=stable[:1], recent=recent, preview=preview[:1],
                issues=issues, license=license_id if license_id not in (None,"","NOASSERTION","OTHER") else "",
                alternative=alternative[0] if alternative else "")
