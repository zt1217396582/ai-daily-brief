"""Public task tags. Only the browser decides what a particular reader wants to see."""
import re


# Short labels describe the job, never a claim that a tool saves time or runs locally.
JOBS = {
    "automate": ("自动处理任务", r"\b(?:computer[- ]use|skydive|(?:desktop|gui|browser|screen|voice)[- ](?:agents?|automation|assistant|control)|workflow automation|agentic browser|rpa|n8n)\b|(?:操控|控制|操作)电脑|桌面(?:助手|自动化|操作|智能体)|语音操控|跨应用|自动(?:处理|执行|填写|操作)|浏览器(?:智能体|自动化)|工作流自动化|桌面.{0,6}语音|语音.{0,9}(?:桌面|操控|操作|打开应用)|(?:操作|查看|操控)屏幕|(?:管理|协调|编排)多个智能体|多智能体协作|跨客户端复用|批量自动|操作工具界面|自动扫描|Copilot Automations|远程任务|多应用|消息平台|语音代理|实时音视频|语音交互|语音对话|屏幕内容|接入消息平台|语音来电|在终端.{0,22}助手对话|personal[- ](?:AI[- ]|\w+\.ai AI )?(?:agent|assistant)"),
    "build": ("开发与调试", r"\b(?:coding (?:agents?|assistant|tools?|tasks?)|agentic coding|claude[- ]code|codex|cursor|copilot|opencode|code[- ]?review|code generation|vscode|debugger|ide|mcp)\b|编程|代码(?:审查|生成|修复|助手|补全|评审|扫描|检查)|调试|开发工具|开发者工具|编辑器插件|编码(?:代理|助手|智能体)|理解代码|代码仓库|讲解 PR|(?:编程|开发)代理|编程助手|仓库扫描|生成测试|智能补全|代码分析|仓库 AI 周扫描|编译产物|架构图|autofix|code review|内核映射|调试网络|代码定位|分词器|tokenizers?\b|devtools|编程任务|控制命令行"),
    "research": ("检索与写作", r"\b(?:deep[- ]research|research (?:agent|assistant)|retrieval|knowledge base|note[- ]taking|notebooklm|rag|summari[sz](?:e|ation)|transcri(?:be|ption)|ocr|translation)\b|深度(?:研究|调研|搜索)|知识库|会议(?:纪要|记录)|转写|转录|文档(?:理解|检索|问答|解析)|(?:论文|资料|文献)(?:检索|搜索|分析)|写作|翻译|搜索助手|长文总结|会议摘要|研究假设|记录.{0,8}会议|整理.{0,8}(?:材料|笔记|文档)|信息检索|语音笔记|知识管理|文档总结|上下文检索|资料整理|抓取网页|网页(?:提取|问答)|把网页.{0,12}结构化|web (?:scraping|extraction)"),
    "create": ("影像与创作", r"\b(?:blender|comfyui|text[- ]to[- ](?:image|video|speech|3d)|video (?:editor|generation|creation)|image (?:editing|generation)|voice (?:cloning|synthesis)|3[dD] (?:modeling|generation|animation)|diffusion|generative (?:music|audio|video))\b|(?:音乐|图像|图片|视频|语音|音频|三维|3D|动画)(?:生成|制作|克隆|合成|编辑|建模|工具)|生成(?:图片|图像|视频|音乐|语音|3D)|文生图|文生视频|图生视频|模型生成|面部绑定|音轨|图像模型|图像编辑|视频和三维|三维模型|三维角色|生成和修改三维|创作工具|图像.{0,8}每张|参考视频|录音生成|剪辑|多镜头视频|视频创作|动画渲染.{0,12}视频|游戏创作工具|图像验证"),
    "local": ("本地运行", r"\b(?:ollama|llama\.cpp|vram|gguf|lm studio|local (?:ai|llms?|models?|inference)|consumer (?:gpu|hardware)|on[- ]device|quantization|memory calculator|run locally)\b|显存|量化|本地(?:运行|部署|推理|模型)|消费级显卡|开放模型.{0,18}部署|端侧推理|单卡运行|本地.{0,6}大模型|本机.{0,12}模型|硬件适配|模型加载|端侧模型|模型占用"),
    "connect": ("接入与部署", r"\b(?:agent api|model context protocol|mcp|sdk[s]?|ai gateway|vllm|inference engine|llm serving|tool call(?:ing)?|function calling|model serving|langchain|openai.compatible)\b|调用工具|工具调用|结构化界面|API 网关|迁移.{0,18}数据|推理(?:框架|服务|引擎|部署)|模型部署|接入.{0,16}(?:模型|API)|智能体框架|服务端推理|模型网关|模型路由|分词器|文本编码|图像验证 API|模型(?:输出|定义).{0,28}(?:训练|渲染|组件)|推理与训练|模型微调|预训练|train your own.{0,12}llm|fine[- ]?tuning|generative[- ]ui|流式输出|多模型接入|(?:把|让).{0,18}(?:模型|助手|智能体).{0,10}接入|智能体插件|开放.{0,6}API"),
    "compare": ("选模型与算成本", r"\b(?:benchmark|coding test|evals?|evaluation|leaderboard|pricing|usage (?:limits?|allowance)|rate limit|tokens? per second|binary size|cost savings)\b|评测|实测|对比|基准|跑分|订阅|限额|额度|计费|涨价|降价|吞吐|延迟|停止支持|(?:推理|模型|API|token).{0,8}(?:价格|定价|费用|成本)"),
    "engine": ("游戏与图形", r"\b(?:unreal|ue[45]|godot|unity|bevy|gamedev|gameplay|game engine|graphics|rendering|ray tracing|webgl[12]?|webgpu|directx|vulkan|shaders?|wgsl|gltf|gpui)\b|游戏引擎|游戏开发|游戏制作|虚幻引擎|着色器|光追|渲染(?!为|出?界面|组件|网页| HTML| UI)|图形学"),
    "infra": ("构建与运维", r"\b(?:ci/cd|kubernetes|k8s|docker|backend|frontend|database|postgresql|gitops|nginx|devops|compiler|profiler|observability)\b|构建|运维|数据库|容器|编译器|排障|性能分析|持续集成"),
}
RELEVANT = re.compile(
    r"\b(?:ai|artificial intelligence|llms?|ml|gpt(?:[- ]?\d+)?|agentic|agents?|chatgpt|gemini|claude|anthropic|openai|deepseek|"
    r"grok|mistral|qwen|hugging face|vllm|llama|computer.use|codex|copilot|cursor|opencode|skydive|mcp|"
    r"ollama|llmfit|gemma|kimi|lyria|huggingface|stable.diffusion|autofix|briefer|llama\.cpp|transformers|pytorch|onnx|diffusion|inference|fine[- ]?tuning|rag|multimodal|comfyui|cuda|vlm|sota)\b|"
    r"人工智能|智能体|桌面助手|编码代理|千问|苹果智能|Apple 智能|AI 编程|模型(?:的流式)?输出.{0,14}(?:界面|组件)|游戏创作工具.{0,30}描述|语音.{0,12}转录|本地推理|操作电脑|推理工具|大模型|多模态|推理模型|模型权重|开源模型|深度学习|生成式|机器学习|向量检索|神经网络|智谱|通义千问|豆包|混元|文心|编程助手|编程代理|编码助手|模型推理|模型部署|模型评测|向量数据库|语音助手|文生图|文生视频|图生视频|实时语音模型|推理引擎|语音合成|深度研究",
    re.I | re.ASCII)
