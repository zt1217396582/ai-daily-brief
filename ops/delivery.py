"""Calculate the intended edition and verify the HTML actually served by Pages."""
import argparse
import hashlib
import json
import os
import time
from datetime import date, datetime, time as clock, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

HK = timezone(timedelta(hours=8))
SLOTS = {"17 16 * * *": clock(0, 17), "43 21 * * *": clock(5, 43)}
PUBLIC = "https://zt1217396582.github.io/ai-daily-brief/"
SITE_REVISION = "site-revision.txt"


def plan(created, cron, manual_day=None):
    created = created.astimezone(HK)
    scheduled = None
    if cron:
        scheduled = datetime.combine(created.date(), SLOTS[cron], HK)
        if scheduled > created:
            scheduled -= timedelta(days=1)
    day = manual_day or ((scheduled or created).date() - timedelta(days=1))
    if day >= created.date():
        raise ValueError("新闻日期须在任务创建日之前")
    return day, scheduled


def timer_slot(value, day, created):
    if not value:
        return None
    slot = datetime.fromisoformat(value)
    if not slot.tzinfo:
        raise ValueError("计时任务缺少时区")
    slot = slot.astimezone(HK)
    if (slot.time() not in (*SLOTS.values(),clock(6),clock(7,15),clock(7,40),clock(8))
            or slot.date()!=day+timedelta(days=1) or slot>created+timedelta(seconds=60)):
        raise ValueError("计划时刻与刊期或创建时间不符")
    return slot


def planned_archive(requested, emergency, now, root=Path(".")):
    from ops.rescue import stage
    if emergency and requested and requested==now.date()-timedelta(days=1):
        stage(root,requested,now)
    if requested and not emergency:
        return archived_day(root/"editions",requested), False
    complete = archived_day(root/"editions")
    drafts = [p for p in (root/"provisional").glob("????-??-??.json") if p.stem>str(complete)]
    if drafts:
        return date.fromisoformat(max(drafts).stem), True
    return complete, False


def archived_day(folder, requested=None):
    if requested:
        if not (folder / f"{requested}.json").is_file():
            raise ValueError(f"{requested} 尚无已归档刊期，无法仅发布页面")
        return requested
    latest = max(folder.glob("????-??-??.json"), default=None)
    if not latest:
        raise ValueError("仓库暂无可发布的已完成刊期")
    return date.fromisoformat(latest.stem)


def emit(**fields):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        for key, value in fields.items():
            print(f"{key}={value}", file=out)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checkpoint_prefix(day, folder=Path("progress")):
    path = folder / f"{day}.json"
    baseline = digest(path.read_bytes()) if path.exists() else "empty"
    return f"partial-edition-v1-{day}-{baseline}-"


def build_hashes(site, day):
    marker = site / SITE_REVISION
    revision = hashlib.sha256()
    for path in sorted(site.rglob("*"), key=lambda p: p.relative_to(site).as_posix()):
        if path.is_file() and path != marker:
            data = path.read_bytes()
            if path.suffix in (".html", ".css", ".js", ".xml"):
                data = data.replace(b"\r\n", b"\n")
            revision.update(f"{digest(data)}  {path.relative_to(site).as_posix()}\n".encode())
    marker.write_bytes((revision.hexdigest() + "\n").encode())
    return {"": digest((site / "index.html").read_bytes()),
            f"issues/{day}/": digest((site / "issues" / str(day) / "index.html").read_bytes()),
            SITE_REVISION: digest(marker.read_bytes())}


def public_bytes(url):
    with urlopen(Request(url, headers={"User-Agent": "AI-Daily-Brief/delivery"}), timeout=12) as response:
        return response.read(2_000_000)


def accessible(day, hashes, read=public_bytes):
    try:
        for route in ("", f"issues/{day}/", SITE_REVISION):
            expected = hashes.get(route)
            if not expected:
                return False
            if digest(read(f"{PUBLIC}{route}?verify={expected[:16]}")) != expected:
                return False
        return True
    except (URLError, OSError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("plan", "compare", "verify"))
    args = parser.parse_args()
    publish_only = os.getenv("PUBLISH_ONLY") == "true"
    if args.command == "plan":
        requested = date.fromisoformat(os.environ["MANUAL_DAY"]) if os.environ["MANUAL_DAY"] else None
        created = datetime.fromisoformat(os.environ["RUN_CREATED"]).astimezone(HK)
        provisional = False
        requested_before = requested
        if publish_only:
            requested, provisional = planned_archive(requested, os.getenv("EMERGENCY")=="true", created)
        day, slot = plan(created, os.environ["SLOT"], requested)
        if not slot and requested_before==day:
            slot = timer_slot(os.getenv("TIMER_SLOT"),day,created)
        quick = bool(slot and slot.time()>=clock(7,15) and created.hour<8)
        emit(day=day, provisional=str(provisional).lower(), quick=str(quick).lower(), scheduled=slot.isoformat() if slot else "", created=created.isoformat(),
             checkpoint_prefix=checkpoint_prefix(day))
        return
    day = date.fromisoformat(os.environ["ISSUE_DATE"])
    if args.command == "compare":
        hashes = build_hashes(Path("dist"), day)
        already_live = (publish_only or os.environ["SLOT"] in SLOTS) and accessible(day, hashes)
        emit(hashes=json.dumps(hashes), deploy=str(not already_live).lower(),
             site_ready=datetime.now(HK).isoformat(timespec="seconds"))
        return
    hashes = json.loads(os.environ["EXPECTED_HASHES"])
    for attempt in range(12):
        if accessible(day, hashes):
            break
        if attempt == 11:
            raise SystemExit("公开首页、刊期页或站点版本与构建结果尚未一致")
        time.sleep(5)
    now = datetime.now(HK)
    data = {"issue_date": str(day), "scheduled": os.environ["PLANNED"] or None,
            "created": os.environ.get("RUN_CREATED") or None, "site_ready": os.environ.get("SITE_READY") or None,
            "started": os.environ["JOB_STARTED"], "verified_public": now.isoformat(timespec="seconds"),
            "deadline": datetime.combine(day + timedelta(days=1), clock(8), HK).isoformat(),
            "run": os.environ["GITHUB_RUN_ID"], "attempt": int(os.environ.get("GITHUB_RUN_ATTEMPT", "1")),
            "deploy": os.environ["DEPLOYED"] == "true", "publish_only": publish_only,
            "trigger": os.getenv("TRIGGER","manual"), "provisional":os.getenv("PROVISIONAL")=="true"}
    report = json.dumps(data, ensure_ascii=False, indent=2)
    Path("delivery.json").write_text(report, encoding="utf-8")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        print("### 日报上线核验\n\n```json\n" + report + "\n```", file=summary)


if __name__ == "__main__":
    main()
