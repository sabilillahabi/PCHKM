"""P0-5 tests: B01 multi-stage prompts/validation, B02 multi-keyframe/easing, OTS/reverse & generalized overscan, CFR 24/1."""

from __future__ import annotations

import pathlib

from PIL import Image
import yaml

from engine.camera_rig import (
    compute_camera_card_yaw_deg,
    evaluate_camera_at_time,
    validate_camera_overscan,
    validate_multistage_scenes,
    validate_sequence_camera_axis,
    validate_shot_camera_rig,
)
from engine.render_shot import encode_cfr_mp4
from pipeline.common import load_episode
from pipeline.prompts import build_multistage_diorama_prompts, export_episode_prompts


def _make_multistage_blocking() -> dict:
    return {
        "episode": 1,
        "scenes": {
            "pos_ronda_front": {
                "location_desc": "Pos ronda bambu depan menghadap sawah malam",
                "stage_role": "front",
                "lights": {"ambient_tint": {"color": "#151F25", "strength": 0.25}},
                "layers": [
                    {"id": "z0_sky_clouds", "asset": "a.png", "pos": [0.0, 14.0, -1.5], "width_m": 28.0, "height_m": 15.0, "rot_z_deg": 0.0, "is_sky_backdrop": True},
                    {"id": "z1_horizon_hills", "asset": "b.png", "pos": [0.0, 10.6, -0.35], "width_m": 22.0, "height_m": 9.8, "rot_z_deg": 0.0},
                    {"id": "z2_mid_back", "asset": "c.png", "pos": [0.0, 7.2, -0.10], "width_m": 17.0, "height_m": 7.8, "rot_z_deg": 0.0},
                    {"id": "z3_pos_ronda_main", "asset": "d.png", "pos": [0.0, 2.85, 0.0], "width_m": 3.1, "height_m": 3.3, "rot_z_deg": 0.0},
                ],
            },
            "pos_ronda_reverse": {
                "description": "Pematang sawah gelap dan jalan tanah belakang pos",
                "stage_role": "reverse",
                "lights": {"ambient_tint": {"color": "#141D22", "strength": 0.22}},
                "layers": [
                    {"id": "z0_sky_rev", "asset": "e.png", "pos": [0.0, -10.0, -1.5], "width_m": 28.0, "height_m": 15.0, "rot_z_deg": 180.0, "is_sky_backdrop": True},
                    {"id": "z1_hills_rev", "asset": "f.png", "pos": [0.0, -7.5, -0.35], "width_m": 22.0, "height_m": 9.8, "rot_z_deg": 180.0},
                    {"id": "z2_sawah_rev", "asset": "g.png", "pos": [0.0, -5.0, -0.10], "width_m": 18.0, "height_m": 7.8, "rot_z_deg": 180.0},
                ],
            },
        },
        "shots": [
            {
                "id": "s01_front_establish",
                "scene": "pos_ronda_front",
                "beats": ["b001"],
                "duration_sec": 4.0,
                "shot_type": "wide",
                "eyeline": "off-camera-right",
                "intent": "establish",
                "reveal": {"type": "none", "timing": None},
                "camera_side": "front",
                "cameras": {
                    "landscape_16x9": {
                        "lens_mm": 38.0,
                        "start_pos": [0.0, -3.0, 1.35],
                        "end_pos": [0.0, -2.5, 1.38],
                        "start_look_at": [0.0, 2.8, 1.35],
                        "end_look_at": [0.0, 2.8, 1.35],
                    },
                    "portrait_9x16": {
                        "lens_mm": 34.0,
                        "start_pos": [0.0, -3.2, 1.35],
                        "end_pos": [0.0, -2.8, 1.38],
                        "start_look_at": [0.0, 2.8, 1.35],
                    },
                },
            },
            {
                "id": "s02_reverse_reaction",
                "scene": "pos_ronda_reverse",
                "beats": ["b002"],
                "duration_sec": 3.5,
                "shot_type": "over-the-shoulder",
                "eyeline": "camera",
                "intent": "reveal",
                "reveal": {"type": "turn-and-smile", "timing": "b002"},
                "camera_side": "reverse",
                "cameras": {
                    "landscape_16x9": {
                        "lens_mm": 40.0,
                        "start_pos": [0.0, 2.0, 1.35],
                        "end_pos": [0.0, 1.4, 1.38],
                        "start_look_at": [0.0, -5.0, 1.35],
                        "end_look_at": [0.0, -5.0, 1.35],
                    },
                },
            },
        ],
    }


