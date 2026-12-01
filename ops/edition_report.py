"""Produce the operator-facing quality and usage summary from a saved edition."""
import argparse
import json
from pathlib import Path

PHASES = {"discovery": "中英文检索", "focused_search": "定向核查", "selection": "判断与聚类", "summary": "逐篇摘要"}


def report(edition):
    lines = [f"### {edition['date']} 刊 · 来源与 API 用量", "",
             f"最终刊发 {len(edition['stories'])} 条。以下用量累计于这期日报的制作过程。"]
    quality = edition.get("quality", {})
    if quality:
        lines.extend([f"检查 {quality['inspected']} 个地址，取得 {quality['readable_in_window']} 篇日期合格的正文。", "",
                      "| 候选阶段 | 事件数 | 含原始发布 | 至少两个已核实出处 |", "|---|---:|---:|---:|"])
        for field, label in (("before_focused_search", "初筛"), ("after_focused_search", "定向核查后")):
            if field in quality:
                row = quality[field]
                lines.append(f"| {label} | {row['events']} | {row['primary']} | {row['cross_sourced']} |")
        if "publisher_feeds" in quality:
            feeds = quality["publisher_feeds"]
            lines.extend(["", f"发布方 RSS 匹配 {feeds['matched']} 个当日候选，补入 {feeds['additional']} 个地址，"
                          f"共取得 {feeds['readable']} 篇日期合格的原文。暂时无法读取的订阅源有 {len(feeds['unavailable'])} 个。"])
    for title, usage in (("模型", edition.get("usage")), ("制作阶段", edition.get("usage_by_phase"))):
        if not usage:
            continue
        lines.extend(["", f"| {title} | 请求 | 搜索动作 | 输入 token | 输出 token |", "|---|---:|---:|---:|---:|"])
        for key, row in usage.items():
            lines.append(f"| {PHASES.get(key, key)} | {row['requests']} | {row['searches']} | "
                         f"{row['input_tokens']:,} | {row['output_tokens']:,} |")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    args = parser.parse_args()
    print(report(json.loads(args.edition.read_text(encoding="utf-8"))))
