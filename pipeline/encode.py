"""Standardized CFR 24.000 fps H.264 High yuv420p encoding & post-AAC true-peak safety guard."""

from __future__ import annotations

import os
import pathlib
from typing import Any

from .common import PipelineError, atomic_out, measure_loudness, probe_video_stream, run_cmd

VIDEO_FPS = 24
VIDEO_GOP = 48
AUDIO_RATE = 48000
AUDIO_BITRATE = "192k"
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


def ensure_aac_peak_ceiling(mp4_path: pathlib.Path, ceiling_dbtp: float = MAX_TRUE_PEAK_DBTP) -> dict[str, Any]:
    """Check true peak after AAC encoding and re-limit audio stream (video stream-copied) if > ceiling."""
    meas = measure_loudness(mp4_path)
    if meas["true_peak_dbtp"] <= ceiling_dbtp:
        return {"adjusted": False, **meas}

    over_db = meas["true_peak_dbtp"] - (ceiling_dbtp - 0.5)
    tmp = atomic_out(mp4_path)
    run_cmd(
        [
            "ffmpeg", "-y", "-i", str(mp4_path),
            "-c:v", "copy",
            "-af", f"volume=-{over_db:.2f}dB,alimiter=limit=0.84:level=disabled:attack=3:release=40",
            *audio_encode_args(),
            "-movflags", "+faststart",
            str(tmp),
        ],
        f"true-peak ceiling fix ({mp4_path.name})",
    )
    os.replace(tmp, mp4_path)
    after = measure_loudness(mp4_path)
    return {"adjusted": True, "before_tp": meas["true_peak_dbtp"], **after}