def test_b01_multistage_prompts_and_scene_validation(tmp_path: pathlib.Path) -> None:
    story_dir = tmp_path / "stories/multi-stage"
    ep_dir = story_dir / "episodes/ep01"
    ep_dir.mkdir(parents=True, exist_ok=True)
    (story_dir / "story.yaml").write_text(
        yaml.safe_dump({
            "title": "Dua Panggung",
            "slug": "multi-stage",
            "format": "oneshot",
            "channel": "kemenyan-malam",
            "tts_engine": "gemini-3.8-flash-tts",
            "gemini_voices": {"narrator": {"voice": "Varo", "style": "Tenang."}},
            "characters": [{"name": "bayu", "character_block": "Javanese man in dark flannel"}],
        }),
        encoding="utf-8",
    )
    (ep_dir / "script.yaml").write_text(
        yaml.safe_dump({
            "episode": 1,
            "title": "Dua Panggung",
            "parts": [{"part": 1, "title": "P1", "beats": [{"id": "b001", "speaker": "narrator", "text": "Teks.", "shot": "s01_front_establish"}]}],
        }),
        encoding="utf-8",
    )
    (ep_dir / "styles.yaml").write_text(yaml.safe_dump({"beats": {}}), encoding="utf-8")
    blk = _make_multistage_blocking()
    (ep_dir / "blocking.yaml").write_text(yaml.safe_dump(blk, sort_keys=False), encoding="utf-8")

    ep = load_episode("multi-stage", "ep01", stories_root=tmp_path / "stories")
    prompts = build_multistage_diorama_prompts(ep)
    assert len(prompts) == 12  # 2 scenes x 6 layers
    assert sum(1 for p in prompts if p["scene_id"] == "pos_ronda_front") == 6
    assert sum(1 for p in prompts if p["scene_id"] == "pos_ronda_reverse") == 6
    assert any("reverse" in p["prompt"].lower() for p in prompts if p["scene_id"] == "pos_ronda_reverse")

    out_md = ep.dir / "prompts_multi.md"
    info = export_episode_prompts(ep, "fallback", out_md=out_md, from_blocking=True)
    assert info["stage_count"] == 2 and info["diorama_prompts"] == 12
    assert "pos_ronda_reverse_z3_mid_main" in out_md.read_text(encoding="utf-8")

    res_ok = validate_multistage_scenes(blk)
    assert res_ok["pass"] is True, res_ok
    assert res_ok["scene_count"] == 2 and res_ok["shots_checked"] == 2

    blk_bad = _make_multistage_blocking()
    blk_bad["shots"][1]["scene"] = "gudang_hantu"
    res_bad = validate_multistage_scenes(blk_bad)
    assert res_bad["pass"] is False and any("gudang_hantu" in e for e in res_bad["errors"])


def test_b02_multi_keyframe_hold_and_snap_push_at_24fps() -> None:
    cam_cfg = {
        "keyframes": [
            {"time_sec": 0.0, "pos": [0.0, -3.5, 1.3], "look_at": [0.0, 2.2, 1.3], "lens_mm": 38.0, "easing": "hold"},
            {"time_sec": 2.0, "pos": [0.0, -3.2, 1.3], "look_at": [0.0, 2.2, 1.3], "lens_mm": 40.0, "easing": "snap_push"},
            {"time_sec": 3.0, "pos": [0.0, -1.2, 1.4], "look_at": [0.0, 2.4, 1.4], "lens_mm": 54.0},
        ]
    }
    # During hold segment [0.0, 2.0), camera stays 100% locked at kf0 position on 24 FPS samples
    hold_positions = [evaluate_camera_at_time(cam_cfg, f / 24.0)["pos"] for f in range(0, 48)]
    assert all(p == [0.0, -3.5, 1.3] for p in hold_positions)

    # At start of snap_push (t=2.0 -> t=3.0), t=2.2 (u=0.2) already covers >65% of move
    st_20 = evaluate_camera_at_time(cam_cfg, 2.0)
    st_22 = evaluate_camera_at_time(cam_cfg, 2.2)
    st_30 = evaluate_camera_at_time(cam_cfg, 3.0)
    assert st_20["pos"][1] == -3.2
    progress_y = (st_22["pos"][1] - st_20["pos"][1]) / (st_30["pos"][1] - st_20["pos"][1])
    assert progress_y > 0.65
    assert 48.0 < st_22["lens_mm"] < 54.0


