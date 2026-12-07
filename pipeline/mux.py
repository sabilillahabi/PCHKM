"""Final video/audio muxer, blocking-vs-timeline AV validator, freeze detector, and full-video reuse guard."""

from __future__ import annotations

import hashlib
import os
import pathlib
import re
import subprocess
import tempfile
from typing import Any

import yaml

from .channel import load_channel, watermark_drawtext_filter
from .common import Episode, PipelineError, atomic_out, probe_duration, run_cmd
from .encode import audio_encode_args, ensure_aac_peak_ceiling, verify_cfr_video, video_encode_args
from .timeline import build_timeline, srt_to_ass, subtitle_burn_filter


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def validate_blocking_vs_timeline(
    ep: Episode,
    blocking_path: pathlib.Path | None = None,
    mode: str = "shorts",
    part_num: int | None = None,
    max_drift_sec: float = 0.15,
) -> dict[str, Any]:
    """Compare blocking.yaml shot durations & beat coverage against actual TTS timeline (A05)."""
    bpath = blocking_path or (ep.dir / "blocking.yaml")
    if not bpath.exists():
        return {
            "pass": False,
            "errors": [f"blocking.yaml tidak ditemukan: {bpath}"],
            "total_blocking_sec": 0.0,
            "total_timeline_sec": 0.0,
            "drift_sec": 0.0,
            "uncovered_beats": [b.id for b in ep.active_beats(mode=mode)],
            "intentional_holds": [],
        }

    blocking = yaml.safe_load(bpath.read_text(encoding="utf-8")) or {}
    shots = list(blocking.get("shots") or [])
    segs = build_timeline(ep, mode=mode, part_num=part_num)
    seg_map = {s.beat.id: s for s in segs}

    errors: list[str] = []
    covered_beats: set[str] = set()
    intentional_holds: list[dict[str, Any]] = []
    total_blocking_dur = 0.0

    for sh in shots:
        sid = str(sh.get("id", "unknown"))
        if "duration_sec" not in sh:
            errors.append(f"Shot {sid}: `duration_sec` wajib diisi untuk validasi AV sync.")
            continue
        shot_dur = float(sh["duration_sec"])
        total_blocking_dur += shot_dur

        shot_beats = [str(bid) for bid in (sh.get("beats") or [])]
        if not shot_beats:
            if sh.get("intent") == "suspense-hold" or bool(sh.get("intentional_hold", False)):
                intentional_holds.append({"shot_id": sid, "duration_sec": shot_dur})
            else:
                errors.append(f"Shot {sid}: tidak memetakan beat dan tidak ditandai `suspense-hold` / `intentional_hold`.")
            continue

        beats_dur = 0.0
        for bid in shot_beats:
            if bid not in seg_map:
                errors.append(f"Shot {sid}: beat `{bid}` tidak ada pada timeline mode `{mode}`.")
                continue
            covered_beats.add(bid)
            s = seg_map[bid]
            beats_dur += max(0.0, s.end_sec - s.start_sec)

        drift = shot_dur - beats_dur
        if drift < -max_drift_sec:
            errors.append(
                f"Shot {sid}: durasi shot ({shot_dur:.3f}s) lebih pendek dari durasi audio beat ({beats_dur:.3f}s, drift={drift:+.3f}s)."
            )
        elif drift > max_drift_sec:
            is_hold = sh.get("intent") == "suspense-hold" or bool(sh.get("intentional_hold", False))
            if drift > 0.5 and is_hold:
                intentional_holds.append({"shot_id": sid, "hold_sec": round(drift, 3)})
            elif drift > 0.5:
                errors.append(
                    f"Shot {sid}: potensi unintended hold/freeze ({shot_dur:.3f}s vs audio {beats_dur:.3f}s, +{drift:.3f}s) tanpa `intent: suspense-hold`."
                )
            else:
                errors.append(
                    f"Shot {sid}: drift durasi terhadap audio melebihi {max_drift_sec:.2f}s (shot={shot_dur:.3f}s vs audio={beats_dur:.3f}s)."
                )

    uncovered = [s.beat.id for s in segs if s.beat.id not in covered_beats]
    if uncovered:
        errors.append(f"Beat aktif belum tercakup di blocking.yaml: {uncovered}")

    total_timeline_dur = round(segs[-1].end_sec, 3) if segs else 0.0
    total_drift = round(total_blocking_dur - total_timeline_dur, 3)
    if not intentional_holds and abs(total_drift) > max_drift_sec:
        errors.append(
            f"Total durasi blocking ({total_blocking_dur:.3f}s) melenceng dari timeline ({total_timeline_dur:.3f}s, drift={total_drift:+.3f}s)."
        )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "total_blocking_sec": round(total_blocking_dur, 3),
        "total_timeline_sec": total_timeline_dur,
        "drift_sec": total_drift,
        "uncovered_beats": uncovered,
        "intentional_holds": intentional_holds,
    }


