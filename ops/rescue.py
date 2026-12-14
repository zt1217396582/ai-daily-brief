"""Prepare a clearly labelled interim issue without a model call or changing the checkpoint."""
import json
from pathlib import Path
from urllib.parse import urlsplit


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def stage(root, day, now):
    name = f"{day}.json"
    target = root/"provisional"/name
    if (root/"editions"/name).exists() or target.exists():
        return
    progress = root/"progress"/name
    state = read(progress) if progress.exists() else {}
    stories, seen = [], set()
    for event in state.get("events", []):
        for url in event.get("candidates",[]):
            story = state.get("summaries",{}).get(url)
            if not story or not all(story.get(k) for k in ("source","title","summary","impact","evidence_excerpt")):
                continue
            source = story["source"]
            if (source.get("published","")[:10]!=str(day) or not source.get("title")
                    or urlsplit(source.get("url","")).scheme not in {"http","https"}
                    or source["url"] in seen):
                continue
            seen.add(source["url"])
            stories.append(dict(story,sources=event.get("sources",[]),count=event.get("confirmed_origins",0)))
            break
        if len(stories)>=15:
            break
    notices = any(row["at"][:10]==str(day) and row["kind"] in {"publication","announcement"}
                  and row["at"]<=now.isoformat() and row["first"]<=now.isoformat()
                  for path in (root/"bulletins").glob("*.json") for row in read(path))
    if not stories and not notices:
        print("暂无符合条件的已核实材料，保留上一期。")
        return
    draft = dict(date=str(day),updated=now.isoformat(timespec="seconds"),stories=stories,
                 usage=state.get("usage",{}),provisional=True)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(draft,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    return target
