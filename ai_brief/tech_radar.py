"""Practical trials and a seven-calendar-day view of sampled GitHub activity."""
from datetime import date, datetime, timedelta
import re

from .sources import HK


LANES = {
    "coding": ("AI 编程", "选一个已解决的小问题，对照原有操作，记录改动行数、人工纠错和调用费用。"),
    "graphics": ("游戏与图形", "选同一场景与分辨率，分别记录导出时间、帧耗时和画面差异。"),
    "engineering": ("AI 工程", "固定模型、输入和硬件，比较首个结果的等待时间、资源占用与输出质量。"),
    "infra": ("全栈与基础设施", "用可丢弃的测试数据复现一次部署和回滚，比较步骤数与恢复时间。"),
}
CODING = re.compile(r"编程(?:助手|代理|智能体)|阅读代码仓库|代码(?:审查|补全|重构|助手)|coding[- ](?:agent|assistant)|"
                    r"code[- ](?:review|completion|assistant)|developer tools protocol|devtools[- ]mcp",re.I)


def lane(card):
    if card["topic"] in ("graphics","infra"):
        return card["topic"]
    text = " ".join([card["name"], card.get("description",""), card["reading"]["purpose"]])
    if re.search(r"密钥和配置|secrets? management|配置中心",text,re.I):
        return "infra"
    return "coding" if CODING.search(text) else "engineering"


def instant(value):
    return datetime.fromisoformat(value).astimezone(HK)


def week(samples, end):
    """Keep the last real observation per local day. Never bridge a gap."""
    first = end - timedelta(days=6)
    daily = [None] * 7
    for row in samples:
        stamp = instant(row["observed"])
        n = (stamp.date()-first).days
        if not 0 <= n < 7 or (daily[n] and daily[n]["time"] >= stamp):
            continue
        daily[n] = {"time":stamp, "stars":row["stars"], "observed":row["observed"]}
    totals = [r["stars"] for r in daily if r]
    low = min(totals,default=0)
    spread = max(totals,default=0)-low
    points, segments, streak = [], [], 0
    for n, row in enumerate(daily):
        point = {"date":str(first+timedelta(days=n)), "x":10+40*n}
        points.append(point)
        if not row:
            streak=0
            continue
        y = 32 if not spread else round(54-44*(row["stars"]-low)/spread,1)
        point.update(stars=row["stars"],at=row["observed"],y=y)
        if not n or not daily[n-1]:
            continue
        last = daily[n-1]
        hours = (row["time"]-last["time"]).total_seconds()/3600
        gain = row["stars"]-last["stars"]
        point.update(gain=gain,minutes=round(hours*60))
        if 6 <= hours <= 36:
            point["rate"]=gain/hours
            segments.append((points[n-1], point))
            streak = streak+1 if gain>0 else 0
        else:
            streak=0
    label = "观察不足"
    if streak >= 2:
        prior, current=points[-2:]
        label = "连续增长"
        if current["gain"] >= 5 and current["rate"] > 1.25*prior["rate"]:
            label = "增长加快"
    elif "rate" in points[-1]:
        label = "最新区间上升" if points[-1]["gain"]>0 else "持平" if not points[-1]["gain"] else "最新区间回落"
    return dict(points=points, segments=segments, label=label, streak=streak,
                count=len(totals), latest=next((p for p in reversed(points) if "at" in p),None))


# These are suggested experiments. Never present them as measured results.
EXPERIMENTS = (
    (r"复用现有组件|复用已有组件", "让助手为现有表单增加一个日期字段，比较新依赖数量和需要手改的行数。"),
    (r"Chrome DevTools|检查正在运行的 Chrome", "在本地演示页复现一次布局错位，比较手动定位与代理定位需要的操作步骤。"),
    (r"阅读代码仓库|了解项目结构", "从同一仓库入口追踪一次请求，核对工具指出的文件与实际调用链。"),
    (r"制作.*游戏", "用同一素材做一段可操控的场景，对照原有引擎记录从导入到首次运行的时间。"),
    (r"视频|渲染", "用同一素材导出两版十秒片段，比较修改字幕所需步骤与导出耗时。"),
    (r"定时运行|找回以往对话", "给一段样例对话设置回查任务，比较手工检索和助手找回关键细节的准确度。"),
    (r"工作区|接入.*聊天", "让同一条测试消息在两个入口流转，核对上下文是否保留、调用次数是否变化。"),
    (r"数据库|Postgres", "在测试库完成一次连接、读写和还原，比较客户端切换次数和配置步骤。"),
    (r"密钥和配置", "用虚构配置项演练一次轮换，对照手工流程检查需同步的环境数。"),
)


