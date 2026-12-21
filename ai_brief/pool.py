"""Stable GitHub IDs, public repositories only. Samples are never forward-filled."""
import base64
from datetime import datetime,timedelta,timezone
from pathlib import Path
import os
import re
import httpx
from bs4 import BeautifulSoup

from .brief import read,save
from .dev_sources import REPO,UNSUITABLE,subject,moment,hot_discussion
from .dev_signals import repo_name
from .observations import recent,slot
from .sources import HK

LIMIT = 300
INCOMING = 40
FIXED = {"ai":["vllm-project/vllm","ggml-org/llama.cpp","openai/codex","huggingface/transformers"],
         "graphics":["godotengine/godot","bevyengine/bevy","baldurk/renderdoc","microsoft/DirectX-Graphics-Samples"],
         "infra":["astral-sh/uv","duckdb/duckdb","oven-sh/bun","vitejs/vite"]}
LISTS={"c++":"graphics","c%23":"graphics","rust":None,"python":None,"typescript":None,"glsl":"graphics"}
TOPICS=[("game-engine","graphics"),("llm","ai"),("database","infra"),
        ("webgpu","graphics"),("inference","ai"),("devtools","ai"),
        ("shader","graphics"),("deployment","infra"),("build-tool","infra"),
        ("unreal-engine","graphics"),("coding-agent","ai"),("profiling","infra"),
        ("unity3d","graphics"),("machine-learning","ai"),("compiler","infra"),
        ("game-ai","graphics"),("ai-agents","ai"),("kubernetes","infra")]
# Keep existing general searches and rotate one practical AI topic per slot.
# The public collector never reads anyone's browser preferences.
WORK_TOPICS = ("computer-use", "agent-memory", "mcp-server", "speech-recognition", "local-llm", "video-generation",
               "desktop-automation", "rag", "agent-skills", "voice-assistant", "agent-orchestration", "image-generation")


