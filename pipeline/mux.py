"""Final video/audio muxer: concatenates CFR 24 fps shots, burns clean SRT, adds watermark, and verifies peaks.

Enforces RULES.md Sections 2.3, 4, and 5:
- Concatenates shot MP4 clips with strict CFR 24.000 fps, GOP 48, H.264 High yuv420p, AAC 48 kHz.
- Burns clean SRT captions (with Gemini inline <tags> already stripped) + plain-text drop-shadow watermark.
- Verifies output CFR 24/1 via ffprobe and ensures post-AAC true peak stays <= -1.5 dBTP.
"""

from __future__ import annotations

import os
import pathlib
import tempfile
from typing import Any

from .channel import load_channel, watermark_drawtext_filter
from .common import Episode, PipelineError, atomic_out, probe_duration, run_cmd
from .encode import audio_encode_args, ensure_aac_peak_ceiling, verify_cfr_video, video_encode_args
from .timeline import srt_to_ass, subtitle_burn_filter


def mux_final_video(
    ep: Episode,
    shot_clips: list[pathlib.Path],
    audio_wav: pathlib.Path,
    out_mp4: pathlib.Path,
    aspect: str = "9x16",
    srt_path: pathlib.Path | None = None,
    burn_watermark: bool = True,
    crf: int = 19,
) -> dict[str, Any]:
    """Assemble final platform-safe CFR 24 fps MP4 from rendered shot clips + mixed audio WAV."""
    if not shot_clips:
        raise PipelineError("Daftar klip shot kosong untuk mux.")
    for clip in shot_clips:
        if not clip.exists():
            raise PipelineError(f"Klip shot tidak ditemukan: {clip}")
    if not audio_wav.exists():
        raise PipelineError(f"Audio master tidak ditemukan: {audio_wav}")

    channel_cfg = load_channel(str(ep.story.get("channel", "kemenyan-malam")))
    tw, th = (1080, 1920) if aspect == "9x16" else (1920, 1080)

    with tempfile.TemporaryDirectory(prefix="pchkm_mux_") as tmp:
        tmp_p = pathlib.Path(tmp)
        vf_parts: list[str] = [f"hqdn3d=2.2:1.8:4.0:3.0,scale={tw}:{th}:flags=lanczos,unsharp=3:3:0.35:3:3:0.0"]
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

        target_dur = probe_duration(audio_wav)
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
    }
