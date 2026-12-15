"""Check a local Pages build. Run separately from daily publishing so art never blocks an issue."""
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlparse
from xml.etree import ElementTree

from PIL import Image


def check(root):
    root=root.resolve()
    media=root/"media"
    gallery=json.loads((media/"catalog.json").read_text(encoding="utf8"))
    counts=Counter()
    maxima=Counter()
    digests={}
    for file in media.iterdir():
        if file.suffix not in {".webp",".svg"}:
            continue
        data=file.read_bytes()
        digest=sha256(data).hexdigest()
        if not file.stem.endswith("-"+digest[:14]):
            raise ValueError(f"{file}: hash mismatch")
        if file.suffix==".svg":
            for node in ElementTree.fromstring(data).iter():
                if (node.tag.rsplit("}",1)[-1] not in {"svg","rect","path","text","polyline","circle","line","g"}
                        or any(k.startswith("on") or k.endswith("href") or "url(" in v for k,v in node.attrib.items())):
                    raise ValueError(f"{file}: unapproved SVG element or reference")
        else:
            with Image.open(file,formats=("WEBP",)) as pic:
                pic.load()
        counts[file.suffix]+=1
        digests[file]=digest
    for key,v in gallery.items():
        if not v.get("alt") or not v.get("caption") or not v.get("rights"):
            raise ValueError(f"{key}: incomplete visual metadata")
        if v["kind"]!="illustration" and not v["source"].startswith("https://"):
            raise ValueError(f"{key}: missing credit")
        for role,cap in (("thumb",60000),("medium",60000),("path",200000)):
            path=root/v[role]
            if path not in digests or path.stat().st_size>cap:
                raise ValueError(f"{key}: bad local {role} asset")
            maxima[role]=max(maxima[role],path.stat().st_size)

    class Assets(HTMLParser):
        def handle_starttag(self,tag,attrs):
            row=dict(attrs)
            if tag=="meta" and row.get("property","").startswith("og:"):
                self.props[row["property"]]=row["content"]
            if tag!="img":
                return
            if self.page.name.startswith("ai-brief-") or not {"alt","width","height","src"}<=row.keys():
                raise ValueError(f"{self.page}: image in offline edition or missing dimensions/alt")
            for src in [row["src"]]+[s.split()[0] for s in row.get("srcset","").split(",") if s.strip()]:
                path=(self.page.parent/src).resolve()
                if not path.is_relative_to(root) or not path.is_file() or urlparse(src).scheme:
                    raise ValueError(f"{self.page}: bad image {src}")
                counts["references"]+=1

    for html in root.rglob("*.html"):
        counts["pages"]+=1
        parsed=Assets()
        parsed.page=html
        parsed.props={}
        parsed.feed(html.read_text(encoding="utf8"))
        meta=parsed.props
        if "og:image" not in meta:
            continue
        og=urlparse(meta["og:image"])
        address=og.path.removeprefix("/ai-daily-brief/")
        if not re.fullmatch(r"[\w./-]+\.png",address) or not (root/address).resolve().is_relative_to(root):
            raise ValueError(f"{html}: bad share path")
        file=root/address
        with Image.open(file,formats=("PNG",)) as cover:
            if cover.size!=(1200,630):
                raise ValueError(f"{file}: wrong dimensions")
            if file.name=="share.png":
                digest=sha256(file.read_bytes()).hexdigest()
                if "v="+digest[:12]!=og.query or cover.info["Title"] not in meta["og:image:alt"]:
                    raise ValueError(f"{html}: wrong share headline or cache key")
                counts["illustrated_shares"]+=1
            maxima["share"]=max(maxima["share"],file.stat().st_size)
    print(dict(counts),"largest bytes",dict(maxima))


if __name__=="__main__":
    check(Path("dist"))
