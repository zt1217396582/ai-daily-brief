"""Per-Hong-Kong-day spending envelopes. Separate files allow independent workflow commits."""
from datetime import datetime,timedelta
from pathlib import Path
import os
from .sources import HK
from .costs import estimate

LIMITS = {"discovery":.95,"selection":.40,"summary":.45,"projects":.30,"coverage":.80,"weekly":.10}
LABELS = dict(discovery="分领域检索",selection="选题与聚合",summary="摘要与影响",projects="项目与技术观察",
              coverage="补证与补刊",weekly="周报分析")
LANES={"news","projects","radar","weekly","supplement"}


class BudgetLimit(RuntimeError):
    pass


def enable(root,lane):
    if lane not in LANES:
        raise ValueError("unknown usage lane")
    os.environ["BRIEF_LEDGER"]=str(Path(root).resolve())
    os.environ["BRIEF_LANE"]=lane


def phase(lane,schema,search,tool_limit):
    if lane=="supplement":
        return "coverage"
    if lane in ("projects","radar"):
        return "projects"
    if lane=="weekly":
        return "weekly"
    if search:
        return "coverage" if tool_limit>2 else "discovery"
    return "selection" if getattr(schema,"__name__","")=="Selection" else "summary"


def read_day(root,day):
    from .brief import read
    return [item for path in sorted((root/"usage-ledger"/str(day)).glob("*.json")) for item in read(path)]


class Charge:
    def __init__(self,root,lane,stage,model,digest,now):
        from .brief import read
        self.root=root
        self.day=now.astimezone(HK).date()
        self.lane=lane
        self.path=root/"usage-ledger"/str(self.day)/(lane+".json")
        self.data=read(self.path) if self.path.exists() else []
        self.records=read_day(root,self.day)
        self.stage=stage
        self.row=dict(at=now.astimezone(HK).isoformat(timespec="seconds"),lane=lane,stage=stage,
                      model=model,digest=digest,repeat=any(r.get("digest")==digest and r["status"]!="deferred"
                                                         for r in self.records))

    def write(self,**fields):
        from .brief import save
        self.row.update(fields)
        if not self.data or self.data[-1] is not self.row:
            self.data.append(self.row)
        save(self.path,self.data)

    def check(self,reserve):
        rows=[r for r in self.records if r["status"]!="deferred"]
        spent=sum(r.get("usd") or r.get("reserve",0) for r in rows)
        group=[r for r in rows if r["stage"]==self.stage]
        subtotal=sum(r.get("usd") or r.get("reserve",0) for r in group)
        cap=LIMITS[self.stage]
        if self.stage in ("coverage","discovery"):
            # Share unused discovery allowance only after selecting concrete gaps. Never
            # borrow from summaries or count a previous transfer as fresh headroom.
            def spend(stage):
                return sum(r.get("usd") or r.get("reserve",0) for r in rows if r["stage"]==stage)
            if self.stage=="coverage":
                spare = max(0, LIMITS["discovery"]-spend("discovery"))
                if any(r["stage"]=="discovery" and r["status"] in ("pending","missing") for r in rows):
                    spare=0
                cap += min(.45,spare)
                if self.lane=="news":
                    cap -= .30  # preserve post-publication searches
                elif self.lane=="supplement" and (self.root/"editions"/f"{self.day-timedelta(days=1)}.json").exists():
                    # Only transfer completed editorial stages, never headroom for an unfinished issue.
                    idle = 0
                    for stage in ("selection","summary"):
                        recorded = [r["status"] for r in rows if r["stage"]==stage]
                        if recorded and all(status=="ok" for status in recorded):
                            idle += max(0,LIMITS[stage]-spend(stage))
                    cap += min(.25,idle)
            else:
                # The protected amount must remain available even after an early transfer.
                cap -= max(0,spend("coverage")-(LIMITS["coverage"]-.30))
        if self.lane=="radar":
            cap=.07
        reason=None
        if any(r["status"]=="quota" for r in rows):
            reason="quota"
        elif any(r["status"] in ("missing","pending") for r in group):
            reason="unknown_cost"
        elif spent+reserve>sum(LIMITS.values())+1e-8 or subtotal+reserve>cap+1e-8:
            reason="budget"
        if reason:
            self.write(status="deferred",reason=reason)
            raise BudgetLimit(LABELS[self.stage]+" 已暂停 · "+reason)
        self.write(status="pending",reserve=reserve)

    def record(self,response):
        usage=response.usage
        searches=sum(o.type=="web_search_call" and getattr(getattr(o,"action",None),"type",None)=="search"
                     for o in response.output)
        if not usage:
            self.write(status="missing",searches=searches)
            return
        detail=getattr(usage,"input_tokens_details",None)
        counts=dict(input_tokens=usage.input_tokens,output_tokens=usage.output_tokens,searches=searches,
                    token_details={k:{"tokens":getattr(detail,field,0) or 0}
                                   for k,field in (("cached_input","cached_tokens"),("cache_write_input","cache_write_tokens"))})
        cost=estimate({self.row["model"]:counts})
        self.write(status="ok" if cost is not None else "missing",usd=cost,**counts)


