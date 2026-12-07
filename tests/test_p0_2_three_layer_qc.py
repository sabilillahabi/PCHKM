"""P0-2 tests: Permanent Three-Layer QC, hash-bound PASS invalidation, lead time, and CLI release-check."""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest
import yaml

from pipeline.common import load_episode, strip_inline_tags
from pipeline.mux import mux_final_video
from pipeline.review import (
    compute_lead_time,
    evaluate_release_gate,
    make_finding,
    review_episode,
    validate_finding,
)
from pipeline.sound import mix_episode_audio
from pipeline.timeline import build_timeline, write_srt_timed
from tests.test_phase2 import _make_sample_episode, _write_tone_wav

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _write_valid_blocking_and_rig(ep, segs) -> None:
    shots = []
    rig_shots = {}
    for idx, s in enumerate(segs, 1):
        sid = s.beat.shot or f"s{idx:02d}"
        dur = round(max(0.1, s.end_sec - s.start_sec), 3)
        shots.append({
            "id": sid,
            "scene": "scene_main",
            "beats": [s.beat.id],
            "duration_sec": dur,
            "shot_type": "medium",
            "eyeline": "camera",
            "intent": "exposition",
            "reveal": {"type": "none", "timing": None},
            "cameras": {
                "portrait_9x16": {
                    "start_pos": [round(-0.12 + idx * 0.02, 3), -3.4, 1.28],
                    "end_pos": [round(0.02 + idx * 0.02, 3), -3.2, 1.28],
                }
            },
        })
        rig_shots[sid] = {"characters": []}

    blocking = {
        "episode": 1,
        "scenes": {
            "scene_main": {
                "layers": [
                    {
                        "id": "z0_sky_bg",
                        "asset": "assets/style_refs/ref_graveyard_couple.jpg",
                        "width_m": 24.0,
                        "height_m": 12.0,
                        "is_sky_backdrop": True,
                    }
                ]
            }
        },
        "shots": shots,
    }
    (ep.dir / "blocking.yaml").write_text(yaml.safe_dump(blocking, sort_keys=False), encoding="utf-8")
    (ep.dir / "rig_anim.yaml").write_text(yaml.safe_dump({"episode": 1, "shots": rig_shots}, sort_keys=False), encoding="utf-8")