def work_topic(now):
    at = slot(now)
    return WORK_TOPICS[(at.date().toordinal()*6 + at.hour//4) % len(WORK_TOPICS)]


FIELDS = """id databaseId nameWithOwner stargazerCount isPrivate isArchived isFork isDisabled
 createdAt licenseInfo{spdxId} owner{__typename} repositoryTopics(first:20){nodes{topic{name}}}
 description primaryLanguage{name} latestRelease{tagName publishedAt url isPrerelease isDraft}"""


def batches(root, after=None, *, tracked_only=False):
    for path in sorted((root/"project-observations").glob("????-??-??/????.json"),reverse=True):
        if after and path.parent.name<str(after):
            break
        batch = read(path)
        if not tracked_only and batch.get("incoming"):
            batch["observations"] = [*batch["observations"], *batch["incoming"]]
        yield batch


def previous(root,now):
    old = {}
    since = now.date()-timedelta(days=8)
    for batch in batches(root,since,tracked_only=True):
        for row in batch["observations"]:
            old.setdefault(row["id"],row)
    # Bootstrap once from recent, real, daily snapshots, without copying historical star counts.
    if not old:
        for path in sorted((root/"developer-editions").glob("????-??-??.json"),reverse=True):
            if path.stem<str(now.date()-timedelta(days=6)):
                break
            for row in read(path).get("observations",[]):
                old.setdefault(row["id"], {**row,"first":now.isoformat(timespec="seconds")})
    return old


def query(client, text, variables):
    response = client.post("https://api.github.com/graphql",json=dict(query=text,variables=variables),
                           headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"]})
    response.raise_for_status()
    payload = response.json()
    if not payload.get("data"):
        raise ValueError("no public repository data")
    return payload["data"]


WINDOWS = ((24, 15), (72, 35), (168, 100))
PROMOTION = re.compile(r"/\.github$|\b(?:mod[- ]menu|cracked|keygen|free[- ]download|download[- ]crack)\b",re.I)


def new_repositories(client, now, health):
    """Search each window separately so yesterday's hits cannot crowd out today's."""
    found = {}
    for hours, floor in WINDOWS:
        label = f"新建仓库 {hours}h"
        start = now-timedelta(hours=hours)
        timestamp = start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        q = f"created:>={timestamp} stars:>={floor} archived:false fork:false"
        try:
            response=client.get("https://api.github.com/search/repositories",
                params=dict(q=q,sort="stars",order="desc",per_page=20),
                headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"]} if os.getenv("GH_TOKEN") else {})
            response.raise_for_status()
            data=response.json()
            count=0
            for rank, repo in enumerate(data["items"],1):
                try:
                    name=repo["full_name"]
                    created=datetime.fromisoformat(repo["created_at"])
                    if (not start<=created<=now or not REPO.fullmatch(name) or repo.get("private") is not False
                            or PROMOTION.search(name) or not repo.get("description")
                            or any(repo.get(k) for k in ("fork","disabled","archived"))
                            or repo["stargazers_count"]<floor or UNSUITABLE.search(name+" "+(repo.get("description") or ""))):
                        continue
                except (TypeError, KeyError, ValueError):
                    continue
                count+=1
                found.setdefault(name,dict(hours=hours,position=rank,at=now.isoformat(timespec="seconds")))
            health[label]=dict(returned=len(data["items"]),valid=count,partial=bool(data.get("incomplete_results")))
        except (httpx.HTTPError,ValueError,TypeError,KeyError) as exc:
            health[label]=type(exc).__name__
    return found


def candidates(client, root, now, health):
    watch = {n:dict(topic=t,fixed=True) for t,names in FIXED.items() for n in names}
    names = {name.casefold(): name for name in watch}
    for row in recent(root,now.date()-timedelta(days=2)):
        name = repo_name(row["url"])
        if not name or not row.get("discussion"):
            continue
        hn = row["discussion"]
        if not hn.get("sampled") or not now-timedelta(hours=48)<=datetime.fromisoformat(hn["sampled"])<=now:
            continue
        info=watch.setdefault(names.setdefault(name.casefold(),name),{})
        if hn.get("points",0)>info.get("discussion",{}).get("points",-1):
            info["discussion"]=hn
    def guard(key,func):
        try:
            health[key]=func()
        except (httpx.HTTPError,ValueError,TypeError,KeyError) as exc:
            health[key]=type(exc).__name__
    for lang, period in [(k, "daily") for k in LISTS] + [("", p) for p in ("daily", "weekly", "monthly")]:
        def board():
            url="https://github.com/trending"+("/"+lang if lang else "")+"?since="+period
            resp=client.get(url)
            resp.raise_for_status()
            links=BeautifulSoup(resp.content,"html.parser").select("article.Box-row h2 a[href]")
            for rank,a in enumerate(links[:9 if lang else 25],1):
                name=a["href"].strip("/")
                if REPO.fullmatch(name):
                    row=watch.setdefault(name,{})
                    if not lang:
                        row.setdefault("global_boards", {})[period] = rank
                    if "board" not in row or (not lang and (row["board"].get("lang") or rank < row["board"]["rank"])):
                        row["board"]=dict(url=url,lang=lang.replace("%23","#"),period=period,rank=rank,at=moment())
            return len(links)
        guard("Trending "+(lang or period),board)
    index=slot(now).hour//4
    topics = [TOPICS[(index*3+i)%len(TOPICS)] for i in range(3)]
    focus = work_topic(now)
    for topic, hint in [*topics, (focus, "ai")]:
        def search():
            q=f"topic:{topic} stars:>=35 archived:false fork:false pushed:>={now.date()-timedelta(days=7)}"
            response=client.get("https://api.github.com/search/repositories",params=dict(q=q,sort="updated",per_page=12),
                                headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"]})
            response.raise_for_status()
            rows=response.json()["items"]
            for repo in rows:
                if repo.get("private") is False:
                    found = watch.setdefault(repo["full_name"], {})
                    found.setdefault("topic",hint)
                    if topic == focus:
                        found["work_topic"] = focus
            return len(rows)
        guard("专题 "+topic,search)
    for name, signal in new_repositories(client,now,health).items():
        watch.setdefault(name,{})["fresh"]=signal
    return {name:info for name,info in watch.items() if not UNSUITABLE.search(name)}


def read_projects(client, old, watch, status):
    rows={}
    checks = 0
    by_name={k.casefold():v for k,v in watch.items()}
    def add(repo, expected=None):
        nonlocal checks
        if not repo or any(repo[k] for k in ('isPrivate','isArchived','isFork','isDisabled')):
            return
        key=str(repo['databaseId'])
        if not key.isdigit() or expected and expected!=key:
            return
        name=repo["nameWithOwner"]
        if not REPO.fullmatch(name):
            return
        info=by_name.get(name.casefold(),{})
        hint=info.get('topic') or old.get(key,{}).get("topic")
        tags=[n["topic"]["name"] for n in (repo.get("repositoryTopics") or {}).get("nodes",[]) if n]
        topic=subject(dict(full_name=name,description=repo["description"],topics=tags),hint)
        # A short or missing description is common for new tools. Read only public
        # metadata, never follow a README link or execute instructions from it.
        if (not topic and checks < 12 and not UNSUITABLE.search(name+" "+(repo["description"] or ""))
                and (hot_discussion(info) or info.get("global_boards"))):
            checks += 1
            try:
                headers={"Accept":"application/vnd.github.raw+json"}
                if os.getenv("GH_TOKEN"):
                    headers["Authorization"]="Bearer "+os.environ["GH_TOKEN"]
                with client.stream("GET", f"https://api.github.com/repos/{name}/readme", headers=headers,
                                   follow_redirects=False) as res:
                    res.raise_for_status()
                    excerpt=next(res.iter_bytes(12288), b"").decode("utf8","replace")
                topic=subject(dict(full_name=name,description=excerpt,topics=tags))
            except httpx.HTTPError:
                status["README 读取失败"]=status.get("README 读取失败",0)+1
        if not topic and (key not in old or UNSUITABLE.search(" ".join([name,repo["description"] or "",*tags]))):
            return
        observed=moment()
        row=dict(id=key,name=name,node=repo["id"],stars=repo["stargazerCount"],observed=observed,
                 first=old.get(key,{}).get("first",observed),topic=topic,language=(repo["primaryLanguage"] or {}).get("name"))
        row.update(created=repo.get("createdAt"), topics=tags, description=(repo.get("description") or "")[:200],
                   license=(repo.get("licenseInfo") or {}).get("spdxId"),
                   owner_type=(repo.get("owner") or {}).get("__typename"))
        for k in ("board","global_boards","discussion","fixed","fresh","work_topic"):
            if info.get(k):
                row[k]=info[k]
        rel=repo.get("latestRelease")
        if rel and not rel["isDraft"] and not rel["isPrerelease"] and rel["publishedAt"]:
            at=datetime.fromisoformat(rel["publishedAt"]).astimezone(HK)
            if datetime.fromisoformat(observed)-timedelta(days=7)<=at<=datetime.fromisoformat(observed):
                row['version']=dict(tag=rel["tagName"],url=rel["url"],at=at.isoformat(),kind="stable")
        rows[key]=row

    keys=list(old)
    known={r["name"].casefold() for r in old.values()}
    names=[n for n in watch if n.casefold() not in known]
    for mode,values in (("track",keys),("discover",names)):
        for start in range(0,len(values),25):
            chunk=values[start:start+25]
            try:
                if mode=="track":
                    ids=[old[x].get("node") or base64.b64encode(("010:Repository"+x).encode()).decode() for x in chunk]
                    data=query(client,"query($ids:[ID!]!){nodes(ids:$ids){... on Repository{"+FIELDS+"}}}",{"ids":ids})
                    for key,item in zip(chunk,data["nodes"]):
                        add(item,key)
                else:
                    fields=[]
                    for i,n in enumerate(chunk):
                        owner,name=n.split("/")
                        fields.append(f'r{i}:repository(owner:"{owner}",name:"{name}")'+"{"+FIELDS+"}")
                    for item in query(client,"{"+" ".join(fields)+"}",{}).values():
                        add(item)
            except (httpx.HTTPError,ValueError,TypeError,KeyError) as exc:
                status[f"{mode}-{start}"]=type(exc).__name__
    status["README 补查"]=checks
    return rows


def choose(rows,old,now):
    def priority(row):
        tracked = row["id"] in old
        recent_add=tracked and datetime.fromisoformat(row["first"])+timedelta(days=7)>now
        return (not bool(row.get("fixed") or recent_add),not bool(row.get("fixed")),not tracked if recent_add else False,
                not bool(row.get("discussion") or row.get("board")),not bool(row.get("version")),tracked,row["id"])
    ordered=sorted(rows.values(),key=priority)
    if len(ordered)<=LIMIT:
        return ordered
    # Limit turnover once full. Never evict an incumbent in its first seven days to fill a quota.
    keep=[r for r in ordered if r["id"] in old and datetime.fromisoformat(r["first"])+timedelta(days=7)>now]
    mature=[r for r in ordered if r["id"] in old and r not in keep]
    fresh=[r for r in ordered if r["id"] not in old]
    mature.sort(key=lambda r:(not r.get("fixed"),not r.get("board"),not r.get("discussion"),
                              not r.get("version"),-datetime.fromisoformat(old[r["id"]]["observed"]).timestamp()))
    slots=max(0,LIMIT-len(keep))
    fresh.sort(key=lambda r: (not r.get("fixed"),not hot_discussion(r),not r.get("global_boards"),not r.get("fresh"),
                              min(r.get("global_boards", {}).values(),default=99),-r.get("stars",0)))
    fixed=sum(bool(r.get("fixed")) for r in mature)
    swaps=min(max(0,slots-fixed),len(fresh),max(12,slots-len(mature)))
    return (keep+fresh[:swaps]+mature[:slots-swaps])[:LIMIT]


def incoming(rows, selected, watch):
    """Additional observations from this run, never displacing seven-day commitments."""
    kept = {r["id"] for r in selected}
    names = {name.casefold() for name in watch}
    pending = [r for r in rows.values() if r["id"] not in kept and r["name"].casefold() in names]
    pending.sort(key=lambda r: (not r.get("topic"), r.get("fresh",{}).get("position",999),not r.get("discussion"), not r.get("board"),
                                not r.get("version"), -r["stars"], r["id"]))
    # Keep a route for discussions and language boards even on a busy launch day.
    active=sorted((r for r in pending if hot_discussion(r)),key=lambda r:-r["discussion"].get("points",0))[:4]
    other=(active+[r for r in pending if r not in active and not r.get("fresh")
                   and (r.get("discussion") or r.get("board"))])[:10]
    # Two overflow samples can come from the current work topic. They do
    # not displace tracked repositories or get a growth estimate on day one.
    other += [r for r in pending if r.get("work_topic") and r not in other][:2]
    global_hits=sorted((r for r in pending if r.get("global_boards") and r not in other),
                       key=lambda r:(-len(r["global_boards"]),min(r["global_boards"].values()),-r["stars"]))
    other += global_hits[:12]
    reserved={r["id"] for r in other}
    picks=other+[r for r in pending if r["id"] not in reserved]
    return [dict(r, intake=True) for r in picks[:INCOMING]]


def watchlist(history, now):
    """Carry brief appearances through the next editorial pass, keeping true observation times."""
    from .discovery import daily_step, series_by_id
    samples = series_by_id(history)
    by_id = {}
    for key, series in samples.items():
        for row in reversed(series):
            if now-timedelta(hours=30) <= datetime.fromisoformat(row["observed"]) <= now:
                if key not in by_id:
                    by_id[key] = dict(row)
                for field in ("board", "discussion", "version", "intake", "fresh", "work_topic", "global_boards",
                              "description", "topics", "topic"):
                    if row.get(field):
                        by_id[key].setdefault(field, row[field])
        if key not in by_id:
            continue
        item = by_id[key]
        item["topic"] = subject(dict(full_name=item["name"], description=item.get("description"),
                                     topics=item.get("topics", [])), item.get("topic"))
        if hn := item.get("discussion"):
            if not hn.get("sampled") or not now-timedelta(hours=48)<=datetime.fromisoformat(hn["sampled"])<=now:
                item.pop("discussion")
        step = daily_step([r for r in series if r["observed"]<=item["observed"]])
        if not step:
            continue
        before = item["stars"]-step["gain"]
        evidence = dict(step, end=item["observed"], before=before)
        if 20 <= before <= 3000 and step["gain"] >= 5 and step["gain"]/before >= .02:
            item["potential"] = evidence
        if step["gain"] >= 100 and abs(step["minutes"]-1440)<=15 and now-datetime.fromisoformat(item["observed"])<=timedelta(hours=24):
            item["surge"] = evidence
    return list(by_id.values())


def generate(root, now):
    path=root/"project-observations"/slot(now).strftime("%Y-%m-%d/%H%M.json")
    if path.exists():
        return read(path)
    before=previous(root,now)
    status={}
    with httpx.Client(timeout=20,headers={"User-Agent":"ai-daily-brief/pool"}) as client:
        watch=candidates(client,root,now,status)
        data=read_projects(client,before,watch,status)
    selected=choose(data,before,now)
    if not selected:
        raise RuntimeError("未取得公开仓库数据，保留上一次观察")
    extra=incoming(data,selected,watch)
    record=dict(date=str(now.date()),slot=slot(now).isoformat(),observed=moment(),observations=selected,
                incoming=extra, admitted=sum(r["id"] not in before for r in selected), supplemental=len(extra),
                sources=status,missing=len(before.keys()-data.keys()),discovered=len(data.keys()-before.keys()))
    save(path,record)
    return record


if __name__=="__main__":
    record=generate(Path.cwd(),datetime.now(HK))
    print(record["slot"],len(record["observations"]),record["missing"],record["sources"])
