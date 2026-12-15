"""Associate a dated action with its source material and discussion without granting editorial credit."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from hashlib import sha256
from urllib.parse import urlsplit
import re
import unicodedata

from .observations import identity, snapshots
from .sources import HK, clean_url, zoned_timestamp

# A version or exact source is required. Brand names and title overlap are insufficient.
VERSION = re.compile(
    r"(?<![a-z0-9])(?P<name>deepseek|gpt|gemini|claude(?:[ -]+(?:opus|sonnet|haiku))?|qwen|"
    r"llama|glm|minimax(?:[ -]?m)?|gemma|mistral|codex|cursor|blender|godot|unity|unreal engine|"
    r"vllm|pytorch|bevy|rust|node\.js|typescript|kotlin|onnx runtime|visual studio code|vs code)"
    r"[ -]*(?:(?:正式)?(?:发布|推出|更新至|升级至|上线|开源|launches|releases)[ -]*)?v?(?P<version>\d+(?:\.\d+){0,3})"
    r"(?P<suffix>(?:[ -]+(?:flash|lite|astra|sol|nano|mini|turbo|pro|plus|preview|beta|rc\d*|\d{4,8})){0,4})"
    r"(?![a-z0-9.]\d|[a-z0-9])",re.I)
TEST = re.compile(r"实测|跑分|基准|测评|评测|上手体验|benchmark|hands.on|after an hour|we tested|serving .+ on ",re.I)
INTEGRATION = re.compile(r"接入|集成|上线至|copilot.*上线|copilot.*支持|加入到|适配|支持了|in github copilot|now available (?:in|on)|adds support|integrat",re.I)
OTHER = re.compile(r"调价|涨价|降价|费率|额度重置|宕机|故障|泄露|传闻|调查|传出|price cut|outage|rumou?r|leak",re.I)
LAUNCH = re.compile(r"发布|推出|上新|上线|更新|开放|开源|问世|升级|release|introduc|announc|launch|update|open.sourc",re.I)


def signature(title):
    title = unicodedata.normalize("NFKC",title).casefold().replace("‑","-").replace("–","-")
    matches=list(VERSION.finditer(title))
    if not matches:
        return
    m=matches[0]
    name=re.sub(r"[\s-]+","",m["name"])
    tail=re.sub(r"[\s-]+","-",m["suffix"]).strip("-")
    version=m["version"]+("-"+tail if tail else "")
    product=name+":"+version
    if TEST.search(title):
        action="test"
    elif INTEGRATION.search(title):
        action="integration"
    elif OTHER.search(title):
        action="other"
    elif LAUNCH.search(title) or not (title[:m.start()]+title[m.end():]).strip(" []()|:·-!"):
        action="launch"
    else:
        action="mention"
    if len({v[0].lower() for v in matches})>1 and action=="launch":
        action="mention"
    return product,action


def event_key(title,day):
    sig=signature(title)
    if not sig or sig[1]!="launch":
        return ""
    return sha256((str(day)+"|"+sig[0]+"|launch").encode()).hexdigest()[:18]


def links_for(title,day,refs,rows):
    """Discussion and publication clocks are different. Require a versioned action on the same HK day."""
    exact={identity(r["url"]) for r in refs}
    key=event_key(title,day)
    threads={}
    primary={}
    for row in rows:
        if not row.get("url") or not row.get("title"):
            continue
        discussion=row.get("discussion") or {}
        posted=(discussion.get("posted") or row.get("at",""))[:10]
        match=bool(key and key==event_key(row["title"],day))
        # Generic changelog URLs point to a moving target. Never join them just by URL.
        direct=row["id"] in exact and not urlsplit(row["url"]).path.rstrip("/").endswith(("/updates","/changelog"))
        if not direct and not match:
            continue
        if discussion and clean_url(discussion["url"]) and posted==str(day):
            threads[discussion["url"]]=dict(discussion,id=row["id"],via="同一原文" if direct else "同版本发布")
        if row.get("official") and row["at"][:10]==str(day) and match and row["kind"]=="publication":
            primary[row["id"]]=row
    return list(threads.values()),list(primary.values())


def resources(story):
    result={}
    refs=[story["source"],*story.get("sources",[])]
    for row in refs:
        kind=row.get("review",{}).get("kind",row.get("kind"))
        if kind in ("primary","independent"):
            result[row["url"]]="原始发布" if kind=="primary" else "独立采写"
    for url in story.get("references",[]):
        p=urlsplit(url)
        if not clean_url(url):
            continue
        if p.hostname in ("huggingface.co","modelscope.cn") and re.fullmatch(r"/(?:models/)?[\w.-]+/[\w.-]+/?",p.path):
            result.setdefault(url,"模型页")
        elif p.hostname=="github.com" and re.fullmatch(r"/[\w.-]+/[\w.-]+(?:/releases/tag/[^/]+)?/?",p.path):
            result.setdefault(url,"代码仓库")
        elif p.hostname=="arxiv.org" and p.path.startswith(("/abs/","/pdf/")):
            result.setdefault(url,"论文")
    return [dict(label=kind,url=url,host=urlsplit(url).hostname) for url,kind in result.items()][:6]


def attach(root,editions):
    """Rebuild live context from snapshots. Edition text, first ranking and permalinks never change."""
    if not editions:
        return
    earliest=date.fromisoformat(editions[0]["date"])-timedelta(days=31)
    by_day=defaultdict(list)
    history=defaultdict(dict)
    for snap in reversed(list(snapshots(root,earliest))):
        for row in snap.get("items",[]):
            d=row.get("discussion")
            if d:
                history[d["url"]][d["sampled"]]=d
                by_day[(d.get("posted") or row["at"])[:10]].append(row)
            elif row.get("official"):
                by_day[row["at"][:10]].append(row)
    for issue in editions:
        day=issue["date"]
        items=issue["stories"]
        for story in items:
            refs=[story["source"],*story.get("sources",[])]
            sig=signature(story["title"])
            threads,officials=links_for(story["title"],day,refs,by_day[day])
            thread=max(threads,key=lambda t:t["points"],default=None)
            trace=list(history[thread["url"]].values()) if thread else []
            materials=resources(story)
            existing={identity(r["url"]) for r in refs}
            for row in officials:
                if row["id"] not in existing and not any(m["host"]==urlsplit(row["url"]).hostname for m in materials):
                    materials.append(dict(label="官方线索",url=row["url"],host=urlsplit(row["url"]).hostname))
            related=[]
            if sig:
                for other in items:
                    if other is story:
                        continue
                    second=signature(other["title"])
                    if not second or {sig[1],second[1]}!={"test","launch"}:
                        continue
                    if sig[0]==second[0] or sig[0]==re.sub(r"-\d{4,8}$","",second[0]) or second[0]==re.sub(r"-\d{4,8}$","",sig[0]):
                        related.append(dict(title=other["title"],path=other["share_path"]))
            story["context"]=dict(key=event_key(story["title"],day),materials=materials,related=related,
                                  thread=thread,trace=trace[-7:])
