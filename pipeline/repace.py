"""Pitch-preserving audio repace (atempo <= 1.25 + silence trim) to hit ~115 wpm without re-calling TTS.

Adapted from horror-pipeline/pipeline/repace.py with PCHKM hard tempo ceiling (<= 1.25),
non-destructive `_orig` backup, perspective FX re-application from raw dry takes, and automatic
`tts.locked: true` writer.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
from typing import Any

from .common import Episode, PipelineError, atomic_out, count_words, probe_duration, run_cmd
from .gemini_tts import EFFECT_FILTERS, FINAL_AUDIO_FMT

MAX_SAFE_TEMPO = 1.25
MIN_SAFE_TEMPO = 0.75
TRIM_EDGES = (
    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.06,"
    "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.12,areverse"
)


def recommend_tempo(current_wpm: float) -> tuple[float | None, str]:
    """Return automated repace decision per RULES.md Section 4 (target 110-130, ideal ~115)."""
    if current_wpm <= 0:
        return None, "Belum ada audio untuk diukur."
    if current_wpm < 105.0:
        return 1.2, f"{current_wpm:.1f} wpm < 105 -> jalankan repace --tempo 1.2 --max-gap 0.8"
    if current_wpm > 135.0:
        return 0.9, f"{current_wpm:.1f} wpm > 135 -> jalankan repace --tempo 0.9 --max-gap 0.8"
    return None, f"{current_wpm:.1f} wpm sudah masuk zona ideal 110-130 wpm (~115 patokan)."


def lock_script_tts(script_path: pathlib.Path) -> None:
    """Safely rewrite or insert `tts: {locked: true}` without creating duplicate YAML keys."""
    lines = script_path.read_text(encoding="utf-8").splitlines(keepends=True)
    cleaned: list[str] = []
    i = 0
    while i < len(lines):
        if lines[i].startswith("tts:"):
            i += 1
            while i < len(lines) and (lines[i].startswith(" ") or lines[i].startswith("\t")):
                i += 1
            continue
        cleaned.append(lines[i])
        i += 1
    block = "tts:\n  locked: true   # dikunci pasca repace agar tts tidak menimpa klip\n"
    for idx, ln in enumerate(cleaned):
        if ln.startswith("episode:"):
            cleaned.insert(idx + 1, block)
            break
    else:
        cleaned.insert(0, block)
    script_path.write_text("".join(cleaned), encoding="utf-8")


def repace_episode(
    ep: Episode,
    tempo: float = 1.2,
    max_gap: float = 0.8,
    beat_filter: set[str] | None = None,
    sample_beat: str | None = None,
    verify_integrity: bool = True,
    transcriber: Any = None,
) -> dict[str, Any]:
    """Adjust existing TTS clips toward ~115 wpm, enforcing A07 integrity before locking script.yaml."""
    if not (MIN_SAFE_TEMPO <= tempo <= MAX_SAFE_TEMPO):
        raise PipelineError(
            f"Tempo {tempo} di luar batas aman ({MIN_SAFE_TEMPO} sampai {MAX_SAFE_TEMPO}; RULES.md melarang > 1.25)."
        )
    if not sample_beat and not verify_integrity:
        raise PipelineError(
            "A07 TTS integrity gate wajib aktif di jalur produksi sebelum menulis tts.locked: true."
        )

    raw_dir = ep.audio_dir / "raw"
    orig_dir = ep.audio_dir / "_orig"
    log_path = ep.audio_dir / "repace.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}

    all_spoken_beats = [b for b in ep.beats if b.text.strip()]
    all_spoken_ids = {b.id for b in all_spoken_beats}
    beats = list(all_spoken_beats)
    if sample_beat:
        beats = [b for b in beats if b.id == sample_beat]
    elif beat_filter is not None:
        beats = [b for b in beats if b.id in beat_filter]

    if not beats:
        raise PipelineError("Tidak ada beat yang cocok untuk di-repace.")

    target_ids = {b.id for b in beats}
    is_partial_filter = (not sample_beat) and (beat_filter is not None) and (target_ids != all_spoken_ids)

    before_sec, after_sec, total_words, done = 0.0, 0.0, 0, 0
    missing: list[str] = []
    processed_beats: list[Any] = []

    for b in beats:
        raw = raw_dir / f"{b.key}.wav"
        clip = ep.audio_path(b.key)
        orig = orig_dir / f"{b.key}.wav"
        src = raw if raw.exists() else (orig if orig.exists() else clip)
        if not src.exists():
            missing.append(b.key)
            continue

        if not sample_beat and clip.exists() and not orig.exists():
            orig_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(clip, orig)

        ref = orig if orig.exists() else clip
        before_sec += probe_duration(ref) if ref.exists() else 0.0
        fx = ep.speaker_effect(b) if src == raw else "none"
        squeeze = f"silenceremove=stop_periods=-1:stop_duration={max_gap:.2f}:stop_threshold=-42dB" if max_gap > 0 else ""
        chain = ",".join(x for x in (TRIM_EDGES, squeeze, f"atempo={tempo:.4f}", EFFECT_FILTERS.get(fx, ""), FINAL_AUDIO_FMT) if x)

        dst = (ep.output_dir / f"repace_sample_{b.key}_{tempo:g}.wav") if sample_beat else clip
        tmp = atomic_out(dst)
        run_cmd(["ffmpeg", "-y", "-i", str(src), "-af", chain, "-ac", "1", "-c:a", "pcm_s16le", str(tmp)], f"repace {b.key}")
        os.replace(tmp, dst)
        after_sec += probe_duration(dst)
        total_words += count_words(b.text)
        if not sample_beat:
            log[b.key] = {"tempo": tempo, "max_gap": max_gap, "source": src.name}
        processed_beats.append(b)
        done += 1

    integrity_rep: dict[str, Any] | None = None
    if not sample_beat and done > 0:
        from .whisper_sync import validate_episode_tts_integrity

        integrity_rep = validate_episode_tts_integrity(ep, beats=processed_beats, transcriber=transcriber)
        if not integrity_rep["pass"]:
            bad_msgs = [
                "; ".join(r["reasons"])
                for r in integrity_rep["results"]
                if not r["pass"]
            ]
            raise PipelineError(
                "A07 TTS integrity gate gagal; tts.locked tidak ditulis:\n- " + "\n- ".join(bad_msgs)
            )

    new_wpm = round(total_words / (after_sec / 60.0), 1) if after_sec > 0 else 0.0
    locked = False
    lock_blocked_reason: str | None = None
    if not sample_beat and done > 0:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(json.dumps(log, indent=2), encoding="utf-8")
        if is_partial_filter:
            lock_blocked_reason = (
                f"partial_beat_filter ({len(processed_beats)}/{len(all_spoken_beats)} beats); "
                f"full episode tts.locked membutuhkan verifikasi A07 seluruh beat."
            )
        else:
            verified_ids = {
                r["beat_id"]
                for r in (integrity_rep or {}).get("results", [])
                if r.get("pass")
            }
            unverified_ids = sorted(all_spoken_ids - verified_ids)
            if missing or unverified_ids:
                raise PipelineError(
                    "A07 full-episode lock ditolak; WAV hilang atau beat belum terverifikasi: "
                    f"missing={missing}, unverified={unverified_ids}"
                )
            lock_script_tts(ep.dir / "script.yaml")
            locked = True
    elif not sample_beat and done == 0 and missing:
        raise PipelineError(f"A07 full-episode lock ditolak; semua WAV hilang: {missing}")

    return {
        "done": done,
        "missing": missing,
        "before_sec": round(before_sec, 2),
        "after_sec": round(after_sec, 2),
        "wpm_after": new_wpm,
        "locked": locked,
        "lock_blocked_reason": lock_blocked_reason,
        "tts_integrity": integrity_rep,
    }
