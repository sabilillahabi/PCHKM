"""Standardized CFR 24.000 fps H.264 High yuv420p encoding & post-AAC final loudness verification (A08)."""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
from typing import Any

from .common import PipelineError, atomic_out, measure_loudness, probe_video_stream, run_cmd

VIDEO_FPS = 24
VIDEO_GOP = 48
AUDIO_RATE = 48000
AUDIO_BITRATE = "192k"
TARGET_LUFS = -14.0
LUFS_TOL = 1.0
MAX_TRUE_PEAK_DBTP = -1.5


def video_encode_args(crf: int = 19, preset: str = "veryfast", maxrate: str = "8M") -> list[str]:
    """Locked platform-safe H.264 CFR 24 fps encoding flags (YouTube, Shorts, TikTok, Reels)."""
    return [
        "-r", str(VIDEO_FPS),
        "-vsync", "cfr",
        "-c:v", "libx264",
        "-profile:v", "high",
        "-level", "4.1",
        "-preset", preset,
        "-crf", str(crf),
        "-maxrate", maxrate,
        "-bufsize", "16M",
        "-pix_fmt", "yuv420p",
        "-g", str(VIDEO_GOP),
        "-keyint_min", str(VIDEO_GOP),
        "-sc_threshold", "0",
        "-movflags", "+faststart",
    ]


def audio_encode_args() -> list[str]:
    return ["-c:a", "aac", "-ar", str(AUDIO_RATE), "-ac", "2", "-b:a", AUDIO_BITRATE]


def verify_cfr_video(path: pathlib.Path, expected_fps: int = VIDEO_FPS) -> dict[str, Any]:
    """Verify video stream has exact CFR frame rate and yuv420p pixel format via ffprobe."""
    info = probe_video_stream(path)
    want = f"{expected_fps}/1"
    if info.get("r_frame_rate") != want or info.get("avg_frame_rate") != want:
        raise PipelineError(
            f"Video bukan CFR {expected_fps} fps: r_frame_rate={info.get('r_frame_rate')}, "
            f"avg_frame_rate={info.get('avg_frame_rate')} ({path})"
        )
    if info.get("pix_fmt") != "yuv420p":
        raise PipelineError(f"Pixel format bukan yuv420p: {info.get('pix_fmt')} ({path})")
    return info


def validate_final_loudness(
    media_path: pathlib.Path,
    target_lufs: float = TARGET_LUFS,
    lufs_tol: float = LUFS_TOL,
    ceiling_dbtp: float = MAX_TRUE_PEAK_DBTP,
) -> dict[str, Any]:
    """Verify final loudness (-14.0 +/- 1.0 LUFS) and true peak (<= -1.5 dBTP) for any final output (A08)."""
    meas = measure_loudness(media_path)
    reasons: list[str] = []
    lufs_ok = abs(meas["lufs"] - target_lufs) <= lufs_tol
    tp_ok = meas["true_peak_dbtp"] <= ceiling_dbtp
    if not lufs_ok:
        reasons.append(f"Loudness {meas['lufs']:.2f} LUFS di luar pita {target_lufs:.1f} +/- {lufs_tol:.1f} LUFS.")
    if not tp_ok:
        reasons.append(f"True peak {meas['true_peak_dbtp']:.2f} dBTP melampaui batas <= {ceiling_dbtp:.1f} dBTP.")
    return {
        "file": str(media_path),
        "lufs": meas["lufs"],
        "true_peak_dbtp": meas["true_peak_dbtp"],
        "lufs_ok": lufs_ok,
        "true_peak_ok": tp_ok,
        "pass": lufs_ok and tp_ok,
        "reasons": reasons,
    }


