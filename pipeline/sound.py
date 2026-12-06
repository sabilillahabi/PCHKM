"""Sound design validator, license auditor (no CC BY-SA), silent-beat cutter, and -14 LUFS mixer.

Enforces RULES.md Section 4:
- Refuses to build without sound.yaml or with < 8 SFX (unless allow_demo=True).
- Rejects CC BY-SA licensed assets in sound_assets.yaml (Pixabay attribution-free preferred).
- Supports `mute_on_beats` AND structured `audio_cuts` (1-2s full BGM+ambience silence before scare).
- Mixes voice + ducked BGM + crossfaded ambience + causal SFX into stereo 48 kHz WAV normalized
  to -14.0 LUFS with -2.5 dBTP pre-AAC ceiling (final <= -1.5 dBTP).
"""

from __future__ import annotations

import os
import pathlib
import re
import tempfile
from typing import Any

from .common import (
    ASSETS_DIR,
    Episode,
    PipelineError,
    atomic_out,
    filter_script_flag,
    load_yaml,
    measure_loudness,
    probe_duration,
    run_cmd,
)
from .timeline import TimedSegment

SOUND_DIR = ASSETS_DIR / "sound"
STEREO_FMT = "aformat=sample_rates=48000:sample_fmts=fltp:channel_layouts=stereo"
TARGET_LUFS = -14.0
PRE_AAC_PEAK_DBTP = -2.5
MIN_SFX_PRODUCTION = 8
CC_BY_SA_RE = re.compile(r"cc[\s\-_]*by[\s\-_]*sa", re.IGNORECASE)


def audit_sound_licenses(sound_assets_path: pathlib.Path) -> list[str]:
    """Reject CC BY-SA assets in sound_assets.yaml (Lesson #38)."""
    if not sound_assets_path.exists():
        return [f"sound_assets.yaml tidak ditemukan: {sound_assets_path}"]
    data = load_yaml(sound_assets_path)
    errors: list[str] = []
    for entry in data.get("assets") or []:
        aid = str(entry.get("id", "unknown"))
        lic = str(entry.get("license", ""))
        src = str(entry.get("source", ""))
        if CC_BY_SA_RE.search(lic) or CC_BY_SA_RE.search(src):
            errors.append(f"Aset suara '{aid}' berlisensi CC BY-SA ('{lic}'): DILARANG. Ganti dengan Pixabay.")
    return errors


def validate_sound_config(
    ep: Episode,
    min_sfx: int = MIN_SFX_PRODUCTION,
    require_silent_beat: bool = True,
) -> list[str]:
    """Validate mandatory sound.yaml contract before building."""
    errors: list[str] = []
    if not ep.sound:
        return [f"sound.yaml wajib ada di {ep.dir / 'sound.yaml'} (build menolak tanpa sound.yaml)."]

    cfg = ep.sound
    if not (cfg.get("music") or {}).get("file"):
        errors.append("sound.yaml: bagian `music.file` wajib diisi.")
    if not (cfg.get("ambience") or []):
        errors.append("sound.yaml: minimal 1 lapisan `ambience` sesuai scene wajib diisi.")

    sfx = cfg.get("sfx") or {}
    if len(sfx) < min_sfx:
        errors.append(f"sound.yaml: hanya ada {len(sfx)} SFX; minimal wajib {min_sfx} SFX kausal per episode.")

    mute_beats = list((cfg.get("music") or {}).get("mute_on_beats") or [])
    audio_cuts = list(cfg.get("audio_cuts") or [])
    if require_silent_beat and not mute_beats and not audio_cuts:
        errors.append(
            "sound.yaml: wajib menyertakan minimal 1 momen hening total 1-2 detik via `mute_on_beats` atau `audio_cuts`."
        )
    for cut in audio_cuts:
        dur = float(cut.get("duration_sec", 0.0))
        if not (0.8 <= dur <= 2.5):
            errors.append(f"sound.yaml audio_cuts pada {cut.get('beat')}: duration_sec={dur} di luar rentang ideal 1-2s.")

    assets_manifest = ep.story_dir / "sound_assets.yaml"
    if assets_manifest.exists():
        errors.extend(audit_sound_licenses(assets_manifest))
    return errors


def _resolve_sound_file(name: str, sound_dir: pathlib.Path = SOUND_DIR) -> pathlib.Path:
    for ext in (".mp3", ".wav", ".ogg", ".flac", ".m4a"):
        cand = sound_dir / f"{name}{ext}"
        if cand.exists():
            return cand
    raise PipelineError(f"Aset suara '{name}' tidak ditemukan di {sound_dir} (jangan di-skip, import dulu!).")


