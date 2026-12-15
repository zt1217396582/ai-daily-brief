"""Draw the headline printed on a shared issue or article, once during publication."""
import logging
import os
import re
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, PngImagePlugin


@lru_cache
def typeface():
    fonts = [
        (os.environ.get("AI_BRIEF_COVER_FONT", ""), 0),
        ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 2),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
        ("C:/Windows/Fonts/simsun.ttc", 0),
        ("/System/Library/Fonts/Supplemental/Songti.ttc", 0),
    ]
    return next(((path, face) for path, face in fonts if Path(path).is_file()), None)


@lru_cache(maxsize=24)
def font(size):
    path, face = typeface()
    return ImageFont.truetype(path, size, index=face)


def wrap_title(title, face, width):
    """Keep model identifiers together and avoid starting a line with punctuation."""
    lines, line = [], ""
    for word in re.findall(r"[A-Za-z0-9]+(?:[-.+/'’][A-Za-z0-9]+)*|\s+|.", title):
        if word.isspace():
            if line:
                line += " "
            continue
        if line and face.getlength(line + word) > width:
            tail = ""
            if word in "，。？！：；、）》】”’％%」』" or line.rstrip()[-1] in "（《【“‘「『":
                # Move the last character with its punctuation only when it can fit.
                last = re.search(r"[A-Za-z0-9.+/'’-]+$|.$", line.rstrip())
                if last and last.start() and face.getlength(last.group() + word) <= width:
                    tail, line = last.group(), line[:last.start()]
            lines.append(line.rstrip())
            line = tail
        if face.getlength(line + word) <= width:
            line += word
            continue
        for char in word:
            if line and face.getlength(line + char) > width:
                lines.append(line.rstrip())
                line = ""
            line += char
    if line.strip():
        lines.append(line.rstrip())
    return lines


@lru_cache(maxsize=12)
def illustration(theme):
    from .visuals import ART, TOPICS
    if theme not in TOPICS:
        return None
    with Image.open(ART / f"{theme}-576.webp", formats=("WEBP",)) as src:
        if src.width > 576 or src.height > 720 or src.is_animated:
            return None
        return ImageOps.fit(src.convert("RGB"), (500, 396), Image.Resampling.LANCZOS)


def write_cover(folder, relative_path, day, section, headline, artwork=None):
    """The share image uses original artwork only. A broken font or asset cannot stop publication."""
    if not typeface():
        return "share-cover.png"
    try:
        return draw_cover(folder, relative_path, day, section, headline, artwork)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        logging.getLogger(__name__).warning("分享封面回退 %s (%s)", relative_path, type(exc).__name__)
        return "share-cover.png"


def draw_cover(folder, relative_path, day, section, headline, artwork):
    paper, ink, cyan, orange = "#051f3a", "#f5faff", "#79e4e5", "#ff8c55"
    art = illustration((artwork or {}).get("theme"))
    image = Image.new("RGB", (1200, 630), paper)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((59, 45, 107, 93), 11, fill=cyan)
    draw.rectangle((70, 56, 97, 82), fill=paper)
    draw.polygon(((96, 72), (107, 72), (107, 93), (85, 93)), fill=orange)
    draw.text((132, 69), "AI 早报", font=font(40), fill=ink, anchor="lm", stroke_width=1)
    draw.text((1140, 69), day, font=font(31), fill=cyan, anchor="rm")
    draw.line((60, 126, 1140, 126), fill="#3e6881", width=2)
    if art:
        mask = Image.new("L", art.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, art.width-1, art.height-1), 23, fill=255)
        image.paste(art, (649, 162), mask)
    draw.rectangle((60, 176, 69, 202), fill=orange)
    draw.text((87, 189), section, font=font(28), fill=cyan, anchor="lm")
    width = 564 if art else 1060
    for size in (65, 57, 50, 45, 40, 36):
        face = font(size)
        lines = wrap_title(headline, face, width)
        if len(lines) * (size + 14) <= 325:
            break
    height = size + 14
    capacity = 325 // height
    if len(lines) > capacity:
        lines = lines[:capacity]
        last = lines[-1]
        while last and face.getlength(last + "…") > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
    top = 391 - (len(lines) - 1) * height / 2
    for row, line in enumerate(lines):
        draw.text((57, round(top + row * height)), line, font=face, fill=ink, anchor="lm", stroke_width=1)
    draw.line((60, 592, 1140, 592), fill="#30576e", width=2)
    draw.line((60, 592, 146, 592), fill=orange, width=4)
    info = PngImagePlugin.PngInfo()
    info.add_itxt("Title", headline)
    info.add_itxt("Description", f"{day} · {section}")
    target = folder / "share.png"
    image.quantize(method=Image.Quantize.FASTOCTREE).save(target, pnginfo=info)
    version = sha256(target.read_bytes()).hexdigest()[:12]
    return f"{relative_path}share.png?v={version}"
