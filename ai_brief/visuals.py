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
    return next((v for v in choices if v["theme"] not in avoid),choices[0] if choices else None)


def assign(editions,front,library):
    previous=""
    mapping={}
    for edition in reversed(editions):
        used=set()
        for story in edition["stories"]:
            event=story["share_path"]
            keys=themes(story["title"],story["summary"],story["topic"])
            story["themes"]=keys
            art=pick(library,keys,used)
            if art:
                used.add(art["theme"])
                story["visual"]=mapping[event]=dict(art,event=event)
            else:
                story.pop("visual",None)
        lead=edition["stories"][:1]
        if lead:
            s=lead[0]
            edition["mast_art"]=pick(library,s["themes"],[previous,s.get("visual",{}).get("theme")])
            if edition["mast_art"]:
                if edition is not editions[0]:
                    previous=edition["mast_art"]["theme"]
    for story in front["stories"]:
        story["visual"]=mapping.get(story["share_path"])
    if front["stories"]:
        s=front["stories"][0]
        front["mast_art"]=pick(library,themes(s["title"],s["summary"],s["topic"]),
                                [previous,(s.get("visual") or {}).get("theme")])
    return mapping


def catalog(output, mapping):
    try:
        (output/"media").mkdir(exist_ok=True)
        (output/"media"/"catalog.json").write_text(
            json.dumps(mapping,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    except OSError as exc:
        LOG.warning("配图目录未写入 (%s)",type(exc).__name__)
