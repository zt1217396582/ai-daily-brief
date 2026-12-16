"""Build the magazine's checked-in responsive WebP assets from approved local inputs."""
import argparse
from hashlib import sha256
import json
import httpx
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
import re
import warnings

from PIL import Image, ImageOps

ART = Path(__file__).resolve().parents[1]/"ai_brief"/"art"
SIZES = ((288, 15_000), (576, 44_000), (1080, 190_000))


def prepare(key, path, dest=ART):
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,60}", key):
        raise ValueError("invalid image key")
    data = path if isinstance(path,bytes) else Path(path).read_bytes()
    if len(data)>12_000_000:
        raise ValueError("oversize input")
    with warnings.catch_warnings(), Image.open(BytesIO(data),formats=("PNG","JPEG","WEBP")) as raw:
        warnings.simplefilter("error",Image.DecompressionBombWarning)
        w,h = raw.size
        if w*h>20_000_000 or min(w,h)<240 or w<480 or not .8<=w/h<=4.2 or raw.is_animated:
            raise ValueError("not a suitable still")
        # Re-encode pixels only. No EXIF, ICC, comments, scripts or remote references.
        src = ImageOps.exif_transpose(raw).convert("RGBA")
        canvas = Image.new("RGB",src.size,"#061e37")
        canvas.paste(src,mask=src.getchannel("A"))
    parts=[]
    for width,limit in SIZES:
        size=min(width,canvas.width)
        pic=canvas.resize((size,round(canvas.height*size/canvas.width)),Image.Resampling.LANCZOS)
        for q in (87,80,73,64,54,44,34,24):
            buf=BytesIO()
            pic.save(buf,"WEBP",quality=q,method=6)
            if buf.tell() <= limit:
                parts.append((dest/f"{key}-{width}.webp",buf.getvalue()))
                break
        else:
            raise ValueError("cannot meet image budget")
    dest.mkdir(exist_ok=True,parents=True)
    for path,data in parts:
        path.write_bytes(data)
    return [len(b) for _,b in parts]


def fetch_approved(row):
    # Only an editorially approved, pinned image can be fetched. Daily rendering is offline.
    if not all(row.get(f) for f in ("author","basis","rights","license","checked","sha256")):
        raise ValueError("missing permission record")
    if not row["asset"].startswith(("https://raw.githubusercontent.com/","https://docs.godotengine.org/",
                                     "https://huggingface.co/datasets/huggingface/documentation-images/resolve/")):
        raise ValueError("unsupported origin")
    address=row["asset"]
    if urlsplit(address).netloc=="huggingface.co":
        head=httpx.head(address,timeout=12,follow_redirects=False)
        if head.is_redirect:
            address=head.headers["Location"]
            dest=urlsplit(address)
            if dest.scheme!="https" or not dest.netloc.endswith(".cdn.hf.co") or dest.username is not None:
                raise ValueError("unexpected image redirect")
    with httpx.stream("GET",address,timeout=12,follow_redirects=False) as response:
        response.raise_for_status()
        if response.headers.get("Content-Type","").split(";")[0] not in ("image/png","image/jpeg","image/webp"):
            raise ValueError("unexpected image type")
        data=bytearray()
        for chunk in response.iter_bytes(chunk_size=65536):
            data.extend(chunk)
            if len(data)>12_000_000:
                raise ValueError("oversize input")
    if sha256(data).hexdigest()!=row["sha256"]:
        raise ValueError("upstream image changed, re-check attribution")
    return bytes(data)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved",action="store_true",help="Refresh reviewed source images")
    parser.add_argument("inputs",nargs="*",metavar="KEY=FILE")
    args=parser.parse_args()
    if args.approved:
        manifest=ART/"approved.json"
        rows=json.loads(manifest.read_text(encoding="utf8"))
        for record in rows:
            if record.get("capture"):
                # Manually reviewed README captures are not downloadable raster originals.
                continue
            key=record["id"]
            print(key,prepare(key,fetch_approved(record)))
            record["files"]={str(w):sha256((ART/f"{key}-{w}.webp").read_bytes()).hexdigest() for w,_ in SIZES}
        manifest.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    for spec in args.inputs:
        name,source=spec.split("=",1)
        print(name,prepare(name,source))
