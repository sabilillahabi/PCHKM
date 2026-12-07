"""Beat timeline builder and SRT/ASS subtitle exporter with automatic Gemini inline tag stripping.

Guarantees:
- All Gemini 3.8 inline vocal tags (<gasp>, <sigh>, <breath>, <short pause>) are stripped
  automatically via strip_inline_tags() so tags NEVER leak into viewer captions.
- Vertical 9:16 subtitles use symmetric left/right margins (150/150) (Lesson #4).
- Respects shorts_only / long_only flags when assembling Shorts vs Long-Form timelines.
"""

from __future__ import annotations

import json
import pathlib
import re
from dataclasses import dataclass
from typing import Any, Callable

from .common import INLINE_TAG_RE, Beat, Episode, count_words, probe_duration, strip_inline_tags
from .whisper_sync import _sha256_file, align_segments_with_whisper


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


def write_srt_timed(
    segments: list[TimedSegment],
    out_path: pathlib.Path,
    audio_path: pathlib.Path | None = None,
    transcriber: Callable[[pathlib.Path], dict[str, Any]] | None = None,
    cache_dir: pathlib.Path | None = None,
    max_chars_per_line: int = 30,
    output_label: str = "default",
    report_out: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Export SRT aligned via measured Whisper word timings + RMS onset verification (A06)."""
    aligned = align_segments_with_whisper(
        segments,
        audio_path=audio_path,
        transcriber=transcriber,
        cache_dir=cache_dir,
        max_chars_per_line=max_chars_per_line,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    blocks: list[str] = []
    for idx, cue in enumerate(aligned["cues"], 1):
        blocks.append(
            f"{idx}\n"
            f"{_fmt_srt_time(float(cue['start_sec']))} --> {_fmt_srt_time(float(cue['end_sec']))}\n"
            f"{cue['text']}\n"
        )
    out_path.write_text("\n".join(blocks), encoding="utf-8")

    rep_path = report_out or out_path.with_suffix(".timing.json")
    audio_sha = _sha256_file(audio_path) if (audio_path is not None and audio_path.exists()) else None
    report: dict[str, Any] = {
        "output_label": output_label,
        "srt_path": str(out_path),
        "audio_path": str(audio_path) if audio_path else None,
        "audio_sha256": audio_sha,
        "whisper_beats": aligned["whisper_beats"],
        "fallback_beats": aligned["fallback_beats"],
        "requires_manual_verification": aligned["requires_manual_verification"],
        "verified_by": "",
        "verified_decision": "",
        "max_rms_adjustment_sec": aligned["max_rms_adjustment_sec"],
        "cues": aligned["cues"],
    }
    rep_path.parent.mkdir(parents=True, exist_ok=True)
    rep_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"srt_path": str(out_path), "report_path": str(rep_path), **report}


def _parse_srt_ts_sec(ts: str) -> float:
    hms, ms = ts.strip().replace(".", ",").split(",")
    h, m, s = [int(x) for x in hms.split(":")]
    return h * 3600.0 + m * 60.0 + s + (int(ms) / 1000.0)


def verify_subtitle_timing(
    srt_path: pathlib.Path,
    timing_report_path: pathlib.Path | None = None,
    require_timing_report: bool = False,
) -> dict[str, Any]:
    """Verify SRT formatting, non-overlap, tag stripping, and proportional fallback verification (A06)."""
    if not srt_path.exists():
        return {
            "srt_path": str(srt_path),
            "status": "NEEDS_FIX",
            "pass": False,
            "cue_count": 0,
            "unverified_fallback": False,
            "errors": [f"File SRT tidak ditemukan: {srt_path}"],
            "warnings": [],
        }

    raw = srt_path.read_text(encoding="utf-8")
    errors: list[str] = []
    warnings: list[str] = []
    if "\u2014" in raw:
        errors.append("Subtitle mengandung em dash (U+2014).")

    blocks = [b for b in raw.strip().split("\n\n") if b.strip()]
    prev_end = -1.0
    cue_count = 0
    for b_idx, blk in enumerate(blocks, 1):
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            errors.append(f"Cue #{b_idx} format SRT tidak valid.")
            continue
        cue_count += 1
        t0_s, t1_s = [p.strip() for p in lines[1].split("-->")]
        try:
            t0 = _parse_srt_ts_sec(t0_s)
            t1 = _parse_srt_ts_sec(t1_s)
        except Exception:
            errors.append(f"Cue #{b_idx} timestamp SRT tidak valid: {lines[1]}")
            continue
        if t1 <= t0:
            errors.append(f"Cue #{b_idx} end ({t1:.3f}s) <= start ({t0:.3f}s).")
        if prev_end >= 0 and t0 < prev_end - 0.005:
            errors.append(f"Cue #{b_idx} overlap dengan cue sebelumnya ({t0:.3f}s < {prev_end:.3f}s).")
        prev_end = t1
        cue_txt = " ".join(lines[2:])
        if INLINE_TAG_RE.search(cue_txt):
            errors.append(f"Cue #{b_idx} membocorkan tag vokal inline: {cue_txt}")

    rep_p = timing_report_path or srt_path.with_suffix(".timing.json")
    unverified_fallback = False
    fallback_beats: list[str] = []
    if rep_p.exists():
        rep = json.loads(rep_p.read_text(encoding="utf-8"))
        fallback_beats = list(rep.get("fallback_beats") or [])
        v_by = str(rep.get("verified_by") or "").strip()
        v_dec = str(rep.get("verified_decision") or "").strip()
        if fallback_beats and (not v_by or not v_dec):
            unverified_fallback = True
            warnings.append(
                f"Subtitle beat {fallback_beats} memakai proportional fallback dan wajib diverifikasi sebelum publish."
            )
    elif require_timing_report:
        errors.append(
            f"Bukti timing subtitle (.timing.json) tidak ditemukan: {rep_p}; missing evidence tidak boleh PASS."
        )

    if errors:
        status = "NEEDS_FIX"
    elif unverified_fallback:
        status = "PENDING_REVIEW"
    else:
        status = "PASS"

    return {
        "srt_path": str(srt_path),
        "timing_report": str(rep_p) if rep_p.exists() else None,
        "status": status,
        "pass": status == "PASS",
        "cue_count": cue_count,
        "fallback_beats": fallback_beats,
        "unverified_fallback": unverified_fallback,
        "errors": errors,
        "warnings": warnings,
    }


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
