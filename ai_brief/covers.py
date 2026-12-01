"""Draw the headline printed on a shared issue or article, once during publication."""
import os
import re
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin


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


def write_cover(folder, relative_path, day, section, headline):
    if not typeface():
        return "share-cover.png"
    paper, ink, green, red = "#faf9f5", "#202724", "#1c5548", "#a13d2b"
    image = Image.new("RGB", (1200, 630), paper)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1199, 13), fill=green)
    badge = (70, 58, 119, 107)
    draw.pieslice(badge, 180, 360, fill=red)
    draw.pieslice(badge, 0, 180, fill=green)
    draw.rectangle((70, 81, 119, 84), fill=paper)
    draw.text((137, 84), "AI 早报", font=font(43), fill=ink, anchor="lm")
    draw.text((1128, 84), day, font=font(34), fill=green, anchor="rm")
    draw.line((70, 137, 1130, 137), fill=ink, width=2)
    draw.text((70, 192), section, font=font(31), fill=red, anchor="lm")
    for size in (80, 72, 64, 56, 48):
        face = font(size)
        lines = wrap_title(headline, face, 1054)
        if len(lines) * (size + 14) <= 307:
            break
    height = size + 14
    capacity = 307 // height
    if len(lines) > capacity:
        lines = lines[:capacity]
        last = lines[-1]
        while last and face.getlength(last + "…") > 1054:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
    top = 380 - (len(lines) - 1) * height / 2
    for row, line in enumerate(lines):
        draw.text((70, round(top + row * height)), line, font=face, fill=ink, anchor="lm")
    draw.line((70, 565, 1130, 565), fill=ink, width=2)
    draw.line((70, 571, 1130, 571), fill=ink, width=1)
    info = PngImagePlugin.PngInfo()
    info.add_itxt("Title", headline)
    info.add_itxt("Description", f"{day} · {section}")
    target = folder / "share.png"
    image.save(target, pnginfo=info)
    # A corrected headline gets a fresh crawler cache key while old image URLs still resolve.
    version = sha256((day + "\n" + section + "\n" + headline).encode()).hexdigest()[:12]
    return f"{relative_path}share.png?v={version}"