def detect_unintended_freezes(
    mp4_path: pathlib.Path,
    min_freeze_sec: float = 2.0,
    noise_db: float = -60.0,
    allowed_windows: list[tuple[float, float]] | None = None,
) -> list[dict[str, Any]]:
    """Detect frozen video spans via FFmpeg freezedetect (catches < 5s freezes too) excluding logged holds."""
    if not mp4_path.exists():
        raise PipelineError(f"Video tidak ditemukan untuk freeze check: {mp4_path}")
    proc = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4_path),
            "-vf", f"freezedetect=n={noise_db:.1f}dB:d={min_freeze_sec:.2f}",
            "-f", "null", "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stderr = proc.stderr
    total_dur = probe_duration(mp4_path)

    events: list[dict[str, Any]] = []
    cur_start: float | None = None
    for line in stderr.splitlines():
        m_st = re.search(r"freeze_start:\s*([\d.]+)", line)
        if m_st:
            cur_start = float(m_st.group(1))
            continue
        m_en = re.search(r"freeze_end:\s*([\d.]+)", line)
        if m_en and cur_start is not None:
            end_t = float(m_en.group(1))
            events.append({
                "start_sec": round(cur_start, 3),
                "end_sec": round(end_t, 3),
                "duration_sec": round(end_t - cur_start, 3),
            })
            cur_start = None
    if cur_start is not None and total_dur - cur_start >= min_freeze_sec - 0.05:
        events.append({
            "start_sec": round(cur_start, 3),
            "end_sec": round(total_dur, 3),
            "duration_sec": round(total_dur - cur_start, 3),
        })

    allowed = allowed_windows or []
    filtered: list[dict[str, Any]] = []
    for ev in events:
        covered_by_allowed = any(
            (ev["start_sec"] >= a0 - 0.25 and ev["end_sec"] <= a1 + 0.25)
            for a0, a1 in allowed
        )
        if not covered_by_allowed:
            filtered.append(ev)
    return filtered


def check_identical_clip_reuse(
    shot_clips: list[pathlib.Path],
    allowed_callbacks: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Detect identical clip files anywhere in the video (consecutive or non-consecutive) unless logged."""
    allowed = allowed_callbacks or set()
    seen: dict[str, int] = {}
    violations: list[dict[str, Any]] = []
    for idx, clip in enumerate(shot_clips):
        if not clip.exists():
            continue
        h = _sha256_file(clip)
        if h in seen:
            first_idx = seen[h]
            if idx not in allowed:
                violations.append({
                    "index": idx,
                    "first_index": first_idx,
                    "clip": str(clip),
                    "first_clip": str(shot_clips[first_idx]),
                    "sha256": h,
                    "consecutive": idx == first_idx + 1,
                })
        else:
            seen[h] = idx
    return violations


def mux_final_video(
    ep: Episode,
    shot_clips: list[pathlib.Path],
    audio_wav: pathlib.Path,
    out_mp4: pathlib.Path,
    aspect: str = "9x16",
    srt_path: pathlib.Path | None = None,
    burn_watermark: bool = True,
    crf: int = 19,
    strict_av_sync: bool = False,
    max_av_drift_sec: float = 0.20,
    allowed_callbacks: set[int] | None = None,
) -> dict[str, Any]:
    """Assemble final platform-safe CFR 24 fps MP4 from rendered shot clips + mixed audio WAV."""
    if not shot_clips:
        raise PipelineError("Daftar klip shot kosong untuk mux.")
    for clip in shot_clips:
        if not clip.exists():
            raise PipelineError(f"Klip shot tidak ditemukan: {clip}")
    if not audio_wav.exists():
        raise PipelineError(f"Audio master tidak ditemukan: {audio_wav}")

    clips_total_dur = round(sum(probe_duration(c) for c in shot_clips), 3)
    target_dur = round(probe_duration(audio_wav), 3)
    av_drift_sec = round(clips_total_dur - target_dur, 3)
    reuse_violations = check_identical_clip_reuse(shot_clips, allowed_callbacks=allowed_callbacks)

    if strict_av_sync:
        if abs(av_drift_sec) > max_av_drift_sec:
            raise PipelineError(
                f"AV duration mismatch menolak silent truncate/freeze: total klip={clips_total_dur:.3f}s "
                f"vs audio={target_dur:.3f}s (drift={av_drift_sec:+.3f}s > +/-{max_av_drift_sec:.2f}s)."
            )
        if reuse_violations:
            raise PipelineError(
                f"Identical clip reuse terdeteksi tanpa callback tercatat: {reuse_violations}"
            )

    channel_cfg = load_channel(str(ep.story.get("channel", "kemenyan-malam")))
    tw, th = (1080, 1920) if aspect == "9x16" else (1920, 1080)

    with tempfile.TemporaryDirectory(prefix="pchkm_mux_") as tmp:
        tmp_p = pathlib.Path(tmp)
        vf_parts: list[str] = [f"scale={tw}:{th}:flags=lanczos,unsharp=3:3:0.25:3:3:0.0"]
        if srt_path and srt_path.exists():
            ass_path = srt_to_ass(srt_path, tmp_p / "captions.ass", aspect=aspect)
            vf_parts.append(subtitle_burn_filter(ass_path, aspect=aspect))
        if burn_watermark:
            wm = watermark_drawtext_filter(channel_cfg, aspect=aspect)
            if wm:
                vf_parts.append(wm)

        concat_txt = tmp_p / "shots.txt"
        concat_lines = [f"file '{c.resolve().as_posix()}'" for c in shot_clips]
        concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

        tmp_out = atomic_out(out_mp4)
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(audio_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-t", f"{target_dur:.3f}",
        ]
        if vf_parts:
            cmd.extend(["-vf", ",".join(vf_parts)])
        cmd.extend(video_encode_args(crf=crf))
        cmd.extend(audio_encode_args())
        cmd.append(str(tmp_out))

        run_cmd(cmd, f"mux final {out_mp4.name}")
        os.replace(tmp_out, out_mp4)

    vinfo = verify_cfr_video(out_mp4, expected_fps=24)
    peak_info = ensure_aac_peak_ceiling(out_mp4, ceiling_dbtp=-1.5)
    return {
        "out_mp4": str(out_mp4),
        "bytes": out_mp4.stat().st_size,
        "video": vinfo,
        "audio": peak_info,
        "av_sync": {
            "clips_total_sec": clips_total_dur,
            "audio_sec": target_dur,
            "drift_sec": av_drift_sec,
            "pass": abs(av_drift_sec) <= max_av_drift_sec,
        },
        "reuse_violations": reuse_violations,
    }
