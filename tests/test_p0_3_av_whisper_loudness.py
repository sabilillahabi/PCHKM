"""P0-3 tests: A05 AV sync/freeze/reuse, A06 Whisper word timing & fallback gate, A07 TTS integrity, A08 loudness."""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import wave

import numpy as np
import pytest
import yaml

from pipeline.common import Beat, PipelineError, load_episode, probe_duration
from pipeline.encode import ensure_aac_peak_ceiling, validate_final_loudness
from pipeline.mux import (
    check_identical_clip_reuse,
    detect_unintended_freezes,
    mux_final_video,
    validate_blocking_vs_timeline,
)
from pipeline.repace import repace_episode
from pipeline.review import review_episode, review_video_file
from pipeline.sound import mix_episode_audio
from pipeline.timeline import build_timeline, verify_subtitle_timing, write_srt_timed
from pipeline.whisper_sync import (
    detect_rms_speech_onset,
    transcribe_audio_cached,
    validate_episode_tts_integrity,
    validate_mix_against_script,
    validate_tts_wav_integrity,
)
from tests.test_phase2 import _make_sample_episode, _write_tone_wav

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _words_from_text(text: str, start: float = 0.0, step: float = 0.16, prob: float = 0.96) -> list[dict]:
    toks = text.split()
    out = []
    cur = start
    for tok in toks:
        out.append({"word": tok, "start": round(cur, 3), "end": round(cur + step * 0.85, 3), "probability": prob})
        cur += step
    return out


