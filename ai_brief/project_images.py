"""Choose one real project preview, without fetching external images at build time."""
import json
from pathlib import Path
import re

from .visual_candidates import _ATTACHMENT, _DECOR, _DIAGRAM, _SCREEN

INDEX = Path(__file__).with_name("art") / "project-photos.json"
_RASTER = re.compile(r"https://[a-z0-9.-]+\.[a-z]{2,}/[\w!./+~-]+\.(?:png|jpe?g|webp|avif)", re.I)


def load_index():
    try:
        rows = json.loads(INDEX.read_text(encoding="utf8"))
        return rows if isinstance(rows, dict) else {}
    except (ValueError, OSError):
        return {}


def preview(card, index):
    repo = card.get("name", "")
    if not isinstance(repo, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or ".." in repo:
        return None
    row = index.get(str(card["id"]))
    # Only this checked-in, repository-bound index may select an off-GitHub origin.
    if (isinstance(row, dict) and row.get("repo") == repo
            and all(isinstance(row.get(k), str) and row[k] for k in ("url","alt","caption","credit","source"))
            and row["source"].startswith("https://") and ".." not in row["url"]
            and (_RASTER.fullmatch(row["url"]) or _ATTACHMENT.fullmatch(row["url"])
                 or re.fullmatch(r"https://raw\.githubusercontent\.com/" + re.escape(repo) +
                                 r"/[\w./-]+\.svg", row["url"]))):
        return dict(row, preview=row["url"], layout="regular")

    origin = f"https://github.com/{repo}"
    readme = card.get("readme") or ""
    if not isinstance(readme, str) or not readme.startswith(origin + "/blob/"):
        return None
    candidates = card.get("visual_candidates")
    for candidate in candidates if isinstance(candidates, list) else ():
        if not isinstance(candidate, dict):
            continue
        url = candidate.get("url")
        if not isinstance(url, str) or ".." in url or _DECOR.search(url):
            continue
        # Never elevate an unreviewed third-party host, SVG, signed link or other
        # repository to an automatic preview, even if its alt text says "screenshot".
        if not (_ATTACHMENT.fullmatch(url) or
                (url.startswith(f"https://raw.githubusercontent.com/{repo}/") and _RASTER.fullmatch(url))):
            continue
        filename = url.rsplit("/", 1)[-1]
        if candidate.get("role") == "preview" or _SCREEN.search(filename):
            caption = "项目预览"
        elif candidate.get("role") == "diagram" or _DIAGRAM.search(filename):
            caption = "项目示意图"
        else:
            continue
        return dict(url=url, preview=url, source=readme, credit="README", caption=caption,
                    alt=f"{repo} · README {caption}", layout="regular")
    return None
