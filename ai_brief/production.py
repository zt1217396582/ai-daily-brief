"""Render production records from archived editions without making network requests."""
import csv
from datetime import date, datetime, timedelta

from .archive import SOURCE_LABELS
from .feed import PUBLIC_ROOT
from .costs import estimate
from .sources import clean_url
from ops.edition_report import PHASES, TOKEN_DETAILS, format_usage
from ops.punctuality import FIRST_MORNING, HK, morning_records, morning_summary, mornings, verification_trigger

METRICS = {"requests": "模型请求", "searches": "网页搜索动作", "input_tokens": "输入 token", "output_tokens": "输出 token"}
REASONS = {
    "conflicting_product":"产品功能或版本不符", "verified":"共同事实与采写来源已核实", "unverified":"独立采写或日期未确认",
    "different_action":"与原刊并非同一次进展", "quote_unverified":"共同事实或采写引文未匹配",
    "incomplete":"模型结果未完整返回",
    "pdf_unreadable":"PDF 文字无法提取", "pdf_encrypted":"PDF 受访问限制",
    "outside_window":"发布时间不在目标日", "published":"补刊成功", "same_event":"同一事件已合并",
    "summary_rejected":"摘要证据未通过", "same_article":"相同原文已经刊登",
    "conflicting_publication_time": "原文日期与发布元数据不一致",
    "unverified_announcement": "公告标识与网页中的发布记录无法互证",
    "missing_publication_time": "缺少可核对的发布时间", "outside_date": "发布时间不在当期",
    "missing_body": "正文不足", "non_html": "非网页正文", "unavailable": "原文暂时不可读",
    "duplicate_article": "与已读取的文章重复", "not_selected": "未选为当日事件",
    "same_editorial_origin": "同一编辑来源", "unverified_summary_or_body": "摘要或正文未通过核对",
    "summary_ineligible": "代表原文不足以支撑目标日的入选事件",
    "previously_reported": "此前已收录同一进展",
    "followup_development_unverified": "与旧刊比对后，正文缺少可核验本次新进展的原句",
    "research_development_unverified": "研究报道缺少能够核验本次新进展的原句",
    "research_release_undated": "早期研究缺少本次开放或发布的时间依据",
    "summary_quote_unverified": "摘要或影响的引文未通过逐字核对",
    "summary_rate_unverified": "摘要或影响中的百分比、百分点缺少对应原句",
    "revision_cutoff_unverified": "原文跨日修订，无法核实本条进展在目标日结束前已发生",
    "summary_format": "摘要长度或必要字段未达刊发要求",
    "same_declined_summary": "同稿的摘要核对结果已复用",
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


def write_source_export(path, editions, index):
    by_path = {row["story_href"]: row.get("materials", {}) for row in index}
    labels = {**SOURCE_LABELS, "unknown": "类型未核实", "primary": "原始材料"}

    def text_cell(value):
        # Spreadsheet applications can interpret leading formula markers in a publisher's title.
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

    with path.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["新闻日期", "报道标题", "报道固定链接", "链接出处", "现核实的材料类型", "材料标题", "材料网址", "发布方中文版本网址"])
        for edition in editions:
            for story in edition["stories"]:
                kinds = {item["href"]: kind for kind, first in by_path[story["share_path"]].items()
                         for item in [first, *first.get("more", [])]}
                translations = {item["href"]: item["chinese_href"] for first in by_path[story["share_path"]].values()
                                for item in [first, *first.get("more", [])] if item.get("chinese_href")}
                refs = [story["source"], *story.get("sources", [])]
                original = [ref for ref in refs if not ref.get("added_at")]
                checked = [ref for ref in refs if ref.get("added_at")]
                checked.extend((story.get("correction") or {}).get("sources", []))
                seen = set()
                for stage, refs in (("原刊所附", original), ("刊后补入", checked)):
                    for ref in refs:
                        url = clean_url(ref.get("url"), keep_fragment=True)
                        if not url or url in seen:
                            continue
                        seen.add(url)
                        kind = kinds.get(url) or ref.get("kind")
                        writer.writerow([edition["date"], text_cell(story["title"]), PUBLIC_ROOT + story["share_path"],
                                         stage, labels.get(kind, "类型未核实"), text_cell(ref.get("title") or ""), url, translations.get(url, "")])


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
    included = [{kind for kind, first_ref in item.items()
                 if any(ref.get("added") is False for ref in [first_ref, *first_ref.get("more", [])])} for item in kinds]

    def coverage(groups):
        return {"primary": sum("primary" in item for item in groups),
                "independent": sum("independent" in item for item in groups),
                "paired": sum("primary" in item and "independent" in item for item in groups)}

    return {"start": first, "end": last, "issues": len(rows), "stories": len(stories),
            "measured": len(measured), "total": totals(measured), "included": coverage(included), **coverage(kinds)}


def write_reports(env, output, editions, receipts, index, *, now=None):
    env.filters["usage_value"] = format_usage
    env.filters["rejection_label"] = rejection_label
    env.filters["elapsed"] = elapsed
    env.filters["verification_trigger"] = verification_trigger
    template = env.get_template("production.html")
    report_dir = output / "reports"
    report_dir.mkdir(exist_ok=True)
    write_usage_export(report_dir / "usage.csv", editions)
    write_source_export(report_dir / "sources.csv", editions, index)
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
                            "recorded": recorded, "has_usage": bool(models), "receipt": receipt, "cost": estimate(models)})
        if not recorded:
            continue
        folder = output / "issues" / edition["date"] / "report"
        folder.mkdir(parents=True, exist_ok=True)
        rejections = sorted(quality.get("rejection_counts", {}).items(), key=lambda r: (-r[1], r[0]))
        addresses = {}
        for url, reason in (quality.get("rejections") or {}).items():
            if reason not in {"invalid_url", "nonpublic_host"} and (href := clean_url(url, keep_fragment=True)):
                addresses.setdefault(reason, []).append(href)
        page = template.render(base="../../../", issue=edition, models=models, cost=estimate(models), quality=quality, receipt=receipt, metrics=METRICS,
                               phase_names=PHASES, detail_names=TOKEN_DETAILS,
                               total=summary, reasons=[(rejection_label(key), value, addresses.get(key, [])) for key, value in rejections])
        (folder / "index.html").write_text(page, encoding="utf-8")
    week = [row for row in history if row["date"] >= start]
    from .coverage_search import performance
    env.globals["publisher_yield"] = performance([e for e in editions if e["date"]>=start])
    from .evidence import coverage
    local = (now or datetime.now(HK)).astimezone(HK)
    current = [e for e in editions if e["date"]>=start and not e.get("provisional")]
    env.globals["multiple"] = coverage(current,receipts,local)
    from .evidence import distinct,refs_for
    env.globals["multi_stories"] = [(issue["date"],s) for issue in current for s in issue["stories"]
                                     if distinct(refs_for(s))>=2 and isinstance(s.get("count"),int)]
    periods = [period_summary(start, latest.isoformat(), history, index),
               period_summary(previous_start, (latest - timedelta(days=7)).isoformat(), history, index)]
    records = morning_records(mornings(local), receipts.values(), local)
    page = template.render(base="../", week=week, start=start, end=editions[0]["date"], archive_size=len(editions),
                           first_morning=FIRST_MORNING, mornings=records, morning_summary=morning_summary(records),
                           morning_slot=f"{local.date()}-{'due' if local.hour >= 8 else 'pending'}",
                           measured=periods[0]["measured"], metrics=METRICS, total=periods[0]["total"], periods=periods)
    (report_dir / "index.html").write_text(page, encoding="utf-8")