BACKGROUND = re.compile(r"融资|估值|收购|股价|财报|据传|消息称|传闻|股东|拟投资|战略协议|赞助商|季报|大会致辞|宣誓陈述|执法和解|合作协议|政务|手游|新赛季|政策备忘录|财务报告|"
                        r"\b(?:funding round|raises? \$|valuation|rumou?r|stock price|acqui(?:res?|sition))\b", re.I)
FRONTIER = re.compile(
    r"\b(?:introducing|announcing|new model|model release|open[- ]weights?|multimodal|reasoning|world model|"
    r"(?:gemini|claude|deepseek|mistral|gpt|llama|qwen|grok)(?:[ -][a-z]+){0,2}[ -]v?\d+(?:\.\d+)?)\b|"
    r"(?:发布|推出|上线|升级|开源|开放|新增|更新|支持|首次|突破|实测)|世界模型|推理能力|多模态|模型权重",
    re.I | re.ASCII)
_COMPILED = {key: re.compile(pattern, re.I | re.ASCII) for key, (_, pattern) in JOBS.items()}


def classify(text):
    """Match public evidence, including English terms beside Chinese punctuation/words."""
    return [key for key, pattern in _COMPILED.items() if pattern.search(text)]


def project_tasks(row):
    text = " ".join([row["name"], row.get("description") or "", *row.get("topics", [])])
    return classify(text) if not BACKGROUND.search(text) else []