def _two_pass_linear_loudnorm_mp4(mp4_path: pathlib.Path, target_lufs: float, pre_tp: float = -2.5) -> bool:
    """Measure loudnorm stats and apply linear gain + disabled-makeup limiter on MP4 audio."""
    proc = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4_path),
            "-af", f"loudnorm=I={target_lufs:.1f}:TP={pre_tp:.1f}:LRA=11:print_format=json",
            "-f", "null", "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.DOTALL)
    if not m:
        return False
    stats = json.loads(m[-1])
    try:
        in_i = float(stats["input_i"])
        in_tp = float(stats["input_tp"])
        in_lra = float(stats["input_lra"])
        in_thr = float(stats["input_thresh"])
        offset = float(stats["target_offset"])
    except (KeyError, ValueError, TypeError):
        return False
    if any(abs(v) > 900 for v in (in_i, in_tp, in_lra, in_thr, offset)):
        return False

    limit_lin = 10.0 ** (-2.0 / 20.0)
    af = (
        f"loudnorm=I={target_lufs:.1f}:TP={pre_tp:.1f}:LRA=11:"
        f"measured_I={in_i:.2f}:measured_TP={in_tp:.2f}:measured_LRA={in_lra:.2f}:"
        f"measured_thresh={in_thr:.2f}:offset={offset:.2f}:linear=true,"
        f"alimiter=limit={limit_lin:.4f}:level=disabled:attack=3:release=40"
    )
    tmp = atomic_out(mp4_path)
    run_cmd(
        [
            "ffmpeg", "-y", "-i", str(mp4_path),
            "-c:v", "copy",
            "-af", af,
            *audio_encode_args(),
            "-movflags", "+faststart",
            str(tmp),
        ],
        f"linear loudnorm re-target ({mp4_path.name})",
    )
    os.replace(tmp, mp4_path)
    return True


def ensure_aac_peak_ceiling(
    mp4_path: pathlib.Path,
    ceiling_dbtp: float = MAX_TRUE_PEAK_DBTP,
    target_lufs: float = TARGET_LUFS,
    lufs_tol: float = LUFS_TOL,
) -> dict[str, Any]:
    """Enforce true peak <= ceiling AND integrated LUFS within target +/- tol after AAC muxing (A08)."""
    meas = measure_loudness(mp4_path)
    in_tp = meas["true_peak_dbtp"] <= ceiling_dbtp
    in_lufs = abs(meas["lufs"] - target_lufs) <= lufs_tol
    if in_tp and in_lufs:
        return {
            "adjusted": False,
            "retargeted_lufs": False,
            "before_lufs": meas["lufs"],
            "before_tp": meas["true_peak_dbtp"],
            "loudness_pass": True,
            **meas,
        }

    retargeted = False
    # Step 1: Trim excess peak if TP > ceiling, or run two-pass linear loudnorm.
    if not in_tp:
        over_db = meas["true_peak_dbtp"] - (ceiling_dbtp - 0.8)
        tmp = atomic_out(mp4_path)
        run_cmd(
            [
                "ffmpeg", "-y", "-i", str(mp4_path),
                "-c:v", "copy",
                "-af", f"volume=-{over_db:.2f}dB,alimiter=limit=0.82:level=disabled:attack=3:release=40",
                *audio_encode_args(),
                "-movflags", "+faststart",
                str(tmp),
            ],
            f"true-peak ceiling fix ({mp4_path.name})",
        )
        os.replace(tmp, mp4_path)

    after = measure_loudness(mp4_path)
    if abs(after["lufs"] - target_lufs) > lufs_tol or after["true_peak_dbtp"] > ceiling_dbtp:
        retargeted = _two_pass_linear_loudnorm_mp4(mp4_path, target_lufs=target_lufs, pre_tp=-2.5)
        after = measure_loudness(mp4_path)

    # Step 2: Final deterministic gain trim if two-pass loudnorm shifted slightly on short clips.
    if abs(after["lufs"] - target_lufs) > lufs_tol or after["true_peak_dbtp"] > ceiling_dbtp:
        retargeted = True
        diff = target_lufs - after["lufs"]
        limit_lin = 10.0 ** (min(-2.1, ceiling_dbtp - 0.6) / 20.0)
        tmp = atomic_out(mp4_path)
        run_cmd(
            [
                "ffmpeg", "-y", "-i", str(mp4_path),
                "-c:v", "copy",
                "-af", f"volume={diff:.2f}dB,alimiter=limit={limit_lin:.4f}:level=disabled:attack=3:release=40",
                *audio_encode_args(),
                "-movflags", "+faststart",
                str(tmp),
            ],
            f"loudness final trim ({mp4_path.name})",
        )
        os.replace(tmp, mp4_path)
        after = measure_loudness(mp4_path)

    loudness_pass = (abs(after["lufs"] - target_lufs) <= lufs_tol) and (after["true_peak_dbtp"] <= ceiling_dbtp)
    if not loudness_pass:
        raise PipelineError(
            f"A08 loudness validation gagal setelah koreksi ({mp4_path.name}): "
            f"{after['lufs']:.2f} LUFS, {after['true_peak_dbtp']:.2f} dBTP"
        )
    return {
        "adjusted": True,
        "retargeted_lufs": retargeted,
        "before_lufs": meas["lufs"],
        "before_tp": meas["true_peak_dbtp"],
        "loudness_pass": loudness_pass,
        **after,
    }
