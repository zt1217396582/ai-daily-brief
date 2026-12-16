"""Evidence-linked public ranking. No browser preferences or reader activity enter these scores."""
from collections import defaultdict
from datetime import datetime,timedelta
import re
from urllib.parse import urlsplit
from .observations import identity, snapshots
from .pool import batches
from .sources import HK

WEIGHTS = {"传播":25,"社区":20,"增长":20,"技术价值":25,"时效":10}
MARKERS = {"可用性":r"available|generally available|开源|开放|发布|上线|可用|推出|launch|release",
           "成本与效率":r"成本|提速|降价|延迟|加速|吞吐|效率|pricing|latency|speedup|faster|cheaper|efficien",
           "接入与兼容":r"API\b|SDK\b|支持|接入|兼容|部署|integrat|deploy|support",
           "应用范围":r"所有|全量|全档位|全球|大规模|公开|all users|worldwide|open.source|publicly"}


def percentile(value, peers):
    if len(peers)<3 or min(peers)==max(peers):
        return None
    lower=sum(x<value for x in peers)
    tied=sum(x==value for x in peers)-1
    return (lower+.5*tied)/(len(peers)-1)


def repo_name(url):
    p=urlsplit(url)
    parts=p.path.strip("/").split("/")
    if p.hostname=="github.com" and len(parts)>=2:
        return "/".join(parts[:2]).casefold()
    return ""


def interval(a,b,field):
    seconds=(datetime.fromisoformat(b["observed"])-datetime.fromisoformat(a["observed"])).total_seconds()
    if not 3600<=seconds<=108000:
        return
    return dict(start=a["observed"],end=b["observed"],gain=b[field]-a[field],
                speed=(b[field]-a[field])*3600/seconds,minutes=round(seconds/60))


def signals(root,day,until):
    out=defaultdict(dict)
    for collection,project in ((snapshots,False),(batches,True)):
        records=[r for r in collection(root,day-timedelta(days=1)) if r['observed']<=until
                 and r['observed'][:10]>=str(day-timedelta(days=1))]
        history=defaultdict(list)
        for batch in reversed(records):
            peers={}
            changes={}
            for item in batch["observations" if project else "items"]:
                if not project and not item.get("discussion"):
                    continue
                row=item if project else dict(**item['discussion'],observed=item['discussion']['sampled'])
                field="stars" if project else "comments"
                key=item["id"] if project else row["url"]
                address="repo:"+item["name"].casefold() if project else item["id"]
                if history[key] and (step:=interval(history[key][-1],row,field)):
                    changes[address]=step
                history[key].append(row)
                peers[address]=row
            points=[r.get('points',0) for r in peers.values()]
            comments=[r.get('comments',0) for r in peers.values()]
            rates=[s["speed"] for s in changes.values()]
            for address,row in peers.items():
                if row["observed"][:10]<str(day):
                    continue
                evidence={}
                if not project:
                    values=[percentile(row["points"],points),percentile(row["comments"],comments)]
                    if all(x is not None for x in values):
                        evidence.update(community=sum(values)/2,hn=row)
                elif row.get("board"):
                    evidence.update(community=max(0,1-(row["board"]["rank"]-1)/9),board=row["board"])
                if address in changes:
                    step=changes[address]
                    growth=percentile(step["speed"],rates)
                    if growth is not None:
                        samples=history[row["id"] if project else row["url"]][-7:]
                        trace=[dict(observed=x["observed"],day=x["observed"][:10],stars=x[field]) for x in samples]
                        evidence.update(growth=growth,step=step,unit="星" if project else "条评论",series=trace,
                                        url="https://github.com/"+row["name"] if project else row["url"])
                if evidence:
                    out[address]=evidence
    return out