def trial(card, end):
    versions = sorted(card.get("versions",[]),key=lambda v: v["at"],reverse=True)
    stable = next((v for v in versions if v["kind"]=="stable"),None)
    preview = next((v for v in versions if v["kind"]=="preview"),None)
    example=card.get("example", {})
    targeted=example.get("entry_url")
    start=targeted or example.get("url") or card.get("readme") or card["url"]
    label="打开示例" if targeted else example.get("label","阅读文档")
    if (end-instant(card["observed"]).date()).days>6:
        verdict,reason="先看更新","上次核对材料已超过七天，先确认当前用法。"
    elif preview and not stable:
        verdict,reason="先观察","本次材料只收录预览版，建议在独立环境验证。"
    elif not card["reading"].get("first_step") or not example.get("url"):
        verdict,reason="先看文档","尚无充分的上手材料。"
    elif re.search(r"早期开发|不可逆|仅用于受信任|实验性|不稳定",card["reading"].get("caveat","")):
        verdict,reason="隔离试用","材料提示兼容或数据风险，先核对限制。"
    elif card.get("demo"):
        verdict,reason="看演示","有官方演示入口，可先看效果再决定是否配置环境。"
    elif stable and targeted:
        verdict,reason="可跑示例","已有正式版，可从具体示例入手。请按示例所在分支核对依赖。"
    elif stable and stable.get("example"):
        verdict,reason="按版本试","有对应正式版的上手材料，先按该版本的环境要求验证。"
    elif targeted:
        verdict,reason="先跑示例","有具体示例，先核对版本和依赖。"
    else:
        verdict,reason="先看文档","已有上手指引，先核对本机环境。"
    experiment=card.get("trial", {}).get("task") or next((task for pattern,task in EXPERIMENTS
                     if re.search(pattern,card["reading"]["purpose"],re.I)),None)
    return dict(stable=stable,preview=preview,start=start,action=label,verdict=verdict,
                reason=reason,experiment=experiment)


def dashboard(projects, samples, end):
    result={k:[] for k in LANES}
    for project in projects:
        c=project["latest"]
        track=week([*samples.get(c["id"],[]),c],end)
        releases = project.get("since_pick", [])
        current = dict(c, versions=[*releases, *c.get("versions", [])])
        result[lane(c)].append(dict(card=c,track=track,read_at=project.get("read_at"),
                                    newer=releases,**trial(current,end)))
    for rows in result.values():
        rows.sort(key=lambda r: (r["verdict"] in ("可跑示例", "按版本试", "看演示"),r["track"]["streak"]>=2,
                                  r["card"]["observed"],r["track"]["count"]),reverse=True)
    return result


def publish(folder, env, projects, samples, observed, snapshot):
    end = instant(observed).date() if observed else None
    groups=dashboard(projects,samples,end) if end else {}
    focus=[]
    if end:
        for group in ("渲染","图形研究","游戏实践","引擎"):
            recent=[item for item in snapshot.get("items",[]) if item.get("group")==group and
                    item.get("at") and 0<=(end-instant(item["at"]).date()).days<7]
            if recent:
                focus.append(max(recent,key=lambda item:item["at"]))
    dest = folder/"radar"
    dest.mkdir(parents=True,exist_ok=True)
    (dest/"index.html").write_text(env.get_template("tech_radar.html").render(
        base="../../", observed=observed, lanes=LANES, groups=groups,
        focus=focus, total=len(projects)),encoding="utf8")
