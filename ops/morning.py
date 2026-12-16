"""Check Pages on a Hong Kong clock independent of Actions schedule event creation."""
import json
import os
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from time import sleep
from urllib.error import URLError
from urllib.request import Request, urlopen

HK = timezone(timedelta(hours=8))
OBSERVE = os.getenv("OBSERVE_CLOCK") == "true"
COLLECT_SLOTS = tuple(time(h, 7) for h in range(0, 24, 4))
NEWS_SLOTS = (time(0, 17),time(5, 43))
SLOTS = tuple(sorted(COLLECT_SLOTS + NEWS_SLOTS)) if OBSERVE else (time(6), time(7, 15), time(7,40), time(8))
# The public repository has matching pre-configured environment wait timers (minutes).
TIMERS = (1363, 360, 73, 10, 1)
WORKFLOW = "observe-clock.yml" if OBSERVE else "morning.yml"
PUBLIC = "https://zt1217396582.github.io/ai-daily-brief/"


REVIEW_HOURS = (6,12,24,48,66)


def review_ticks(root):
    """Round public delivery offsets up to a quarter hour to combine nearby deadlines."""
    ticks = set()
    for path in sorted((root/"delivery").glob("????-??-??.json"))[-6:]:
        if not (root/"editions"/path.name).is_file():
            continue
        try:
            row = json.loads(path.read_text(encoding="utf8"))
            if row.get("provisional") or not row.get("verified_public"):
                continue
            stamp = datetime.fromisoformat(row["verified_public"])
            if not stamp.tzinfo:
                continue
            local = stamp.astimezone(HK)
            rounded = local.replace(minute=local.minute//15*15,second=0,microsecond=0)
            if rounded<local:
                rounded+=timedelta(minutes=15)
            ticks.update(rounded+timedelta(hours=h) for h in REVIEW_HOURS)
        except (OSError,ValueError,TypeError):
            continue
    return ticks


def review_tick(target):
    return target.minute%15==0 and not (target.second or target.microsecond)


def next_check(now,root=Path(".")):
    local = now.astimezone(HK)
    deadlines = [datetime.combine(local.date()+timedelta(days=d),slot,HK)
                 for d in (0,1) for slot in SLOTS]
    if OBSERVE:
        deadlines.extend(review_ticks(root))
    return min(t for t in deadlines if t>local)


def checks(day, public, root):
    """The archives have different dating conventions and fail independently."""
    yesterday = str(day - timedelta(days=1))
    today = str(day)
    jobs = {}
    news_missing = not (root / "editions" / f"{yesterday}.json").exists()
    dev_missing = not (root / "developer-editions" / f"{today}.json").exists()
    radar_missing = not (root / "radar-editions" / f"{today}.json").exists()
    if dev_missing or radar_missing:
        jobs["developers.yml"] = {}
    if news_missing:
        jobs["daily.yml"] = {"date": yesterday}
    elif (public.get("date", "") < yesterday or
          (not dev_missing and public.get("developer_date", "") < today) or
          (not radar_missing and public.get("radar_date", "") < today) or
          not (root / "delivery" / f"{yesterday}.json").exists()):
        jobs["daily.yml"] = {"date": yesterday, "publish_only": True}
    return jobs


def github(path, payload=None):
    url = "https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"] + "/actions/" + path
    request = Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                               "Content-Type": "application/json", "User-Agent": "brief-morning"})
    with urlopen(request, timeout=20) as response:
        return json.loads(response.read() or b"{}")


def dispatch(workflow, inputs):
    print("触发", workflow, inputs)
    github(f"workflows/{workflow}/dispatches", {"ref": os.environ["BRANCH"], "inputs": inputs})


def arm(now, target):
    runs = github(f"workflows/{WORKFLOW}/runs?per_page=15")["workflow_runs"]
    if any(r["status"] != "completed" and str(r["id"]) != os.getenv("GITHUB_RUN_ID") for r in runs):
        print("已有计时任务")
        return
    minutes = (target - now).total_seconds() / 60
    timer = next((m for m in TIMERS if m <= minutes), 1)
    dispatch(WORKFLOW, {"delay": str(timer), "target": target.isoformat()})


def editorial_jobs(target, now):
    if target and target.time() in NEWS_SLOTS:
        return {"daily.yml":{"date":str(target.date()-timedelta(days=1))}}
    jobs={"observe.yml":{}}
    if target and target.time()==COLLECT_SLOTS[0] and now>=datetime.combine(target.date(),NEWS_SLOTS[0],HK):
        jobs["daily.yml"]={"date":str(target.date()-timedelta(days=1))}
    return jobs


