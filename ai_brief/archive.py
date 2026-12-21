"""Build portable story URLs and an offline index from already published editions."""
import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from .research import PAPER_DATES
from .sources import HK, chinese_version, clean_url

SOURCE_LABELS = {"primary": "原始发布", "independent": "独立报道", "syndicated": "转载或综述",
                 "unknown": "来源", "status": "原站状态"}
SOURCE_LANGUAGES = {"zh": "中文", "en": "英文"}
TOPICS = {
    "policy": ("政策与治理", r"法案|法规|治理|标准|禁令|出口(?:许可|管制)|限制向|起诉|监管|决策监督|人类监督|(?:印发|颁布)[^，。]{0,32}(?:方案|规定|条例|办法)"),
    "industry": ("算力与产业", r"芯片|服务器|数据中心|算力|融资|投资|IPO|配售|并购|采购|合资"),
    "research": ("研究与评测", r"评估|评测|证明|基准|论文|研究发现|研究表明|(?:任务|测试集)[^，。；]{0,18}(?:准确率|成功率|召回率)从\s*\d"),
    "open": ("开源与工具", r"开源|开放[^，。；]{0,40}权重|开发工具|SDK|GitHub Actions"),
    "models": ("模型发布", r"发布.{0,24}模型|模型[^，。；]{0,48}上线|正式版|模型权重|Gemini \d|GPT.{0,2}\d|GLM.{0,2}\d|Genie \d"),
    "products": ("产品与应用", ""),
}

ARCHIVE_NOTES = json.loads(Path(__file__).with_name("archive_notes.json").read_text(encoding="utf-8"))
VERIFIED_TIMES = json.loads(Path(__file__).with_name("verified_source_times.json").read_text(encoding="utf-8"))["published"]
REVIEWED_SOURCES = json.loads(Path(__file__).with_name("reviewed_sources.json").read_text(encoding="utf-8"))


def category(title):
    for key, (_, pattern) in TOPICS.items():
        if pattern and re.search(pattern, title, re.IGNORECASE):
            return key
    return "products"


def anchor(url):
    return "item-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def revision_anchor(story_anchor, note):
    stamp = note.get("updated") or note["date"]
    return "revision-" + story_anchor + "-" + hashlib.sha256(stamp.encode("utf-8")).hexdigest()[:12]


def review_time(note):
    stamp = datetime.fromisoformat(note.get("updated") or note["date"])
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=HK)


def review_changes(before, after):
    fields = []
    for key, label in (("headline", "核对标题"), ("text", "核对说明"), ("impact", "核对后的影响"), ("event_date", "事件日期")):
        old, new = before.get(key) or "", after.get(key) or ""
        if old != new:
            fields.append((label, old, new))
    if bool(before.get("clarifies_original")) != bool(after.get("clarifies_original")):
        fields.append(("记录类型", "事实澄清" if before.get("clarifies_original") else "补充材料",
                       "事实澄清" if after.get("clarifies_original") else "补充材料"))

    def sources(note):
        return {url: ref for ref in note.get("sources", []) if (url := clean_url(ref.get("url"), keep_fragment=True))}

    def milestones(note):
        return {(m["date"], m["label"], clean_url(m.get("url"), keep_fragment=True)): m
                for m in note.get("related_dates", [])}

    old, new = sources(before), sources(after)
    materials = []
    for url, ref in new.items():
        if url not in old:
            materials.append(("新增", ref))
        elif (ref.get("kind"), ref.get("title")) != (old[url].get("kind"), old[url].get("title")):
            materials.append(("调整材料说明", ref))
    materials.extend(("移出", ref) for url, ref in old.items() if url not in new)
    past, present = milestones(before), milestones(after)
    dates = [("新增", m) for key, m in present.items() if key not in past]
    dates.extend(("移出", m) for key, m in past.items() if key not in present)
    return {"before": before, "after": after, "fields": fields, "materials": materials, "dates": dates}


