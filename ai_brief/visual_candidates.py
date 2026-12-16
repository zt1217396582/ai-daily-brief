"""Find potential art in material already fetched. A hint never grants permission."""
import re
from urllib.parse import urljoin, urlsplit


def address(base, value):
    # Keep only plain candidate paths. Signed URLs, instructions and third-party metadata
    # stay out of prompts and published HTML. This module never downloads a resource.
    if not isinstance(value, str) or not value or len(value)>550:
        return ""
    try:
        url=urlsplit(urljoin(base,value))
        if (url.scheme!="https" or not url.hostname or not re.fullmatch(r"[\w.-]+\.[a-z]{2,}",url.netloc,re.I)
                or not re.fullmatch(r"[/\w.+%~-]+",url.path)):
            return ""
        return url._replace(fragment="",query="").geturl()
    except ValueError:
        return ""


def shortlist(base, images, license_hint=""):
    records=[]
    found=set()
    for image in images:
        ref=address(base,image)
        if (not ref or ref in found or not ref.lower().endswith((".webp",".jpg",".jpeg",".png"))
                or re.search(r"(shields\.io|badge|avatar|favicon|logo[-_.])",ref,re.I)):
            continue
        found.add(ref)
        row={"url":ref,"review":"pending"}
        if license_hint:
            row["license_hint"]=license_hint
        records.append(row)
        if len(records)==3:
            break
    return {"visual_candidates":records} if records else {}


def article(soup, root, url):
    from .press import detect
    try:
        selections=detect(soup,root,url)
        if selections:
            return {"visual_candidates":selections}
    except (ValueError,TypeError,AttributeError,KeyError):
        return {}
    hint=soup.select_one('link[rel~=license][href],a[rel~=license][href]')
    images=[tag.get("content") for tag in soup.select('meta[property="og:image"],meta[name="twitter:image"]',limit=4)]
    images.extend(img.get("src") for img in root.select('figure img[src],img[src]',limit=12))
    return shortlist(url,images,address(url,hint["href"]) if hint else "")


_PICTURE = re.compile(
    r"""!\[([^\]\n]{0,300})\]\(\s*<?([^\s)>]{1,550})|<img\b([^>]{1,1500})>""", re.I)
_ATTR = re.compile(r"""(?:^|\s)(src|alt)\s*=\s*["']([^"']{1,550})["']""", re.I)
_DECOR = re.compile(
    r"badge|shields[.]io|avatar|favicon|sponsor|donate|star[-_]?history|contribut|"
    r"(?:^|[./_-])(?:logo|icon|banner|lockup|brand|promo|pixel|tracking|qr|button|social)(?:[./_-]|$)", re.I)
_SCREEN = re.compile(
    r"screenshot|screen[-_ ]?shot|dashboard|terminal|playground|mockup|frontend|web[-_ ]?ui|"
    r"preview|showcase|interface|(?:^|[\W_])(?:ui|demo|editor|cli|tui)(?:[\W_]|$)|截图|界面|演示|效果图", re.I)
_DIAGRAM = re.compile(r"architecture|diagram|workflow|pipeline|架构|流程图", re.I)
_ATTACHMENT = re.compile(r"https://github\.com/user-attachments/assets/[a-f0-9-]{36}", re.I)


def readme(text, url):
    """Rank screenshots ahead of decorative art. Never forward arbitrary alt text."""
    url = re.sub(r"^https://github\.com/([^/]+/[^/]+)/blob/", r"https://raw.githubusercontent.com/\1/", url)
    root = re.match(r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/(?:refs/heads/)?[^/]+/", url)
    found = {}
    for match in _PICTURE.finditer(text[:90000]):
        alt, path, tag = match.groups()
        if tag:
            attrs = {k.lower():v for k,v in _ATTR.findall(tag)}
            path, alt = attrs.get("src", ""), attrs.get("alt", "")
        # /img/... in a GitHub README starts at the repo root, not the CDN root.
        if root and path.startswith("/") and not path.startswith("//"):
            path = root[0] + path[1:]
        ref = address(url, path)
        if not ref or ref in found or _DECOR.search(ref):
            continue
        if not ref.lower().endswith((".webp", ".png", ".jpg", ".jpeg", ".avif")) and not _ATTACHMENT.fullmatch(ref):
            continue
        hint = ref.rsplit("/", 1)[-1] + " " + alt
        row = {"url":ref, "review":"pending"}
        if root and _SCREEN.search(hint):
            row["role"] = "preview"
        elif root and _DIAGRAM.search(hint):
            row["role"] = "diagram"
        found[ref] = row
        if len(found) == 40:
            break
    ranked = sorted(found.values(), key=lambda r: {"preview":0, "diagram":1}.get(r.get("role"), 2))
    return {"visual_candidates":ranked[:3]} if ranked else {}
