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


def readme(text, url):
    # Limit the input and the pattern lengths. Ignore prose, alt text and repo-level licenses.
    urls=[a or b for a,b in re.findall(r"""!\[[^\]\n]{0,150}\]\(\s*([^\s)]{1,550})|<img\b[^>\n]{0,300}?\bsrc=["']([^'"]{1,550})""",text[:90000],re.I)]
    return shortlist(url,urls[:40])