def test_b02_ots_reverse_stage_card_yaw_axis_and_generalized_overscan() -> None:
    blk = _make_multistage_blocking()
    rev_scene = blk["scenes"]["pos_ronda_reverse"]
    rev_shot = blk["shots"][1]
    rev_cam = rev_shot["cameras"]["landscape_16x9"]

    # Reverse card rot_z_deg=180 viewed along -Y has 0.0 deg yaw error and passes generalized overscan
    assert compute_camera_card_yaw_deg(rev_cam["start_pos"], rev_cam["start_look_at"], layer_rot_z_deg=180.0) == 0.0
    assert validate_camera_overscan(rev_scene["layers"], rev_cam, aspect="16x9", duration_sec=3.5) == []
    assert validate_shot_camera_rig(rev_shot, rev_scene)["pass"] is True

    # Narrow reverse z2 backdrop triggers generalized overscan failure!
    narrow_layers = [dict(l, width_m=4.0) if l["id"] == "z2_sawah_rev" else l for l in rev_scene["layers"]]
    ov_narrow = validate_camera_overscan(narrow_layers, rev_cam, aspect="16x9", duration_sec=3.5)
    assert len(ov_narrow) >= 1 and ov_narrow[0]["layer"] == "z2_sawah_rev"

    # Forced wide orbit > 35 deg around flat front card (rot_z_deg=0) MUST fail!
    orbit_shot = {
        "id": "s_bad_orbit",
        "scene": "pos_ronda_front",
        "intent": "reaction",
        "reveal": {"type": "none", "timing": None},
        "cameras": {
            "landscape_16x9": {
                "lens_mm": 38.0,
                "start_pos": [4.0, 0.2, 1.3],
                "end_pos": [4.0, 0.2, 1.3],
                "start_look_at": [0.0, 2.85, 1.3],
            }
        },
    }
    res_orbit = validate_shot_camera_rig(orbit_shot, blk["scenes"]["pos_ronda_front"])
    assert res_orbit["pass"] is False and any("35.0 deg" in e for e in res_orbit["errors"]), res_orbit

    # 180-deg sequence axis jump caught unless axis_cross_justified=True
    axis_bad = validate_sequence_camera_axis([
        {"id": "s1", "scene": "sc1", "camera_side": "ots_left"},
        {"id": "s2", "scene": "sc1", "camera_side": "ots_right"},
    ])
    assert len(axis_bad) == 1 and "180-deg" in axis_bad[0]
    axis_ok = validate_sequence_camera_axis([
        {"id": "s1", "scene": "sc1", "camera_side": "ots_left"},
        {"id": "s2", "scene": "sc1", "camera_side": "ots_right", "axis_cross_justified": True},
    ])
    assert axis_ok == []

    # Missing intent or raw-string reveal rejected by validate_shot_camera_rig
    bad_meta = dict(rev_shot)
    bad_meta.pop("intent")
    bad_meta["reveal"] = "turn-and-smile"
    res_meta = validate_shot_camera_rig(bad_meta, rev_scene)
    assert res_meta["pass"] is False and len(res_meta["errors"]) >= 2


