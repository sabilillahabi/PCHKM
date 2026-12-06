"""Beat timeline builder and SRT/ASS subtitle exporter with automatic Gemini inline tag stripping.

Guarantees:
- All Gemini 3.8 inline vocal tags (<gasp>, <sigh>, <breath>, <short pause>) are stripped
  automatically via strip_inline_tags() so tags NEVER leak into viewer captions.
- Vertical 9:16 subtitles use symmetric left/right margins (150/150) (Lesson #4).
- Respects shorts_only / long_only flags when assembling Shorts vs Long-Form timelines.
"""

from __future__ import annotations

import pathlib
from dataclasses import dataclass
from typing import Any

from .common import Beat, Episode, count_words, probe_duration, strip_inline_tags


@dataclass
class TimedSegment:
    beat: Beat
    start_sec: float
    speech_end_sec: float
    end_sec: float
    clean_text: str
    audio_path: pathlib.Path | None


def build_timeline(
    ep: Episode,
    mode: str = "shorts",
    part_num: int | None = None,
    fallback_wpm: float = 115.0,
) -> list[TimedSegment]:
    """Build deterministic beat timeline from real WAV durations (or fallback_wpm estimate)."""
    beats = ep.part_beats(part_num, mode=mode) if part_num is not None else ep.active_beats(mode=mode)
    cursor = 0.0
    segments: list[TimedSegment] = []

    for idx, b in enumerate(beats):
        clean = strip_inline_tags(b.text)
        wav = ep.audio_path(b.key)
        if wav.exists():
            dur = probe_duration(wav)
            ap: pathlib.Path | None = wav
        else:
            words = max(1, count_words(clean))
            dur = round((words / fallback_wpm) * 60.0, 3)
            ap = None

        pause = b.pause_after
        # Tight Shorts tail: last beat in a Short never exceeds 0.8s tail (RULES.md Section 5.1).
        if mode == "shorts" and idx == len(beats) - 1:
            pause = min(pause, 0.75)

        start = round(cursor, 3)
        speech_end = round(cursor + dur, 3)
        end = round(speech_end + pause, 3)
        segments.append(
            TimedSegment(
                beat=b,
                start_sec=start,
                speech_end_sec=speech_end,
                end_sec=end,
                clean_text=clean,
                audio_path=ap,
            )
        )
        cursor = end

    return segments


def _fmt_srt_time(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _wrap_caption(text: str, max_chars: int = 38) -> str:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return "\n".join(lines[:2]) if len(lines) <= 2 else "\n".join(lines)


def write_srt(
    segments: list[TimedSegment],
    out_path: pathlib.Path,
    max_chars_per_line: int = 38,
) -> pathlib.Path:
    """Export clean SRT captions with all Gemini <tags> stripped and em dashes normalized."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    blocks: list[str] = []
    idx = 1
    for seg in segments:
        txt = strip_inline_tags(seg.clean_text).replace("\u2014", ", ").strip()
        if not txt:
            continue
        blocks.append(
            f"{idx}\n"
            f"{_fmt_srt_time(seg.start_sec)} --> {_fmt_srt_time(seg.speech_end_sec)}\n"
            f"{_wrap_caption(txt, max_chars=max_chars_per_line)}\n"
        )
        idx += 1
    out_path.write_text("\n".join(blocks), encoding="utf-8")
    return out_path


def subtitle_burn_filter(srt_path: pathlib.Path, aspect: str = "16x9") -> str:
    """Return FFmpeg subtitles filter with symmetric vertical margins (150/150)."""
    escaped = str(srt_path).replace("\\", "/").replace(":", "\\:")
    if aspect == "9x16":
        style = (
            "FontName=DejaVu Sans,FontSize=15,PrimaryColour=&H00D6E2E8,"
            "OutlineColour=&H00000000,BackColour=&H64000000,BorderStyle=1,"
            "Outline=1.8,Shadow=1.0,Alignment=2,MarginL=150,MarginR=150,MarginV=240"
        )
    else:
        style = (
            "FontName=DejaVu Sans,FontSize=19,PrimaryColour=&H00D6E2E8,"
            "OutlineColour=&H00000000,BackColour=&H64000000,BorderStyle=1,"
            "Outline=1.8,Shadow=1.0,Alignment=2,MarginL=80,MarginR=80,MarginV=48"
        )
    return f"subtitles='{escaped}':force_style='{style}'"
