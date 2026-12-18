"""Shared editorial intake. Discussion times and release edit times are never publication times."""
from datetime import date, timedelta
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from .observations import CHANNELS, CATEGORIES, recent, NEWS, identity
from .sources import clean_url


HANDS_ON = re.compile(r"computer[- ]use|desktop[- ]agent|skydive|桌面助手|电脑操作助手|开源.{0,14}(工具|助手|替代)|codex|claude code|mcp\b|引擎插件|显存门槛|订阅额度|API.{0,6}(定价|降价)|本地推理|图像编辑|视频生成|渲染演示", re.I)


ACTION = re.compile(
    r"claude code|opencode|codex|copilot|cursor|mcp\b|skydive|computer[- ]use|desktop[- ]agent|"
    r"语音操控|操[作控]电脑|跨应用|编程助手|代码审查|终端访问|插件|工具调用|显存|量化|本地推理|"
    r"benchmark|coding test|coding agent|memory calculator|coding.{0,20}task|"
    r"vulkan|shader|webgl|unreal engine|godot|blender|3d model|建模|渲染|"
    r"(?:deepseek|gpt-|gemini|mistral|kimi|claude).{0,32}(?:发布|升级|上线|更新|实测|flash|agent)",re.I)
TERMS = re.compile(r"订阅.{0,12}(?:额度|涨价|下架)|限额|降价|(?:API|token).{0,12}(?:费用|定价|价格|停止支持)|"
                   r"停止服务|停止支持|不再支持|usage limits?|pricing changes?", re.I)
COMMENT = re.compile(r"融资|估值|收购|股价|财报|大会致辞|价格战|CEO.{0,16}谈|消息称|传闻|手游|新赛季", re.I)
WORKFLOW = re.compile(r"claude code|opencode|codex|mcp\b|skydive|computer[- ]use|desktop[- ]agent|"
                      r"语音操控|操作电脑|代码审查|引擎插件|渲染调试|本地推理|显存门槛",re.I)


def practical(title):
    if TERMS.search(title):
        return 3
    if COMMENT.search(title):
        return -1
    if WORKFLOW.search(title):
        return 3
    if ACTION.search(title):
        return 2
    return int(bool(HANDS_ON.search(title)))


def community_lead(row, day):
    """Discussion dates limit the search window only. The linked page must supply its own date."""
    if row["kind"]!="discussion" or not row.get("discussion"):
        return False
    url = urlsplit(clean_url(row["url"]))
    if (url.scheme!="https" or url.hostname in {"github.com","news.ycombinator.com","x.com","twitter.com"}
            or url.path in ("","/") or not str(day)<=row["first"][:10]<=str(day+timedelta(days=2))):
        return False
    hn=row["discussion"]
    return (hn.get("points",0)>=100 or hn.get("comments",0)>=50) and practical(row["title"]+" "+url.path)>=2


def leads(root, day):
    rows = recent(root,day-timedelta(days=1))
    rows = [r for r in rows if (r['at'][:10]==str(day) and r["kind"] in ("publication","announcement")
            and (r['topics'] or NEWS.search(r['title']))) or community_lead(r,day)]
    return sorted(rows,key=lambda r:(-practical(r['title']+" "+urlsplit(r["url"]).path), not r['official'],
                                     not r.get('discussion'),r['kind']=='announcement',
                                     -r.get('discussion',{}).get("points",0),r['id']))


def entry(r):
    if r["kind"]=="discussion":
        return dict(url=r["url"],title=r["title"],published="",feed=r["discussion"]["url"],
                    observed=True,trusted=False,kind="discussion")
    feed = next((CHANNELS[n][1] for n in r['sources'] if n in CHANNELS
                 and urlsplit(CHANNELS[n][1]).hostname == urlsplit(r['url']).hostname),None)
    newsroom = any(CHANNELS.get(n) == ("媒体", feed) for n in r["sources"])
    return dict(url=r['url'],title=r['title'],published=r['at'],feed=feed or r['url'],
                **({"publisher_date":True} if newsroom else {}),
                observed=True, trusted=r['official'] and bool(feed), kind=r['kind'])


