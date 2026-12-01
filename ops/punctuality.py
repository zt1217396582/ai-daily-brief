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
    today = now.astimezone(HK).date()
    start = max(first, today - timedelta(days=6))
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


def summary(days, reports, now, repo):
    first = {}
    for report in reports:
        morning = date.fromisoformat(report["issue_date"]) + timedelta(days=1)
        verified = datetime.fromisoformat(report["verified_public"]).astimezone(HK)
        if morning in days and verified <= now and (morning not in first or verified < first[morning][0]):
            first[morning] = (verified, report)
    rows, due, on_time, late, missing = [], 0, 0, 0, 0
    for day in days:
        deadline = datetime.combine(day, time(8), HK)
        reached = now >= deadline
        due += int(reached)
        record = first.get(day)
        if record:
            verified, report = record
            early = verified < deadline
            on_time += int(reached and early)
            late += int(reached and not early)
            run = f"https://github.com/{repo}/actions/runs/{report['run']}"
            stamp = verified.isoformat(sep=" ", timespec="seconds")[:19]
            observation = f"[{stamp}]({run})"
            status = "08:00 前已核验" if early else "08:00 后首次核验"
        else:
            missing += int(reached)
            observation, status = "—", "缺少核验记录" if reached else "等待核验"
        rows.append(f"| {day} | {day - timedelta(days=1)} | {observation} | {status} |")
    lines = ["### 近七个早晨的公开可读时间", ""]
    if not days:
        return "\n".join(lines + [f"新调度从香港时间 {FIRST_MORNING} 开始观测。"])
    return "\n".join(lines + [
        f"已到 08:00 的 {due} 日中，{on_time} 日提前核验，{late} 日首次核验较晚，{missing} 日缺少记录。",
        "每期取公开首页与刊期页都通过核验的最早时间。时间均为香港时间。", "",
        "| 早晨日期 | 新闻日期 | 首次公网核验 | 结果 |", "|---|---|---|---|", *rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "zt1217396582/ai-daily-brief"))
    parser.add_argument("--current", type=Path, help="include a fresh delivery.json still being indexed")
    args = parser.parse_args()
    now = datetime.now(HK)
    days = mornings(now)
    reports = list(published_reports(args.repo, days))
    if args.current:
        reports.append(json.loads(args.current.read_text(encoding="utf-8")))
    print(summary(days, reports, now, args.repo))


if __name__ == "__main__":
    main()
