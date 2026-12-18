"""Shared editorial intake. Discussion times and release edit times are never publication times."""
from datetime import timedelta
import re
from urllib.parse import urlsplit
from .observations import CHANNELS, CATEGORIES, recent, NEWS, identity
from .sources import clean_url


HANDS_ON = re.compile(r"computer[- ]use|desktop[- ]agent|skydive|桌面助手|电脑操作助手|开源.{0,14}(工具|助手|替代)|codex|claude code|mcp\b|引擎插件|显存门槛|订阅额度|API.{0,6}(定价|降价)|本地推理|图像编辑|视频生成|渲染演示", re.I)


def leads(root, day):
    rows = recent(root,day-timedelta(days=1))
    rows = [r for r in rows if r['at'][:10]==str(day) and r["kind"] in ("publication","announcement")
            and (r['topics'] or NEWS.search(r['title']))]
    return sorted(rows,key=lambda r:(not bool(HANDS_ON.search(r['title'])), not r['official'],
                                     not r.get('discussion'),r['kind']=='announcement',r['id']))


def entry(r):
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
        for t in row['topics']:
            if t in domains:
                domains[t].add(urlsplit(row['url']).hostname)
    # Limit repeated publications by the same channel, keeping at least one pass across outlets.
    used = set()
    for priority in range(3):
        by_domain = set()
        for row in rows:
            host = urlsplit(row['url']).hostname
            if row["id"] in used or host in by_domain or len(used)>=42:
                continue
            by_domain.add(host)
            used.add(row['id'])
            data = entry(row)
            result['entries'].setdefault(clean_url(data['url'],keep_fragment=data["feed"].startswith("https://api-docs.deepseek.com/")).rstrip('/'),data)
            if data['feed'] not in result.setdefault('checked',[]):
                result['checked'].append(data['feed'])
    result['coverage'] = {k:len(v) for k,v in domains.items()}
    result["practical_coverage"]=sum(bool(HANDS_ON.search(r["title"])) for r in rows if r["id"] in used)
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
