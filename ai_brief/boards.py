"""Current reader-facing ranking. Rebuild from observed signals without rewriting the edition."""
from datetime import date, datetime
import re

from .ranking import signals, score, WEIGHTS
from .sources import HK
from .evidence import credited, distinct, refs_for
from .tracks import tags, NAMES

TECH = re.compile("模型|推理|开源|训练|编译|渲染|加速|基准|吞吐|延迟|部署|引擎|算法|量化|软件|芯片|GPU|SDK|API|工具调用|代码生成|AI 编程",re.I)


# These are suggested checks for a reader, not claims about the release.
CHECKS = (
    (r"语音.{0,10}(?:控制|操控)电脑|桌面助手|computer.use", "桌面操作",
     "先确认系统和权限要求。在空白文档里测试输入一句话、撤销和中途停止，观察是否需要手动接管。"),
    (r"MCP Apps|交互式 MCP", "对话中的工具",
     "确认客户端和服务端都支持目标界面，再用只读数据试一次查询，记录少切换了几个窗口。"),
    (r"跨客户端.{0,8}(?:钩子|插件)|agent plugins", "复用配置",
     "在两个受支持的测试项目里复用同一份配置，对照触发时机、权限和结果。"),
    (r"代码扫描|仓库 AI 周扫描|Copilot Autofix", "检查代码",
     "用测试仓库对照已有告警，检查结果是否重复、修复建议是否能通过原有测试。"),
    (r"(?:协作|多个|多)智能体.{0,20}(?:评测|任务|协作)|multi.agent", "多助手协作",
     "固定总用量和验收标准，对比单个助手和多个助手完成同一组任务的成功数与耗时。"),
    (r"转录模型|(?:音频|语音|会议|模型).{0,10}(?:转录|转写)|transcri(?:ption|be)", "语音转文字",
     "取一段含人名、数字和停顿的自有录音，比较首段文字出现的时间和需要手动订正的字数。"),
    (r"实时音视频|全双工|实时语音对话", "实时对话",
     "准备三句可以检查答案的问题，中途打断并改口一次，核对响应是否沿用了最新要求。"),
    (r"生成音乐|编辑.{0,6}音轨|音乐生成", "音乐创作",
     "用自有录音试做两个版本，比较节奏和旋律保留情况，再确认导出和用途限制。"),
    (r"多镜头视频|生成视频|视频(?:生成|编辑)|文生视频|图生视频", "视频创作",
     "用同一份分镜和自有素材制作一段短片，检查镜头衔接、可修改范围和单次用量。"),
    (r"图像(?:生成|编辑)|生成和编辑图像|文生图", "图像制作",
     "在同一张自有素材上只改一个元素，核对其余区域的细节和输出分辨率。"),
    (r"Tokenizers?\b|分词器", "文本编码",
     "用同一批中英文文本，固定词表与线程数，对比编码结果是否一致，再记录速度和峰值内存。"),
    (r"CUDA Graph.{0,8}内核映射|性能剖析", "定位耗时",
     "选一段已知瓶颈的小模型，在同一输入上核对耗时能否追到具体代码或模型层。"),
    (r"决策模型|IDecisionClient", "辅助选择",
     "准备一组有已知答案的选项，打乱顺序再运行一遍，核对选择是否稳定、是否符合约束。"),
    (r"模型.{0,10}显存|显存.{0,10}模型|本地推理|注意力后端", "本机推理",
     "先核对支持的硬件和模型精度，再用固定输入对比峰值显存与首个词元的延迟。"),
    (r"图像验证 API|C2PA 凭证", "图片来源",
     "用有来源记录的图片和移除元数据的副本做对照，区分缺少凭证与验证失败。"),
    (r"代码审查|code review","代码审查","选一条已完成人工审查的变更，比较不同设置下的有效发现、误报和用量。"),
    (r"Copilot Automations|自动化工作流","自动化","用一个测试仓库复用相同任务，对照配置、权限和输出位置，确认能否减少重复设置。"),
    (r"沙箱|云端开发环境","开发环境","选一个不含敏感数据的小项目，记录从打开环境到跑通测试所需的步骤和时间。"),
    (r"并行工具|工具调用","工具调用","准备一组相互独立的只读任务，比较串行和并行的总耗时，并检查每个结果是否完整。"),
    (r"基准|吞吐|推理加速|解码性能|量化","推理性能","先核对硬件、模型版本和并发条件，再用相同输入比较吞吐、延迟和显存占用。"),
    (r"渲染|着色器|光追|光线追踪|游戏引擎","渲染","固定场景、分辨率和驱动版本，比较帧时间和同一视角的画面细节。"),
    (r"Copilot|Codex|Claude Code|编程智能体","编程助手","选一个有现成测试的小改动，比较完成时间、测试通过情况和人工返工量。"),
    (r"电脑操作|跨应用|桌面操作","跨应用操作","使用测试数据完成一次简单任务，检查操作前的确认步骤和最终结果。"),
)


def reader_check(story):
    refs = refs_for(story)
    original = next((r for r in refs if credited(r)=="primary" and distinct([r])),None)
    if not original or (story.get("correction") or {}).get("clarifies_original"):
        return
    for pattern,label,check in CHECKS:
        if re.search(pattern,story["title"],re.I):
            link = next((p for p in original.get("project_links",[]) if p.get("href")),None)
            return dict(label=label,check=check,href=link["href"] if link else original["url"],
                        caption=link.get("label") if link and link.get("label") else "查看原始发布")


