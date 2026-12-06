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


def _chunk_caption_words(text: str, max_line_chars: int = 28, max_lines: int = 2) -> list[str]:
    """Split a long spoken sentence into concise 1-2 line caption cues for Shorts readability."""
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_line_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    cues: list[str] = []
    for i in range(0, len(lines), max_lines):
        cues.append("\n".join(lines[i : i + max_lines]))
    return cues


def write_srt(
    segments: list[TimedSegment],
    out_path: pathlib.Path,
    max_chars_per_line: int = 30,
) -> pathlib.Path:
    """Export clean, well-paced SRT captions with all Gemini <tags> stripped and em dashes normalized."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    blocks: list[str] = []
    idx = 1
    for seg in segments:
        txt = strip_inline_tags(seg.clean_text).replace("\u2014", ", ").strip()
        if not txt:
            continue
        cues = _chunk_caption_words(txt, max_line_chars=max_chars_per_line, max_lines=2)
        total_w = sum(max(1, len(c.split())) for c in cues)
        span = max(0.2, seg.speech_end_sec - seg.start_sec)
        cur_t = seg.start_sec
        for ci, cue in enumerate(cues):
            frac = max(1, len(cue.split())) / total_w
            end_t = seg.speech_end_sec if ci == len(cues) - 1 else min(seg.speech_end_sec, cur_t + span * frac)
            blocks.append(
                f"{idx}\n"
                f"{_fmt_srt_time(cur_t)} --> {_fmt_srt_time(end_t)}\n"
                f"{cue}\n"
            )
            cur_t = end_t
            idx += 1
    out_path.write_text("\n".join(blocks), encoding="utf-8")
    return out_path


def _fmt_ass_time(srt_ts: str) -> str:
    """Convert HH:MM:SS,mmm into ASS H:MM:SS.cc format."""
    hms, ms = srt_ts.strip().replace(".", ",").split(",")
    h, m, s = [int(x) for x in hms.split(":")]
    cs = int(round(int(ms) / 10.0))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def srt_to_ass(srt_path: pathlib.Path, out_ass: pathlib.Path, aspect: str = "9x16") -> pathlib.Path:
    """Convert SRT to ASS with explicit PlayResX/PlayResY so font size and margins are pixel-exact."""
    if aspect == "9x16":
        px, py, fsize, ml, mr, mv, outline = 1080, 1920, 44, 150, 150, 260, 3.2
    else:
        px, py, fsize, ml, mr, mv, outline = 1920, 1080, 46, 90, 90, 68, 3.0

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {px}\n"
        f"PlayResY: {py}\n"
        "ScaledBorderAndShadow: yes\n"
        "WrapStyle: 2\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,DejaVu Sans,{fsize},&H00E4ECF0,&H000000FF,&H000C1014,&H78000000,"
        f"1,0,0,0,100,100,0,0,1,{outline:.1f},1.8,2,{ml},{mr},{mv},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: list[str] = []
    raw_blocks = srt_path.read_text(encoding="utf-8").strip().split("\n\n")
    for blk in raw_blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        t0, t1 = [p.strip() for p in lines[1].split("-->")]
        text_ass = "\\N".join(lines[2:])
        events.append(f"Dialogue: 0,{_fmt_ass_time(t0)},{_fmt_ass_time(t1)},Default,,0,0,0,,{text_ass}")

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_ass


def subtitle_burn_filter(sub_path: pathlib.Path, aspect: str = "16x9") -> str:
    """Return FFmpeg subtitle filter (pixel-exact ASS when .ass, safe fallback for .srt)."""
    escaped = str(sub_path).replace("\\", "/").replace(":", "\\:")
    if sub_path.suffix.lower() == ".ass":
        return f"ass='{escaped}'"
    # Safe PlayRes=288 calibrated fallback if someone passes raw .srt directly.
    if aspect == "9x16":
        style = (
            "FontName=DejaVu Sans,FontSize=8,PrimaryColour=&H00E4ECF0,"
            "OutlineColour=&H000C1014,BorderStyle=1,Outline=0.6,Shadow=0.4,"
            "Alignment=2,MarginL=22,MarginR=22,MarginV=38"
        )
    else:
        style = (
            "FontName=DejaVu Sans,FontSize=14,PrimaryColour=&H00E4ECF0,"
            "OutlineColour=&H000C1014,BorderStyle=1,Outline=1.0,Shadow=0.6,"
            "Alignment=2,MarginL=24,MarginR=24,MarginV=20"
        )
    return f"subtitles='{escaped}':force_style='{style}'"
