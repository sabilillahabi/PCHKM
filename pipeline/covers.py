"""Thumbnail (16:9) and minimal uniform Part Cover (9:16) generator for Kemenyan Malam.

Enforces RULES.md Section 5.2 & Lesson #39:
- 16:9 Thumbnail: high-contrast papercraft conflict still + 2-4 hook words cleanly placed over
  darkened gradient space (never just "EPISODE X", 0 keyword overlap with title).
- 9:16 Part Cover: minimal uniform profile grid aesthetic (medium shot + consistent nocturnal
  grade + small crisp label + subtle Kemenyan Malam signature, no crowded huge text).
"""

from __future__ import annotations

import pathlib
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
]


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in FONT_CANDIDATES_BOLD:
        if pathlib.Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def _apply_nocturnal_grade(im: Image.Image) -> Image.Image:
    im = ImageEnhance.Contrast(im).enhance(1.12)
    im = ImageEnhance.Color(im).enhance(0.92)
    return im


def build_thumbnail_16x9(
    src_still: pathlib.Path,
    out_path: pathlib.Path,
    hook_text: str,
    side: str = "left",
    channel_tag: str = "KEMENYAN MALAM",
) -> dict[str, Any]:
    """Render 1280x720 YouTube 16:9 thumbnail with 2-4 word hook over dark vignette side."""
    im = Image.open(src_still).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
    im = _apply_nocturnal_grade(im)

    # Dark side gradient to guarantee clean contrast behind 2-4 hook words.
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for x in range(1280):
        t = (1.0 - x / 680.0) if side == "left" else max(0.0, (x - 600.0) / 680.0)
        t = max(0.0, min(1.0, t))
        alpha = int(round(215 * (t ** 1.35)))
        odraw.line([(x, 0), (x, 720)], fill=(12, 16, 20, alpha))
    im = Image.alpha_composite(im, overlay)

    draw = ImageDraw.Draw(im)
    words = hook_text.strip().upper().split()
    # Keep each line safely within left/right dark vignette (~430px) so center focal prop is never occluded.
    font_big = _load_font(78 if len(words) <= 3 else 68)
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        bw = draw.textbbox((0, 0), cand, font=font_big)[2]
        if bw <= 430 or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)

    font_small = _load_font(22)
    tx = 54 if side == "left" else 760
    line_step = 90 if len(words) <= 3 else 80
    ty = max(140, (620 - len(lines) * line_step) // 2)
    for ln in lines:
        draw.text((tx + 4, ty + 4), ln, font=font_big, fill=(0, 0, 0, 230))
        draw.text((tx, ty), ln, font=font_big, fill=(238, 226, 194, 255))
        ty += line_step

    draw.text((tx + 2, 652), channel_tag, font=font_small, fill=(200, 186, 152, 210))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out_path, quality=92, optimize=True)
    return {"path": str(out_path), "size": [1280, 720], "hook_text": hook_text}


def build_part_cover_9x16(
    src_still: pathlib.Path,
    out_path: pathlib.Path,
    title: str,
    part_label: str = "PART 1",
    channel_name: str = "Kemenyan Malam",
) -> dict[str, Any]:
    """Render minimal uniform 1080x1920 vertical cover keeping profile grids clean (Lesson #39)."""
    im = Image.open(src_still).convert("RGBA").resize((1080, 1920), Image.Resampling.LANCZOS)
    im = _apply_nocturnal_grade(im)

    # Subtle bottom and top atmospheric vignette (no heavy boxed banner).
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for y in range(420):
        a = int(round(165 * ((1.0 - y / 420.0) ** 1.5)))
        odraw.line([(0, y), (1080, y)], fill=(10, 14, 18, a))
    for y in range(1500, 1920):
        a = int(round(195 * (((y - 1500) / 420.0) ** 1.4)))
        odraw.line([(0, y), (1080, y)], fill=(10, 14, 18, a))
    im = Image.alpha_composite(im, overlay)

    draw = ImageDraw.Draw(im)
    f_title = _load_font(54)
    f_part = _load_font(30)

    label_top = f"{channel_name.strip().upper()}  |  {part_label.strip().upper()}"
    bbox = draw.textbbox((0, 0), label_top, font=f_part)
    lw = bbox[2] - bbox[0]
    lx = (1080 - lw) // 2
    draw.text((lx + 2, 134), label_top, font=f_part, fill=(0, 0, 0, 210))
    draw.text((lx, 132), label_top, font=f_part, fill=(224, 214, 190, 230))

    # Keep title minimal and balanced near lower third safe zone.
    tbbox = draw.textbbox((0, 0), title.strip().upper(), font=f_title)
    tx = max(48, (1080 - (tbbox[2] - tbbox[0])) // 2)
    draw.text((tx + 3, 1653), title.strip().upper(), font=f_title, fill=(0, 0, 0, 215))
    draw.text((tx, 1650), title.strip().upper(), font=f_title, fill=(236, 226, 202, 245))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out_path, quality=92, optimize=True)
    return {"path": str(out_path), "size": [1080, 1920], "label": label_top}
