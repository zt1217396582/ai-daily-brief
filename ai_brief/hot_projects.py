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


def daily_leaders(samples, end, days=7):
    """Replay the public burst board at each day's last sample, by immutable ID."""
    dates = [str(date.fromisoformat(end)-timedelta(days=d)) for d in reversed(range(days))]
    actual = {}
    for day in dates:
        ranked = []
        for key, records in samples.items():
            series = [r for r in records if r["observed"][:10] <= day]
            if not series or series[-1]["observed"][:10] != day:
                continue
            step = daily_step(series)
            if step and step["gain"] >= 100:
                ranked.append((key, series[-1], step))
        for rank, (key, row, step) in enumerate(sorted(ranked, key=lambda t: -t[2]["gain"])[:10], 1):
            first = actual.get(key, {}).get("first", row["observed"])
            actual[key] = dict(id=key, name=row["name"], first=first, end=row["observed"], rank=rank, **step)
    return actual


def intraday_leaders(samples, batches, end, depth=10):
    """Replay each actual batch as it was then, without looking ahead to the close."""
    start = str(date.fromisoformat(end)-timedelta(days=6))
    moments = sorted({b["observed"] for b in batches if start <= b.get("observed", "")[:10] <= end})
    offsets, steps, hits = {}, {}, {}
    for moment in moments:
        ranking = []
        for key, history in samples.items():
            i = offsets.get(key, 0)
            while i < len(history) and history[i]["observed"] <= moment:
                i += 1
            if not i or history[i-1]["observed"][:10] != moment[:10]:
                continue
            if offsets.get(key) != i:
                offsets[key], steps[key] = i, daily_step(history[:i])
            step = steps[key]
            if step and step["gain"] >= 100:
                ranking.append((key, history[i-1], step))
        for rank, (key, row, step) in enumerate(sorted(ranking, key=lambda x:-x[2]["gain"])[:depth],1):
            prev = hits.get(key, {})
            hit = dict(id=key, name=row["name"], first=prev.get("first",moment), last=moment,
                       end=row["observed"], rank=rank, batch=moment, count=prev.get("count",0)+1, **step)
            if prev and (prev["rank"], -prev["gain"]) < (rank, -step["gain"]):
                hit = dict(prev, last=moment, count=hit["count"])
            hits[key] = hit
    return hits


def review_board(samples, editions, end, projects, *, leaders=None):
    """Keep lead-only entries separate from selected projects and checked guides."""
    start = str(date.fromisoformat(end)-timedelta(days=6))
    picks = {c["id"] for e in editions if start<=e["date"]<=end for c in e["cards"]}
    indexed = {p["latest"]["id"]:p for p in projects}
    reasons = {}
    for e in sorted(editions,key=lambda d:d["date"]):
        if start<=e["date"]<=end:
            reasons.update(e.get("discovery",{}).get("outcomes",{}))
    result = []
    for key, item in (daily_leaders(samples,end) if leaders is None else leaders).items():
        item = item.copy()
        record = indexed.get(key)
        latest = samples[key][-1]
        if not REPO.fullmatch(item["name"]):
            continue
        text = next((r["description"] for r in reversed(samples[key])
                     if r.get("description") and r["name"]==item["name"] and r["observed"][:10]<=end), "")
        item["reason"] = reasons.get(key,"尚未进入当期核验队列")
        if key in picks:
            item["status"] = "本周精选"
        elif record:
            item["status"] = "已有指南" if record["day"]>=start else "往期已收录"
        elif (not text or "license (" in text.lower() or UNSUITABLE.search(item["name"]+" "+text) or
              {"side-channel","keylogger"}.intersection(latest.get("topics",[])) or
              not RELEVANT.search(item["name"]+" "+text)):
            item["status"] = "仅热榜 · 未确认上手场景"
        else:
            item.update(status="热榜线索", summary="仓库自述 · "+text[:140], topic=latest.get("topic",""))
        result.append(item)
    return sorted(result,key=lambda x:(x["end"][:10],-x["rank"]),reverse=True)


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