def test_a07_tts_integrity_false_start_wrong_content_ambiguous_cache_and_repace_lock(tmp_path: pathlib.Path) -> None:
    ep = _make_sample_episode(tmp_path / "a07")
    b1 = ep.beats[0]
    b1.text = "Batu nisan di pojok makam itu masih basah oleh tanah merah."
    wav_ok = ep.audio_path(b1.key)
    _write_tone_wav(wav_ok, duration_sec=2.0, freq_hz=240.0, amp=0.3)

    # 1. Clean transcript passes + SHA-256 disk cache avoids calling transcriber twice.
    calls = {"n": 0}

    def ok_transcriber(_p: pathlib.Path) -> dict:
        calls["n"] += 1
        return {
            "available": True,
            "text": b1.text,
            "words": _words_from_text(b1.text, prob=0.95),
        }

    r1 = validate_tts_wav_integrity(b1, wav_ok, transcriber=ok_transcriber, cache_dir=ep.cache_dir / "w")
    r2 = validate_tts_wav_integrity(b1, wav_ok, transcriber=ok_transcriber, cache_dir=ep.cache_dir / "w")
    assert r1["pass"] is True and r1["status"] == "PASS"
    assert r2["cache_hit"] is True and calls["n"] == 1

    # 2. Repeated phrase / false start (b026b pattern) fails even if word ratio <= 1.6!
    wav_rep = tmp_path / "b026b_rep.wav"
    _write_tone_wav(wav_rep, duration_sec=2.2, freq_hz=240.0, amp=0.3)
    rep_txt = "Batu n batu nisan di pojok makam batu nisan di pojok makam itu masih basah oleh tanah merah."
    res_rep = validate_tts_wav_integrity(
        b1, wav_rep,
        transcriber=lambda _p: {"available": True, "text": rep_txt, "words": _words_from_text(rep_txt)},
        cache_dir=tmp_path / "c1",
    )
    assert res_rep["pass"] is False and res_rep["status"] == "NEEDS_FIX"
    assert res_rep["repetitions"]

    # 3. Same word count (ratio = 1.0 inside 0.6-1.6) but wrong/missing/extra words MUST fail!
    wrong_txt = "Kucing hitam di genteng rumah nenek berteriak keras sepanjang malam hujan."
    assert len(wrong_txt.split()) == len(b1.text.split())
    res_wrong = validate_tts_wav_integrity(
        b1, wav_rep,
        transcriber=lambda _p: {"available": True, "text": wrong_txt, "words": _words_from_text(wrong_txt)},
        cache_dir=tmp_path / "c2",
    )
    assert 0.6 <= res_wrong["word_ratio"] <= 1.6
    assert res_wrong["pass"] is False and res_wrong["status"] == "NEEDS_FIX"
    assert res_wrong["similarity"] < 0.65

    # 4. Low-confidence ambiguous transcript triggers PENDING_REVIEW (not silent PASS).
    res_amb = validate_tts_wav_integrity(
        b1, wav_rep,
        transcriber=lambda _p: {"available": True, "text": b1.text, "words": _words_from_text(b1.text, prob=0.40)},
        cache_dir=tmp_path / "c3",
    )
    assert res_amb["pass"] is False and res_amb["status"] == "PENDING_REVIEW" and res_amb["ambiguous"] is True

    # 5. Repace gate MUST enforce A07 by default (even without passing verify_integrity=True) & reject verify_integrity=False!
    script_before = (ep.dir / "script.yaml").read_text(encoding="utf-8")
    with pytest.raises(PipelineError, match="A07 TTS integrity gate wajib"):
        repace_episode(ep, tempo=1.1, max_gap=0.8, beat_filter={b1.id}, verify_integrity=False)
    with pytest.raises(PipelineError, match="TTS integrity"):
        repace_episode(
            ep,
            tempo=1.1,
            max_gap=0.8,
            beat_filter={b1.id},
            transcriber=lambda _p: {"available": True, "text": rep_txt, "words": _words_from_text(rep_txt)},
        )
    assert (ep.dir / "script.yaml").read_text(encoding="utf-8") == script_before
    assert load_episode(ep.slug, ep.ep_name, stories_root=ep.story_dir.parent).tts_locked is False

    # 6. Full mix validation against active script beats
    for b in ep.beats:
        _write_tone_wav(ep.audio_path(b.key), duration_sec=0.5, freq_hz=240.0, amp=0.3)
    mix_wav = ep.output_dir / "mix_shorts.wav"
    _write_tone_wav(mix_wav, duration_sec=2.0, freq_hz=240.0, amp=0.3)
    full_script = " ".join(b.text.replace("<breath>", "").replace("<short pause>", "").replace("<gasp>", "").replace("<sigh>", "") for b in ep.beats)
    mix_ok = validate_mix_against_script(
        ep, mix_wav, mode="shorts",
        transcriber=lambda _p: {"available": True, "text": full_script, "words": _words_from_text(full_script, step=0.05)},
        cache_dir=tmp_path / "c4",
    )
    assert mix_ok["pass"] is True

    # Verify CLI verify-tts cleanly exits 1 when Whisper isn't installed / unverified instead of crashing
    env = dict(os.environ, PCHKM_STORIES_DIR=str(ep.story_dir.parent))
    p_cli = subprocess.run(
        [sys.executable, "pchkm.py", "verify-tts", ep.slug, ep.ep_name, "--beats", b1.id],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert p_cli.returncode == 1
    assert json.loads(p_cli.stdout)["status"] in {"PENDING_REVIEW", "NEEDS_FIX"}


def test_a07_repace_blocks_full_lock_on_partial_filter_missing_wav_and_unverified_beat(tmp_path: pathlib.Path) -> None:
    """Closure regression: partial beat_filter, unverified beats, or missing WAVs MUST NOT set full tts.locked."""
    from pipeline.common import strip_inline_tags

    ep = _make_sample_episode(tmp_path / "a07_partial_missing")
    for idx, b in enumerate(ep.beats):
        freq = 220.0 + idx * 14.0
        _write_tone_wav(ep.audio_dir / "raw" / f"{b.key}.wav", duration_sec=1.2, freq_hz=freq, amp=0.32)
        _write_tone_wav(ep.audio_path(b.key), duration_sec=1.2, freq_hz=freq, amp=0.32)

    def _clean_match(p: pathlib.Path) -> dict:
        tb = next(x for x in ep.beats if x.key == p.stem)
        clean = strip_inline_tags(tb.text)
        return {"available": True, "text": clean, "words": _words_from_text(clean, step=0.04)}

    # (a) Partial beat_filter succeeds cleanly on processed beats WITHOUT writing full tts.locked: true.
    res_part = repace_episode(ep, tempo=1.05, max_gap=0.8, beat_filter={"b001"}, transcriber=_clean_match)
    assert res_part["done"] == 1
    assert res_part["locked"] is False
    assert "partial_beat_filter" in (res_part["lock_blocked_reason"] or "")
    assert load_episode(ep.slug, ep.ep_name, stories_root=ep.story_dir.parent).tts_locked is False

    # (b) Corrupted/wrong second beat (b002): partial b001 still leaves locked=False, full repace fails closed on b002.
    def _corrupt_b002(p: pathlib.Path) -> dict:
        if p.stem == "b002":
            bad = "Kucing hitam melompat tinggi melewati pagar rumah tua."
            return {"available": True, "text": bad, "words": _words_from_text(bad, step=0.04)}
        return _clean_match(p)

    with pytest.raises(PipelineError, match="TTS integrity"):
        repace_episode(ep, tempo=1.05, max_gap=0.8, transcriber=_corrupt_b002)
    assert load_episode(ep.slug, ep.ep_name, stories_root=ep.story_dir.parent).tts_locked is False

    # Simulate a real fixed TTS retake for b002 with a distinct WAV (new SHA-256 misses ep.cache_dir/whisper).
    b2 = ep.beats[1]
    _write_tone_wav(ep.audio_dir / "raw" / f"{b2.key}.wav", duration_sec=1.2, freq_hz=510.0, amp=0.32)

    # (c) Missing WAV on b003 during full-episode repace MUST raise PipelineError at the lock guard and refuse tts.locked: true.
    b3 = ep.beats[2]
    for p in (ep.audio_dir / "raw" / f"{b3.key}.wav", ep.audio_path(b3.key), ep.audio_dir / "_orig" / f"{b3.key}.wav"):
        if p.exists():
            p.unlink()
    with pytest.raises(PipelineError, match="A07 full-episode lock ditolak") as exc_missing:
        repace_episode(ep, tempo=1.05, max_gap=0.8, transcriber=_clean_match)
    assert b3.key in str(exc_missing.value)
    assert load_episode(ep.slug, ep.ep_name, stories_root=ep.story_dir.parent).tts_locked is False

    # Explicit empty beat_filter=set() must reject instead of silently running full-episode repace.
    with pytest.raises(PipelineError, match="Tidak ada beat"):
        repace_episode(ep, tempo=1.05, max_gap=0.8, beat_filter=set(), transcriber=_clean_match)
    assert load_episode(ep.slug, ep.ep_name, stories_root=ep.story_dir.parent).tts_locked is False

    # Partial beat_filter={"b001"} while b003 is missing succeeds cleanly on b001 WITHOUT locking the episode.
    res_still_partial = repace_episode(ep, tempo=1.05, max_gap=0.8, beat_filter={"b001"}, transcriber=_clean_match)
    assert res_still_partial["done"] == 1
    assert res_still_partial["locked"] is False
    assert load_episode(ep.slug, ep.ep_name, stories_root=ep.story_dir.parent).tts_locked is False

    # Restore b003 then verify clean full-episode run verifies all beats and locks properly.
    _write_tone_wav(ep.audio_dir / "raw" / f"{b3.key}.wav", duration_sec=1.2, freq_hz=220.0 + 2 * 14.0, amp=0.32)
    res_full = repace_episode(ep, tempo=1.05, max_gap=0.8, transcriber=_clean_match)
    assert res_full["done"] == len(ep.beats)
    assert res_full["locked"] is True
    assert res_full["lock_blocked_reason"] is None
    assert load_episode(ep.slug, ep.ep_name, stories_root=ep.story_dir.parent).tts_locked is True


def test_a06_whisper_word_timing_rms_onset_multi_output_and_fallback_gate(tmp_path: pathlib.Path) -> None:
    ep = _make_sample_episode(tmp_path / "a06")
    # Add shorts_only and long_only variants to verify distinct vertical vs long-form output timing!
    ep.beats.append(Beat(
        id="b_short_hook", part=1, part_title="Dapur", speaker="narrator",
        text="Pintu kamar mandi itu terbuka lagi dari dalam.", shot="s12", pause_after=0.35, shorts_only=True,
    ))
    ep.beats.append(Beat(
        id="b_long_epilog", part=1, part_title="Dapur", speaker="narrator",
        text="Keesokan paginya warga menemukan meja pos ronda penuh abu kemenyan.", shot="s13", pause_after=0.35, long_only=True,
    ))

    # Write WAV for b001 with 0.55s leading silence before real speech tone!
    b0 = ep.beats[0]
    b0.text = "Malam itu pintu pos ronda berderit pelan tertiup angin sawah yang dingin sekali."
    _write_tone_wav(ep.audio_path(b0.key), duration_sec=1.5, freq_hz=260.0, amp=0.35, lead_silence=0.55)
    for b in ep.beats[1:]:
        _write_tone_wav(ep.audio_path(b.key), duration_sec=0.8, freq_hz=240.0, amp=0.3, lead_silence=0.04)

    onset = detect_rms_speech_onset(ep.audio_path(b0.key), 0.0, 1.4)
    assert onset is not None and 0.50 <= onset <= 0.62

    # Mock Whisper places b0's first word too early (0.05s during lead silence). RMS must shift it onto ~0.52s!
    def seg_transcriber(p: pathlib.Path) -> dict:
        bid = p.stem
        target_b = next((x for x in ep.beats if x.key == bid), None)
        txt = (target_b.text if target_b else "").replace("<breath>", "").replace("<short pause>", "").replace("<gasp>", "").replace("<sigh>", "")
        if bid == b0.key:
            start_at, step = 0.05, 0.06
        else:
            wc = max(1, len(txt.split()))
            start_at, step = 0.04, min(0.05, 0.70 / wc)
        return {"available": True, "text": txt, "words": _words_from_text(txt, start=start_at, step=step)}

    segs_shorts = build_timeline(ep, mode="shorts")
    segs_long = build_timeline(ep, mode="long")

    srt_shorts = ep.output_dir / "captions_shorts_v.srt"
    res_shorts = write_srt_timed(
        segs_shorts, srt_shorts, transcriber=seg_transcriber, cache_dir=tmp_path / "wc", output_label="vertical_p1_hook"
    )
    assert res_shorts["fallback_beats"] == []
    assert res_shorts["max_rms_adjustment_sec"] >= 0.35
    first_cue_start = float(res_shorts["cues"][0]["start_sec"])
    assert 0.48 <= first_cue_start <= 0.60, f"RMS failed to shift early Whisper start: {first_cue_start}"

    srt_long = ep.output_dir / "captions_long.srt"
    res_long = write_srt_timed(
        segs_long, srt_long, transcriber=seg_transcriber, cache_dir=tmp_path / "wc", output_label="longform_16x9"
    )
    assert len(res_long["cues"]) != len(res_shorts["cues"]) or res_long["output_label"] == "longform_16x9"
    assert verify_subtitle_timing(srt_shorts)["pass"] is True
    assert verify_subtitle_timing(srt_long)["pass"] is True

    # Proportional fallback on b002 MUST fail review_episode until verified_by + verified_decision are logged!
    def partial_transcriber(p: pathlib.Path) -> dict:
        if p.stem == "b002":
            return {"available": True, "text": "", "words": []}
        return seg_transcriber(p)

    srt_fb = ep.output_dir / "captions_fb.srt"
    res_fb = write_srt_timed(segs_shorts, srt_fb, transcriber=partial_transcriber, cache_dir=tmp_path / "wc_fb")
    assert "b002" in res_fb["fallback_beats"] and res_fb["requires_manual_verification"] is True
    rep_fb = review_episode(ep, subtitle_path=srt_fb, make_contact_sheet=False)
    assert rep_fb["qc"]["technical"]["status"] == "PENDING_REVIEW"
    assert rep_fb["ready_to_publish"] is False

    # Mark manual verification complete -> Technical PASS returns cleanly.
    tjson = pathlib.Path(res_fb["report_path"])
    tdata = json.loads(tjson.read_text(encoding="utf-8"))
    tdata["verified_by"] = "aboy"
    tdata["verified_decision"] = "Dicek sinkron 0.04s"
    tjson.write_text(json.dumps(tdata, indent=2), encoding="utf-8")
    rep_verified = review_episode(ep, subtitle_path=srt_fb, make_contact_sheet=False)
    assert rep_verified["qc"]["technical"]["status"] == "PASS"


def test_a05_blocking_sync_non_consecutive_reuse_and_sub5s_freeze(tmp_path: pathlib.Path) -> None:
    ep = _make_sample_episode(tmp_path / "a05")
    for b in ep.beats:
        _write_tone_wav(ep.audio_path(b.key), duration_sec=0.6, freq_hz=250.0, amp=0.3)
    segs = build_timeline(ep, mode="shorts")

    # 1. blocking.yaml exact sync passes; >0.15s drift or missing beat fails.
    shots_ok = [
        {"id": s.beat.shot or s.beat.id, "beats": [s.beat.id], "duration_sec": round(s.end_sec - s.start_sec, 3), "intent": "exposition"}
        for s in segs
    ]
    bfile = ep.dir / "blocking.yaml"
    bfile.write_text(yaml.safe_dump({"episode": 1, "shots": shots_ok}), encoding="utf-8")
    assert validate_blocking_vs_timeline(ep, blocking_path=bfile)["pass"] is True

    shots_bad = [dict(x) for x in shots_ok]
    shots_bad[0]["duration_sec"] = round(shots_bad[0]["duration_sec"] - 0.45, 3)  # audio truncation drift!
    shots_bad = shots_bad[:-1]  # uncovered beat!
    bfile_bad = ep.dir / "blocking_bad.yaml"
    bfile_bad.write_text(yaml.safe_dump({"episode": 1, "shots": shots_bad}), encoding="utf-8")
    v_bad = validate_blocking_vs_timeline(ep, blocking_path=bfile_bad)
    assert v_bad["pass"] is False and len(v_bad["errors"]) >= 2

    # 2. Real FFmpeg MP4 clips: check_identical_clip_reuse (non-consecutive) & strict_av_sync & <5s freeze detection.
    c0 = tmp_path / "c0.mp4"
    c1 = tmp_path / "c1.mp4"
    c0_copy = tmp_path / "c0_copy.mp4"
    # c0: animated color gradient (scrolls) 1.0s; c1: static freeze 2.5s (< 5s!); c2: animated 1.0s
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "testsrc2=s=320x240:r=24:d=1.0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "48", str(c0),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "color=c=#1b2428:s=320x240:r=24:d=2.6",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "48", str(c1),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    c0_copy.write_bytes(c0.read_bytes())

    # Non-consecutive reuse [c0, c1, c0_copy] caught unless index 2 is in allowed_callbacks!
    reuse_errs = check_identical_clip_reuse([c0, c1, c0_copy])
    assert len(reuse_errs) == 1 and reuse_errs[0]["first_index"] == 0 and reuse_errs[0]["index"] == 2 and reuse_errs[0]["consecutive"] is False
    assert check_identical_clip_reuse([c0, c1, c0_copy], allowed_callbacks={2}) == []

    # strict_av_sync=True rejects mismatched audio duration & rejects unlogged reuse.
    wav_46 = tmp_path / "mix_46.wav"
    _write_tone_wav(wav_46, duration_sec=4.6, freq_hz=220.0, amp=0.35)
    wav_20 = tmp_path / "mix_20.wav"
    _write_tone_wav(wav_20, duration_sec=2.0, freq_hz=220.0, amp=0.35)

    with pytest.raises(PipelineError, match="AV duration mismatch"):
        mux_final_video(ep, [c0, c1], wav_20, tmp_path / "bad_dur.mp4", strict_av_sync=True)

    with pytest.raises(PipelineError, match="Identical clip reuse"):
        mux_final_video(ep, [c0, c1, c0_copy], wav_46, tmp_path / "bad_reuse.mp4", strict_av_sync=True)

    # Mux with allowed_callbacks={2} & check_freeze catches the 2.6s (< 5s!) static freeze!
    out_freeze = tmp_path / "with_freeze.mp4"
    mux_final_video(
        ep, [c0, c1, c0_copy], wav_46, out_freeze,
        aspect="16x9", strict_av_sync=True, allowed_callbacks={2}, burn_watermark=False,
    )
    freezes = detect_unintended_freezes(out_freeze, min_freeze_sec=2.0)
    assert len(freezes) >= 1 and freezes[0]["duration_sec"] >= 2.0
    vrev = review_video_file(out_freeze, is_short=False, check_freeze=True)
    assert vrev["pass"] is False and any("freeze" in f.lower() for f in vrev["failures"])


def test_a08_post_attenuation_loudness_retarget_and_all_format_gate(tmp_path: pathlib.Path) -> None:
    # 1. Hot spiky MP4 (amp=0.95 -> TP > -1.5 dBTP) must be peak-trimmed AND stay inside -14.0 +/- 1.0 LUFS!
    hot_mp4 = tmp_path / "hot_final.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "color=c=#1b2428:s=360x640:r=24:d=5.0",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=5.0",
            "-af", "volume=0.95",
            "-r", "24", "-vsync", "cfr", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "48",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            str(hot_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    fix = ensure_aac_peak_ceiling(hot_mp4, ceiling_dbtp=-1.5, target_lufs=-14.0, lufs_tol=1.0)
    assert fix["adjusted"] is True and fix["loudness_pass"] is True
    assert validate_final_loudness(hot_mp4)["pass"] is True

    # 2. Quiet long-form 16:9 MP4 (-25 LUFS) MUST fail review_video_file(..., is_short=False) too!
    quiet_long_mp4 = tmp_path / "quiet_long.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "color=c=#1b2428:s=640x360:r=24:d=4.0",
            "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=4.0",
            "-af", "volume=-22dB",
            "-r", "24", "-vsync", "cfr", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "48",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            str(quiet_long_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    assert validate_final_loudness(quiet_long_mp4)["pass"] is False
    v_long = review_video_file(quiet_long_mp4, is_short=False)
    assert v_long["pass"] is False and any("Loudness" in f for f in v_long["failures"])