def product_names(title, reviewed=()):
    # An unversioned name is eligible only when identified on the earlier story.
    title = unicodedata.normalize("NFKC", title).casefold().replace("‑", "-")
    if reviewed:
        return {name for name in reviewed
                if re.search(r"(?<![a-z0-9-])" + re.escape(name.casefold()) + r"(?![a-z0-9-])", title)}
    title = re.sub(r"(?<=[a-z])[ -]+v(?=\d)", " ", title)
    return set(re.findall(r"[a-z][a-z-]{1,32}[ -]?\d+(?:[.-]\d+)*[a-z]*(?:-[a-z][a-z0-9]*)*", title))


def edition_note(url, day):
    note = ARCHIVE_NOTES.get(url, {})
    return note if note.get("edition_date") == day else {}


def verified_citation_targets():
    return {alias: (url, note["edition_date"]) for url, note in ARCHIVE_NOTES.items()
            for alias in note.get("verified_citation_urls", [])}


def latest_citation(past, aliases, reference):
    clean = clean_url(reference)
    dated = past.get(reference) or past.get(clean)
    if dated:
        return next(reversed(dated.values()))
    original, day = aliases.get(clean, (None, None))
    return past.get(original, {}).get(day)


def source_materials(day, sources, correction):
    """Keep verified reading links in publication order, with the original edition first."""
    materials = {}
    seen = set()
    included = {clean_url(ref["url"], keep_fragment=True) for ref in sources}
    for supplemental, refs in ((False, sources), (True, (correction or {}).get("sources", []))):
        for ref in refs:
            review = REVIEWED_SOURCES.get(ref["url"], {})
            if not supplemental and "review" not in ref and review.get("edition") == day:
                ref["review"] = review
                if review.get("language") in SOURCE_LANGUAGES:
                    ref.setdefault("language", review["language"])
                if review.get("published", "")[:10] == day:
                    ref.setdefault("published", review["published"])
            kind = ref.get("review", {}).get("kind") or ref.get("kind")
            if kind not in ("primary", "independent", "syndicated"):
                continue
            url = clean_url(ref["url"], keep_fragment=True)
            if not url or url in seen:
                continue
            seen.add(url)
            publisher = ref.get("review", {}).get("publisher") or ref.get("credited_publisher") or urlsplit(url).hostname
            label = (ref.get("title") or publisher) if supplemental else publisher
            item = {"href": url, "label": label, "added": bool(ref.get("added_at")) or (supplemental and url not in included)}
            if ref.get("language") in SOURCE_LANGUAGES:
                item["language"] = ref["language"]
            if translation := chinese_version(ref):
                item["chinese_href"] = translation
            if kind in materials:
                materials[kind].setdefault("more", []).append(item)
            else:
                materials[kind] = item
    return materials


def attach_timelines(past):
    linked = {row["href"]: (row, story) for dated in past.values() for row, story in dated.values() if row.get("tracked")}
    unseen = set(linked)
    while unseen:
        pending = [unseen.pop()]
        members = []
        while pending:
            href = pending.pop()
            row, story = linked[href]
            members.append((row, story))
            for other in (*story["previous"], *story["followups"]):
                if other["href"] in unseen:
                    unseen.remove(other["href"])
                    pending.append(other["href"])
        timeline = [{"id": row["timeline_id"], "date": row["date"], "title": row["title"], "path": story["share_path"],
                     "original": row["original"], "previous": story["previous"]}
                    for row, story in sorted(members, key=lambda pair: (pair[0]["date"], pair[0]["href"]))]
        for row, story in members:
            story["timeline"] = timeline
            row["timeline_href"] = story["share_path"] + "#timeline"
            row["timeline_size"] = len(timeline)


# A shared model identifier is context, not proof of a common news event.
MODEL_ID = re.compile(r"(?<![a-z0-9.-])[a-z][a-z0-9.]*\d[a-z0-9.]*-\d+(?:\.\d+)?b-[a-z0-9]+(?:-[a-z0-9]+)*(?![a-z0-9.-])", re.I)


def pair_readings(past):
    models = {}
    for entries in past.values():
        for row, story in entries.values():
            story["other_readings"] = []
            ids = set(MODEL_ID.findall(story["title"].lower()))
            if len(ids) == 1:
                models.setdefault(ids.pop(), []).append((row, story))
    for readings in models.values():
        for row, story in readings:
            source = story["source"]
            for other, peer in reversed(readings):
                ref = peer["source"]
                if {source.get("kind"), ref.get("kind")} != {"independent", "primary"}:
                    continue
                if urlsplit(source["url"]).hostname == urlsplit(ref["url"]).hostname:
                    continue
                story["other_readings"].append({
                    "date": other["date"], "title": peer["title"], "href": other["story_href"],
                    "url": ref["url"], "label": SOURCE_LABELS[ref["kind"]]})
                break


