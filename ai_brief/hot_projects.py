"""Small, factual pointers for fast projects without a tested guide."""
from datetime import date, timedelta
from .discovery import daily_step
from .dev_sources import REPO, UNSUITABLE, hot_discussion
from .use_cases import RELEVANT


# A dated editorial review, separate from the automated stream and its metrics.
REVIEW = {
    "1183888342": ("stablyai/orca", "集中管理 Codex、Claude Code 等多个编程代理，适合并行开发。", "GitHub 全语言周榜第 15、月榜第 5"),
    "1087192965": ("shanraisshan/claude-code-best-practice", "对照 Claude Code 的工作流、技能与多代理编排案例。", ""),
    "1073224795": ("obra/superpowers", "把需求澄清、规划、测试和代码审查串成编程代理工作流。", ""),
    "1086419061": ("hindsightai/hindsight", "给智能体增加可存储、召回和反思的长期记忆。", ""),
    "1500835946": ("anthropics/rattle", "类 Rust 的实验语言，用契约和证明核对程序行为。作者不建议用于生产。", "HN 807 分 · 451 条评论"),
    "1465013787": ("cleett/amda", "查看作者列出的 AMD 硬件测试范围和 CUDA 兼容边界。", "HN 200 分 · 59 条评论"),
    "1503277210": ("the-shop/mitnc", "许可证提案，适合了解社区讨论，没有可运行的工具。", ""),
}


def peak(records):
    best = None
    for i, row in enumerate(records):
        step = daily_step(records[:i+1])
        if step and abs(step["minutes"]-1440)<=15 and (not best or step["gain"]>best["gain"]):
            best = dict(step, end=row["observed"])
    return best


def brief(samples, editions, end):
    start = str(date.fromisoformat(end)-timedelta(days=6))
    selected = {c["id"] for d in editions if start<=d["date"]<=end for c in d["cards"]}
    notes = REVIEW if start <= "2026-12-21" <= end else {}
    ranks, signals, seen = [], [], set()
    for key, series in samples.items():
        records = [r for r in series if start<=r["observed"][:10]<=end]
        if not records:
            continue
        row = records[-1]
        name = row["name"]
        if not REPO.fullmatch(name) or UNSUITABLE.search(name) or {"side-channel","keylogger"}.intersection(row.get("topics", [])):
            continue
        change = peak(records)
        if change and change["gain"] > 0:
            ranks.append((change["gain"],key,change))
        if key in selected:
            continue
        hn = max((r["discussion"] for r in records if hot_discussion(r) and
                  start<=r["discussion"].get("sampled","")[:10]<=end), default={},key=lambda x:x.get("points",0))
        board = next((r for r in reversed(records) if r.get("global_boards")),None)
        if (hn or board) and (key in notes or RELEVANT.search(name+" "+(row.get("description") or ""))):
            signals.append((key, hn, board))
    result = []
    def add(key, reason):
        if key in seen or key in selected:
            return
        records = samples.get(key, [])
        name, note, fallback = notes.get(key, ("","",""))
        if records:
            name = records[-1]["name"]
        if not name or not reason and not fallback:
            return
        if not note:
            description = next((r["description"] for r in reversed(records) if r.get("description")), "")
            if UNSUITABLE.search(description):
                return
            note = "仓库自述 · "+description[:120] if description else "尚无试用指南，请先查看仓库说明。"
        seen.add(key)
        result.append(dict(id=key,name=name,note=note,reason=reason or fallback,manual=key in notes))
    for key in notes:
        if key not in samples:
            add(key, "")
    for pos,(gain,key,step) in enumerate(sorted(ranks,key=lambda x:(-x[0],x[1])),1):
        if pos>20 and (key not in notes or notes[key][2]):
            continue
        add(key, f"{step['start'][5:16].replace('T',' ')} 至 {step['end'][5:16].replace('T',' ')} · +{gain:,} ⭐")
    for key, hn, board in sorted(signals,key=lambda x:-x[1].get("points",0)):
        if hn:
            add(key, f"{hn['sampled'][5:10]} · HN {hn.get('points',0)} 分 · {hn.get('comments',0)} 条评论")
        elif board:
            period,rank = min(board["global_boards"].items(),key=lambda item:item[1])
            label = {"weekly":"周","daily":"日","monthly":"月"}[period]
            add(key, f"{board['observed'][5:10]} · GitHub 全语言{label}榜第 {rank}")
    return result[:16]