@pytest.fixture(scope="module")
def av_fixture_template(tmp_path_factory: pytest.TempPathFactory) -> dict[str, pathlib.Path]:
    """Build ONE compact real FFmpeg CFR 24 MP4 + WAV + SRT + .timing.json + blocking fixture."""
    root = tmp_path_factory.mktemp("p0_2_av_base")
    ep = _make_sample_episode(root)
    sound_dir = root / "sound_lib"
    _write_tone_wav(sound_dir / "bgm_dark.wav", duration_sec=2.0, freq_hz=90.0, amp=0.18)
    _write_tone_wav(sound_dir / "amb_night.wav", duration_sec=2.0, freq_hz=140.0, amp=0.12)
    _write_tone_wav(sound_dir / "sfx_hit.wav", duration_sec=0.35, freq_hz=65.0, amp=0.45)
    for b in ep.beats:
        _write_tone_wav(ep.audio_path(b.key), duration_sec=0.45, freq_hz=260.0, amp=0.35, lead_silence=0.05)

    segs = build_timeline(ep, mode="shorts")
    mix_wav = ep.output_dir / "mix_shorts.wav"
    mix_episode_audio(ep, segs, mix_wav, sound_dir=sound_dir)

    def _seg_transcriber(wav_p: pathlib.Path) -> dict:
        target_b = next((b for b in ep.beats if b.key == wav_p.stem), None)
        clean = strip_inline_tags(target_b.text if target_b else "")
        toks = clean.split()
        words = [
            {"word": w, "start": round(0.05 + i * 0.015, 3), "end": round(0.062 + i * 0.015, 3), "probability": 0.96}
            for i, w in enumerate(toks)
        ]
        return {"available": True, "text": clean, "words": words}

    srt_path = ep.output_dir / "captions_shorts.srt"
    write_srt_timed(segs, srt_path, transcriber=_seg_transcriber, cache_dir=root / "wcache")
    _write_valid_blocking_and_rig(ep, segs)

    shot_mp4 = root / "shot_01.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=24:d=12",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "48", str(shot_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    final_mp4 = ep.output_dir / "final_9x16.mp4"
    mux_final_video(ep, [shot_mp4], mix_wav, final_mp4, aspect="9x16", srt_path=srt_path, burn_watermark=True)
    return {"root": root}


def _copy_fixture(base_root: pathlib.Path, dst_root: pathlib.Path):
    shutil.copytree(base_root / "stories", dst_root / "stories")
    ep = load_episode("uji-horor", 1, stories_root=dst_root / "stories")
    return ep, ep.output_dir / "final_9x16.mp4", ep.output_dir / "mix_shorts.wav", ep.output_dir / "captions_shorts.srt"


def test_missing_creative_and_concerns_block_publish(
    tmp_path: pathlib.Path, av_fixture_template: dict[str, pathlib.Path]
) -> None:
    ep_clean, mp4, wav, srt = _copy_fixture(av_fixture_template["root"], tmp_path / "clean")
    rep_no_creative = review_episode(
        ep_clean, video_mp4=mp4, audio_path=wav, subtitle_path=srt, make_contact_sheet=False, maker="agoy"
    )
    assert rep_no_creative["qc"]["technical"]["status"] == "PASS", rep_no_creative["qc"]["technical"]
    assert rep_no_creative["qc"]["creative"]["status"] == "PENDING_REVIEW"
    assert rep_no_creative["qc"]["market"]["status"] == "NOT_EVALUATED"
    assert rep_no_creative["pass"] is True
    assert rep_no_creative["ready_to_publish"] is False

    # triple_negation_slop triggers story_check CONCERNS -> must NOT be masked as Technical PASS!
    slop_txt = "Tak ada angin, tak ada suara, hanya gelap."
    ep_conc = _make_sample_episode(tmp_path / "concerns", extra_text=slop_txt)
    rep_conc = review_episode(
        ep_conc, video_mp4=mp4, audio_path=wav, subtitle_path=srt, make_contact_sheet=False, maker="agoy"
    )
    assert rep_conc["story_check"]["verdict"] == "CONCERNS"
    assert rep_conc["qc"]["technical"]["status"] == "PENDING_REVIEW"
    assert rep_conc["pass"] is False
    assert rep_conc["ready_to_publish"] is False


def test_invalid_status_reviewer_maker_and_finding_schema_block() -> None:
    bundle = "abc123"
    # 1. Invalid status & NOT_EVALUATED on technical/creative
    for bad_status in ("APPROVED", "NOT_EVALUATED", "NEEDS_FIX", "PENDING_REVIEW"):
        qc = {
            "technical": {"status": bad_status, "bound_bundle_sha256": bundle, "findings": []},
            "creative": {"status": "PASS", "reviewer": "aboy", "bound_bundle_sha256": bundle, "findings": []},
            "market": {"status": "NOT_EVALUATED"},
        }
        gate = evaluate_release_gate(qc, current_bundle_sha256=bundle, maker="agoy")
        assert gate["ready_to_publish"] is False

    # 2. Invalid market status blocks publish
    gate_bad_mkt = evaluate_release_gate(
        {
            "technical": {"status": "PASS", "bound_bundle_sha256": bundle, "findings": []},
            "creative": {"status": "PASS", "reviewer": "aboy", "bound_bundle_sha256": bundle, "findings": []},
            "market": {"status": "DONE"},
        },
        current_bundle_sha256=bundle,
        maker="agoy",
    )
    assert gate_bad_mkt["ready_to_publish"] is False

    # 3. reviewer == maker fails
    gate_same_maker = evaluate_release_gate(
        {
            "technical": {"status": "PASS", "bound_bundle_sha256": bundle, "findings": []},
            "creative": {"status": "PASS", "reviewer": "Agoy", "bound_bundle_sha256": bundle, "findings": []},
            "market": {"status": "NOT_EVALUATED"},
        },
        current_bundle_sha256=bundle,
        maker="agoy",
    )
    assert gate_same_maker["ready_to_publish"] is False

    # 4. Technical PASS with unresolved critical or major finding MUST be rejected even when decision is non-empty!
    for bad_sev in ("critical", "major"):
        qc_override = {
            "technical": {
                "status": "PASS",
                "bound_bundle_sha256": bundle,
                "findings": [make_finding("00:12", bad_sev, "AV drift 0.6s", "Diterima oleh operator", "aboy")],
            },
            "creative": {"status": "PASS", "reviewer": "aboy", "bound_bundle_sha256": bundle, "findings": []},
            "market": {"status": "NOT_EVALUATED"},
        }
        gate_no_override = evaluate_release_gate(qc_override, current_bundle_sha256=bundle, maker="agoy")
        assert gate_no_override["ready_to_publish"] is False
        assert gate_no_override["section_statuses"]["technical"] == "NEEDS_FIX"

    # Minor technical finding with explicit decision does NOT block PASS.
    gate_minor_ok = evaluate_release_gate(
        {
            "technical": {
                "status": "PASS",
                "bound_bundle_sha256": bundle,
                "findings": [make_finding("00:05", "minor", "Peak -1.6 dBTP dekat batas", "OK", "aboy")],
            },
            "creative": {"status": "PASS", "reviewer": "aboy", "bound_bundle_sha256": bundle, "findings": []},
            "market": {"status": "NOT_EVALUATED"},
        },
        current_bundle_sha256=bundle,
        maker="agoy",
    )
    assert gate_minor_ok["ready_to_publish"] is True

    # 5. Uppercase severity or missing finding field fails validation
    assert len(validate_finding({"timestamp": "00:10", "severity": "MAJOR", "evidence": "e", "decision": "ok", "reviewer": "aboy"})) > 0
    assert len(validate_finding({"timestamp": "00:10", "severity": "major", "evidence": "e", "reviewer": "aboy"})) > 0
    assert validate_finding(make_finding("00:10", "minor", "tepi kabut", "terima", "aboy"), maker="agoy") == []


def test_hash_bound_pass_and_invalidation_on_artifact_mutation(
    tmp_path: pathlib.Path, av_fixture_template: dict[str, pathlib.Path]
) -> None:
    ep, mp4, wav, srt = _copy_fixture(av_fixture_template["root"], tmp_path / "hash_test")
    base = review_episode(
        ep,
        video_mp4=mp4,
        audio_path=wav,
        subtitle_path=srt,
        make_contact_sheet=False,
        maker="agoy",
        release_gate=True,
        lead_time={
            "script_approved_at": "2026-12-07T08:00:00+07:00",
            "ready_to_publish_at": "2026-12-07T14:30:00+07:00",
        },
    )
    assert base["production_lead_time"]["total_lead_time_sec"] == 23400.0
    assert base["production_lead_time"]["total_lead_time_hours"] == 6.5

    creative_ok = {
        "status": "PASS",
        "reviewer": "aboy",
        "bound_bundle_sha256": base["bundle_sha256"],
        "findings": [
            make_finding("00:05", "minor", "Cardstock rim light jelas", "Disetujui Sabil", "aboy")
        ],
    }
    passed = review_episode(
        ep,
        video_mp4=mp4,
        audio_path=wav,
        subtitle_path=srt,
        make_contact_sheet=False,
        creative_qc=creative_ok,
        maker="agoy",
        release_gate=True,
    )
    assert passed["ready_to_publish"] is True, passed["release_gate"]
    assert passed["qc"]["technical"]["status"] == "PASS"
    assert passed["qc"]["creative"]["status"] == "PASS"
    assert passed["qc"]["market"]["status"] == "NOT_EVALUATED"

    # Mutate subtitle by 1 byte -> hash-bound Creative PASS must invalidate to PENDING_REVIEW!
    srt.write_bytes(srt.read_bytes() + b"\n")
    invalidated = review_episode(
        ep,
        video_mp4=mp4,
        audio_path=wav,
        subtitle_path=srt,
        make_contact_sheet=False,
        creative_qc=creative_ok,
        maker="agoy",
        release_gate=True,
    )
    assert invalidated["qc"]["creative"]["status"] == "PENDING_REVIEW"
    assert invalidated["qc"]["creative"].get("hash_valid") is False
    assert invalidated["ready_to_publish"] is False


def test_cli_review_and_release_check_integration_and_missing_evidence_blocks(
    tmp_path: pathlib.Path, av_fixture_template: dict[str, pathlib.Path]
) -> None:
    ep, mp4, wav, srt = _copy_fixture(av_fixture_template["root"], tmp_path / "cli_int")
    env = dict(os.environ, PCHKM_STORIES_DIR=str(tmp_path / "cli_int/stories"))

    # Without creative QC: `review` passes technical (0), `release-check` blocks (1).
    p_rev = subprocess.run(
        [
            sys.executable, "pchkm.py", "review", ep.slug, ep.ep_name,
            "--video", str(mp4), "--audio", str(wav), "--subtitle", str(srt),
        ],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert p_rev.returncode == 0, p_rev.stderr
    rep = json.loads(p_rev.stdout)
    assert rep["mute_contact_sheet"] is not None

    # Compute exact bundle hash including subtitle_timing via full release-gate inspection
    rep_full = review_episode(
        ep, video_mp4=mp4, audio_path=wav, subtitle_path=srt, make_contact_sheet=False, maker="agoy", release_gate=True
    )
    assert rep_full["qc"]["technical"]["status"] == "PASS", rep_full["qc"]["technical"]

    p_rel_fail = subprocess.run(
        [
            sys.executable, "pchkm.py", "release-check", ep.slug, ep.ep_name,
            "--video", str(mp4), "--audio", str(wav), "--subtitle", str(srt),
        ],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert p_rel_fail.returncode == 1

    # Write valid hash-bound qc_creative.yaml -> `release-check` runs all checks and exits 0!
    cfile = ep.dir / "qc_creative.yaml"
    cfile.write_text(
        yaml.safe_dump(
            {
                "status": "PASS",
                "reviewer": "aboy",
                "bound_bundle_sha256": rep_full["bundle_sha256"],
                "findings": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    out_json = tmp_path / "qc_out.json"
    p_rel_ok = subprocess.run(
        [
            sys.executable, "pchkm.py", "release-check", ep.slug, ep.ep_name,
            "--video", str(mp4), "--audio", str(wav), "--subtitle", str(srt),
            "--creative-qc", str(cfile),
            "--out-json", str(out_json),
        ],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert p_rel_ok.returncode == 0, p_rel_ok.stdout + p_rel_ok.stderr
    assert out_json.exists()
    assert json.loads(out_json.read_text(encoding="utf-8"))["ready_to_publish"] is True

    # Missing ANY required evidence (--video / --audio / --subtitle / .timing.json / blocking.yaml) MUST block `release-check`!
    for omit_args in (
        ["--audio", str(wav), "--subtitle", str(srt)],
        ["--video", str(mp4), "--subtitle", str(srt)],
        ["--video", str(mp4), "--audio", str(wav)],
    ):
        p_miss = subprocess.run(
            [
                sys.executable, "pchkm.py", "release-check", ep.slug, ep.ep_name,
                *omit_args, "--creative-qc", str(cfile),
            ],
            cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
        )
        assert p_miss.returncode == 1
        miss_rep = json.loads(p_miss.stdout)
        assert miss_rep["ready_to_publish"] is False
        assert miss_rep["qc"]["technical"]["status"] == "NEEDS_FIX"

    # Deleting .timing.json sidecar MUST cause release-check to reject Technical PASS
    timing_json = srt.with_suffix(".timing.json")
    timing_backup = timing_json.read_text(encoding="utf-8")
    timing_json.unlink()
    p_no_timing = subprocess.run(
        [
            sys.executable, "pchkm.py", "release-check", ep.slug, ep.ep_name,
            "--video", str(mp4), "--audio", str(wav), "--subtitle", str(srt),
            "--creative-qc", str(cfile),
        ],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert p_no_timing.returncode == 1
    assert json.loads(p_no_timing.stdout)["qc"]["technical"]["status"] == "NEEDS_FIX"
    timing_json.write_text(timing_backup, encoding="utf-8")

    # Deleting blocking.yaml MUST fail AV sync & continuity checks inside release-check
    b_path = ep.dir / "blocking.yaml"
    b_backup = b_path.read_text(encoding="utf-8")
    b_path.unlink()
    p_no_block = subprocess.run(
        [
            sys.executable, "pchkm.py", "release-check", ep.slug, ep.ep_name,
            "--video", str(mp4), "--audio", str(wav), "--subtitle", str(srt),
            "--creative-qc", str(cfile),
        ],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert p_no_block.returncode == 1
    assert json.loads(p_no_block.stdout)["qc"]["technical"]["status"] == "NEEDS_FIX"
    b_path.write_text(b_backup, encoding="utf-8")

    # Mutate MP4 bytes -> `release-check` immediately blocks (exit 1)!
    mp4.write_bytes(mp4.read_bytes() + b"\x00")
    p_rel_mut = subprocess.run(
        [
            sys.executable, "pchkm.py", "release-check", ep.slug, ep.ep_name,
            "--video", str(mp4), "--audio", str(wav), "--subtitle", str(srt),
            "--creative-qc", str(cfile),
        ],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert p_rel_mut.returncode == 1
    assert compute_lead_time(None)["total_lead_time_sec"] is None