def index_editions(editions):
    """Decorate in-memory stories without modifying the original dated records."""
    index, past = [], {}
    aliases = verified_citation_targets()
    for edition in sorted(editions, key=lambda row: row["date"]):
        day = edition["date"]
        today = {}
        for story in edition["stories"]:
            source = story["source"]
            url = source["url"]
            stamp = VERIFIED_TIMES.get(url)
            if stamp and stamp[:10] == day:
                source.setdefault("published", stamp)
            verified_note = edition_note(url, day)
            if verified_note.get("source_language") in SOURCE_LANGUAGES:
                source.setdefault("language", verified_note["source_language"])
            if verified_note.get("project_links"):
                source.setdefault("project_links", verified_note["project_links"])
            if revised := verified_note.get("updated_after_issue"):
                source.setdefault("updated_after_issue", revised)
            sources = [source, *story.get("sources", [])]
            excerpt = verified_note.get("source_excerpt", {})
            if excerpt:
                story.setdefault("evidence_excerpt", excerpt["text"])
            impact_excerpt = verified_note.get("impact_excerpt")
            if impact_excerpt:
                story.setdefault("impact_evidence_excerpt", impact_excerpt)
            title_fix = verified_note.get("source_title", {})
            if title_fix:
                for ref in sources:
                    if ref["url"] == url and ref.get("title") == title_fix["recorded"]:
                        ref["title"] = title_fix["verified"]
            story["correction"] = verified_note.get("correction")
            story["prior_revisions"] = sorted(verified_note.get("prior_revisions", []), key=review_time, reverse=True)
            story["anchor"] = anchor(url)
            story["share_path"] = f"issues/{day}/{story['anchor']}/"
            story["review_changes"] = {}
            if story["correction"]:
                versions = [story["correction"], *story["prior_revisions"]]
                for current, previous in zip(versions, versions[1:]):
                    changes = review_changes(previous, current)
                    if changes["fields"] or changes["materials"] or changes["dates"]:
                        story["review_changes"][revision_anchor(story["anchor"], current)] = changes
            story["topic"] = category(story.get("original_title", story["title"]))
            correction = story["correction"] or {}
            if correction.get("clarifies_original") and correction.get("headline"):
                story.setdefault("original_title", story["title"])
                story["title"] = correction["headline"]
            timeline_id = f"{day}-{story['anchor']}"
            story["topic_href"] = f"topics/{story['topic']}/{day[:7]}/#{timeline_id}"
            domains = list(dict.fromkeys(urlsplit(ref["url"]).hostname for ref in sources))
            native_titles = dict.fromkeys(ref["title"] for ref in sources if ref.get("title"))
            row = {"title": story["title"], "summary": story["summary"], "date": day,
                   "impact": story.get("impact", ""),
                   "topic": story["topic"], "domain": domains[0], "more_domains": domains[1:],
                   "source_titles": " ".join(native_titles), "timeline_id": timeline_id,
                   "href": f"issues/{day}/#{story['anchor']}", "story_href": story["share_path"], "original": url}
            if story.get("added"):
                row["added"] = story["added"]
            if verified_note.get("former_topic") in TOPICS and verified_note["former_topic"] != story["topic"]:
                row["former_topic"] = verified_note["former_topic"]
            if source.get("project_links"):
                row["project_links"] = source["project_links"]
            if source.get("updated_after_issue"):
                row["updated_after_issue"] = source["updated_after_issue"]
            if story.get("original_title"):
                row["original_title"] = story["original_title"]
            if source.get("language") in SOURCE_LANGUAGES:
                row["language"] = source["language"]
            credits = dict.fromkeys(ref["credited_publisher"] for ref in sources if ref.get("credited_publisher"))
            if credits:
                row["credited_publishers"] = " · ".join(credits)
            if story["correction"]:
                note = story["correction"]
                row["note"] = note["text"]
                if note.get("impact"):
                    row["reviewed_impact"] = note["impact"]
                row["note_checked"] = note.get("updated", note["date"])
                row["note_href"] = f"{story['share_path']}#note-{story['anchor']}"
                row["note_version"] = revision_anchor(story["anchor"], note)
                if note.get("clarifies_original"):
                    row["clarified"] = True
                if note.get("event_date"):
                    row["event_date"] = note["event_date"]
                if note.get("related_dates"):
                    row["related_dates"] = note["related_dates"]
                row["note_sources"] = " · ".join(
                    f'{ref["title"]} ({urlsplit(ref["url"]).hostname})' for ref in note["sources"])
                other_links = [{"kind": ref["kind"], "href": address, "label": ref["title"],
                                "language": ref.get("language"), "added": True}
                               for ref in note["sources"] if ref.get("kind") in ("unknown", "status")
                               and (address := clean_url(ref["url"], keep_fragment=True))]
                if other_links:
                    row["other_review_links"] = other_links
            story["related_dates"] = list(row.get("related_dates", []))
            paper = source.get("research_paper") or {}
            if address := clean_url(paper.get("url"), keep_fragment=True):
                title = paper.get("title") or urlsplit(address).hostname
                row["paper"] = {"href": address, "label": title}
                kind = PAPER_DATES.get(paper.get("date_kind"))
                proof = clean_url(paper.get("date_source"), keep_fragment=True)
                if kind and proof and (stamp := paper.get("period")):
                    row["paper"].update(period=stamp, date_label=kind, date_href=proof)
                if kind and proof and (stamp := paper.get("date")):
                    row["paper"].update(date=stamp, date_label=kind, date_href=proof)
                    event = {"date": stamp, "label": kind + " · " + title, "url": proof}
                    if event not in story["related_dates"]:
                        story["related_dates"].append(event)
                    row["related_dates"] = story["related_dates"]
            materials = source_materials(day, sources, story["correction"])
            if materials:
                story["materials"] = materials
                row["materials"] = materials
            reviewed_names = dict.fromkeys(ref["review"]["publisher"] for ref in sources if ref.get("review", {}).get("publisher"))
            if reviewed_names:
                row["reviewed_publishers"] = " · ".join(reviewed_names)
            story["previous"] = []
            story["followups"] = []
            story.pop("timeline", None)
            cited = list(story.get("references", []))
            checked = verified_note.get("previous")
            if checked:
                cited.insert(0, checked)
            for ref in dict.fromkeys(cited):
                if ref == checked:
                    earlier = past.get(ref, {}).get(verified_note.get("previous_date"))
                else:
                    earlier = latest_citation(past, aliases, ref)
                if not earlier:
                    continue
                old_row, old_story = earlier
                if any(item["href"] == old_row["href"] for item in story["previous"]):
                    continue
                current_title = story.get("original_title", story["title"])
                earlier_title = old_story.get("original_title", old_story["title"])
                old_note = ARCHIVE_NOTES.get(old_row["original"], {})
                reviewed = old_note.get("product_names", []) if old_note.get("edition_date") == old_row["date"] else []
                shared = product_names(current_title, reviewed) & product_names(earlier_title, reviewed)
                if ref == checked or shared:
                    if ref == checked:
                        reason = verified_note.get("previous_reason")
                    elif aliases.get(clean_url(ref)) == (old_row["original"], old_row["date"]):
                        reason = f"已核对后文引用的链接，所述事件与此前 {sorted(shared)[0]} 报道一致。"
                    else:
                        reason = f"后文直接引用此前原文，两篇标题均提到 {sorted(shared)[0]}。"
                    for links, endpoint in ((story["previous"], old_row), (old_story["followups"], row)):
                        links.append({"date": endpoint["date"], "title": endpoint["title"], "href": endpoint["href"],
                                      "original": endpoint["original"], "reason": reason})
                    row["tracked"] = old_row["tracked"] = True
                    if len(story["previous"]) == 2:
                        break
            if story["previous"]:
                row["previous_hrefs"] = [old["href"] for old in story["previous"]]
            today[url] = (row, story)
            index.append(row)
        for url, entry in today.items():
            past.setdefault(url, {})[day] = entry
    attach_timelines(past)
    pair_readings(past)
    return sorted(index, key=lambda row: row["date"], reverse=True)