def test_cfr_24_fps_yuv420p_encode_and_ffprobe_verification(tmp_path: pathlib.Path) -> None:
    frames_dir = tmp_path / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for i in range(24):
        im = Image.new("RGB", (320, 180), (20 + i, 28, 34))
        im.save(frames_dir / f"f_{i:04d}.png")

    out_mp4 = tmp_path / "shot_cfr24.mp4"
    info = encode_cfr_mp4(frames_dir, out_mp4, fps=24)
    assert out_mp4.exists()
    assert info["r_frame_rate"] == "24/1"
    assert info["avg_frame_rate"] == "24/1"
    assert info["pix_fmt"] == "yuv420p"
    assert str(info["nb_frames"]) == "24"


def test_stage_schema_fail_closed_story_dir_resolution_and_template_sync(tmp_path: pathlib.Path) -> None:
    """P0 corrective regression: reject obsolete stage_layers, accidental empty stages, missing PNGs; resolve story_dir; keep template in sync."""
    import pytest
    from engine.render_shot import build_job_payload

    # 1. Template blocking.yaml must use active `ground` + `layers` (never obsolete `stage_layers`).
    tmpl_blk = yaml.safe_load(
        (pathlib.Path(__file__).resolve().parent.parent / "stories/_template/episodes/ep01/blocking.yaml").read_text(encoding="utf-8")
    )
    for sc_id, sc_cfg in (tmpl_blk.get("scenes") or {}).items():
        assert "stage_layers" not in sc_cfg, f"Template scene {sc_id} still has obsolete stage_layers"
        assert sc_cfg.get("layers"), f"Template scene {sc_id} missing active layers"
        assert sc_cfg.get("ground"), f"Template scene {sc_id} missing ground"

    # 2. Setup minimal episode with PNG inside story_dir/assets/diorama/
    story_dir = tmp_path / "stories" / "uji-stage"
    ep_dir = story_dir / "episodes" / "ep01"
    ep_dir.mkdir(parents=True, exist_ok=True)
    diorama = story_dir / "assets" / "diorama"
    diorama.mkdir(parents=True, exist_ok=True)
    (diorama / "sky.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (diorama / "ground.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (ep_dir / "rig_anim.yaml").write_text("episode: 1\nrig_fps: 12\nshots:\n  s01:\n    characters: []\n", encoding="utf-8")

    def _write_blk(scene_cfg: dict) -> None:
        blk = {
            "episode": 1,
            "scenes": {"kamar": scene_cfg},
            "shots": [
                {
                    "id": "s01",
                    "scene": "kamar",
                    "duration_sec": 2.0,
                    "cameras": {
                        "portrait_9x16": {
                            "lens_mm": 42,
                            "start_pos": [0.0, -3.5, 1.3],
                            "end_pos": [0.0, -3.2, 1.3],
                            "look_at": [0.0, 1.8, 1.2],
                        }
                    },
                }
            ],
        }
        (ep_dir / "blocking.yaml").write_text(yaml.safe_dump(blk, sort_keys=False), encoding="utf-8")

    # (a) Obsolete `stage_layers` MUST fail closed.
    _write_blk({"stage_layers": [{"id": "z0", "asset": "assets/diorama/sky.png"}]})
    with pytest.raises(ValueError, match="stage_layers"):
        build_job_payload(ep_dir, "s01", aspect="9x16")

    # (b) Accidental empty `layers: []` without `intentional_empty_stage: true` MUST fail closed.
    _write_blk({"layers": []})
    with pytest.raises(ValueError, match="intentional_empty_stage"):
        build_job_payload(ep_dir, "s01", aspect="9x16")

    # (c) Intentional empty stage with creative justification IS allowed.
    _write_blk({"layers": [], "intentional_empty_stage": True, "empty_stage_reason": "Black void nightmare beat"})
    payload_void, _ = build_job_payload(ep_dir, "s01", aspect="9x16")
    assert payload_void["stage"]["layers"] == []

    # (d) Missing PNG file MUST fail closed.
    _write_blk({"layers": [{"id": "z0", "asset": "assets/diorama/missing.png", "pos": [0, 10, 0], "width_m": 10, "height_m": 6}]})
    with pytest.raises(ValueError, match="tidak ditemukan"):
        build_job_payload(ep_dir, "s01", aspect="9x16")

    # (e) Deterministic story_dir resolution loads existing story_dir/assets/diorama/*.png cleanly.
    _write_blk({
        "ground": {"asset": "assets/diorama/ground.png", "width_m": 10.0, "depth_m": 10.0, "center_y": 4.0},
        "layers": [{"id": "z0", "asset": "assets/diorama/sky.png", "pos": [0, 10, 0], "width_m": 12.0, "height_m": 8.0}],
    })
    payload_ok, _ = build_job_payload(ep_dir, "s01", aspect="9x16")
    assert pathlib.Path(payload_ok["stage"]["ground"]["asset"]) == (diorama / "ground.png").resolve()
    assert pathlib.Path(payload_ok["stage"]["layers"][0]["asset"]) == (diorama / "sky.png").resolve()


def test_layer_pos_track_validation_interpolation_and_cache_invalidation(tmp_path: pathlib.Path) -> None:
    """Native Blender motion: validate pos_track schema, linear/ease_in_out/hold interpolation, and shot cache invalidation."""
    import pytest
    from engine.render_shot import build_job_payload, compute_shot_hash
    from engine.scene_builder import eval_pos_track, validate_pos_track

    # 1. Interpolation & easing checks
    track = [
        {"time_sec": 0.0, "pos": [0.0, 2.0, 1.8], "easing": "hold"},
        {"time_sec": 1.0, "pos": [0.0, 2.0, 1.8], "easing": "linear"},
        {"time_sec": 3.0, "pos": [0.0, 2.0, 1.0], "easing": "ease_in_out"},
    ]
    assert eval_pos_track(track, 0.5) == (0.0, 2.0, 1.8)
    assert eval_pos_track(track, 2.0) == pytest.approx((0.0, 2.0, 1.4))
    assert eval_pos_track(track, 4.0) == (0.0, 2.0, 1.0)

    # 2. Schema validation rejects non-monotonic time_sec, bad pos length, bad easing
    with pytest.raises(ValueError, match="terurut naik"):
        validate_pos_track([{"time_sec": 2.0, "pos": [0, 0, 0]}, {"time_sec": 1.0, "pos": [0, 0, 0]}])
    with pytest.raises(ValueError, match="3 angka"):
        validate_pos_track([{"time_sec": 0.0, "pos": [0, 0]}])
    with pytest.raises(ValueError, match="easing"):
        validate_pos_track([{"time_sec": 0.0, "pos": [0, 0, 0], "easing": "bounce"}])

    # 3. Changing pos_track MUST invalidate compute_shot_hash (never reuse stale cache)
    story_dir = tmp_path / "stories" / "uji-postrack"
    ep_dir = story_dir / "episodes" / "ep01"
    diorama = story_dir / "assets" / "diorama"
    ep_dir.mkdir(parents=True, exist_ok=True)
    diorama.mkdir(parents=True, exist_ok=True)
    (diorama / "sky.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (ep_dir / "rig_anim.yaml").write_text("episode: 1\nrig_fps: 12\nshots:\n  s01:\n    characters: []\n", encoding="utf-8")

    def _build_hash(pt):
        blk = {
            "episode": 1,
            "scenes": {"kamar": {"layers": [{"id": "z2_hand", "asset": "assets/diorama/sky.png", "pos": [0, 2, 1], "width_m": 2, "height_m": 2, "pos_track": pt}]}},
            "shots": [{"id": "s01", "scene": "kamar", "duration_sec": 3.0, "cameras": {"portrait_9x16": {"lens_mm": 42, "start_pos": [0, -3, 1.5], "end_pos": [0, -3, 1.5], "look_at": [0, 2, 1.5]}}}],
        }
        (ep_dir / "blocking.yaml").write_text(yaml.safe_dump(blk, sort_keys=False), encoding="utf-8")
        payload, _ = build_job_payload(ep_dir, "s01", aspect="9x16")
        return compute_shot_hash(payload)

    h1 = _build_hash([{"time_sec": 0.0, "pos": [0, 2, 1.8]}, {"time_sec": 2.0, "pos": [0, 2, 1.2]}])
    h2 = _build_hash([{"time_sec": 0.0, "pos": [0, 2, 1.8]}, {"time_sec": 2.0, "pos": [0, 2, 0.9]}])
    assert h1 != h2
