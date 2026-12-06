"""First-Frame Audio Gate (0-3s): verifies meaningful audio starts immediately with zero dead-air hook.

Enforces RULES.md Section 4:
- First 0.0 to 3.0 seconds of any Short/episode MUST carry audible signal (narration or trigger SFX).
- Fails if leading silence exceeds `max_leading_silence_sec` (default 0.65s) or if RMS energy in the
  first 3.0 seconds is below `min_rms_db` (default -42.0 dB).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
from typing import Any


def check_opening_audio(
    media_path: pathlib.Path,
    window_sec: float = 3.0,
    max_leading_silence_sec: float = 0.65,
    min_rms_db: float = -42.0,
    silence_thresh_db: float = -45.0,
) -> dict[str, Any]:
    """Inspect opening 0..window_sec audio track using FFmpeg silencedetect + astats."""
    if not media_path.exists():
        raise FileNotFoundError(f"File media tidak ditemukan: {media_path}")

    cmd = [
        "ffmpeg", "-hide_banner", "-nostats",
        "-t", f"{window_sec:.2f}",
        "-i", str(media_path),
        "-af", f"silencedetect=noise={silence_thresh_db:.1f}dB:d=0.15,astats=metadata=0:reset=0",
        "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    stderr = proc.stderr

    # Parse RMS level overall from astats output.
    rms_matches = re.findall(r"RMS level dB:\s*(-?\d+(?:\.\d+)?|-inf)", stderr)
    rms_db = -120.0
    if rms_matches:
        val = rms_matches[-1]
        rms_db = -120.0 if val == "-inf" else float(val)

    # Parse leading silence (silence_start <= 0.05).
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", stderr)]
    leading_silence = 0.0
    if starts and starts[0] <= 0.05:
        leading_silence = ends[0] if ends else window_sec

    reasons: list[str] = []
    if rms_db < min_rms_db:
        reasons.append(f"Energi audio 0-{window_sec:.0f}s terlalu lemah ({rms_db:.1f} dB < {min_rms_db:.1f} dB).")
    if leading_silence > max_leading_silence_sec:
        reasons.append(
            f"Jeda hening di frame 0 terlalu lama ({leading_silence:.2f}s > {max_leading_silence_sec:.2f}s)."
        )

    return {
        "file": str(media_path),
        "window_sec": window_sec,
        "rms_db": round(rms_db, 2),
        "leading_silence_sec": round(leading_silence, 3),
        "pass": len(reasons) == 0,
        "reasons": reasons,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="PCHKM First-Frame 0-3s Audio Gate")
    parser.add_argument("media", type=pathlib.Path)
    parser.add_argument("--max-lead-silence", type=float, default=0.65)
    parser.add_argument("--min-rms", type=float, default=-42.0)
    args = parser.parse_args()
    res = check_opening_audio(
        args.media,
        max_leading_silence_sec=args.max_lead_silence,
        min_rms_db=args.min_rms,
    )
    print(json.dumps(res, indent=2))
    if not res["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
