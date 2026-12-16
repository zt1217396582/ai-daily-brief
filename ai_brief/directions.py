"""Seven-day cross-project reading paths, backed only by dated editorial records."""
from datetime import date, timedelta
import re

from .sources import clean_url

AREAS = (
    ("agents","编程代理与多任务协作",r"编码代理|编程代理|编程助手|coding agents?|Claude Code|GitHub Copilot|AI 编程",
     "给两个工具同一项小改动，比较上下文隔离、人工确认次数和最终差异。"),
    ("editors","用 MCP 操作创作工具",r"MCP.{0,30}(?:Maya|编辑器|场景)|(?:Maya|游戏编辑器).{0,30}MCP",
     "先在场景副本里查询一个对象，再修改属性并撤销，观察工具能否正确还原状态。"),
    ("shading","着色器与图形调试",r"着色器|shader|HLSL|DirectX 12",
     "从同一帧入手，把着色器输入、输出与帧捕获中的结果逐项对照。"),
    ("rendering","跨平台三维渲染",r"跨平台渲染|不同渲染|Vulkan.{0,20}OpenGL|three\.js|WebGPU|跨平台图形",
     "固定场景和分辨率，对照不同后端的画面差异、帧时间与显存占用。"),
    ("inference","大模型推理与部署",r"运行大语言模型|本地.{0,10}大模型|模型推理|llama\.cpp|vLLM|LLM inference|推理框架",
     "固定权重、精度和输入长度，分别记录首个词元延迟与持续吞吐。"),
    ("chat","把智能体接入日常沟通",r"(?:智能体|助手).{0,35}(?:Slack|聊天平台|Telegram|Discord)|聊天平台.{0,25}助手",
     "用两个测试会话验证上下文隔离和消息转交。"),
    ("containers","容器与集群运维",r"Kubernetes|容器管理|容器部署|容器镜像|容器编排",
     "在临时环境里发布并回滚一个服务，对比所需步骤和故障定位信息。"),
)


def subjects(text):
    return [key for key,_,pattern,_ in AREAS if re.search(pattern,text,re.I)]


def update_counts(projects, end, recorded):
    # Only days with an archived edition qualify. Material checks, first picks
    # and popularity alone never inflate the number of changed repositories.
    start = end-timedelta(days=6)
    days = {str(start+timedelta(days=d)) for d in range(7)}
    if not days.issubset(recorded):
        return None
    counts = {key:set() for key,_,_,_ in AREAS}
    for p in projects:
        for event in p["cards"]:
            item=event["card"]
            if event["day"] not in days or not item.get("developments"):
                continue
            for k in subjects(item["name"].split("/")[-1]+" "+item["reading"]["purpose"]):
                counts[k].add(item["id"])
    return {k:len(v) for k,v in counts.items()}


def weekly(projects, day, news=(), materials=(), recorded=()):
    if not day:
        return []
    start = str(date.fromisoformat(day)-timedelta(days=6))
    rows = []
    for p in projects:
        c = p["latest"]
        # A release or first inclusion is different from a new editorial guide.
        entries = [e for e in p["cards"] if start<=e["day"]<=day and
                   (e["card"].get("first_pick") or e["card"].get("developments"))]
        if entries:
            record = max(entries, key=lambda e:e["day"])
            item, at = record["card"], record["day"]
        elif c.get("guide") and start<=p["day"]<=day:
            item, at = c, p["day"]
        else:
            continue
        purpose = item["reading"]["purpose"]
        area = subjects(item["name"].split("/")[-1]+" "+purpose)
        if not area:
            continue
        changes = item.get("developments",[])
        update = next((d for d in changes if d.get("major")),next(iter(changes), None))
        rows.append(dict(areas=area, name=item["name"], id=item["id"], day=at,
                         owner=item["name"].split("/")[0].casefold(), team=str(item.get("team") or ""),
                         type="材料核对" if c.get("guide") else "版本或示例" if update else "首次收录",
                         update=update, purpose=purpose, path="developers/projects/"+item["id"]+"/"))
    end = date.fromisoformat(day)
    current = update_counts(projects,end,recorded)
    previous = update_counts(projects,end-timedelta(days=7),recorded)
    paths = []
    for key,label,_,experiment in AREAS:
        selected, owners, teams = [], set(), set()
        for r in sorted(rows,key=lambda r:(bool(r["update"]),r["day"]),reverse=True):
            if key not in r["areas"] or r["owner"] in owners or (r["team"] and r["team"] in teams):
                continue
            selected.append(r)
            owners.add(r["owner"])
            if r["team"]:
                teams.add(r["team"])
        if len(selected)<2:
            continue
        links = []
        for n in news:
            if start<=n["date"]<=day and key in subjects(n["title"]):
                links.append(dict(day=n["date"], title=n["title"], path=n["story_href"]))
        for n in materials:
            if start<=n["at"][:10]<=day and key in subjects(n["title"]) and clean_url(n["url"]):
                links.append(dict(day=n["at"][:10], title=n["title"], url=n["url"]))
        clips = sorted(links,key=lambda e:e["day"],reverse=True)
        paths.append(dict(key=key,label=label,items=selected,links=clips[:5],start=start,
                          updates=sum(bool(r["update"]) for r in selected),experiment=experiment,
                          compared=(previous[key],current[key]) if current and previous else None))
    return paths
