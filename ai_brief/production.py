"""Render production records from archived editions without making network requests."""
from datetime import date, datetime, timedelta

from ops.punctuality import FIRST_MORNING

METRICS = {"requests": "模型请求", "searches": "网页搜索动作", "input_tokens": "输入 token", "output_tokens": "输出 token"}
REASONS = {
    "missing_publication_time": "缺少可核对的发布时间", "outside_date": "发布时间不在当期",
    "missing_body": "正文不足", "non_html": "非网页正文", "unavailable": "原文暂时不可读",
    "duplicate_article": "与已读取的文章重复", "not_selected": "未选为当日事件",
    "same_editorial_origin": "同一编辑来源", "unverified_summary_or_body": "摘要或正文未通过核对",
    "invalid_url": "地址无效", "nonpublic_host": "地址未解析为公共网络", "redirect_limit": "跳转次数超限",
    "size_limit": "原文超过读取上限"
}


def totals(records):
    records = list(records)
    return {key: sum(row[key] for row in records) if records and all(isinstance(row.get(key), int) for row in records)
            else None for key in METRICS}


def rejection_label(reason):
    if reason.startswith("http_") and reason[5:].isdigit():
        return "原站返回 HTTP " + reason[5:]
    return REASONS.get(reason, reason)


def write_reports(env, output, editions, receipts):
    template = env.get_template("production.html")
    report_dir = output / "reports"
    report_dir.mkdir(exist_ok=True)
    latest = date.fromisoformat(editions[0]["date"])
    start = (latest - timedelta(days=6)).isoformat()
    week = []
    for edition in editions:
        models = edition.get("usage") or {}
        quality = edition.get("quality") or {}
        receipt = receipts.get(edition["date"])
        recorded = bool(models or quality or receipt)
        summary = totals(models.values())
        if edition["date"] >= start:
            week.append({"date": edition["date"], "count": len(edition["stories"]), "total": summary,
                           "recorded": recorded, "has_usage": bool(models), "receipt": receipt})
        if not recorded:
            continue
        folder = output / "issues" / edition["date"] / "report"
        folder.mkdir(parents=True, exist_ok=True)
        rejections = sorted(quality.get("rejection_counts", {}).items(), key=lambda r: (-r[1], r[0]))
        page = template.render(base="../../../", issue=edition, models=models, quality=quality, receipt=receipt, metrics=METRICS,
                               total=summary, reasons=[(rejection_label(key), value) for key, value in rejections])
        (folder / "index.html").write_text(page, encoding="utf-8")
    measured = [row["total"] for row in week if row["has_usage"]]
    first_day = FIRST_MORNING - timedelta(days=1)
    observed = [receipt for day, receipt in receipts.items() if max(start, first_day.isoformat()) <= day <= latest.isoformat()]
    in_window = max(0, (latest - max(date.fromisoformat(start), first_day)).days + 1)
    early = sum(datetime.fromisoformat(r["verified_public"]) < datetime.fromisoformat(r["deadline"]) for r in observed)
    page = template.render(base="../", week=week, start=start, end=editions[0]["date"],
                           first_morning=FIRST_MORNING, in_window=in_window, observed=len(observed), early=early,
                           measured=len(measured), metrics=METRICS, total=totals(measured))
    (report_dir / "index.html").write_text(page, encoding="utf-8")
