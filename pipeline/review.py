"""Unified episode QA gate: CFR 24 fps, <=2:55 Shorts cap, -14 LUFS, 0-3s audio, de-slop, YouTube SEO, & Mute Contact Sheet.

Implements RULES.md Section 6:
- Every reported metric comes directly from ffprobe / ffmpeg ebur128 / opening_audio_check.
- Generates a visual Mute Review Contact Sheet (no subtitles required) so horror readability,
  cardstock look, and character articulation can be verified directly by eye.
"""

from __future__ import annotations

import pathlib
import tempfile
from typing import Any

from PIL import Image, ImageDraw

from engine.opening_audio_check import check_opening_audio

from .common import Episode, measure_loudness, probe_duration, probe_video_stream, run_cmd
from .sound import validate_sound_config
from .story_check import check_story
from .youtube_check import check_youtube_packaging

SHORTS_HARD_MAX_SEC = 175.0
LUFS_TARGET = -14.0
LUFS_TOL = 1.0
TP_MAX_DBTP = -1.5


def build_mute_contact_sheet(
    mp4_path: pathlib.Path,
    out_png: pathlib.Path,
    samples: int = 9,
    cols: int = 3,
    thumb_w: int = 420,
) -> pathlib.Path:
    """Extract evenly spaced video frames into a dark contact sheet for mandatory mute visual QA."""
    dur = max(0.2, probe_duration(mp4_path))
    times = [round((dur * (i + 0.5)) / samples, 3) for i in range(samples)]
    with tempfile.TemporaryDirectory(prefix="pchkm_sheet_") as tmp:
        tmp_p = pathlib.Path(tmp)
        imgs: list[tuple[float, Image.Image]] = []
        for idx, ts in enumerate(times):
            fp = tmp_p / f"s_{idx:02d}.png"
            run_cmd(
                ["ffmpeg", "-y", "-ss", f"{ts:.3f}", "-i", str(mp4_path), "-frames:v", "1", str(fp)],
                f"contact frame {idx}",
            )
            im = Image.open(fp).convert("RGB")
            th = int(round(im.height * (thumb_w / im.width)))
            imgs.append((ts, im.resize((thumb_w, th), Image.Resampling.LANCZOS)))

        rows = (len(imgs) + cols - 1) // cols
        cell_w = thumb_w + 16
        cell_h = imgs[0][1].height + 34
        sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (16, 20, 24))
        draw = ImageDraw.Draw(sheet)
        for idx, (ts, im) in enumerate(imgs):
            r, c = divmod(idx, cols)
            ox, oy = c * cell_w + 8, r * cell_h + 24
            sheet.paste(im, (ox, oy))
            draw.text((ox, oy - 18), f"t = {ts:05.2f}s (mute QA)", fill=(224, 214, 184))
        out_png.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_png, optimize=True)
    return out_png


def review_video_file(mp4_path: pathlib.Path, is_short: bool = True) -> dict[str, Any]:
    """Run all deterministic technical checks (CFR 24, duration <= 2:55, LUFS, TP, 0-3s audio) on an MP4."""
    failures: list[str] = []
    vinfo = probe_video_stream(mp4_path)
    dur = probe_duration(mp4_path)
    loud = measure_loudness(mp4_path)
    opening = check_opening_audio(mp4_path)

    if vinfo.get("r_frame_rate") != "24/1" or vinfo.get("avg_frame_rate") != "24/1":
        failures.append(
            f"Video bukan CFR 24 fps: r_frame_rate={vinfo.get('r_frame_rate')}, avg={vinfo.get('avg_frame_rate')}."
        )
    if vinfo.get("pix_fmt") != "yuv420p":
        failures.append(f"pix_fmt bukan yuv420p: {vinfo.get('pix_fmt')}.")
    if is_short and dur > SHORTS_HARD_MAX_SEC:
        failures.append(f"Durasi Short {dur:.2f}s melebihi batas keras {SHORTS_HARD_MAX_SEC:.0f}s (2:55).")
    if abs(loud["lufs"] - LUFS_TARGET) > LUFS_TOL:
        failures.append(f"Loudness {loud['lufs']:.2f} LUFS di luar target -14.0 +/- 1.0 LUFS.")
    if loud["true_peak_dbtp"] > TP_MAX_DBTP:
        failures.append(f"True peak {loud['true_peak_dbtp']:.2f} dBTP melampaui batas <= -1.5 dBTP.")
    if not opening["pass"]:
        failures.extend(opening["reasons"])

    return {
        "file": str(mp4_path),
        "duration_sec": round(dur, 3),
        "video": vinfo,
        "loudness": loud,
        "opening_audio": opening,
        "failures": failures,
        "pass": len(failures) == 0,
    }


def review_episode(
    ep: Episode,
    video_mp4: pathlib.Path | None = None,
    is_short: bool = True,
    make_contact_sheet: bool = True,
) -> dict[str, Any]:
    """Run full pre-release QA across story de-slop, sound contract, YouTube packaging, and rendered MP4."""
    story_rep = check_story(ep)
    yt_rep = check_youtube_packaging(ep)
    sound_errs = validate_sound_config(ep)

    video_rep: dict[str, Any] | None = None
    contact_sheet_path: str | None = None
    if video_mp4 and video_mp4.exists():
        video_rep = review_video_file(video_mp4, is_short=is_short)
        if make_contact_sheet:
            cs_out = ep.output_dir / f"{video_mp4.stem}_mute_contact.png"
            build_mute_contact_sheet(video_mp4, cs_out)
            contact_sheet_path = str(cs_out)

    all_pass = (
        story_rep["verdict"] != "REJECT"
        and yt_rep["pass"]
        and len(sound_errs) == 0
        and (video_rep is None or video_rep["pass"])
    )
    return {
        "episode": f"{ep.slug}/{ep.ep_name}",
        "pass": all_pass,
        "story_check": story_rep,
        "youtube_check": yt_rep,
        "sound_errors": sound_errs,
        "video_check": video_rep,
        "mute_contact_sheet": contact_sheet_path,
    }