def technical_lead(title):
    if BACKGROUND.search(title):
        return False
    jobs = classify(title)
    return bool(RELEVANT.search(title) and (jobs or FRONTIER.search(title)) or
                any(job in jobs for job in ("engine", "local", "automate")))


def profile(title, summary="", extra="", explicit=()):
    """Order tasks by the headline, then by what the reader could actually do.

    The result is public descriptive metadata, not a reader's interests. Human
    checks can disambiguate a headline (e.g. a named tool with no description).
    """
    jobs = [key for key in explicit if key in JOBS]
    if not jobs:
        for part in (title, summary, extra):
            jobs.extend(key for key in classify(part) if key not in jobs)
            if len(jobs) >= 2:
                break
    text = " ".join((title, summary, extra))
    ai = bool(RELEVANT.search(re.sub(r"Ryzen AI|AI PC|AI 芯片|AI 处理器", "", text, flags=re.I)))
    # Calendar/marketing/finance mentions are not evidence of a new capability.
    frontier = bool(ai and FRONTIER.search(title + " " + summary) and not BACKGROUND.search(title))
    paths = threads(title + " " + summary) if ai else []
    if not explicit:
        jobs = list(dict.fromkeys(jobs[:1] + [THREADS[k][0] for k in paths] + jobs[1:]))
    # Prefer an AI-specific use in the description itself. Database platforms
    # advertising support for AI apps and incidental GitHub tags are weak signals.
    central = ai and (bool(RELEVANT.search(title + " " + summary)) or bool(paths) or
                      bool(jobs) and jobs[0] in ("automate", "local", "research", "create"))
    if jobs and jobs[0] == "infra" and not RELEVANT.search(title):
        central = False
    if "engine" in jobs and re.search(r"界面|组件|网页|React|渲染.{0,16}视频", summary) and not re.search(r"3D|图形|图像|引擎|GPU", summary, re.I):
        jobs.remove("engine")
    # Subscription details describe a constraint, not the purpose of a creative tool.
    if jobs[:1]==["compare"] and "create" in jobs and "video" in paths:
        jobs.insert(0, jobs.pop(jobs.index("create")))
    return dict(jobs=jobs[:3], ai=ai, central=central, frontier=frontier, paths=paths)