def arrange(stories):
    """Keep every canonical story, choosing one fully attributed lead per product."""
    featured, others, waiting = [], [], []
    owners = {}
    maximum = 3+(len(stories)>=8)+(len(stories)>=12)
    for s in sorted(stories,key=lambda s:-s["heat"]["value"]):
        s = dict(s, proof_count=distinct(refs_for(s)))
        if not s["proof_count"]:
            waiting.append(s)
            continue
        products = tags(s["title"])
        repeated = next((tag for tag in products if tag in owners),None)
        if repeated:
            owners[repeated].setdefault("companions",[]).append(
                dict(name=NAMES[repeated],title=s["title"],anchor=s["anchor"]))
        if not repeated and len(featured)<maximum:
            featured.append(s)
            owners.update({tag:s for tag in products})
        else:
            others.append(s)
    return dict(stories=featured+others+waiting,must=len(featured),confirmed=len(featured)+len(others))


def refresh(root, issue):
    day=date.fromisoformat(issue["date"])
    evidence=signals(root,day,datetime.now(HK).isoformat())
    result=[]
    for s in issue["stories"]:
        ctx=s.get("context",{})
        thread=ctx.get("thread")
        refs=[s["source"],*s.get("sources",[])]
        heat=score(refs, s["title"]+" "+s["source"].get("title","")+" "+s.get("summary",""), day, evidence,
                   s.get("references",[]),[thread["id"]] if thread else [])
        heat["weights"]=WEIGHTS
        # Keep a reference to the fresh ranking for the full story and catch-up views.
        s["current_heat"]=heat
        result.append(dict(s,heat=heat))
    return dict(issue,**arrange(result))


def lists(issue,dev):
    industry, rising, technology, trials = [],[],[],[]
    for s in issue["stories"]:
        if s.get("proof_count")==0:
            continue
        h=s["heat"]
        record=dict(title=s["title"],href=s["share_path"],detail=s.get("impact",""),
                    reason=" · ".join(h["reasons"]),badge=h["badge"],score=h["value"])
        industry.append(record)
        dims=h["dimensions"]
        signals=h["signals"]
        step=signals.get("step")
        if step and step["gain"]>0 and dims["增长"] is not None and dims["增长"]>=.75:
            rising.append(dict(record,score=dims["增长"],badge="评论上升" if signals.get("hn") else "Star 上升"))
        if dims["技术价值"] and TECH.search(s["title"]) and dims["传播"] is not None:
            technology.append(dict(record,score=dims["技术价值"],badge="技术进展"))
    for c in (dev or {}).get("cards",[]):
        read=c.get("reading",{})
        if not (c.get("example") and c["example"].get("url") and read.get("first_step")):
            continue
        stable=any(s.get("kind")=="stable" for s in c.get("signals",[]))
        trials.append(dict(title=c["name"],url=c["example"]["url"],detail=read["first_step"],
                           reason=read["purpose"],badge="官方示例" if not stable else "含正式版",
                           score=2*int(stable)+bool(read.get("caveat"))))
    def ordered(rows):
        return sorted(rows,key=lambda r:-r["score"])
    return [("industry","行业热点","综合传播、讨论、增长、技术价值和时效。仅列有原始发布或独立采写的报道。",ordered(industry)),
            ("rising","快速升温","仅列有两次实际观察、增量为正且增速进入同平台前四分之一的新闻。",ordered(rising)),
            ("tech","技术突破","关注能力、效率或接入变化。须有原始材料或独立采写，厂商测试不代表独立复现。",ordered(technology)),
            ("try","值得尝试","提供官方示例和具体起步方式，优先有正式版本与限制说明的项目。",ordered(trials))]


def publish(output,env,front,dev):
    folder=output/"signals"
    folder.mkdir(exist_ok=True)
    sections=lists(front,dev)
    env.globals["news_boards"]=sections
    (folder/"index.html").write_text(env.get_template("boards.html").render(
        base="../",edition=front,boards=sections,dev=dev),encoding="utf8")

def discussions(root, front):
    """Separate recent engineering threads from verified stories and source counts."""
    from .observations import snapshots
    from itertools import islice
    batches = list(islice(snapshots(root,front["date"]),7))
    if not batches:
        return []
    linked = {thread["url"] for story in front["stories"]
              if (thread:=(story.get("context") or {}).get("thread"))}
    seen = {}
    for item in batches[0]["items"]:
        h = item.get("discussion")
        if not h or not h.get("url","").startswith("https://news.ycombinator.com/item?id="):
            continue
        if h["url"] not in linked and not {"游戏与图形","AI 编程","AI 工程"}.intersection(item.get("topics",[])):
            continue
        seen.setdefault(h["url"],dict(title=item["title"],**h))
    rows = sorted(seen.values(),key=lambda r:(-r["points"],-r["comments"]))[:3]
    for row in rows:
        history = {}
        for batch in batches:
            for item in batch["items"]:
                h=item.get("discussion")
                if h and h["url"]==row["url"] and h["sampled"]<=row["sampled"]:
                    history[h["sampled"]]=h["comments"]
        row["trace"]=[dict(observed=t,day=t[:10],stars=history[t]) for t in sorted(history)]
    return rows