def due_jobs(target, now, public, root):
    jobs = checks(now.date(), public, root)
    if target and target.time()==time(7,40) and target.date()==now.date():
        # Keep the fast path independent of API availability, including missing project editions.
        if "daily.yml" not in jobs:
            return {}
        return {"daily.yml": dict(jobs["daily.yml"], publish_only=True, emergency=True)}
    return jobs


def mark_dispatch(jobs, target, now):
    for workflow, inputs in jobs.items():
        if workflow=="daily.yml" and target:
            slot = target
            if target.time() == time(0,7):
                slot = datetime.combine(target.date(),time(0,17),HK)
            if inputs.get("date")==str(slot.date()-timedelta(days=1)):
                inputs = dict(inputs, planned_at=slot.isoformat())
        dispatch(workflow,inputs)


def probe(day, now, public, read=None):
    expected = str(day-timedelta(days=1))
    def fetch(route):
        with urlopen(PUBLIC+route+"?probe="+str(int(now.timestamp())),timeout=12) as response:
            return response.read(2_000_000)
    row = dict(morning=str(day), expected=expected, checked_at=now.isoformat(timespec="seconds"),
               public_date=public.get("date"), provisional=bool(public.get("provisional")),
               run=os.getenv("GITHUB_RUN_ID"), home=False, issue=False)
    marker = ('data-brief-date="'+expected+'"').encode()
    for name, path in (("home",""),("issue","issues/"+expected+"/")):
        try:
            row[name]=marker in (read or fetch)(path)
        except (URLError,ValueError,OSError):
            pass
    row["readable"] = bool(row["home"] and row["issue"] and row["public_date"]==expected)
    return row


def main():
    now = datetime.now(HK)
    if os.environ.get("ENSURE") == "true":
        arm(now, next_check(now))
        return
    raw = os.environ.get("TARGET")
    if raw:
        target = datetime.fromisoformat(raw).astimezone(HK)
        if (target.time() not in SLOTS and not (OBSERVE and review_tick(target))) or target > now + timedelta(days=1):
            raise ValueError("无效检查时间")
        delay = int(os.environ["DELAY"])
        run = github("runs/" + os.environ["GITHUB_RUN_ID"])
        elapsed = (now - datetime.fromisoformat(run["created_at"])).total_seconds()
        if elapsed < 60 * delay - 10:
            raise RuntimeError("环境等待计时器未生效，请核对仓库设置")
        remaining = (target - now).total_seconds()
        if remaining >= 600:
            arm(now, target)
            return
        if remaining > 0:
            sleep(remaining)
        now = datetime.now(HK)
    # Arm before checking network health. A failed check must not stop the next one.
    try:
        arm(now, next_check(now))
    except (URLError,ValueError,OSError,KeyError) as exc:
        print("::warning::下次计时未能安排，仍执行当前时段。",type(exc).__name__)
    if OBSERVE:
        # The observation job deduplicates by its actual start slot, including delayed cron runs.
        current = target if raw else None
        if current and current.time() not in SLOTS and review_tick(current):
            # Never turn a check into a fresh first edition, or attribute it to the original schedule.
            archived = sorted(Path("editions").glob("????-??-??.json"))
            if archived and current in review_ticks(Path(".")):
                dispatch("daily.yml",{"date":archived[-1].stem, "review_only":True})
            return
        mark_dispatch(editorial_jobs(current,now),current,now)
        return
    try:
        with urlopen(PUBLIC + "latest.json?check=" + str(int(now.timestamp())), timeout=15) as response:
            public = json.load(response)
    except (URLError, ValueError, OSError):
        public = {}
    current = target if raw else None
    jobs = due_jobs(current,now,public,Path("."))
    if current and current.time()==time(8) and current.date()==now.date():
        audit = probe(current.date(),datetime.now(HK),public)
        folder = Path("delivery-audits")
        folder.mkdir(exist_ok=True)
        path = folder / (audit["morning"]+".json")
        if not path.exists():
            path.write_text(json.dumps(audit,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
        print("08:00 现场检查",audit)
        if not audit["readable"] and "daily.yml" not in jobs:
            jobs["daily.yml"] = {"date":audit["expected"], "publish_only":True}
    print("香港时间", now.isoformat(), "公开版本", public, "需补跑", list(jobs))
    mark_dispatch(jobs,current,now)


if __name__ == "__main__":
    main()