def milestone(title, summary="", *, proof=0, primary=False):
    """Describe a concrete change a person can use. Popularity cannot replace verification."""
    if not proof or not (primary or proof >= 2):
        return
    text = title+" "+summary
    if BACKGROUND.search(title) or re.search(r"传言|传闻|未证实|拟推出|计划推出|或将|有望|据称|调查|融资|报告|盘点|概念演示|移植实测|替代品",title):
        return
    profile = story_profile(title,summary)
    if not profile["central"] or profile.get("specialist"):
        return
    # Require the action in the headline. A comparison or a passing mention is insufficient.
    if not re.search(r"登陆|上线|开放|推出|开源|发布|首发|支持|新增|推送|接入|降价|免费|集成|正式可用|引入", title):
        return
    platform = re.search(r"Windows|macOS|iOS\b|Android|Linux|桌面端|移动端",title,re.I)
    access = re.search(r"登陆|开放至|推送|首次|上线|免费试用|限时试用|免费推出|全面开放",title)
    control = re.search(r"桌面操作|操控电脑|操作电脑|控制电脑|跨应用.{0,12}(?:点击|输入|操作|执行)|控制屏幕|代操",text)
    if control and (platform or access):
        return dict(label="跨应用操控", weight=5 if platform and access else 4)
    if platform and access and re.search(r"智能体|语音|实时对话|编程助手|多模态|图像生成",text):
        return dict(label="平台扩展",weight=4)
    if re.search(r"免费开放|全面免费|降价|免费推出|大幅下调|开放权重",title) and re.search(
            r"模型|智能体|Agent|推理|编程|API",text,re.I):
        return dict(label="使用门槛降低",weight=4)
    if re.search(r"发布|推出|首发|开源|开放权重",title) and not re.search(r"评测|实测|测试|基准|榜单|插件|教程|推理服务",title):
        if re.search(r"全双工|实时语音|生成音乐|生成视频|视频生成|图像生成|世界模型|多模态",title):
            return dict(label="交互与创作",weight=4)
        if re.search(r"新一代|大模型|开源模型|开放模型|语言模型|推理模型|模型权重|"
                     r"(?:发布|开源|推出)\s*v?\d+[.]\d+[^，。]{0,30}(?:推理|工具调用|多模态|上下文|模型)|"
                     r"\b(?:GPT|Gemini|Claude|DeepSeek|Qwen|Llama|Mistral|Grok)[- .][a-z0-9]",title,re.I|re.ASCII):
            return dict(label="模型发布",weight=3)


def story_profile(title, summary, impact=""):
    """Use only reported conditions. No inference about the reader's plan or hardware."""
    row = profile(title, summary, impact)
    copy = title + " " + summary
    limits = []
    if re.search(r"获批(?:伙伴|机构|研究者|合作方)|仅向.{0,20}(?:机构|企业|团队|合作伙伴)|仅限(?:获批|企业|受邀)", copy):
        limits.append("需核对资格")
        row["specialist"] = True
    if re.search(r"多节点(?:部署|推理)|\bPB\s*级|(?:[3-9]\d|[1-9]\d{2,})\s*(?:个|张|块)\s*(?:GPU|NPU)|超节点|千卡集群", copy, re.I | re.ASCII):
        limits.append("大规模部署")
        row["specialist"] = True
    if re.search(r"(?:订阅|付费)(?:者|用户|套餐)|面向.{1,32}套餐|按量计费的订阅|仅限.{0,12}套餐|(?:Plus|Business|Pro).{0,20}试用", copy) and not re.search(r"所有套餐|无需订阅|不再需要订阅", copy):
        limits.append("核对套餐")
    if re.search(r"(?:部分|指定)(?:国家|地区|市场)|(?:在|向)(?:美、加|美国、|美英|美国和).{0,16}(?:率先|用户|开放)|仅在.{1,16}(?:提供|可用)", copy):
        limits.append("核对地区")
    if re.search(r"分批开放|逐步推送|分批推送|逐步开放", copy):
        limits.append("分批开放")
    if limits:
        row["access"] = limits
    # A vendor name alone is weak evidence, e.g. a cloud migration utility.
    subject = re.sub(r"Hugging Face|OpenAI|Anthropic|NVIDIA|HuggingFace|英伟达", "", copy, flags=re.I)
    if not RELEVANT.search(subject) and not re.search(
            r"分词器|模型|词元|推理|智能|图像生成|编码提速|tokenizers?\b|生成(?:和编辑)?图像|语音助手|语言工具", subject, re.I):
        row.update(central=False, frontier=False)
    if BACKGROUND.search(title):
        row["central"] = False
    return row


def project_profile(card):
    description = card.get("description") or ""
    row = profile(card["name"].split("/")[-1], card["reading"]["purpose"],
                  " ".join([description, *card.get("topics", [])]))
    # A stated integration in the project description is stronger evidence than a tag.
    if row["ai"] and "build" in row["jobs"] and re.search(
            r"\b(?:agent skills? for|plugins? for coding agents?|coding agent plugin|agentic coding assistant)\b|"
            r"(?:编程助手|编码代理)(?:的插件|使用的工具)", description, re.I | re.ASCII):
        row["central"] = True
    return row

