"""Summarize first public verifications across a rolling week of Hong Kong mornings."""
import argparse
import io
import json
import os
import re
import subprocess
import zipfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

HK = timezone(timedelta(hours=8))
FIRST_MORNING = date(2026, 12, 2)


def mornings(now, first=FIRST_MORNING):
    local = now.astimezone(HK)
    today = local.date()
    last_due = today if local.hour >= 8 else today - timedelta(days=1)
    start = max(first, last_due - timedelta(days=6))
    return [start + timedelta(days=i) for i in range((today - start).days + 1)]


def published_reports(repo, days):
    """Read delivery artifacts only. A Pages upload by itself does not prove public availability."""
    if not days:
        return
    edition_dates = {str(day - timedelta(days=1)) for day in days}
    endpoint = f"repos/{repo}/actions/artifacts"
    listing = subprocess.check_output(["gh", "api", endpoint + "?per_page=100", "--paginate", "--slurp"])
    for page in json.loads(listing):
        for artifact in page["artifacts"]:
            match = re.fullmatch(r"delivery-(\d{4}-\d{2}-\d{2})-\d+", artifact["name"])
            if not match or match[1] not in edition_dates or artifact["expired"]:
                continue
            blob = subprocess.check_output(["gh", "api", f"{endpoint}/{artifact['id']}/zip"])
            with zipfile.ZipFile(io.BytesIO(blob)) as archive:
                data = json.loads(archive.read("delivery.json"))
            if data["issue_date"] == match[1] and str(artifact["workflow_run"]["id"]) == str(data["run"]):
                yield data


def reports_with_records(repo, days, folder):
    missing = []
    for morning in days:
        day = str(morning - timedelta(days=1))
        file = folder / f"{day}.json"
        if file.is_file():
            record = json.loads(file.read_bytes())
            if record["issue_date"] == day:
                yield record
                continue
        missing.append(morning)
    yield from published_reports(repo, missing)


def record_first(report, folder, repo):
    """Recover prior verification artifacts when the durable record is missing."""
    day = date.fromisoformat(report["issue_date"])
    file = folder / f"{day}.json"
    def verified(row):
        return datetime.fromisoformat(row["verified_public"])
    if file.exists():
        if verified(json.loads(file.read_bytes())) <= verified(report):
            return False
    else:
        previous = published_reports(repo, [day + timedelta(days=1)])
        report = min([report, *previous], key=verified)
    folder.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def verification_trigger(report):
    if report.get("scheduled") and report.get("trigger")=="timer":
        slot = datetime.fromisoformat(report["scheduled"]).astimezone(HK).strftime("%H:%M")
        return f"{slot} 独立计时器"
    if report.get("scheduled"):
        slot = datetime.fromisoformat(report["scheduled"]).astimezone(HK).strftime("%H:%M")
        return f"{slot} 定时运行"
    if "scheduled" in report:
        if "publish_only" in report:
            return "手动发布归档" if report["publish_only"] else "手动生成或补跑"
        return "手动运行"
    return ""


def morning_records(days, reports, now):
    first = {}
    for report in reports:
        if report.get("provisional"):
            continue
        morning = date.fromisoformat(report["issue_date"]) + timedelta(days=1)
        verified = datetime.fromisoformat(report["verified_public"]).astimezone(HK)
        if morning in days and verified <= now and (morning not in first or verified < first[morning][0]):
            first[morning] = (verified, report)
    rows = []
    for day in days:
        deadline = datetime.combine(day, time(8), HK)
        reached = now >= deadline
        record = first.get(day)
        if record:
            verified, report = record
            status = "08:00 前已核验" if verified < deadline else "到点或之后首次核验"
        else:
            verified, report = None, {}
            status = "缺少核验记录" if reached else "尚未到 08:00"
        rows.append({"day": day.isoformat(), "issue": (day - timedelta(days=1)).isoformat(),
                     "verified": verified.isoformat() if verified else None, "run": report.get("run"),
                     "trigger": verification_trigger(report), "due": reached, "early": bool(verified and verified < deadline), "status": status})
    return rows


def morning_summary(records):
    due = [row for row in records if row["due"]]
    on_time = sum(row["early"] for row in due)
    missing = sum(not row["verified"] for row in due)
    return f"已到 08:00 的 {len(due)} 日中，{on_time} 日提前核验，{len(due) - on_time - missing} 日首次核验较晚，{missing} 日缺少记录。"


def summary(days, reports, now, repo):
    lines = ["### 近七个早晨的公开可读时间", ""]
    if not days:
        return "\n".join(lines + [f"新调度从香港时间 {FIRST_MORNING} 开始观测。"])
    records = morning_records(days, reports, now)
    rows = []
    for row in records:
        observation = "—"
        if row["verified"]:
            stamp = row["verified"][:19].replace("T", " ")
            observation = f"[{stamp}](https://github.com/{repo}/actions/runs/{row['run']})"
        rows.append(f"| {row['day']} | {row['issue']} | {observation} | {row['trigger'] or '—'} | {row['status']} |")
    return "\n".join(lines + [
        morning_summary(records),
        "每期取公开首页与刊期页都通过核验的最早时间。时间均为香港时间。", "",
        "| 早晨日期 | 新闻日期 | 首次公网核验 | 核验任务 | 结果 |", "|---|---|---|---|---|", *rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "zt1217396582/ai-daily-brief"))
    parser.add_argument("--current", type=Path, help="include a fresh delivery.json still being indexed")
    parser.add_argument("--records", type=Path, help="read archived first verifications before querying Actions artifacts")
    parser.add_argument("--save-first", action="store_true", help="archive the earliest verification of the current edition")
    args = parser.parse_args()
    if args.save_first:
        if not args.current or not args.records:
            parser.error("--save-first requires --current and --records")
        record_first(json.loads(args.current.read_bytes()), args.records, args.repo)
        return
    now = datetime.now(HK)
    days = mornings(now)
    reports = list(reports_with_records(args.repo, days, args.records) if args.records else published_reports(args.repo, days))
    if args.current:
        reports.append(json.loads(args.current.read_text(encoding="utf-8")))
    print(summary(days, reports, now, args.repo))


if __name__ == "__main__":
    main()
