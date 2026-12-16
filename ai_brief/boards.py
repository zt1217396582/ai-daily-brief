"""Current reader-facing ranking. Rebuild from observed signals without rewriting the edition."""
from datetime import date, datetime
import re

from .ranking import signals, score, WEIGHTS
from .sources import HK
from .evidence import distinct, refs_for
from .tracks import tags, NAMES

TECH = re.compile("模型|推理|开源|训练|编译|渲染|加速|基准|吞吐|延迟|部署|引擎|算法|量化|软件|芯片|GPU|SDK|API|工具调用|代码生成|AI 编程",re.I)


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
