"""Brand channel configuration loader, voice-lock enforcement, and watermark/outro specs."""

from __future__ import annotations

import pathlib
from typing import Any

from .common import CHANNELS_DIR, Episode, PipelineError, load_yaml


def load_channel(channel_slug: str = "kemenyan-malam") -> dict[str, Any]:
    """Load channels/<slug>.yaml brand contract."""
    path = CHANNELS_DIR / f"{channel_slug}.yaml"
    return load_yaml(path)


def validate_channel_voice_locks(ep: Episode, channel_cfg: dict[str, Any] | None = None) -> list[str]:
    """Enforce Kemenyan Malam voice locks from RULES.md Section 4.

    Checks:
    - Male narrator locked to Varo; female narrator locked to Aoede.
    - Outro voice (Vindemiatrix) MUST NEVER be assigned to any story character.
    - Max 4 distinct speaking roles per one-shot.
    """
    ch = channel_cfg or load_channel(str(ep.story.get("channel", "kemenyan-malam")))
    errors: list[str] = []

    voices_map = ep.story.get("gemini_voices") or {}
    locked_narrators = ch.get("narrator_voices") or {}
    allowed_narrators = {str(v).strip().lower() for v in locked_narrators.values() if v}
    outro_voice = str(ch.get("outro_voice", "Vindemiatrix")).strip().lower()

    nar_cfg = voices_map.get("narrator") or {}
    nar_voice = str(nar_cfg.get("voice", "")).strip()
    if not nar_voice:
        errors.append("gemini_voices.narrator.voice belum diisi di story.yaml")
    elif allowed_narrators and nar_voice.lower() not in allowed_narrators:
        errors.append(
            f"Voice narator '{nar_voice}' melanggar brand lock channel '{ch.get('name')}': "
            f"wajib salah satu dari {sorted(locked_narrators.values())}"
        )

    for spk, cfg in voices_map.items():
        vname = str((cfg or {}).get("voice", "")).strip()
        if vname and vname.lower() == outro_voice:
            errors.append(
                f"Tokoh '{spk}' memakai voice outro '{vname}'. Voice outro channel tidak boleh dipakai tokoh cerita."
            )

    if ep.format == "oneshot":
        active_speakers = {b.speaker.lower() for b in ep.beats if b.text.strip()}
        if len(active_speakers) > 4:
            errors.append(
                f"One-shot memiliki {len(active_speakers)} peran bersuara ({sorted(active_speakers)}); batas maksimal 4."
            )

    return errors


def watermark_drawtext_filter(channel_cfg: dict[str, Any], aspect: str = "16x9") -> str | None:
    """Return FFmpeg drawtext filter string for plain-text + soft drop-shadow watermark (no box)."""
    wm = channel_cfg.get("watermark") or {}
    if not wm.get("enabled", True):
        return None
    text = str(wm.get("text", channel_cfg.get("name", "Kemenyan Malam"))).replace(":", "\\:").replace("'", "")
    opacity = float(wm.get("opacity", 0.6))
    color = str(channel_cfg.get("text_color", "#E8E2D6")).lstrip("#")

    if aspect == "9x16":
        fontsize = 28
        x_expr = "(w-text_w)/2"
        y_expr = "128"
    else:
        fontsize = 26
        x_expr = "w-text_w-36"
        y_expr = "h-text_h-30"

    return (
        f"drawtext=text='{text}':fontcolor=0x{color}@{opacity:.2f}:fontsize={fontsize}"
        f":x={x_expr}:y={y_expr}:shadowcolor=black@0.65:shadowx=2:shadowy=2:box=0"
    )


def outro_card_spec(channel_cfg: dict[str, Any]) -> dict[str, Any]:
    """Return layout spec for the 16:9 Long-form pure-black channel outro."""
    return {
        "tagline": str(channel_cfg.get("tagline", "")),
        "signature": str(channel_cfg.get("signature", channel_cfg.get("name", "Kemenyan Malam"))),
        "text_color": str(channel_cfg.get("text_color", "#E8E2D6")),
        "voice": str(channel_cfg.get("outro_voice", "Vindemiatrix")),
        "style": str(channel_cfg.get("outro_style", "")),
    }