def score(refs, text, day, evidence, links=(), discussion_ids=()):
    primary,media,addresses=set(),set(),set()
    for ref in refs:
        kind=ref.get("review",{}).get("kind") if ref.get("review") else ref.get("kind")
        key=ref.get("credited_publisher") or (urlsplit(ref["url"]).hostname or "").removeprefix("www.")
        if kind=="primary":
            primary.add(key)
        if kind=="independent":
            media.add(key)
        if kind!="syndicated":
            addresses.add(identity(ref["url"]))
            if name:=repo_name(ref["url"]):
                addresses.add("repo:"+name)
    for link in links:
        if name:=repo_name(link):
            addresses.add("repo:"+name)
    addresses.update(discussion_ids)
    matched=[evidence[k] for k in sorted(addresses) if k in evidence]
    social=max((x for x in matched if "community" in x),key=lambda x:x["community"],default={})
    growth=max((x for x in matched if "growth" in x),key=lambda x:x["growth"],default={})
    distinct=media-primary
    reasons=[]
    if primary:
        reasons.append("有原始发布")
    if distinct:
        reasons.append(f"{len(distinct)} 家独立采写")
    if not reasons:
        reasons.append("未确认独立采写或原始发布")
    # One established source should never score below an unknown editorial origin.
    reach=min(1,.54+.18*min(max(0,len(primary|distinct)-1),2)+.13*bool(social))
    if not primary and not distinct:
        reach=None
    facets=[k for k,regex in MARKERS.items() if re.search(regex,text,re.I)]
    if facets:
        reasons.append("技术线索涉及"+"、".join(facets))
    if hn:=social.get("hn"):
        reasons.append(f"HN {hn['points']} 分、{hn['comments']} 条评论")
    if board:=social.get("board"):
        reasons.append(f"GitHub Trending {board['lang']} 日榜第 {board['rank']} 位")
    if step:=growth.get("step"):
        reasons.append(f"{step['minutes']//60} 小时 {step['minutes']%60} 分钟内净变化 {step['gain']:+,} {growth['unit']}")
    timestamps=[r["published"] for r in refs if r.get("published","")[:10]==str(day) and len(r["published"])>10]
    freshness=None
    if timestamps:
        at=datetime.fromisoformat(min(timestamps))
        if at.tzinfo:
            # A full news day is one cohort. Clock time only breaks close ties.
            local=at.astimezone(HK)
            freshness=.45+.10*(local.hour+local.minute/60)/24
    dims={"传播":reach,"社区":social.get("community"),"增长":growth.get("growth"),
          "技术价值":min(1,.40+.14*len(facets)) if facets else None,"时效":freshness}
    value=sum(w*(dims[k] if dims[k] is not None else .5) for k,w in WEIGHTS.items())
    if not social and not growth:
        reasons.append("缺少可比的社区和增长数据")
    badge="多方报道" if len(distinct|primary)>1 else "原始发布" if primary else "单一来源" if len(refs)==1 else "来源待分类"
    if growth.get("growth",0)>=.85 and growth["step"]["gain"]>0:
        badge="快速升温"
    readings=growth.get("series",[])
    if len(readings)>=3 and social.get("community",0)>=.75 and len({i["day"] for i in readings})>=2 and all(
            a["stars"]<b["stars"] for a,b in zip(readings[-3:],readings[-2:])):
        badge="持续热门"
    return dict(value=round(value,2),badge=badge,reasons=reasons,signals={**social,**growth},
                missing=[k for k in dims if dims[k] is None],dimensions=dims)


def rank_events(root,day,events):
    from .event_links import links_for
    from .observations import recent
    from .evidence import distinct
    evidence=signals(root,day,datetime.now(HK).isoformat())
    rows=recent(root,day)
    for event in events:
        refs=event["sources"]
        # Enforce the same independence rules before allocating searches and on
        # every possible replacement story, including positions beyond the first 15.
        event["confirmed_origins"]=distinct(refs)
        links=[l["href"] for r in refs for l in r.get("project_links",[]) if l.get("href")]
        threads,_=links_for(event["subject"],day,refs,rows)
        event["heat"]=score(refs,event["subject"]+" "+" ".join(r["title"] for r in refs),day,evidence,links,[d["id"] for d in threads])
    return sorted(events,key=lambda r:-r["heat"]["value"])


def enrich(issues):
    """Backfill only observable editorial evidence. Never reshuffle an already published archive."""
    from datetime import date
    for issue in issues:
        n=len(issue["stories"])
        issue["must"]=min(n,3+(n>=8)+(n>=12))
        for story in issue["stories"]:
            if not story.get("heat"):
                story["heat"]=score(story.get("sources") or [story["source"]],story["title"]+" "+story["summary"],
                                    date.fromisoformat(issue["date"]),{})
            story["heat"]["weights"]=WEIGHTS