# Pair only records with a shared, specific mechanism. Broad task tags such
# as "creation" or "development" are deliberately insufficient for a signal.
THREADS = {
    "desktop": ("automate", "让助手操作桌面",
                r"skydive|computer.use|桌面(?:操作|助手|控制|自动化)|(?:查看|操作|控制)屏幕|(?:操控|控制|操作)(?:电脑|桌面)|按语音.{0,12}点击|语音.{0,6}桌面",
                "用一项可撤销的桌面操作，比较需要确认的步骤和中途停止方式。"),
    "memory": ("local", "先判断本机能运行多大的模型",
               r"llmfit|显存.{0,18}(?:估算|本地|模型|放不下|多少|运行)|本机硬件.{0,16}模型|(?:llm|model) memory calculator|本地.{0,9}显存|大模型.{0,7}显存",
               "固定一台电脑和同一个模型，改变上下文长度，比较估算值和实际占用。"),
    "actions": ("connect", "通过 MCP 让助手调用工具",
                r"\bMCP\b|Model Context Protocol|[a-z]+-mcp\b",
                "从只读操作开始，核对助手能看到哪些数据、哪些操作需要你确认。"),
    "scene": ("create", "用 AI 生成或编辑三维场景",
              r"Blender|Maya 场景|三维(?:场景|模型|制作)|3D (?:modeling|generation)|(?:制作|生成|修改).{0,5}3D",
              "在空白场景中创建简单几何体，再改一个参数，检查结果是否还能继续编辑。"),
    "video": ("create", "从提示词或素材制作视频",
              r"视频(?:创作|生成|编辑|和三维模型)|(?:制作|生成|改编).{0,14}(?:视频|短片)|(?:text|image).to.video|video creation",
              "选一段自有素材，比较从草稿到可编辑成片需要几次手动调整。"),
    "review": ("build", "把代码检查接入开发流程",
               r"代码(?:审查|评审|扫描)|自动审查|仓库 AI 周扫描|code.review|copilot autofix",
               "取一次已知问题的小改动，检查哪些问题能被发现、哪些仍需人工复核。"),
    "parallel": ("build", "协调多个编程助手",
                 r"多(?:个|种|路).{0,12}(?:助手|智能体|代理)|(?:助手|智能体|代理).{0,12}(?:并排|协作|分工|协同|并行)|multi.agent",
                 "用两个独立小任务检查上下文是否隔离，以及如何汇总和复核结果。"),
    "editor": ("build", "把编程助手接入编辑器或终端",
               r"(?:Copilot|编程助手|编码代理|Claude Code).{0,32}(?:Xcode|编辑器|终端|vscode|IDE\b)|(?:终端|编辑器).{0,12}(?:编程助手|编码代理|Copilot)",
               "用同一个小仓库定位一处调用关系，比较需要提供多少文件和上下文。"),
    "speech": ("research", "把录音变成可复查的笔记",
               r"转写|会议(?:纪要|记录)|转录|transcri(?:be|ption)|语音笔记",
               "用同一段录音，检查专有名词、时间戳和结论是否可追溯。"),
    "quality": ("compare", "比较模型解决编程任务的成本",
                r"(?:编程|代码|coding).{0,25}(?:评测|实测|基准|费用|成本|benchmark)|(?:评测|比较|对比|benchmark).{0,16}(?:编程|开发任务|代码)",
                "用同一组能自动验收的小任务，记录通过数、重试次数和总费用。"),
    "inference": ("connect", "部署模型推理服务",
                  r"\bvllm\b|推理(?:框架|服务|部署)|模型服务|inference server|推理后端|llm serving",
                  "先核对硬件、模型版本和精度是否可比，再看延迟与吞吐数据。"),
    "chat": ("automate", "把智能助手接入常用消息平台",
             r"消息平台|聊天平台|Slack|Discord|Telegram|企业微信",
             "先用一个测试会话检查消息接收范围、历史记录和权限设置。"),
}
_MATCHERS = {key: re.compile(pattern, re.I | re.ASCII) for key, (_, _, pattern, _) in THREADS.items()}


def threads(text):
    return [key for key, pattern in _MATCHERS.items() if pattern.search(text)]
