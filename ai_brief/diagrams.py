"""Draw facts from a reviewed table or actual timed snapshots. No language model estimates."""
from datetime import datetime
from html import escape
import json
import logging
import math

from .sources import HK
from .visuals import ART, svg_asset

LOG = logging.getLogger(__name__)
WIDTH = 800


def label(x, y, message, size=26, color="#f0f7ff", weight=500, anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-weight="{weight}" '
            f'font-size="{size}" text-anchor="{anchor}">{escape(str(message))}</text>')


def panel(title, subtitle, height):
    return (f'<rect width="800" height="{height}" fill="#061e37"/>'
            '<circle cx="44" cy="42" r="8" fill="#ff8049"/>'
            +label(66,51,title,32,weight=700)
            +label(37,90,subtitle,23,"#a5d1e9"))


def tools(spec):
    height=360
    body=panel(spec["title"],spec["label"],height)
    body+='<g stroke="#58d7db" stroke-width="3" fill="none">'
    for y in (145,224,303):
        body+=f'<path d="M211 224 C270 224 256 {y} 314 {y} M486 {y} C544 {y} 534 224 589 224"/>'
    body+='</g>'
    for x,w,y,title in [(35,176,224,"拆分任务"),(314,172,145,"工具 A"),(314,172,224,"工具 B"),
                        (314,172,303,"工具 C"),(589,176,224,"汇总结果")]:
        color="#59d7d7" if x==314 else "#ff9566"
        body+=(f'<rect x="{x}" y="{y-28}" width="{w}" height="56" rx="13" fill="#0e3552" stroke="{color}" stroke-width="2"/>'
               +label(x+w//2,y+9,title,27,weight=650,anchor="middle"))
        if x>35:
            body+=f'<path d="M{x-12} {y-8} l12 8 -12 8 z" fill="{color}"/>'
    return body,height,spec["alt"]


def bars(spec):
    rows=spec["rows"]
    unit=spec["unit"]
    if not 2<=len(rows)<=8 or spec["baseline"]!=0:
        raise ValueError("unverified scale")
    if any(not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 or (unit=="%" and v>100)
           or not k or len(k)>9 for k,v in rows):
        raise ValueError("invalid series")
    peak=max(v for _,v in rows)
    if peak==0:
        raise ValueError("empty series")
    height=136+len(rows)*56
    body=panel(spec["title"],spec["label"],height)
    scale=100 if unit=="%" else peak
    body+=label(756,52,spec.get("metric","受访者占比" if unit=="%" else unit),22,"#9de6e9",anchor="end")
    texts=[]
    for n,(k,v) in enumerate(rows):
        y=134+n*56
        value=f"{v:g}%" if unit=="%" else f"{v:,.2f}"
        if k in spec.get("approximate",[]):
            value="约 "+value
        texts.append(k+" "+value)
        body+=label(36,y+9,k,25)
        body+=f'<rect x="241" y="{y-10}" width="365" height="20" rx="6" fill="#173b57"/>'
        color="#ff9262" if v==peak else "#62d7d8"
        body+=f'<rect x="241" y="{y-10}" width="{365*v/scale:.2f}" height="20" rx="6" fill="{color}"/>'
        body+=label(757,y+9,value,26,color,650,"end")
    return body,height,spec["title"]+"（"+unit+"）"+"，".join(texts)


def trend(output,story):
    heat=story.get("current_heat") or story.get("heat") or {}
    evidence=heat.get("signals") or {}
    series=(evidence.get("series") or [])[-7:]
    if len(series)<3 or evidence.get("unit") not in ("条评论","星") or not evidence.get("url","").startswith("https://"):
        return
    times=[datetime.fromisoformat(s["observed"]).astimezone(HK) for s in series]
    seconds=[(t-times[0]).total_seconds() for t in times]
    if any(b<=a or b-a>108000 for a,b in zip(seconds,seconds[1:])):
        return
    values=[s["stars"] for s in series]
    if not all(type(n) is int and n>=0 for n in values):
        return
    height=320
    low,peak=min(values),max(values)
    title="HN 评论数" if evidence["unit"]=="条评论" else "GitHub Star 总数"
    caption=f'{times[0]:%m-%d %H:%M} 至 {times[-1]:%m-%d %H:%M} · 香港时间'
    body=panel(title,caption,height)
    xy=[(round(95+610*t/seconds[-1]),round(235-90*(v-low)/(peak-low)) if low!=peak else 190)
        for t,v in zip(seconds,values)]
    points=" ".join(f"{x},{y}" for x,y in xy)
    body+=f'<polyline points="{points}" stroke="#57d5d7" fill="none" stroke-width="4"/>'
    for i,(x,y) in enumerate(xy):
        body+=f'<circle cx="{x}" cy="{y}" r="7" fill="#ff9869"/>'
        if i in (0,len(xy)-1):
            body+=label(x,y-18,f"{values[i]:,}",24,anchor="middle")
            body+=label(x,286,times[i].strftime("%H:%M"),23,"#aed7ed",anchor="middle")
    return dict(svg_asset(output,"trend",body,WIDTH,height),kind="chart",caption=caption,
                credit="原始页面",source=evidence["url"],rights="本站采样制图",
                alt=title+"，"+"，".join(f"{t:%m-%d %H:%M} 为 {v:,}" for t,v in zip(times,values)),
                event=story["share_path"],samples=series)


def attach(output, editions, front, gallery, file=ART/"charts.json"):
    try:
        specs=json.loads(file.read_text(encoding="utf8"))
        if not isinstance(specs,dict):
            specs={}
    except (OSError,ValueError):
        specs={}
    for issue in editions:
        for story in issue["stories"]:
            key=story["share_path"]
            try:
                brief=trend(output,story)
                if brief:
                    story["trend_visual"]=brief
                spec=specs.get(key)
                if (not spec or (story.get("correction") or {}).get("clarifies_original") or
                    spec["headline"] not in story["title"] or not spec["source"].startswith("https://")
                    or not spec["checked"] or not spec["credit"]):
                    continue
                body,h,alt={"flow":tools,"bars":bars}[spec["type"]](spec)
                files=svg_asset(output,"chart",body,WIDTH,h)
                drawing=dict(spec,**files,kind="chart",event=key,alt=alt,rights="本站依据所列资料制图")
                if (story.get("visual") or {}).get("kind")=="official":
                    story["extra_visual"]=drawing
                else:
                    story["visual"]=gallery[key]=drawing
            except (ValueError,OSError,TypeError,KeyError,OverflowError,AttributeError,IndexError):
                LOG.warning("图表资料不完整，保留原版 %s",key)
    paired={s["share_path"]:s for s in editions[0]["stories"]}
    for s in front["stories"]:
        for key in ("visual","extra_visual","trend_visual"):
            s[key]=paired[s["share_path"]].get(key)

# Illustrate documented paths, not inferred runtime traces or measurements.
WORKFLOWS = {
    "1054793726": ("Chrome DevTools MCP", "通过 MCP 检查浏览器", "项目 README",
                   "https://github.com/ChromeDevTools/chrome-devtools-mcp",
                   (("编程助手","请求调试工具"), ("MCP 服务","连接到 Chrome"), ("浏览器","检查页面与性能"))),
    "834369920": ("MiniMind", "从预训练到评估", "训练指南",
                  "https://github.com/jingyaogong/minimind",
                  (("预训练","train_pretrain.py"), ("指令微调","train_full_sft.py"), ("评估","eval_llm.py"))),
    "26337322": ("Rancher", "默认的代理访问路径", "Rancher 文档",
                 "https://ranchermanager.docs.rancher.com/reference-guides/rancher-manager-architecture/communicating-with-downstream-user-clusters",
                 (("客户端","发起 API 请求"), ("Rancher","认证并转发"), ("下游集群","Kubernetes API"))),
    "258469100": ("Flux", "以 podinfo 配置为例", "Flux 文档",
                  "https://fluxcd.io/flux/components/kustomize/kustomizations/",
                  (("GitRepository","获取仓库制品"), ("Kustomization","构建与校验"), ("目标集群","应用配置"))),
}


def workflow(output, key):
    title, subtitle, credit, source, stages=WORKFLOWS[key]
    body=panel(title,subtitle,267)
    for i,(step,note) in enumerate(stages):
        x=36+252*i
        color="#76e3db" if i<2 else "#ffae80"
        body+=(f'<rect x="{x}" y="120" width="224" height="114" rx="13" fill="#0e3552" stroke="{color}" stroke-width="2"/>'
               +label(x+112,167,step,26,color,650,"middle")
               +label(x+112,207,note,23 if len(note)<15 else 21,anchor="middle"))
        if i<2:
            body+=f'<path d="M{x+233} 166 l12 11 -12 11" stroke="#6cddde" stroke-width="4" fill="none"/>'
    return dict(svg_asset(output,"flow-"+key,body,WIDTH,267),kind="example",
                caption="流程示意图 · "+subtitle,credit=credit,source=source,checked="2026-12-15",
                alt=title+"，"+" → ".join(" · ".join(s) for s in stages),rights="本站按项目资料制图")