def _trap_env(intervals: list[tuple[float, float]], ramp: float = 0.25) -> str:
    if not intervals:
        return "0"
    terms = [
        f"min(clip((t-{max(0.0, a - ramp):.3f})/{ramp:.3f},0,1),clip(({b + ramp:.3f}-t)/{ramp:.3f},0,1))"
        for a, b in intervals
    ]
    return "min(1," + "+".join(terms) + ")"


def _collect_mute_intervals(cfg: dict[str, Any], seg_map: dict[str, TimedSegment]) -> list[tuple[float, float]]:
    intervals: list[tuple[float, float]] = []
    for bid in (cfg.get("music") or {}).get("mute_on_beats") or []:
        seg = seg_map.get(str(bid))
        if seg:
            intervals.append((seg.start_sec, seg.end_sec))
    for cut in cfg.get("audio_cuts") or []:
        seg = seg_map.get(str(cut.get("beat", "")))
        if not seg:
            continue
        dur = float(cut.get("duration_sec", 1.5))
        at = cut.get("at", "start")
        if at == "start":
            t0 = seg.start_sec
        elif at == "end":
            t0 = max(0.0, seg.end_sec - dur)
        else:
            t0 = seg.start_sec + float(at)
        intervals.append((t0, t0 + dur))
    return sorted(intervals)