def intake(root, day, discovery):
    result = discovery(day) if discovery else {"entries":{}, "unavailable":[], "checked":[]}
    rows = leads(root,day)
    domains = {t:set() for t in CATEGORIES}
    for row in rows:
        if row["kind"]=="discussion":
            continue
        for t in row['topics']:
            if t in domains:
                domains[t].add(urlsplit(row['url']).hostname)
    # Limit repeated publications by the same channel, keeping at least one pass across outlets.
    used, discussion = set(), set()
    for priority in range(3):
        by_domain = set()
        for row in rows:
            host = urlsplit(row['url']).hostname
            if row["id"] in used or host in by_domain or len(used)>=42:
                continue
            if row["kind"]=="discussion":
                if len(discussion)>=4:
                    continue
                discussion.add(row["id"])
            by_domain.add(host)
            used.add(row['id'])
            data = entry(row)
            result['entries'].setdefault(clean_url(data['url'],keep_fragment=data["feed"].startswith("https://api-docs.deepseek.com/")).rstrip('/'),data)
            if data['feed'] not in result.setdefault('checked',[]):
                result['checked'].append(data['feed'])
    result['coverage'] = {k:len(v) for k,v in domains.items()}
    result["practical_coverage"]=sum(practical(r["title"])>0 for r in rows if r["id"] in used-discussion)
    result["intake_stats"]=dict(candidates=len(rows),queued=len(used),community=len(discussion),
                                practical=sum(practical(r["title"])>=2 for r in rows if r["id"] in used))
    # Domain counts alone include unreadable leads, unattributed commentary and duplicates.
    result["qualified"]={t:len({urlsplit(r["url"]).hostname for r in rows
                                 if r["id"] in used and t in r["topics"] and r["official"]
                                 and r["kind"]=="publication"}) for t in CATEGORIES}
    return result


def gaps(feeds):
    coverage = feeds.get("coverage",{})
    qualified=feeds.get("qualified")
    if qualified is None:
        return [t for t in sorted(CATEGORIES,key=lambda t:coverage.get(t,0)) if coverage.get(t,0)<3]
    ordered=sorted(CATEGORIES,key=lambda t:(qualified.get(t,0),coverage.get(t,0)))
    missing=[t for t in ordered if qualified.get(t,0)<2 or coverage.get(t,0)<3]
    # Check two weakest areas even when every broad category has several sources.
    sections=missing if len(missing)>=2 else ordered[:2]
    # Spend one existing query on hands-on tools if general announcements filled every category.
    if feeds.get("practical_coverage")==0 and "AI 编程" not in sections and "开源与研究" not in sections:
        return [*sections[:-1],"AI 编程"]
    return sections


def event_links(stories):
    return {identity(ref["url"]) for story in stories for ref in [story["source"], *story.get("sources",[])]}


def reading_links(root, issues):
    """Surface verified late releases even if the issue already has 15 stories."""
    end=date.fromisoformat(issues[0]["date"])
    start=str(end-timedelta(days=6))
    taken=event_links([s for e in issues if e["date"]>=start for s in e["stories"]])
    samples={r["id"]:r for r in recent(root,start)}
    through=max((r.get("observed","") for r in samples.values()),default="")
    checked=json.loads(Path(__file__).with_name("practical_links.json").read_text(encoding="utf8"))
    links={}
    for row in checked:
        key=identity(row["url"])
        if key not in taken and key in samples and start<=row["date"]<=str(end) and through>=row["checked"]:
            links[key]=row
    reviewed=list(links.values())
    extra=[]
    for issue in issues:
        if issue["date"]<start:
            continue
        for row in issue["notices"]:
            key=row["id"]
            sample=samples.get(key,{})
            if (key in taken or key in links or row["first"]<=issue["updated"]
                    or not sample.get("official") or sample.get("kind")!="publication"):
                continue
            hn=sample.get("discussion",{})
            if practical(row["title"])>=2 or hn.get("points",0)>=100 or hn.get("comments",0)>=50:
                # One release may also have distributor announcements. Prefer the issuer.
                words=set(re.findall(r"[a-z0-9]+",row["title"].lower()))
                if any(v["date"]==row["at"][:10] and len(words & set(re.findall(
                        r"[a-z0-9]+",v["title"].lower())))>=3 for v in reviewed+extra):
                    continue
                extra.append(dict(url=row["url"],title=row["title"],date=row["at"][:10],label="官方更新"))
    return sorted(reviewed+extra[:max(0,5-len(reviewed))],key=lambda r:r["date"],reverse=True)[:5]
