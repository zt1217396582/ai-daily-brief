"""Render production records from archived editions without making network requests."""
import csv
from datetime import date, datetime, timedelta

from ops.edition_report import PHASES, TOKEN_DETAILS, format_usage
from ops.punctuality import FIRST_MORNING, HK, morning_records, morning_summary, mornings

METRICS = {"requests": "模型请求", "searches": "网页搜索动作", "input_tokens": "输入 token", "output_tokens": "输出 token"}
REASONS = {
    "conflicting_publication_time": "原文日期与发布元数据不一致",
    "unverified_announcement": "公告标识与网页中的发布记录无法互证",
    "missing_publication_time": "缺少可核对的发布时间", "outside_date": "发布时间不在当期",
    "missing_body": "正文不足", "non_html": "非网页正文", "unavailable": "原文暂时不可读",
    "duplicate_article": "与已读取的文章重复", "not_selected": "未选为当日事件",
    "same_editorial_origin": "同一编辑来源", "unverified_summary_or_body": "摘要或正文未通过核对",
    "invalid_url": "地址无效", "nonpublic_host": "地址未解析为公共网络", "redirect_limit": "跳转次数超限",
    "size_limit": "原文超过读取上限"
}


def totals(records):
    records = list(records)
    result = {key: sum(row[key] for row in records) if records and all(isinstance(row.get(key), int) for row in records)
              else None for key in METRICS}
    missing = sum(row.get("responses_without_usage", 0) for row in records)
    if missing:
        result["responses_without_usage"] = missing
    return result


def rejection_label(reason):
    if reason.startswith("http_") and reason[5:].isdigit():
        return "原站返回 HTTP " + reason[5:]
    return REASONS.get(reason, reason)


def write_usage_export(path, editions):
    with path.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        columns = ["新闻日期", "早报生成时间（香港）", "响应创建日（UTC）", "模型", "模型响应数", "网页搜索动作",
                   "已记录输入 token", "已记录输出 token", "已知未返回 token 用量的响应数"]
        for label in TOKEN_DETAILS.values():
            columns.extend([label + " token", label + "的明细响应数"])
        writer.writerow(columns)
        for edition in editions:
            groups = edition.get("usage_by_utc_day") or {"undated": edition.get("usage", {})}
            for day, models in sorted(groups.items()):
                for model, row in sorted(models.items()):
                    missing = row.get("responses_without_usage", 0 if day != "undated" else None)
                    empty = missing is not None and missing == row.get("requests")
                    values = [edition["date"], edition["updated"], "" if day == "undated" else day, model,
                              row.get("requests"), row.get("searches"), None if empty else row.get("input_tokens"),
                              None if empty else row.get("output_tokens"), missing]
                    for key in TOKEN_DETAILS:
                        detail = row.get("token_details", {}).get(key, {})
                        values.extend([detail.get("tokens"), detail.get("responses")])
                    writer.writerow(values)


def elapsed(start, end):
    if not start or not end:
        return ""
    seconds = int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())
    if seconds < 0:
        return ""
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return (f"{hours} 小时 " if hours else "") + (f"{minutes} 分 " if minutes else "") + f"{seconds} 秒"


def period_summary(first, last, history, index):
    rows = [row for row in history if first <= row["date"] <= last]
    stories = [row for row in index if first <= row["date"] <= last]
    measured = [row["total"] for row in rows if row["has_usage"]]
    kinds = [row.get("materials", {}) for row in stories]
    return {"start": first, "end": last, "issues": len(rows), "stories": len(stories),
            "measured": len(measured), "total": totals(measured),
            "primary": sum("primary" in item for item in kinds),
            "independent": sum("independent" in item for item in kinds),
            "paired": sum("primary" in item and "independent" in item for item in kinds)}


def write_reports(env, output, editions, receipts, index, *, now=None):
    env.filters["usage_value"] = format_usage
    env.filters["elapsed"] = elapsed
    template = env.get_template("production.html")
    report_dir = output / "reports"
    report_dir.mkdir(exist_ok=True)
    write_usage_export(report_dir / "usage.csv", editions)
    latest = date.fromisoformat(editions[0]["date"])
    start = (latest - timedelta(days=6)).isoformat()
    previous_start = (latest - timedelta(days=13)).isoformat()
    history = []
    for edition in editions:
        models = edition.get("usage") or {}
        quality = edition.get("quality") or {}
        receipt = receipts.get(edition["date"])
        recorded = bool(models or quality or receipt)
        summary = totals(models.values())
        if edition["date"] >= previous_start:
            history.append({"date": edition["date"], "count": len(edition["stories"]), "total": summary,
                            "recorded": recorded, "has_usage": bool(models), "receipt": receipt})
        if not recorded:
            continue
        folder = output / "issues" / edition["date"] / "report"
        folder.mkdir(parents=True, exist_ok=True)
        rejections = sorted(quality.get("rejection_counts", {}).items(), key=lambda r: (-r[1], r[0]))
        page = template.render(base="../../../", issue=edition, models=models, quality=quality, receipt=receipt, metrics=METRICS,
                               phase_names=PHASES, detail_names=TOKEN_DETAILS,
                               total=summary, reasons=[(rejection_label(key), value) for key, value in rejections])
        (folder / "index.html").write_text(page, encoding="utf-8")
    week = [row for row in history if row["date"] >= start]
    periods = [period_summary(start, latest.isoformat(), history, index),
               period_summary(previous_start, (latest - timedelta(days=7)).isoformat(), history, index)]
    local = (now or datetime.now(HK)).astimezone(HK)
    records = morning_records(mornings(local), receipts.values(), local)
    page = template.render(base="../", week=week, start=start, end=editions[0]["date"], archive_size=len(editions),
                           first_morning=FIRST_MORNING, mornings=records, morning_summary=morning_summary(records),
                           morning_slot=f"{local.date()}-{'due' if local.hour >= 8 else 'pending'}",
                           measured=periods[0]["measured"], metrics=METRICS, total=periods[0]["total"], periods=periods)
    (report_dir / "index.html").write_text(page, encoding="utf-8")
