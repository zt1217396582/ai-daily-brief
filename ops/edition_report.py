"""Produce the operator-facing quality and usage summary from a saved edition."""
import argparse
import json
from pathlib import Path

PHASES = {"discovery": "中英文检索", "focused_search": "定向核查", "selection": "判断与聚类",
          "followup_check": "与旧刊核对本次进展", "summary": "逐篇摘要"}
TOKEN_DETAILS = {"cached_input": "缓存命中的输入", "cache_write_input": "写入缓存的输入", "reasoning_output": "推理输出"}


def format_usage(row, key):
    value = row.get(key)
    if not isinstance(value, int):
        return "未记录"
    missing = row.get("responses_without_usage", 0)
    if key in ("input_tokens", "output_tokens") and missing:
        return "未返回" if missing == row.get("requests") else f"至少 {value:,}"
    return f"{value:,}"


def report(edition):
    lines = [f"### {edition['date']} 刊 · 来源与 API 用量", "",
             f"最终刊发 {len(edition['stories'])} 条。以下用量累计于这期日报的制作过程。"]
    quality = edition.get("quality", {})
    if quality:
        lines.extend([f"检查 {quality['inspected']} 个地址，取得 {quality['readable_in_window']} 篇日期合格的正文。", "",
                      "| 候选阶段 | 事件数 | 含原始发布 | 有独立报道 | 两种材料齐全 | 至少两个已核实出处 |",
                      "|---|---:|---:|---:|---:|---:|"])
        for field, label in (("before_focused_search", "初筛"), ("after_focused_search", "定向核查后")):
            if field in quality:
                row = quality[field]
                cells = [str(row.get(key, "未记录")) for key in ("events", "primary", "independent", "paired", "cross_sourced")]
                lines.append("| " + " | ".join([label, *cells]) + " |")
        if "publisher_feeds" in quality:
            feeds = quality["publisher_feeds"]
            lines.extend(["", f"发布方 RSS 匹配 {feeds['matched']} 个当日候选，补入 {feeds['additional']} 个地址，"
                          f"共取得 {feeds['readable']} 篇日期合格的原文。暂时无法读取的订阅源有 {len(feeds['unavailable'])} 个。"])
            if feeds.get("cited_checked"):
                lines.append(f"沿订阅源文章引用核查 {feeds['cited_checked']} 个新地址，补入 {feeds['cited_added']} 篇同日正文。")
    for title, usage in (("模型", edition.get("usage")), ("制作阶段", edition.get("usage_by_phase"))):
        if not usage:
            continue
        lines.extend(["", f"| {title} | 请求 | 搜索动作 | 输入 token | 输出 token |", "|---|---:|---:|---:|---:|"])
        for key, row in usage.items():
            cells = [format_usage(row, metric) for metric in ("requests", "searches", "input_tokens", "output_tokens")]
            lines.append("| " + " | ".join([PHASES.get(key, key), *cells]) + " |")
    for model, row in (edition.get("usage") or {}).items():
        if row.get("token_details"):
            lines.extend(["", f"{model} 已返回的 token 明细", ""])
            for key, detail in row["token_details"].items():
                lines.append(f"- {TOKEN_DETAILS.get(key, key)} {detail['tokens']:,}，覆盖 {detail['responses']} 次响应。")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    args = parser.parse_args()
    print(report(json.loads(args.edition.read_text(encoding="utf-8"))))
