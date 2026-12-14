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
SLOTS = tuple(sorted(COLLECT_SLOTS + NEWS_SLOTS)) if OBSERVE else (time(6), time(7, 15))
# The public repository has matching pre-configured environment wait timers (minutes).
TIMERS = (1363, 360, 73, 10, 1)
WORKFLOW = "observe-clock.yml" if OBSERVE else "morning.yml"
PUBLIC = "https://zt1217396582.github.io/ai-daily-brief/"


def next_check(now):
    local = now.astimezone(HK)
    for slot in SLOTS:
        candidate = datetime.combine(local.date(), slot, HK)
        if candidate > local:
            return candidate
    return datetime.combine(local.date() + timedelta(days=1), SLOTS[0], HK)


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


def main():
    now = datetime.now(HK)
    if os.environ.get("ENSURE") == "true":
        arm(now, next_check(now))
        return
    raw = os.environ.get("TARGET")
    if raw:
        target = datetime.fromisoformat(raw).astimezone(HK)
        if target.time() not in SLOTS or target > now + timedelta(days=1):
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
    arm(now, next_check(now))
    if OBSERVE:
        # The observation job deduplicates by its actual start slot, including delayed cron runs.
        for workflow, inputs in editorial_jobs(target if raw else None, now).items():
            dispatch(workflow,inputs)
        return
    try:
        with urlopen(PUBLIC + "latest.json?check=" + str(int(now.timestamp())), timeout=15) as response:
            public = json.load(response)
    except (URLError, ValueError, OSError):
        public = {}
    jobs = checks(now.date(), public, Path("."))
    print("香港时间", now.isoformat(), "公开版本", public, "需补跑", list(jobs))
    for workflow, inputs in jobs.items():
        dispatch(workflow, inputs)


if __name__ == "__main__":
    main()