def reserve(model,digest,schema,search,tool_limit,request,*,purpose=None):
    root=os.getenv("BRIEF_LEDGER")
    if not root:
        return
    lane=os.environ["BRIEF_LANE"]
    stage="coverage" if purpose=="coverage" else phase(lane,schema,search,tool_limit)
    charge=Charge(Path(root),lane,stage,model,digest,datetime.now(HK))
    # Forecast tool input and output. The provider determines final usage, so a call can overshoot.
    # Multi-query search can produce several billed actions in one tool invocation.
    actions = max(2, tool_limit) if search and stage=="coverage" else tool_limit
    assumed=dict(input_tokens=len(request.encode("utf8"))//2+(5400*actions if search else 0),
                 output_tokens=950 if search else 3600 if stage=="selection" else 1000,
                 searches=actions if search else 0)
    projected=estimate({model:assumed})
    charge.check(projected if projected is not None else 3.1)
    return charge


def report(root,issues):
    from .brief import read
    now=datetime.now(HK).date()
    days=[]
    for offset in range(7):
        day=now-timedelta(days=offset)
        items=read_day(root,day)
        if not items:
            continue
        stages=[]
        for phase,label in LABELS.items():
            rows=[r for r in items if r["stage"]==phase]
            calls=[r for r in rows if r["status"]!="deferred"]
            stages.append(dict(label=label,models="、".join(sorted({c["model"] for c in calls})),limit=LIMITS[phase],
                requests=len(calls),repeats=sum(c["repeat"] for c in calls),deferred=len(rows)-len(calls),
                input=sum(c.get("input_tokens",0) for c in calls),output=sum(c.get("output_tokens",0) for c in calls),
                searches=sum(c.get("searches",0) for c in calls),usd=sum(c.get("usd") or 0 for c in calls),
                unknown=sum(c.get("usd") is None for c in calls)))
        transfer=max(0,next(s['usd'] for s in stages if s["label"]==LABELS["coverage"])-LIMITS["coverage"])
        days.append(dict(day=str(day),stages=stages,transfer=transfer,usd=sum(s['usd'] for s in stages),
                         unknown=sum(s["unknown"] for s in stages)))
    # Pre-ledger comparison by issue. Projects and technical radar are dated the following morning.
    comparisons=[]
    for issue in issues[:7]:
        day=date_next(issue["date"])
        costs={"news":estimate(issue.get("usage",{}))}
        for folder in ("developer-editions","radar-editions"):
            path=root/folder/(day+".json")
            u=read(path).get("usage",{}) if path.exists() else {}
            costs[folder]=estimate({u["model"]:u}) if "model" in u else None
        checked=issue.get("evidence",{}).get("usage",{})
        if checked:
            costs["evidence"]=estimate(checked)
        extra=issue.get("supplement",{}).get("usage",{})
        if extra:
            costs["supplement"]=estimate(extra)
        comparisons.append(dict(day=issue["date"],costs=costs,usd=sum(c for c in costs.values() if c is not None)))
    return dict(days=days,comparisons=comparisons,average=sum(r['usd'] for r in comparisons)/max(1,len(comparisons)),
                limits={LABELS[k]:v for k,v in LIMITS.items()})


def date_next(day):
    return str(datetime.fromisoformat(day).date()+timedelta(days=1))
