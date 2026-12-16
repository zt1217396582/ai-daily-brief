"""Static artwork for editions. The archive and the live ranking have different lead items."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import logging
import re

from PIL import Image

ART = Path(__file__).with_name("art")
# Ordered from specific applications to general subjects.
TOPICS = {
    "agents": ("智能体与工具调用", r"智能体|工具调用|电脑操作|\bagents?\b|MCP\b|工作流"),
    "robot": ("机器人与具身智能", r"机械臂|机器人|具身|robotic"),
    "game": ("游戏引擎与实时渲染", r"游戏|引擎|game engine|godot|unity|unreal|bevy"),
    "graphics": ("图形学与三维技术", r"光追|纹理|渲染|图形|三维|3D\b|shader|graphics|rendering"),
    "cloud": ("数据中心与云计算", r"云计算|数据中心|算力中心|服务器|云服务|集群|kubernetes|docker|数据库|基础设施|部署"),
    "chip": ("GPU 与算力芯片", r"芯片|显卡|主机|加速卡|半导体|处理器|显存|GPU|NPU|TPU|RTX\b|英伟达"),
    "code": ("AI 编程与开发工具", r"编程|开发工具|工程师|代码|IDE\b|终端|命令行|调试|开发者|codex|cursor|claude code|coding|SDK\b"),
    "research": ("科研与论文", r"论文|科学|研究|基准|评测|测试|实验|吞吐|调查|跑分|benchmark|arxiv"),
    "policy": ("政策、安全与治理", r"监管|立法|法案|禁令|版权|许可|协议|合规|安全|隐私|治理|政策|风险"),
    "open": ("开源与开发者生态", r"开源|社区|github|hugging face|权重|开放源|open source"),
    "industry": ("产业与商业", r"融资|收购|投[资行]|上市|成交|市场|亿美元|营收|企业|订单|裁员|估值"),
    "models": ("大语言模型与神经网络", r"大模型|语言模型|训练|推理|生成式|DeepSeek|Claude|Gemini|GPT|Qwen|Llama|神经|模型"),
}
DEFAULTS = {
    "products": ("models","code","agents"), "industry": ("industry","cloud"),
    "research": ("research","models"), "models": ("models","agents"),
    "open": ("open","code"), "policy": ("policy","industry"),
    "ai": ("agents","models","code"), "graphics": ("graphics","game"), "infra": ("cloud","code"),
}
LOG = logging.getLogger(__name__)


def themes(title, detail, topic):
    # A second relevant subject lets the masthead differ from the story without random art.
    keys = [k for text in (title,detail) for k,(_,pattern) in TOPICS.items()
            if re.search(pattern,text,re.I)]
    return list(dict.fromkeys([*keys,*DEFAULTS.get(topic,("models",))]))


def export(output, key, art=ART):
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,60}",key):
        return None
    files={}
    for label,w,cap in (("thumb",288,15_000),("medium",576,44_000),("path",1080,190_000)):
        data=(art/f"{key}-{w}.webp").read_bytes()
        if len(data)>cap:
            raise ValueError("image over budget")
        with Image.open(BytesIO(data),formats=("WEBP",)) as im:
            if im.width>w or im.height>1500 or im.is_animated:
                raise ValueError("unexpected size")
            im.load()
            files[label+"_width"]=im.width
            files[label+"_height"]=im.height
        target=Path("media")/f"{key}-{sha256(data).hexdigest()[:14]}.webp"
        dest=output/target
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists() or dest.read_bytes()!=data:
            dest.write_bytes(data)
        files[label]=target.as_posix()
    return files


def install(output):
    library={}
    for key,(topic,_) in TOPICS.items():
        try:
            files=export(output,key)
            if files:
                library[key]=dict(files,kind="illustration",theme=key,alt=topic+"主题插画",
                                  caption=topic,credit="AI 早报原创插画",rights="本站制作",source="")
        except (OSError,ValueError,Image.DecompressionBombError) as exc:
            LOG.warning("跳过配图 %s (%s)",key,type(exc).__name__)
    return library


def pick(library,keys,avoid=()):
    choices=[library[k] for k in keys if k in library]
    # If only the lead story's image and yesterday's cover are available, vary the cover.
    candidates=[v for v in choices if v["theme"] not in avoid]
    if not candidates and isinstance(avoid,(tuple,list)) and avoid:
        candidates=[v for v in choices if v["theme"]!=avoid[0]]
    return next(iter(candidates or choices),None)


def assign(editions,front,library,approved=None):
    mapping={}
    for edition in reversed(editions):
        used=set()
        for story in edition["stories"]:
            event=story["share_path"]
            keys=themes(story["title"],story["summary"],story["topic"])
            story["themes"]=keys
            art=(approved or {}).get((event,"main"))
            if art and art.get("source") != (story.get("source") or {}).get("url"):
                art=None
            art=art or pick(library,keys,used)
            if art:
                if "theme" in art:
                    used.add(art["theme"])
                story["visual"]=mapping[event]=dict(art,event=event)
            else:
                story.pop("visual",None)
    for story in front["stories"]:
        story["themes"]=themes(story["title"],story["summary"],story["topic"])
        story["visual"]=mapping.get(story["share_path"])
    return mapping


def covers(editions,front,library):
    previous=""
    for edition in reversed(editions):
        lead=next(iter(edition["stories"]),{})
        choices=lead.get("themes",("open","research","models"))
        avoid=(previous,(lead.get("visual") or {}).get("theme"))
        edition["mast_art"]=pick(library,choices,avoid)
        if edition is not editions[0] and edition["mast_art"]:
            previous=edition["mast_art"]["theme"]
    front["mast_art"]=editions[0].get("mast_art")
    if front["stories"]:
        s=front["stories"][0]
        front["mast_art"]=pick(library,s["themes"],
                                [previous,(s.get("visual") or {}).get("theme")])


def catalog(output, mapping):
    try:
        (output/"media").mkdir(exist_ok=True)
        (output/"media"/"catalog.json").write_text(
            json.dumps(mapping,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    except OSError as exc:
        LOG.warning("配图目录未写入 (%s)",type(exc).__name__)

def reviewed(output, art=ART):
    """Index only pinned derivatives matched by immutable project ID or news URL."""
    try:
        approvals=json.loads((art/"approved.json").read_text(encoding="utf8"))
    except (OSError,ValueError):
        return {}
    result={}
    for record in approvals if isinstance(approvals,list) else []:
        try:
            if not isinstance(record,dict) or record.get("kind") != "official" or not all(record.get(f) for f in (
                    "id","event","source","asset","license","basis","rights","author","checked","sha256","caption","alt","credit")):
                continue
            if not all(str(record[k]).startswith("https://") for k in ("source","asset","basis","license")):
                continue
            if not re.fullmatch(r"[a-z][a-z0-9-]{1,60}",record["id"]):
                continue
            if not all(sha256((art/f"{record['id']}-{w}.webp").read_bytes()).hexdigest()==record["files"][str(w)]
                       for w in (288,576,1080)):
                continue
            visual=dict(record,**export(output,record["id"],art))
            if record.get("capture"):
                (output/"media"/"project-credits.txt").write_bytes((art/"project-credits.txt").read_bytes())
            result[(record["event"],record.get("role","main"))]=visual
        except (KeyError,OSError,ValueError,TypeError,Image.DecompressionBombError):
            LOG.warning("跳过未核准的官方图片")
    return result


def svg_asset(output, name, body, width, height):
    if not re.fullmatch(r"[a-z0-9-]+",name):
        raise ValueError("unexpected drawing name")
    svg=(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
         f'viewBox="0 0 {width} {height}" font-family="Inter, Arial, Microsoft YaHei, sans-serif">'
         +body+'</svg>').encode('utf8')
    target=Path("media")/f"{name}-{sha256(svg).hexdigest()[:14]}.svg"
    dest=output/target
    dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.exists() or dest.read_bytes()!=svg:
        dest.write_bytes(svg)
    return dict(thumb=target.as_posix(),medium=target.as_posix(),path=target.as_posix(),
                path_width=width,path_height=height)


# Short command names verified against the project's own README on 2026-12-15.
# This is a reference card, with no simulated terminal output.
COMMANDS = {
    "1024554267": (("hermes model","选择模型"),("hermes tools","配置工具"),("hermes","开始对话")),
    "1008713177": (("qwen daemon start","启动服务"),("qwen daemon status","检查状态"),("qwen daemon stop","停止服务")),
}


def example(output, c):
    from html import escape
    from .diagrams import WORKFLOWS, workflow
    key=str(c["id"])
    if key in WORKFLOWS:
        return workflow(output, key)
    sample=c.get("example") or {}
    commands=COMMANDS.get(key)
    entries=[s for s in sample.get("entries",[]) if isinstance(s,str) and not s.startswith((".", "_"))
             and len(s)<=34 and re.fullmatch(r"[\w.\-+]+",s)]
    selected=c["reading"].get("entry")
    if commands and c.get("readme"):
        lines=commands
        caption,heading,source="命令速查 · 2026-12-15 核对","CLI",c["readme"]
    elif entries and sample.get("url"):
        if selected in entries:
            entries.remove(selected)
            entries.insert(0,selected)
        lines=[(s,"上手入口" if s==selected else "") for s in entries[:3]]
        caption,heading,source="仓库示例目录节选","EXAMPLES",sample["url"]
    else:
        return None
    if not source.startswith("https://github.com/"):
        return None
    tall=105+len(lines)*62
    subject=escape(c["name"].split("/")[-1][:24])
    drawing=f"""<rect width="640" height="{tall}" fill="#061e37"/>
        <path d="M0 69H640" stroke="#2c4a64" stroke-width="2"/>
        <circle cx="36" cy="35" r="7" fill="#ff7447"/><circle cx="59" cy="35" r="7" fill="#42d6cf"/>
        <text x="85" y="43" font-size="26" font-weight="600" fill="#e8f4ff">{subject}</text>
        <text x="605" y="43" text-anchor="end" font-size="21" letter-spacing="2" fill="#8fcae3">{heading}</text>"""
    for ix,(line,label) in enumerate(lines):
        y=120+ix*62
        mark="$" if commands else "└─" if ix==len(lines)-1 else "├─"
        size=min(28,int((430 if label else 530)/max(1,len(line)*.64)))
        drawing+=f"""<g font-family="Consolas,monospace" font-size="{size}">
            <text x="34" y="{y}" fill="#5ad9d3">{mark}</text>
            <text x="90" y="{y}" fill="{'#ffb78d' if ix==0 else '#f2f8fa'}">{escape(line)}</text></g>
            <text x="605" y="{y}" text-anchor="end" font-size="22" fill="#8de9ef">{label}</text>"""
    files=svg_asset(output,"example-"+key,drawing,640,tall)
    return dict(files,kind="example",caption=caption,alt=caption+"，"+"，".join(l+" "+s for l,s in lines),
                credit="README" if commands else "GitHub",source=source,rights="本站按项目资料制图")


def projects(editions, approved, gallery):
    from .project_images import load_index, preview
    index = load_index()
    previous = {}
    for day in reversed(editions):
        for card in day.get("cards",[]):
            event=f"developers/projects/{card['id']}/"
            record=approved.get((event,"main"))
            if record:
                card["visual"]=gallery[event]=dict(record,event=event)
            else:
                key = (card["id"], card["name"])
                chosen = preview(card, index) or previous.get(key)
                if chosen:
                    card["project_photo"] = previous[key] = chosen
