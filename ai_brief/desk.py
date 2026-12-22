"""Shared editorial intake. Discussion times and release edit times are never publication times."""
from datetime import date, timedelta
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from .observations import CHANNELS, CATEGORIES, recent, NEWS, identity
from .sources import clean_url
from .use_cases import technical_lead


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
    if technical_lead(title):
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
    # Fixed historical cohort for comparison with the original heat report.
    text = row["title"] + " " + url.path
    return bool((hn.get("points",0)>=100 or hn.get("comments",0)>=50)
                and (TERMS.search(text) or not COMMENT.search(text) and (WORKFLOW.search(text) or ACTION.search(text))))


def leads(root, day):
    from .community import records, channel
    rows = recent(root, day-timedelta(days=1))
    checks = {}
    for item in records(root, day-timedelta(days=1), day+timedelta(days=3)):
        if not item.get("recovery"):
            checks.setdefault(item["id"], item)
    accepted = []
    for row in rows:
        checked = checks.get(row["id"])
        if row["kind"] in ("publication", "announcement"):
            if row["at"][:10] == str(day) and (row["topics"] or NEWS.search(row["title"])):
                accepted.append(row)
        elif row["kind"] == "discussion" and checked and checked["status"] == "article":
            if checked["published"][:10] == str(day):
                accepted.append(dict(row, verified_at=checked["checked"], title=checked["title"]))
        elif row["kind"] == "discussion" and not checked and (
                community_lead(row, day) or (channel(row) not in ("","watch") and urlsplit(row["url"]).path not in ("", "/")
                and str(day) <= row["first"][:10] <= str(day+timedelta(days=2)))):
            accepted.append(row)
    return sorted(accepted, key=lambda r: (not r.get("verified_at"), -practical(r["title"]+" "+urlsplit(r["url"]).path),
                  not r["official"], not r.get("discussion"), r["kind"]=="announcement",
                  -r.get("discussion", {}).get("points", 0), r["id"]))


def entry(r):
    if r["kind"]=="discussion":
        return dict(url=r["url"],title=r["title"],published="",feed=r["discussion"]["url"],
                    observed=True,trusted=False,kind="discussion", verified_at=r.get("verified_at"))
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


def source_references(stories):
    """Explicit publisher references are useful context; they are not reporting credits."""
    return {identity(url) for story in stories for url in story.get("references", []) if clean_url(url)}


def reading_links(root, issues, *, archive=False):
    """Weekly adjunct, independent of the fifteen-story publication cap."""
    from .community import records, ACCEPTED
    from .use_cases import technical_lead
    end = date.fromisoformat(issues[0]["date"])
    start = min(e["date"] for e in issues) if archive else str(end - timedelta(days=6))
    through_date = end + timedelta(days=1)
    stories = [s for e in issues if e["date"] >= start for s in e["stories"]]
    # A subsequent full article must not invalidate a saved link in another browser.
    taken = set() if archive else event_links(stories)
    related = set() if archive else source_references(stories)
    samples = {r["id"]: r for r in recent(root, start, until=through_date) if r.get("first", "")[:10] <= str(through_date)}
    through = max((r.get("observed", "") for r in samples.values()), default="")
    links = {}
    from .release_notes import reviewed
    for item in reviewed():
        key = identity(item["url"])
        if (start <= item["date"] <= str(end) and key not in taken
                and item["checked"][:10] <= through[:10]
                and any(e["date"] == item["date"] for e in issues)):
            links[key] = dict(item, id=key, origin="editorial", kind="article", edited=True, label="核对补录")
    for key, row in samples.items():
        if (row["kind"] == "changelog" and row["official"] and start <= row["at"][:10] <= str(end)
                and key not in links and key not in taken and key not in related):
            links[key] = dict(id=key, url=row["url"], title=row["title"], date=row["at"][:10], checked=row["first"],
                              first=row["first"], label="开发日志", kind="article", origin="log")
    for item in records(root, start, through_date):
        key = item["id"]
        if key not in samples or item["status"] not in ACCEPTED or key in links:
            continue
        uri = item["target"]
        if {key, identity(uri)} & (taken | related):
            continue
        tool = item["status"] == "tool"
        stamp = item["first"] if tool else item["published"]
        if not start <= stamp[:10] <= str(through_date if tool else end):
            continue
        links[key] = dict(id=key, url=uri, title=item.get("display", item["title"]), date=stamp[:10],
                          source_title=item["title"], edited="display" in item,
                          use=item.get("use") or ("本站建议 · " + item["advice"] if item.get("advice") else ""),
                          label="工具首见" if tool else "原文补读", kind=item["status"],
                          origin="recovery" if item.get("recovery") else "automatic",
                          tasks=item.get("tasks", []), thread=item["thread"], points=item["points"],
                          checked=item["checked"], first=item["first"])
    # Preserve editorial translations on old links, recording their provenance separately.
    curated = json.loads(Path(__file__).with_name("practical_links.json").read_text(encoding="utf8"))
    for row in curated:
        key = identity(row["url"])
        if (key not in taken and key not in related and key in samples and start <= row["date"] <= str(end)
                and through >= row["checked"]):
            if key in links:
                if links[key]["date"] == row["date"]:
                    links[key].update(title=row["title"], label=row["label"], edited=True, curated=True)
            else:
                links[key] = dict(row, id=key, origin="editorial", kind="article", edited=True)
    for issue in issues:
        if issue["date"] < start:
            continue
        for row in issue["notices"]:
            key = row["id"]
            sample = samples.get(key, {})
            if (key in taken or key in related or key in links or row["first"] <= issue["updated"]
                    or not sample.get("official") or sample.get("kind") != "publication"):
                continue
            hn = sample.get("discussion", {})
            if (practical(row["title"]) >= 2 or technical_lead(row["title"])
                    or hn.get("points", 0) >= 100 or hn.get("comments", 0) >= 50):
                # Require a shared version and product before suppressing a distributor's notice.
                words = set(re.findall(r"[a-z0-9]+", row["title"].lower()))
                if any(v["date"] == row["at"][:10] and len(shared := words & set(re.findall(
                        r"[a-z0-9]+", v.get("source_title", v["title"]).lower()))) >= 3 and any(w.isdigit() for w in shared)
                        for v in links.values()):
                    continue
                links[key] = dict(id=key, url=row["url"], title=row["title"], date=row["at"][:10],
                                  first=row["first"], label="官方更新", kind="article", origin="official")
    return sorted(links.values(), key=lambda r: (r["origin"] == "official", -int(r["date"].replace("-", "")),
                                                -r.get("points", 0), r["id"]))
