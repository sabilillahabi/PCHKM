"""Live Release Validation Suite (Jepeng Audit Findings 4, 5, 6):

- Finding 4: Real faster-whisper Indonesian TTS integrity (A07), repace lock, and measured word timings (A06).
- Finding 5: Real Blender 4.0.2 B01-B04 smoke render (multi-stage, OTS/reverse, pose/variants/expression_track,
  attached_props, action_events contact/SFX, Z0/Z1 sky blend) + FFmpeg mux + strict release-check.
- Finding 6: Actual B05 Blender 4.0.2 benchmark matrix (cold per-shot vs scene-batched vs cache hit vs preview).

Uses isolated tmp_path fixtures only; NEVER modifies stories/kopi-pahit-pos-ronda/.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
from typing import Any

import numpy as np
import pytest
import yaml
from PIL import Image, ImageDraw

from engine.camera_rig import validate_multistage_scenes
from engine.render_shot import render_episode_batched, run_render_benchmark
from pipeline.common import Episode, PipelineError, load_episode, measure_loudness
from pipeline.continuity import validate_continuity_manifest
from pipeline.mux import mux_final_video
from pipeline.prompts import build_multistage_diorama_prompts, build_prop_prompts
from pipeline.repace import repace_episode
from pipeline.review import review_episode
from pipeline.sound import mix_episode_audio
from pipeline.timeline import build_timeline, verify_subtitle_timing, write_srt_timed
from pipeline.whisper_sync import (
    transcribe_audio_cached,
    validate_tts_wav_integrity,
)
from tests.test_phase2 import _write_tone_wav

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
EVIDENCE_PATH = pathlib.Path("/tmp/pchkm_release_evidence.json")


def _record_evidence(key: str, data: dict[str, Any]) -> None:
    cur: dict[str, Any] = {}
    if EVIDENCE_PATH.exists():
        try:
            cur = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
        except Exception:
            cur = {}
    cur[key] = data
    EVIDENCE_PATH.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _synth_id_wav(text: str, out_wav: pathlib.Path) -> pathlib.Path:
    """Synthesize real spoken Indonesian WAV (24 kHz mono PCM16) via gTTS or espeak-ng fallback."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_src = out_wav.with_suffix(".mp3")
    try:
        from gtts import gTTS

        gTTS(text=text, lang="id").save(str(tmp_src))
    except Exception:
        tmp_src = out_wav.with_suffix(".espeak.wav")
        subprocess.run(["espeak-ng", "-v", "id", "-w", str(tmp_src), text], check=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(tmp_src),
            "-af", "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04",
            "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if tmp_src.exists():
        tmp_src.unlink()
    return out_wav


def _write_textured_card_png(
    path: pathlib.Path,
    size: tuple[int, int],
    base_rgba: tuple[int, int, int, int],
    accent_rgba: tuple[int, int, int, int],
    transparent_border: bool = False,
) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGBA", size, (0, 0, 0, 0) if transparent_border else base_rgba)
    dr = ImageDraw.Draw(im)
    w, h = size
    margin_x = max(2, w // 8) if transparent_border else 0
    margin_y = max(2, h // 8) if transparent_border else 0
    dr.rectangle([margin_x, margin_y, w - 1 - margin_x, h - 1 - margin_y], fill=base_rgba)
    dr.ellipse([w // 4, h // 4, (3 * w) // 4, (3 * h) // 4], fill=accent_rgba)
    dr.rectangle([w // 5, h // 2 - 4, (4 * w) // 5, h // 2 + 4], fill=(220, 210, 180, 255))
    im.save(path, format="PNG")
    return path


def _build_rig_anchors(assets_dir: pathlib.Path) -> pathlib.Path:
    parts_dir = assets_dir / "bayu_parts"
    tense_png = _write_textured_card_png(parts_dir / "head_tense.png", (64, 64), (210, 170, 140, 255), (160, 40, 40, 255), True)
    neutral_png = _write_textured_card_png(parts_dir / "head_neutral.png", (64, 64), (200, 175, 150, 255), (40, 50, 60, 255), True)
    torso_png = _write_textured_card_png(parts_dir / "torso.png", (96, 128), (42, 68, 92, 255), (180, 190, 200, 255), True)
    pelvis_png = _write_textured_card_png(parts_dir / "pelvis.png", (80, 48), (30, 38, 48, 255), (90, 100, 110, 255), True)
    arm_png = _write_textured_card_png(parts_dir / "arm.png", (48, 96), (52, 78, 102, 255), (195, 165, 140, 255), True)
    leg_png = _write_textured_card_png(parts_dir / "leg.png", (48, 96), (28, 34, 42, 255), (70, 80, 92, 255), True)
    foot_png = _write_textured_card_png(parts_dir / "foot.png", (48, 32), (24, 24, 28, 255), (120, 110, 95, 255), True)

    anchors = {
        "character": "bayu",
        "flashlight_hand": "left",
        "parts": {
            "pelvis": {"parent": None, "local_offset_xz_m": [0.0, 0.85], "depth_y_offset_m": 0.0, "file": str(pelvis_png), "size_m": [0.32, 0.20], "pivot_uv": [0.5, 0.5]},
            "thigh_L": {"parent": "pelvis", "local_offset_xz_m": [0.08, -0.05], "depth_y_offset_m": 0.01, "file": str(leg_png), "size_m": [0.14, 0.42], "pivot_uv": [0.5, 0.9]},
            "calf_L": {"parent": "thigh_L", "local_offset_xz_m": [0.0, -0.38], "depth_y_offset_m": 0.02, "file": str(leg_png), "size_m": [0.12, 0.40], "pivot_uv": [0.5, 0.9]},
            "foot_L": {"parent": "calf_L", "local_offset_xz_m": [0.02, -0.36], "depth_y_offset_m": 0.02, "file": str(foot_png), "size_m": [0.18, 0.08], "pivot_uv": [0.3, 0.8]},
            "thigh_R": {"parent": "pelvis", "local_offset_xz_m": [-0.08, -0.05], "depth_y_offset_m": -0.01, "file": str(leg_png), "size_m": [0.14, 0.42], "pivot_uv": [0.5, 0.9]},
            "calf_R": {"parent": "thigh_R", "local_offset_xz_m": [0.0, -0.38], "depth_y_offset_m": -0.01, "file": str(leg_png), "size_m": [0.12, 0.40], "pivot_uv": [0.5, 0.9]},
            "foot_R": {"parent": "calf_R", "local_offset_xz_m": [-0.02, -0.36], "depth_y_offset_m": -0.01, "file": str(foot_png), "size_m": [0.18, 0.08], "pivot_uv": [0.7, 0.8]},
            "torso": {"parent": "pelvis", "local_offset_xz_m": [0.0, 0.08], "depth_y_offset_m": 0.0, "file": str(torso_png), "size_m": [0.36, 0.52], "pivot_uv": [0.5, 0.1]},
            "head_neutral": {
                "parent": "torso",
                "local_offset_xz_m": [0.0, 0.46],
                "depth_y_offset_m": -0.01,
                "file": str(neutral_png),
                "size_m": [0.24, 0.26],
                "pivot_uv": [0.5, 0.1],
                "variants": {"head_tense": str(tense_png)},
            },
            "arm_upper_L": {"parent": "torso", "local_offset_xz_m": [0.18, 0.40], "depth_y_offset_m": -0.02, "file": str(arm_png), "size_m": [0.12, 0.30], "pivot_uv": [0.5, 0.9]},
            "arm_lower_L": {"parent": "arm_upper_L", "local_offset_xz_m": [0.0, -0.26], "depth_y_offset_m": -0.03, "file": str(arm_png), "size_m": [0.10, 0.28], "pivot_uv": [0.5, 0.9]},
            "arm_upper_R": {"parent": "torso", "local_offset_xz_m": [-0.18, 0.40], "depth_y_offset_m": 0.02, "file": str(arm_png), "size_m": [0.12, 0.30], "pivot_uv": [0.5, 0.9]},
            "arm_lower_R": {"parent": "arm_upper_R", "local_offset_xz_m": [0.0, -0.26], "depth_y_offset_m": 0.03, "file": str(arm_png), "size_m": [0.10, 0.28], "pivot_uv": [0.5, 0.9]},
        },
    }
    ap = parts_dir / "rig_anchors.json"
    ap.write_text(json.dumps(anchors, indent=2), encoding="utf-8")
    return ap


def _make_base_story_yamls(
    root: pathlib.Path,
    slug: str,
    beats: list[dict[str, Any]],
    sound: dict[str, Any],
    char_turnaround: str = "assets/char_turn.png",
    variants: dict[str, str] | None = None,
) -> pathlib.Path:
    story_dir = root / "stories" / slug
    ep_dir = story_dir / "episodes" / "ep01"
    ep_dir.mkdir(parents=True, exist_ok=True)
    _write_textured_card_png(story_dir / char_turnaround, (64, 64), (80, 90, 100, 255), (200, 180, 150, 255))
    for vrel in (variants or {}).values():
        _write_textured_card_png(story_dir / vrel, (48, 96), (90, 120, 140, 255), (235, 225, 190, 255), True)

    story = {
        "title": "Pos Ronda Malam",
        "slug": slug,
        "format": "oneshot",
        "channel": "kemenyan-malam",
        "tts_engine": "gemini-3.8-flash-tts",
        "gemini_language": "id-ID",
        "gemini_voices": {
            "narrator": {"voice": "Varo", "style": "Rendah dan tenang."},
        },
        "characters": [
            {
                "name": "bayu",
                "character_block": "Young Javanese man wearing dark navy flannel",
                "wardrobe": "flannel navy",
                "turnaround": char_turnaround,
                "variants": variants or {},
                "effect": "none",
            }
        ],
    }
    script = {
        "episode": 1,
        "title": "Pos Ronda Malam",
        "youtube_title": "Ada Suara Ketukan dari Pintu Pos Ronda Tengah Malam",
        "thumbnail": {"beat": beats[0]["id"], "text": "SIAPA MENGETUK?"},
        "tts": {"locked": False},
        "parts": [{"part": 1, "title": "Pos Ronda", "beats": beats}],
    }
    styles = {"beats": {b["id"]: {"slow": False, "style": "Tenang dan jelas."} for b in beats[:1]}}
    publish_md = """# Publish
## 1. Judul & Thumbnail
- **Judul YouTube:**
  `Ada Suara Ketukan dari Pintu Pos Ronda Tengah Malam`
- **Teks Thumbnail 16:9:**
  `SIAPA MENGETUK?`

## 2. Deskripsi YouTube
Pintu pos ronda terbuka di tengah kabut malam saat Bayu melihat gelas kopi hangat dan sosok pucat di balik gapura batu.
Cerita horor Jawa pedesaan Kemenyan Malam.

### Hashtag
- **YouTube Shorts (3):** `#KemenyanMalam #CeritaHoror #HororJawa`
- **YouTube Long-Form (5):** `#KemenyanMalam #CeritaHoror #HororJawa #PapercraftHorror #KisahMisteri`

## 3. Kolom Tag YouTube Studio
`kemenyan malam, cerita horor jawa, animasi papercraft horor, pos ronda tengah malam, kisah misteri jawa, horor lokal indonesia, gapura batu kuburan, kopi hangat pos ronda, stop motion horor, cerita horor singkat`

## 4. Pinned Comment
- **Pinned Comment:**
  `Menurutmu sosok di balik gapura batu itu penjaga lama atau pengikut dari rumah kosong?`
"""
    (story_dir / "story.yaml").write_text(yaml.safe_dump(story, sort_keys=False), encoding="utf-8")
    (ep_dir / "script.yaml").write_text(yaml.safe_dump(script, sort_keys=False), encoding="utf-8")
    (ep_dir / "styles.yaml").write_text(yaml.safe_dump(styles, sort_keys=False), encoding="utf-8")
    (ep_dir / "sound.yaml").write_text(yaml.safe_dump(sound, sort_keys=False), encoding="utf-8")
    (ep_dir / "publish.md").write_text(publish_md, encoding="utf-8")
    return ep_dir


def test_live_faster_whisper_tts_integrity_repace_and_word_timing(tmp_path: pathlib.Path) -> None:
    """Finding 4: Live faster-whisper A07 TTS integrity, mandatory repace gate, and A06 word timings (no mock)."""
    beats_ok = [
        {"id": "b001", "speaker": "narrator", "shot": "s01", "pause_after": 0.30, "text": "Pintu rumah kosong itu terbuka pelan di tengah malam."},
        {"id": "b002", "speaker": "narrator", "shot": "s02", "pause_after": 0.30, "text": "Bayu melihat gelas kopi hangat di atas meja kayu."},
    ]
    sound_cfg = {
        "music": {"file": "bgm_dark", "vol": -18, "duck_under_voice": -5, "fade_in": 0.3, "fade_out": 0.3, "mute_on_beats": ["b002"]},
        "ambience": [{"file": "amb_night", "from": "b001", "to": "b002", "vol": -16}],
        "sfx": {f"b{i:03d}": {"file": "sfx_hit", "at": "start", "vol": -10} for i in range(1, 9)},
    }
    sound_dir = tmp_path / "sound_lib"
    _write_tone_wav(sound_dir / "bgm_dark.wav", duration_sec=3.0, freq_hz=90.0, amp=0.18)
    _write_tone_wav(sound_dir / "amb_night.wav", duration_sec=3.0, freq_hz=140.0, amp=0.12)
    _write_tone_wav(sound_dir / "sfx_hit.wav", duration_sec=0.4, freq_hz=65.0, amp=0.45)

    ep_ok_dir = _make_base_story_yamls(tmp_path / "clean_root", "live-fw", beats_ok, sound_cfg)
    ep_ok = load_episode("live-fw", 1, stories_root=tmp_path / "clean_root/stories")
    for b in ep_ok.beats:
        w = _synth_id_wav(b.text, ep_ok.audio_path(b.key))
        raw_p = ep_ok.audio_dir / "raw" / f"{b.key}.wav"
        raw_p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(w, raw_p)

    # 1. Live faster-whisper A07 validation on real Indonesian speech WAV (no mock transcriber!)
    wcache = tmp_path / "whisper_cache"
    raw_tr = transcribe_audio_cached(ep_ok.audio_path(ep_ok.beats[0].key), cache_dir=wcache, transcriber=None)
    assert raw_tr["available"] is True
    assert raw_tr["engine"] == "faster-whisper"
    assert len(raw_tr["words"]) >= 5

    r1 = validate_tts_wav_integrity(ep_ok.beats[0], ep_ok.audio_path(ep_ok.beats[0].key), transcriber=None, cache_dir=wcache)
    r2 = validate_tts_wav_integrity(ep_ok.beats[0], ep_ok.audio_path(ep_ok.beats[0].key), transcriber=None, cache_dir=wcache)
    assert r1["pass"] is True, r1
    assert r1["similarity"] >= 0.65
    assert r2["cache_hit"] is True

    # 2. Defective repeated-take WAV fails live faster-whisper A07 check & blocks repace tts.locked!
    ep_bad_dir = _make_base_story_yamls(tmp_path / "bad_root", "live-fw-bad", beats_ok[:1], sound_cfg)
    ep_bad = load_episode("live-fw-bad", 1, stories_root=tmp_path / "bad_root/stories")
    bad_wav = ep_bad.audio_path(ep_bad.beats[0].key)
    _synth_id_wav(
        "Pintu rumah kosong pintu rumah kosong itu terbuka pelan di tengah malam.",
        bad_wav,
    )
    bad_raw = ep_bad.audio_dir / "raw" / f"{ep_bad.beats[0].key}.wav"
    bad_raw.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(bad_wav, bad_raw)

    r_bad = validate_tts_wav_integrity(ep_bad.beats[0], bad_wav, transcriber=None, cache_dir=tmp_path / "bad_cache")
    assert r_bad["pass"] is False and r_bad["status"] == "NEEDS_FIX"
    with pytest.raises(PipelineError, match="TTS integrity"):
        repace_episode(ep_bad, tempo=1.05, max_gap=0.8, beat_filter={"b001"}, transcriber=None)
    assert load_episode("live-fw-bad", 1, stories_root=tmp_path / "bad_root/stories").tts_locked is False

    # 3. Clean repace passes mandatory A07 via live faster-whisper and locks script.yaml!
    rep_ok = repace_episode(ep_ok, tempo=1.05, max_gap=0.8, beat_filter={"b001", "b002"}, transcriber=None)
    assert rep_ok["locked"] is True and rep_ok["tts_integrity"]["pass"] is True

    # 4. Build timeline + real mix + live faster-whisper measured SRT + .timing.json (0 fallbacks!)
    segs = build_timeline(ep_ok, mode="shorts")
    mix_wav = ep_ok.output_dir / "mix_shorts.wav"
    mix_episode_audio(ep_ok, segs, mix_wav, sound_dir=sound_dir)

    srt_path = ep_ok.output_dir / "captions_shorts.srt"
    srt_res = write_srt_timed(segs, srt_path, audio_path=mix_wav, transcriber=None, cache_dir=wcache)
    assert srt_res["fallback_beats"] == []
    assert srt_res["whisper_beats"] == ["b001", "b002"]
    sub_ver = verify_subtitle_timing(srt_path, require_timing_report=True)
    assert sub_ver["pass"] is True and sub_ver["cue_count"] >= 2

    _record_evidence(
        "finding_4_live_whisper",
        {
            "engine": raw_tr["engine"],
            "model": raw_tr.get("model", "base"),
            "clean_transcript": raw_tr["text"],
            "clean_words": len(raw_tr["words"]),
            "clean_similarity": r1["similarity"],
            "cache_hit_on_recheck": r2["cache_hit"],
            "bad_repeat_status": r_bad["status"],
            "bad_repeat_reasons": r_bad["reasons"],
            "repace_locked": rep_ok["locked"],
            "whisper_beats": srt_res["whisper_beats"],
            "fallback_beats": srt_res["fallback_beats"],
            "cue_count": sub_ver["cue_count"],
        },
    )


def test_real_blender_b01_b04_smoke_mux_and_release_check(tmp_path: pathlib.Path) -> None:
    """Finding 5: Real Blender 4.0.2 smoke render for B01-B04 + real FFmpeg mux + strict release-check."""
    if shutil.which("blender") is None:
        pytest.skip("blender binary not installed")

    beats = [
        {
            "id": "b001", "speaker": "narrator", "shot": "sh01", "pause_after": 0.12,
            "characters_in_scene": ["bayu"],
            "wardrobe": {"bayu": "flannel navy"},
            "props": [
                {"name": "kentongan", "state": "on-ground", "owner": "bayu", "location": "pos_ronda"},
                {"name": "prop_hp", "state": "in-hand", "owner": "bayu", "location": "tangan_kanan_bayu"},
            ],
            "posture": {"bayu": "sitting"},
            "location_time": {"location": "pos_ronda_malam", "time": "night"},
            "action": "Bayu duduk memukul kentongan di pos ronda",
            "transition": "cut",
            "shot_type": "medium",
            "eyeline": "off-camera-right",
            "intent": "establish",
            "reveal": {"type": "none", "timing": None},
            "text": "Pintu rumah kosong terbuka di malam hari.",
        },
        {
            "id": "b002", "speaker": "narrator", "shot": "sh02", "pause_after": 0.12,
            "characters_in_scene": ["bayu"],
            "wardrobe": {"bayu": "flannel navy"},
            "props": [
                {"name": "kentongan", "state": "on-ground", "owner": "bayu", "location": "pos_ronda"},
                {"name": "prop_hp", "state": "in-hand", "owner": "bayu", "location": "tangan_kanan_bayu"},
            ],
            "posture": {"bayu": "sitting"},
            "location_time": {"location": "pos_ronda_malam", "time": "night"},
            "action": "Bayu melihat gelas kopi dari sudut bahu",
            "transition": "cut",
            "shot_type": "over-the-shoulder",
            "eyeline": "at-subject",
            "intent": "reaction",
            "reveal": {"type": "object-reveal", "timing": "b002"},
            "text": "Gelas kopi hangat ada di meja kayu.",
        },
        {
            "id": "b003", "speaker": "narrator", "shot": "sh03", "pause_after": 0.12,
            "characters_in_scene": ["bayu"],
            "wardrobe": {"bayu": "flannel navy"},
            "props": [
                {"name": "kentongan", "state": "on-ground", "owner": "bayu", "location": "jalan_desa"},
                {"name": "prop_hp", "state": "in-hand", "owner": "bayu", "location": "tangan_kanan_bayu"},
            ],
            "posture": {"bayu": "standing"},
            "location_time": {"location": "jalan_desa_gelap", "time": "night"},
            "action": "Bayu berdiri menoleh ke arah gapura batu",
            "transition": "cut",
            "shot_type": "close-up",
            "eyeline": "camera",
            "intent": "scare",
            "reveal": {"type": "identity-reveal", "timing": "b003"},
            "text": "Sosok pucat berdiri di balik pintu kayu.",
        },
    ]
    sound_cfg = {
        "music": {"file": "bgm_dark", "vol": -18, "duck_under_voice": -5, "fade_in": 0.3, "fade_out": 0.3, "mute_on_beats": ["b002"]},
        "ambience": [{"file": "amb_night", "from": "b001", "to": "b003", "vol": -16}],
        "sfx": {
            "b001": {"file": "sfx_hit", "at": 0.5, "vol": -8},
            **{f"b{i:03d}": {"file": "sfx_hit", "at": "start", "vol": -10} for i in range(2, 9)},
        },
    }
    sound_dir = tmp_path / "sound_lib"
    _write_tone_wav(sound_dir / "bgm_dark.wav", duration_sec=3.0, freq_hz=90.0, amp=0.18)
    _write_tone_wav(sound_dir / "amb_night.wav", duration_sec=3.0, freq_hz=140.0, amp=0.12)
    _write_tone_wav(sound_dir / "sfx_hit.wav", duration_sec=0.4, freq_hz=65.0, amp=0.45)

    ep_dir = _make_base_story_yamls(
        tmp_path,
        "live-smoke",
        beats,
        sound_cfg,
        variants={"hand_hp_R": "assets/bayu_hand_hp_R.png"},
    )
    ep = load_episode("live-smoke", 1, stories_root=tmp_path / "stories")
    for b in ep.beats:
        w = _synth_id_wav(b.text, ep.audio_path(b.key))
        raw_p = ep.audio_dir / "raw" / f"{b.key}.wav"
        raw_p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(w, raw_p)

    # Enforce mandatory A07 before tts.locked on this smoke episode too
    repace_episode(ep, tempo=1.12, max_gap=0.5, transcriber=None)
    ep = load_episode("live-smoke", 1, stories_root=tmp_path / "stories")
    segs = build_timeline(ep, mode="shorts")
    dur_by_beat = {s.beat.id: round(s.end_sec - s.start_sec, 3) for s in segs}

    # Generate real diorama stage PNGs (two distinct color-coded 6-layer stages), prop PNGs, and articulated rig
    diorama_dir = ep.story_dir / "assets" / "diorama"
    anchors_path = _build_rig_anchors(ep.story_dir / "assets")
    hp_png = _write_textured_card_png(ep.story_dir / "assets" / "prop_hp.png", (32, 64), (25, 35, 50, 255), (140, 220, 255, 255), True)
    kentongan_png = _write_textured_card_png(diorama_dir / "prop_kentongan.png", (48, 128), (78, 52, 34, 255), (165, 118, 72, 255), True)
    ground_png = _write_textured_card_png(diorama_dir / "ground.png", (128, 128), (28, 34, 28, 255), (45, 52, 42, 255), False)

    def _stage_layers(prefix: str, sky_c: tuple[int, int, int, int], mid_c: tuple[int, int, int, int]) -> list[dict[str, Any]]:
        z0 = _write_textured_card_png(diorama_dir / f"{prefix}_z0.png", (192, 108), sky_c, (220, 195, 130, 255), False)
        z1 = _write_textured_card_png(diorama_dir / f"{prefix}_z1.png", (192, 108), (sky_c[0] // 2 + 10, sky_c[1] // 2 + 18, sky_c[2] // 2 + 24, 255), (120, 140, 150, 255), True)
        z2 = _write_textured_card_png(diorama_dir / f"{prefix}_z2.png", (160, 96), mid_c, (90, 100, 110, 255), True)
        z3 = _write_textured_card_png(diorama_dir / f"{prefix}_z3.png", (128, 96), (mid_c[0] + 15, mid_c[1] + 12, mid_c[2] + 8, 255), (185, 165, 115, 255), True)
        z5 = _write_textured_card_png(diorama_dir / f"{prefix}_z5.png", (96, 96), (18, 28, 22, 255), (40, 68, 48, 255), True)
        return [
            {"id": "z0_sky_clouds", "asset": str(z0), "pos": [0.0, 12.0, -1.0], "width_m": 28.0, "height_m": 14.0, "pivot_uv": [0.5, 0.0], "is_sky_backdrop": True, "cast_shadow": False},
            {"id": "z1_horizon_hills", "asset": str(z1), "pos": [0.0, 9.5, -0.3], "width_m": 24.0, "height_m": 9.0, "pivot_uv": [0.5, 0.0], "cast_shadow": False},
            {"id": "z2_mid_back", "asset": str(z2), "pos": [0.0, 6.8, 0.0], "width_m": 18.0, "height_m": 6.0, "pivot_uv": [0.5, 0.0], "cardstock_mm": 3.5},
            {"id": "z3_main_gate", "asset": str(z3), "pos": [0.2, 4.2, 0.0], "width_m": 7.5, "height_m": 3.8, "pivot_uv": [0.5, 0.0], "cardstock_mm": 3.5},
            {"id": "prop_kentongan_hanging", "asset": str(kentongan_png), "pos": [-0.9, 2.2, 1.3], "width_m": 0.18, "height_m": 0.55, "pivot_uv": [0.5, 0.9], "wind_sway": {"amplitude_deg": 0.0, "bursts": [[0.5, 0.95, 12.0]]}},
            {"id": "z5_fg_branch", "asset": str(z5), "pos": [-2.8, 0.8, 2.6], "width_m": 2.4, "height_m": 1.6, "pivot_uv": [0.05, 0.9], "cardstock_mm": 3.0},
        ]

    stage_pos_layers = _stage_layers("pos", (38, 48, 72, 255), (54, 48, 44, 255))
    stage_jalan_layers = _stage_layers("jalan", (18, 62, 74, 255), (28, 78, 86, 255))

    blocking_cfg = {
        "episode": 1,
        "render_profile": {"fps": 24, "rig_fps": 12, "camera_fps": 24, "transparent_max_bounces": 24, "use_denoising": False},
        "scenes": {
            "stage_pos": {
                "location_desc": "pos ronda kayu gelap beratap rumbia di pinggir sawah berkabut",
                "lights": {
                    "ambient_tint": {"color": "#1c262c", "strength": 0.38},
                    "horizon_backlight": {"pos": [0.0, 11.0, 3.0], "size_x": 10.0, "size_y": 4.5, "color": "#DFD3B0", "energy": 420.0},
                    "moon_rim": {"rot_deg": [50.0, 14.0, -28.0], "color": "#9BB6C6", "energy": 1.15},
                    "stage_fill": {"pos": [-1.2, -2.5, 3.2], "size_x": 8.0, "size_y": 4.0, "color": "#8EA8B6", "energy": 200.0},
                },
                "ground": {"asset": str(ground_png), "width_m": 18.0, "depth_m": 15.0, "center_y": 5.0, "z_height": 0.0, "tilt_deg": 0.8},
                "layers": stage_pos_layers,
            },
            "stage_jalan": {
                "location_desc": "jalan setapak desa berkabut menghadap gapura batu tua dari arah berlawanan",
                "stage_role": "reverse",
                "lights": {
                    "ambient_tint": {"color": "#143038", "strength": 0.42},
                    "horizon_backlight": {"pos": [0.0, 11.0, 3.0], "size_x": 10.0, "size_y": 4.5, "color": "#9CE0DC", "energy": 460.0},
                    "moon_rim": {"rot_deg": [48.0, -12.0, 22.0], "color": "#8CE0E8", "energy": 1.25},
                    "stage_fill": {"pos": [1.0, -2.5, 3.2], "size_x": 8.0, "size_y": 4.0, "color": "#7CC0CA", "energy": 220.0},
                },
                "ground": {"asset": str(ground_png), "width_m": 18.0, "depth_m": 15.0, "center_y": 5.0, "z_height": 0.0, "tilt_deg": 0.8},
                "layers": stage_jalan_layers,
            },
        },
        "shots": [
            {
                "id": "sh01",
                "scene": "stage_pos",
                "beats": ["b001"],
                "duration_sec": dur_by_beat["b001"],
                "shot_type": "medium",
                "eyeline": "off-camera-right",
                "camera_side": "front",
                "intent": "establish",
                "reveal": {"type": "none", "timing": None},
                "action_events": [
                    {"name": "pukul_kentongan", "actor": "bayu", "rig_part": "arm_lower_L_deg", "target_prop": "prop_kentongan_hanging", "time_sec": 0.5, "sfx_beat": "b001"}
                ],
                "cameras": {
                    "landscape_16x9": {
                        "keyframes": [
                            {"time_sec": 0.0, "pos": [-0.35, -3.5, 1.35], "look_at": [0.0, 2.0, 1.20], "lens_mm": 35.0, "easing": "hold"},
                            {"time_sec": 0.4, "pos": [-0.35, -3.5, 1.35], "look_at": [0.0, 2.0, 1.20], "lens_mm": 35.0, "easing": "snap_push"},
                            {"time_sec": dur_by_beat["b001"], "pos": [0.25, -2.2, 1.32], "look_at": [-0.15, 2.0, 1.22], "lens_mm": 42.0, "easing": "linear"},
                        ]
                    }
                },
            },
            {
                "id": "sh02",
                "scene": "stage_pos",
                "beats": ["b002"],
                "duration_sec": dur_by_beat["b002"],
                "shot_type": "over-the-shoulder",
                "eyeline": "at-subject",
                "camera_side": "ots_left",
                "intent": "reaction",
                "reveal": {"type": "object-reveal", "timing": "b002"},
                "cameras": {
                    "landscape_16x9": {
                        "start_pos": [-0.75, -3.3, 1.40],
                        "end_pos": [-0.65, -2.7, 1.38],
                        "look_at": [0.10, 2.2, 1.22],
                        "lens_mm": 38.0,
                        "easing": "ease_in",
                    }
                },
            },
            {
                "id": "sh03",
                "scene": "stage_jalan",
                "beats": ["b003"],
                "duration_sec": dur_by_beat["b003"],
                "shot_type": "close-up",
                "eyeline": "camera",
                "camera_side": "reverse",
                "intent": "scare",
                "reveal": {"type": "identity-reveal", "timing": "b003"},
                "cameras": {
                    "landscape_16x9": {
                        "start_pos": [0.20, -2.9, 1.35],
                        "end_pos": [0.0, -2.1, 1.30],
                        "look_at": [0.0, 2.0, 1.25],
                        "lens_mm": 45.0,
                        "easing": "snap_push",
                    }
                },
            },
        ],
    }

    char_base_sh01 = {
        "name": "bayu",
        "anchors": str(anchors_path),
        "pos": [-0.45, 1.85, 0.0],
        "scale": 1.0,
        "pose": "sitting",
        "rot_z_deg": 8.0,
        "flip_x": False,
        "flashlight_on": False,
        "part_variants": {"arm_lower_R": "hand_hp_R"},
        "attached_props": [
            {
                "id": "prop_hp",
                "socket": "arm_lower_R",
                "asset": str(hp_png),
                "size_m": [0.08, 0.15],
                "pivot_uv": [0.5, 0.2],
                "offset_xyz": [0.02, -0.02, -0.18],
                "rot_deg": [0.0, 0.0, 0.0],
                "emission_strength": 0.4,
            }
        ],
        "anim": {
            "expression_track": [
                {"time_sec": 0.0, "expression": "neutral"},
                {"time_sec": 0.5, "expression": "tense"},
            ]
        },
    }
    char_base_sh02 = dict(char_base_sh01, pos=[-0.40, 1.85, 0.0], pose="sitting", rot_z_deg=-6.0)
    char_base_sh03 = dict(char_base_sh01, pos=[0.0, 1.95, 0.0], pose="standing", rot_z_deg=0.0)

    rig_anim_cfg = {
        "episode": 1,
        "rig_fps": 12,
        "shots": {
            "sh01": {"characters": [char_base_sh01]},
            "sh02": {"characters": [char_base_sh02]},
            "sh03": {"characters": [char_base_sh03]},
        },
    }
    (ep.dir / "blocking.yaml").write_text(yaml.safe_dump(blocking_cfg, sort_keys=False), encoding="utf-8")
    (ep.dir / "rig_anim.yaml").write_text(yaml.safe_dump(rig_anim_cfg, sort_keys=False), encoding="utf-8")
    ep = load_episode("live-smoke", 1, stories_root=tmp_path / "stories")

    # 1. Pre-render B01-B04 validation checks (continuity, multistage camera/overscan, prompts)
    ms_val = validate_multistage_scenes(blocking_cfg, base_dir=ep.dir, require_assets=True)
    assert ms_val["pass"] is True and ms_val["scene_count"] == 2, ms_val
    cont_val = validate_continuity_manifest(ep, require_assets=True)
    assert cont_val["pass"] is True, cont_val
    stage_prompts = build_multistage_diorama_prompts(ep)
    prop_prompts = build_prop_prompts(ep)
    assert len({p["scene_id"] for p in stage_prompts}) == 2
    assert len(prop_prompts) >= 1

    # 2. REAL Blender 4.0.2 batched render across 2 scenes (3 shots, 24 FPS CFR, camera stride 1, RGB PNG)
    render_res = render_episode_batched(
        ep.dir,
        aspect="16x9",
        samples=2,
        res_scale=0.25,
        force=True,
        frame_stride=1,
        render_mode="final",
        device="auto",
        color_mode="RGB",
        cache_dir=tmp_path / "blender_cache",
        blender_cmd_runner=None,
    )
    assert render_res["shots_total"] == 3
    assert render_res["blender_invocations"] == 2  # stage_pos (2 shots) + stage_jalan (1 shot)

    shot_mp4s = [pathlib.Path(r["mp4"]) for r in render_res["results"]]
    ffprobe_streams: list[dict[str, Any]] = []
    for smp4 in shot_mp4s:
        assert smp4.exists()
        probe = json.loads(
            subprocess.check_output(
                [
                    "ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height,r_frame_rate,avg_frame_rate,pix_fmt,codec_name,nb_frames",
                    "-of", "json", str(smp4),
                ],
                text=True,
            )
        )["streams"][0]
        assert probe["r_frame_rate"] == "24/1"
        assert probe["avg_frame_rate"] == "24/1"
        assert probe["pix_fmt"] == "yuv420p"
        assert probe["codec_name"] == "h264"
        ffprobe_streams.append(probe)

    # Extract rendered frames to prove non-blank image, live 24fps camera/rig motion, and stage swap!
    def _extract_arr(mp4: pathlib.Path, frame_idx: int, out_png: pathlib.Path) -> np.ndarray:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(mp4), "-vf", f"select=eq(n\\,{frame_idx})", "-vframes", "1", str(out_png)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return np.asarray(Image.open(out_png).convert("RGB"), dtype=np.float32)

    sh01_f0 = _extract_arr(shot_mp4s[0], 0, tmp_path / "sh01_f0.png")
    last_n = max(1, int(ffprobe_streams[0]["nb_frames"]) - 1)
    sh01_last = _extract_arr(shot_mp4s[0], last_n, tmp_path / "sh01_last.png")
    sh03_f0 = _extract_arr(shot_mp4s[2], 0, tmp_path / "sh03_f0.png")
    assert float(sh01_f0.mean()) > 2.0 and float(sh01_f0.std()) > 3.0
    motion_diff = float(np.mean(np.abs(sh01_f0 - sh01_last)))
    stage_diff = float(np.mean(np.abs(sh01_f0 - sh03_f0)))
    assert motion_diff > 0.4, f"sh01 camera/rig showed near-zero motion: {motion_diff}"
    assert stage_diff > 1.5, f"sh01 vs sh03 multistage swap showed near-zero diff: {stage_diff}"

    # 3. Mix audio + live faster-whisper SRT + mux 3 real Blender MP4s + run strict CLI release-check!
    mix_wav = ep.output_dir / "mix_long.wav"
    mix_episode_audio(ep, segs, mix_wav, sound_dir=sound_dir)
    srt_path = ep.output_dir / "captions_long.srt"
    srt_res = write_srt_timed(segs, srt_path, audio_path=mix_wav, transcriber=None, cache_dir=tmp_path / "wc2")
    assert srt_res["fallback_beats"] == []

    final_mp4 = ep.output_dir / "final_16x9.mp4"
    mux_res = mux_final_video(ep, shot_mp4s, mix_wav, final_mp4, aspect="16x9", srt_path=srt_path, strict_av_sync=True, burn_watermark=True)
    assert mux_res["video"]["r_frame_rate"] == "24/1"
    loud = measure_loudness(final_mp4)
    assert -15.0 <= loud["lufs"] <= -13.0 and loud["true_peak_dbtp"] <= -1.5

    pre_rep = review_episode(
        ep, video_mp4=final_mp4, is_short=False, audio_path=mix_wav, subtitle_path=srt_path,
        make_contact_sheet=False, maker="agoy", release_gate=True,
    )
    assert pre_rep["qc"]["technical"]["status"] == "PASS", pre_rep["qc"]["technical"]

    creative_file = ep.dir / "qc_creative.yaml"
    creative_file.write_text(
        yaml.safe_dump(
            {
                "status": "PASS",
                "reviewer": "simulated-gate-fixture",
                "bound_bundle_sha256": pre_rep["bundle_sha256"],
                "findings": [
                    {
                        "timestamp": "00:01",
                        "severity": "minor",
                        "evidence": "Simulated creative QC fixture for release-check gate mechanics only (NOT actual independent review)",
                        "decision": "OK",
                        "reviewer": "simulated-gate-fixture",
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    env = dict(os.environ, PCHKM_STORIES_DIR=str(tmp_path / "stories"))
    cli_rel = subprocess.run(
        [
            sys.executable, "pchkm.py", "release-check", "live-smoke", "ep01",
            "--long", "--video", str(final_mp4), "--audio", str(mix_wav),
            "--subtitle", str(srt_path), "--creative-qc", str(creative_file),
        ],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert cli_rel.returncode == 0, cli_rel.stdout + cli_rel.stderr
    rel_rep = json.loads(cli_rel.stdout)
    assert rel_rep["ready_to_publish"] is True
    assert rel_rep["qc"]["technical"]["status"] == "PASS"
    assert rel_rep["qc"]["creative"]["status"] == "PASS"
    assert rel_rep["qc"]["market"]["status"] == "NOT_EVALUATED"

    _record_evidence(
        "finding_5_blender_b01_b04",
        {
            "scenes_validated": ms_val["scene_count"],
            "shots_rendered": len(shot_mp4s),
            "blender_invocations_for_3_shots_2_scenes": render_res["blender_invocations"],
            "batched_telemetry": render_res["telemetry"],
            "ffprobe_streams": ffprobe_streams,
            "sh01_motion_mean_abs_diff": round(motion_diff, 3),
            "stage_pos_vs_jalan_diff": round(stage_diff, 3),
            "final_mp4_lufs": loud["lufs"],
            "final_mp4_true_peak_dbtp": loud["true_peak_dbtp"],
            "release_check_ready_to_publish": rel_rep["ready_to_publish"],
            "section_statuses": rel_rep["release_gate"]["section_statuses"],
            "qc_mode": "simulated_gate_validation_fixture",
            "actual_independent_qc_performed": False,
            "qc_note": "Creative PASS validates release-check gate mechanics using a synthetic fixture; NOT actual independent review by Aboy or Jepeng.",
        },
    )


def test_real_blender_b05_benchmark_actual(tmp_path: pathlib.Path) -> None:
    """Finding 6: Real Blender 4.0.2 B05 benchmark matrix keeping 24 FPS CFR, camera stride 1, char on-twos."""
    if shutil.which("blender") is None:
        pytest.skip("blender binary not installed")

    story_dir = tmp_path / "stories" / "bench-live"
    ep_dir = story_dir / "episodes" / "ep01"
    ep_dir.mkdir(parents=True, exist_ok=True)
    diorama_dir = story_dir / "assets" / "diorama"
    z0 = _write_textured_card_png(diorama_dir / "z0.png", (192, 108), (32, 42, 60, 255), (210, 185, 120, 255), False)
    z2 = _write_textured_card_png(diorama_dir / "z2.png", (160, 96), (48, 54, 46, 255), (90, 105, 85, 255), True)

    (story_dir / "story.yaml").write_text(
        yaml.safe_dump({"title": "Bench Live", "slug": "bench-live", "format": "oneshot", "channel": "kemenyan-malam", "characters": []}, sort_keys=False),
        encoding="utf-8",
    )
    (ep_dir / "script.yaml").write_text(
        yaml.safe_dump({"episode": 1, "title": "Bench", "parts": [{"part": 1, "beats": []}]}, sort_keys=False),
        encoding="utf-8",
    )
    (ep_dir / "rig_anim.yaml").write_text(
        yaml.safe_dump({"episode": 1, "rig_fps": 12, "shots": {"sh01": {"characters": []}, "sh02": {"characters": []}}}, sort_keys=False),
        encoding="utf-8",
    )
    blocking = {
        "episode": 1,
        "render_profile": {"fps": 24, "rig_fps": 12, "camera_fps": 24, "transparent_max_bounces": 24, "use_denoising": False},
        "scenes": {
            "stage_pos": {
                "lights": {
                    "ambient_tint": {"color": "#1c262c", "strength": 0.35},
                    "horizon_backlight": {"pos": [0.0, 11.0, 3.0], "size_x": 10.0, "size_y": 4.5, "color": "#DFD3B0", "energy": 380.0},
                    "moon_rim": {"rot_deg": [50.0, 14.0, -28.0], "color": "#9BB6C6", "energy": 1.0},
                    "stage_fill": {"energy": 0.0},
                },
                "layers": [
                    {"id": "z0_sky", "asset": str(z0), "pos": [0.0, 12.0, -1.0], "width_m": 26.0, "height_m": 14.0, "pivot_uv": [0.5, 0.0], "is_sky_backdrop": True, "cast_shadow": False},
                    {"id": "z2_mid", "asset": str(z2), "pos": [0.0, 6.0, 0.0], "width_m": 18.0, "height_m": 6.0, "pivot_uv": [0.5, 0.0], "cardstock_mm": 3.5},
                ],
            }
        },
        "shots": [
            {
                "id": "sh01", "scene": "stage_pos", "duration_sec": 0.5, "intent": "establish", "reveal": {"type": "none", "timing": None},
                "cameras": {"landscape_16x9": {"start_pos": [0.0, -3.5, 1.3], "end_pos": [0.1, -3.1, 1.3], "look_at": [0.0, 2.0, 1.2], "lens_mm": 35.0, "easing": "smoothstep"}},
            },
            {
                "id": "sh02", "scene": "stage_pos", "duration_sec": 0.5, "intent": "reaction", "reveal": {"type": "none", "timing": None},
                "cameras": {"landscape_16x9": {"start_pos": [-0.2, -3.2, 1.3], "end_pos": [0.2, -2.9, 1.3], "look_at": [0.0, 2.0, 1.2], "lens_mm": 40.0, "easing": "linear"}},
            },
        ],
    }
    (ep_dir / "blocking.yaml").write_text(yaml.safe_dump(blocking, sort_keys=False), encoding="utf-8")

    out_json = tmp_path / "bench_actual.json"
    bench = run_render_benchmark(
        ep_dir,
        aspect="16x9",
        samples=4,
        res_scale=0.25,
        preview_stride=2,
        device="auto",
        cache_dir=tmp_path / "bench_cache",
        out_json=out_json,
        blender_cmd_runner=None,
    )
    assert out_json.exists()
    assert bench["final_standard"] == {"fps": 24, "cfr": True, "camera_stride": 1, "rig_fps": 12, "color_mode": "RGB"}
    assert bench["cold_per_shot"]["blender_invocations"] == 2
    assert bench["scene_batched"]["blender_invocations"] == 1
    assert bench["scene_batched"]["wall_sec"] < bench["cold_per_shot"]["wall_sec"]
    assert bench["cache_hit"]["blender_invocations"] == 0
    assert bench["cache_hit"]["cache_hit"] is True
    assert bench["preview"]["frame_stride"] == 2

    out_mp4s = sorted((ep_dir / "output").glob("*.mp4"))
    assert len(out_mp4s) >= 2
    for mp4 in out_mp4s:
        probe = json.loads(
            subprocess.check_output(
                [
                    "ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=r_frame_rate,avg_frame_rate,pix_fmt,codec_name",
                    "-of", "json", str(mp4),
                ],
                text=True,
            )
        )["streams"][0]
        assert probe["r_frame_rate"] == "24/1"
        assert probe["avg_frame_rate"] == "24/1"
        assert probe["pix_fmt"] == "yuv420p"

    _record_evidence("finding_6_b05_benchmark", bench)