def mix_episode_audio(
    ep: Episode,
    segments: list[TimedSegment],
    out_wav: pathlib.Path,
    sound_dir: pathlib.Path = SOUND_DIR,
    min_sfx: int = MIN_SFX_PRODUCTION,
    target_lufs: float = TARGET_LUFS,
    pre_aac_peak: float = PRE_AAC_PEAK_DBTP,
) -> dict[str, Any]:
    """Render master episode audio (voice + ducked BGM + ambience + SFX + silent cuts) at -14 LUFS."""
    errs = validate_sound_config(ep, min_sfx=min_sfx)
    if errs:
        raise PipelineError("sound.yaml tidak lolos validasi:\n- " + "\n- ".join(errs))
    if not segments:
        raise PipelineError("Timeline kosong; tidak ada audio untuk di-mix.")

    cfg = ep.sound or {}
    total_dur = max(0.5, segments[-1].end_sec)
    seg_map = {s.beat.id: s for s in segments}
    speech_intervals = [(s.start_sec, s.speech_end_sec) for s in segments if s.audio_path]
    mute_intervals = _collect_mute_intervals(cfg, seg_map)

    inputs: list[str] = []
    filter_lines: list[str] = []
    in_idx = 0

    # 1. Base silent stereo canvas of exact total duration.
    filter_lines.append(f"aevalsrc=0:c=stereo:s=48000:d={total_dur:.3f}[base]")
    mix_labels = ["[base]"]

    # 2. Voice track (concatenated with exact beat start delays).
    voice_labels: list[str] = []
    for seg in segments:
        if not seg.audio_path or not seg.audio_path.exists():
            continue
        inputs.extend(["-i", str(seg.audio_path)])
        delay_ms = int(round(seg.start_sec * 1000))
        lbl = f"v{in_idx}"
        filter_lines.append(f"[{in_idx}:a]{STEREO_FMT},adelay={delay_ms}|{delay_ms}[{lbl}]")
        voice_labels.append(f"[{lbl}]")
        in_idx += 1
    if voice_labels:
        filter_lines.append(f"{''.join(voice_labels)}amix=inputs={len(voice_labels)}:normalize=0:duration=longest[voice_bus]")
        mix_labels.append("[voice_bus]")

    # 3. Music bed (looped to total_dur, ducked under voice, cut to 0 during silent beats!).
    mcfg = cfg.get("music") or {}
    m_path = _resolve_sound_file(str(mcfg["file"]), sound_dir)
    inputs.extend(["-stream_loop", "-1", "-i", str(m_path)])
    m_vol_db = float(mcfg.get("vol", -18.0))
    duck_db = float(mcfg.get("duck_under_voice", -5.0))
    duck_lin = 10.0 ** (duck_db / 20.0)
    speech_env = _trap_env(speech_intervals, ramp=0.25)
    mute_env = _trap_env(mute_intervals, ramp=0.15)
    vol_expr = f"(1-(1-{duck_lin:.4f})*({speech_env}))*(1-({mute_env}))"
    fade_in = float(mcfg.get("fade_in", 1.5))
    fade_out = float(mcfg.get("fade_out", 2.0))
    fo_start = max(0.0, total_dur - fade_out)
    filter_lines.append(
        f"[{in_idx}:a]{STEREO_FMT},atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,"
        f"volume={m_vol_db:.2f}dB,volume='{vol_expr}':eval=frame,"
        f"afade=t=in:st=0:d={fade_in:.2f},afade=t=out:st={fo_start:.3f}:d={fade_out:.2f}[music_bus]"
    )
    mix_labels.append("[music_bus]")
    in_idx += 1

    # 4. Ambience beds (muted during audio_cuts silent beats as well!).
    for a_i, acfg in enumerate(cfg.get("ambience") or []):
        s_from = seg_map.get(str(acfg.get("from", "")))
        s_to = seg_map.get(str(acfg.get("to", "")))
        if not s_from or not s_to:
            continue
        a_path = _resolve_sound_file(str(acfg["file"]), sound_dir)
        inputs.extend(["-stream_loop", "-1", "-i", str(a_path)])
        a_start = s_from.start_sec
        a_dur = max(0.2, s_to.end_sec - a_start)
        a_vol = float(acfg.get("vol", -16.0))
        delay_ms = int(round(a_start * 1000))
        lbl = f"amb{a_i}"
        amb_mute = f"(1-({mute_env}))"
        filter_lines.append(
            f"[{in_idx}:a]{STEREO_FMT},atrim=0:{a_dur:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.0, a_dur - 0.6):.3f}:d=0.6,"
            f"volume={a_vol:.2f}dB,adelay={delay_ms}|{delay_ms},volume='{amb_mute}':eval=frame[{lbl}]"
        )
        mix_labels.append(f"[{lbl}]")
        in_idx += 1

    # 5. Causal SFX one-shots (never muted by silent beats since SFX often triggers the scare return!).
    for s_i, (bid, scfg) in enumerate((cfg.get("sfx") or {}).items()):
        seg = seg_map.get(str(bid))
        if not seg:
            continue
        s_path = _resolve_sound_file(str(scfg["file"]), sound_dir)
        inputs.extend(["-i", str(s_path)])
        at = scfg.get("at", "start")
        if at == "start":
            t_off = seg.start_sec
        elif at == "end":
            t_off = seg.speech_end_sec
        else:
            t_off = seg.start_sec + float(at)
        delay_ms = max(0, int(round(t_off * 1000)))
        s_vol = float(scfg.get("vol", -8.0))
        lbl = f"sfx{s_i}"
        filter_lines.append(
            f"[{in_idx}:a]{STEREO_FMT},volume={s_vol:.2f}dB,adelay={delay_ms}|{delay_ms}[{lbl}]"
        )
        mix_labels.append(f"[{lbl}]")
        in_idx += 1

    # Final bus combine + trim to exact timeline length.
    filter_lines.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:normalize=0:duration=first,"
        f"atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS[raw_mix]"
    )

    with tempfile.TemporaryDirectory(prefix="pchkm_mix_") as tmp:
        tmp_p = pathlib.Path(tmp)
        fc_file = tmp_p / "mix.fc"
        fc_file.write_text(";\n".join(filter_lines), encoding="utf-8")
        raw_mix = tmp_p / "raw_mix.wav"
        run_cmd(
            ["ffmpeg", "-y", *inputs, filter_script_flag(), str(fc_file), "-map", "[raw_mix]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_f32le", str(raw_mix)],
            "audio stem mix",
        )

        # Iterative loudness normalization to exact -14.0 LUFS with -2.5 dBTP pre-AAC limiter.
        limit_lin = 10.0 ** (pre_aac_peak / 20.0)
        cur_in = raw_mix
        for pass_i in range(3):
            m_cur = measure_loudness(cur_in)
            diff = target_lufs - m_cur["lufs"]
            if pass_i > 0 and abs(diff) <= 0.35 and m_cur["true_peak_dbtp"] <= pre_aac_peak + 0.3:
                break
            nxt = tmp_p / f"norm_{pass_i}.wav"
            run_cmd(
                [
                    "ffmpeg", "-y", "-i", str(cur_in),
                    "-af", f"volume={diff:.2f}dB,alimiter=limit={limit_lin:.4f}:level=disabled:attack=3:release=40",
                    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(nxt),
                ],
                f"loudness normalize pass {pass_i + 1}",
            )
            cur_in = nxt

        tmp_out = atomic_out(out_wav)
        run_cmd(["ffmpeg", "-y", "-i", str(cur_in), "-c:a", "copy", str(tmp_out)], "copy final wav")
        os.replace(tmp_out, out_wav)

    final_meas = measure_loudness(out_wav)
    return {
        "out_wav": str(out_wav),
        "duration_sec": round(probe_duration(out_wav), 3),
        "lufs": final_meas["lufs"],
        "true_peak_dbtp": final_meas["true_peak_dbtp"],
        "silent_cuts_count": len(mute_intervals),
        "sfx_count": len(cfg.get("sfx") or {}),
    }
