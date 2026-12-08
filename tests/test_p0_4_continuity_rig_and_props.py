"""P0-4 tests: A09 Continuity Manifest, B03 pose/variants/expression_track/action_events, B04 prop sockets/scale/prompts/sky-blend, & Kopi Pahit read-only regression."""

from __future__ import annotations

import copy
import json
import os
import pathlib
import subprocess
import sys

import pytest
import yaml

from engine.puppet_rig import (
    apply_action_events_to_tracks,
    normalize_attached_props,
    resolve_character_variants,
    resolve_expression_at_time,
    resolve_pose_transform,
)
from engine.render_shot import build_job_payload, compute_shot_hash
from engine.scene_builder import compile_prop_impulse_bursts, compute_layer_blend_profile
from pipeline.common import Episode, load_episode
from pipeline.continuity import (
    validate_action_events_sync,
    validate_continuity_manifest,
    validate_prop_scales_and_sockets,
)
from pipeline.prompts import build_prop_prompts, export_episode_prompts

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _make_valid_continuity_ep(base_dir: pathlib.Path) -> tuple[Episode, dict, dict]:
    """Build a valid multi-scene episode satisfying all A09, B03, B04, and P0-1/P0-2 contracts."""
    story_dir = base_dir / "stories/uji-kontinuitas"
    ep_dir = story_dir / "episodes/ep01"
    assets_dir = story_dir / "assets"
    ep_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    # Create tiny valid dummy asset files so build_job_payload & require_assets can inspect them
    dummy_png = assets_dir / "dummy.png"
    dummy_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    mug_hand_png = assets_dir / "bayu_hand_mug.png"
    mug_hand_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x01" * 32)
    phone_png = assets_dir / "prop_hp.png"
    phone_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x02" * 32)
    anchors_file = story_dir / "characters/bayu/rig_anchors.json"
    anchors_file.parent.mkdir(parents=True, exist_ok=True)
    anchors_file.write_text(json.dumps({"character": "bayu", "parts": {}}), encoding="utf-8")

    story = {
        "title": "Gelas di Teras",
        "slug": "uji-kontinuitas",
        "format": "oneshot",
        "channel": "kemenyan-malam",
        "style_reference": "assets/style_refs/ref_graveyard_couple.jpg",
        "tts_engine": "gemini-3.8-flash-tts",
        "gemini_voices": {
            "narrator": {"voice": "Varo", "style": "Tenang dan dingin."},
        },
        "characters": [
            {
                "name": "bayu",
                "character_block": "Young Javanese man wearing faded dark flannel",
                "wardrobe": "flannel navy pudar",
                "turnaround": "assets/dummy.png",
                "parts_sheets": {"upper": "assets/dummy.png", "lower": "assets/dummy.png"},
                "variants": {"hand_mug_R": "assets/bayu_hand_mug.png"},
                "effect": "none",
            }
        ],
    }

    beats = [
        {
            "id": "b001",
            "speaker": "narrator",
            "shot": "s01_teras",
            "pause_after": 0.35,
            "characters_in_scene": ["bayu"],
            "wardrobe": {"bayu": "flannel navy pudar"},
            "props": [
                {"name": "gelas_kopi", "state": "on-table", "owner": "bayu", "location": "meja_teras"},
                {"name": "hp_bayu", "state": "in-hand", "owner": "bayu", "location": "tangan_kiri_bayu"},
            ],
            "posture": {"bayu": "sitting"},
            "location_time": {"location": "teras_pos", "time": "night"},
            "action": "duduk memandangi gelas kopi hangat",
            "transition": "cut",
            "shot_type": "medium",
            "eyeline": "off-camera-right",
            "intent": "establish",
            "reveal": {"type": "none", "timing": None},
            "text": "Aku duduk pelan di bangku kayu teras sambil menatap uap tipis dari gelas kopi yang baru diletakkan di atas meja bambu.",
        },
        {
            "id": "b002",
            "speaker": "narrator",
            "shot": "s02_dapur",
            "pause_after": 0.40,
            "characters_in_scene": ["bayu"],
            "wardrobe": {"bayu": "flannel navy pudar"},
            "props": [
                {"name": "gelas_kopi", "state": "in-hand", "owner": "bayu", "location": "tangan_kanan_bayu"},
                {"name": "hp_bayu", "state": "in-hand", "owner": "bayu", "location": "tangan_kiri_bayu"},
            ],
            "posture": {"bayu": "standing"},
            "location_time": {"location": "dapur_belakang", "time": "night"},
            "action": "berdiri mengangkat gelas kopi masuk ke dapur",
            "transition": "cut",
            "shot_type": "close-up",
            "eyeline": "down",
            "intent": "reveal",
            "reveal": {"type": "object-reveal", "timing": "b002"},
            "text": "Ketika aku berdiri membawa gelas itu ke dapur, dua kelopak bunga kantil basah mengambang tenang di permukaan cairan yang berubah keruh.",
        },
    ]

    script = {
        "episode": 1,
        "title": "Gelas di Teras",
        "youtube_title": "Ada Kelopak Bunga di Gelas Kopi Tengah Malam",
        "thumbnail": {"beat": "b002", "text": "CAIRAN BERUBAH KERUH"},
        "tts": {"locked": True},
        "parts": [{"part": 1, "title": "Teras dan Dapur", "beats": beats}],
    }
    styles = {"beats": {"b001": {"slow": False, "style": "Tenang."}}}
    sound = {
        "music": {"file": "bgm_dark", "vol": -18, "mute_on_beats": ["b002"]},
        "ambience": [{"file": "amb_night", "from": "b001", "to": "b002", "vol": -16}],
        "sfx": {f"b{i:03d}": {"file": "sfx_hit", "at": 1.4 if i == 2 else "start", "vol": -8} for i in range(1, 9)},
    }

    blocking = {
        "episode": 1,
        "scenes": {
            "scene_teras": {
                "layers": [
                    {"id": "z0_sky_clouds", "asset": "assets/dummy.png", "width_m": 24.0, "height_m": 12.0, "is_sky_backdrop": True},
                    {"id": "prop_gelas_kopi", "asset": "assets/dummy.png", "width_m": 0.09, "height_m": 0.12, "on_surface": True},
                ]
            },
            "scene_dapur": {
                "layers": [
                    {"id": "z0_sky_clouds", "asset": "assets/dummy.png", "width_m": 24.0, "height_m": 12.0, "is_sky_backdrop": True},
                    {"id": "prop_gelas_kantil", "asset": "assets/dummy.png", "width_m": 0.09, "height_m": 0.12, "wind_sway": {"amplitude_deg": 0.0, "bursts": [[1.4, 3.0, 8.0]]}},
                ]
            },
        },
        "shots": [
            {
                "id": "s01_teras",
                "scene": "scene_teras",
                "beats": ["b001"],
                "duration_sec": 6.0,
                "shot_type": "medium",
                "eyeline": "off-camera-right",
                "intent": "establish",
                "reveal": {"type": "none", "timing": None},
                "cameras": {"landscape_16x9": {"lens_mm": 38}, "portrait_9x16": {"lens_mm": 32}},
            },
            {
                "id": "s02_dapur",
                "scene": "scene_dapur",
                "beats": ["b002"],
                "duration_sec": 6.0,
                "shot_type": "close-up",
                "eyeline": "down",
                "intent": "reveal",
                "reveal": {"type": "object-reveal", "timing": "b002"},
                "action_events": [
                    {
                        "id": "set_mug_down",
                        "actor": "bayu",
                        "time_sec": 1.4,
                        "rig_part": "arm_upper_R_deg",
                        "target_prop": "prop_gelas_kantil",
                        "sfx_beat": "b002",
                        "contact_required": True,
                    }
                ],
                "cameras": {"landscape_16x9": {"lens_mm": 50}, "portrait_9x16": {"lens_mm": 44}},
            },
        ],
    }

    rig_anim = {
        "episode": 1,
        "rig_fps": 12,
        "shots": {
            "s01_teras": {
                "characters": [
                    {
                        "name": "bayu",
                        "anchors": "characters/bayu/rig_anchors.json",
                        "pose": "sitting",
                        "rot_z_deg": 0.0,
                        "flip_x": False,
                        "attached_props": [
                            {"id": "prop_hp_bayu", "socket": "arm_lower_L", "asset": "assets/prop_hp.png", "size_m": [0.08, 0.15]}
                        ],
                        "anim": {
                            "expression_track": [[0.0, "neutral"], [3.0, "tense"]],
                            "tracks": {"arm_upper_L_deg": [[0.0, 10.0], [3.0, 14.0]]},
                        },
                    }
                ]
            },
            "s02_dapur": {
                "characters": [
                    {
                        "name": "bayu",
                        "anchors": "characters/bayu/rig_anchors.json",
                        "pose": "standing",
                        "part_variants": {"arm_lower_R": "hand_mug_R"},
                        "attached_props": [
                            {"id": "prop_hp_bayu", "socket": "arm_lower_L", "asset": "assets/prop_hp.png", "size_m": [0.08, 0.15]}
                        ],
                        "anim": {
                            "expression_track": [[0.0, "tense"], [1.4, "tense"]],
                            "tracks": {"arm_upper_R_deg": [[0.0, 5.0], [1.2, 2.0], [1.4, 24.0], [1.7, 10.0]]},
                        },
                    }
                ]
            },
        },
    }

    (story_dir / "story.yaml").write_text(yaml.safe_dump(story, sort_keys=False), encoding="utf-8")
    (ep_dir / "script.yaml").write_text(yaml.safe_dump(script, sort_keys=False), encoding="utf-8")
    (ep_dir / "styles.yaml").write_text(yaml.safe_dump(styles, sort_keys=False), encoding="utf-8")
    (ep_dir / "sound.yaml").write_text(yaml.safe_dump(sound, sort_keys=False), encoding="utf-8")
    (ep_dir / "blocking.yaml").write_text(yaml.safe_dump(blocking, sort_keys=False), encoding="utf-8")
    (ep_dir / "rig_anim.yaml").write_text(yaml.safe_dump(rig_anim, sort_keys=False), encoding="utf-8")
    publish_md = """# Publish
## 1. Judul & Thumbnail
- **Judul YouTube:**
  `Ada Kelopak Bunga di Gelas Kopi Tengah Malam`
- **Teks Thumbnail 16:9:**
  `CAIRAN BERUBAH KERUH`

## 2. Deskripsi YouTube
Kelopak bunga kantil basah mengambang di cangkir hangat teras malam ini.
Cerita horor Jawa pedesaan papercraft stop-motion Kemenyan Malam.

### Hashtag
- **YouTube Shorts (3):** `#KemenyanMalam #CeritaHoror #HororJawa`
- **YouTube Long-Form (5):** `#KemenyanMalam #CeritaHoror #HororJawa #PapercraftHorror #KisahMisteri`

## 3. Kolom Tag YouTube Studio
`kemenyan malam, cerita horor jawa, animasi papercraft horor, kisah misteri teras pos, horor pedesaan indonesia, cerita horor singkat, stop motion horor, kopi pahit tengah malam, bunga kantil, horor lokal`

## 4. Pinned Comment
- **Pinned Comment:**
  `Pernahkah kamu menemukan sesuatu mengambang di cangkirmu saat tengah malam sepi?`
"""
    (ep_dir / "publish.md").write_text(publish_md, encoding="utf-8")

    ep = load_episode("uji-kontinuitas", "ep01", stories_root=base_dir / "stories")
    return ep, blocking, rig_anim


def test_readonly_kopi_pahit_regression_catches_all_pilot_defects() -> None:
    """Read-only regression on Kopi Pahit Pos Ronda: NEVER edits pilot files, catches all 5 documented defects."""
    ep = load_episode("kopi-pahit-pos-ronda", "ep01")
    res = validate_continuity_manifest(ep)

    assert res["pass"] is False and res["status"] == "NEEDS_FIX"

    # 1. B04: prop_gelas_kantil 0.38m metric prop scale violation
    prop_viols = res["prop_check"]["violations"]
    assert any(
        v["prop_id"] == "prop_gelas_kantil" and v["kind"] == "metric_scale" and v.get("height_m") == 0.38
        for v in prop_viols
    ), f"Missing 0.38m gelas violation: {prop_viols}"

    # 2. B04: prop_hp_keranda 0.31m scale AND unparented floating handheld prop
    assert any(
        v["prop_id"] == "prop_hp_keranda" and v["kind"] == "metric_scale" and v.get("height_m") == 0.31
        for v in prop_viols
    ), f"Missing 0.31m hp violation: {prop_viols}"
    assert any(
        v["prop_id"] == "prop_hp_keranda" and v["kind"] == "unparented_handheld_prop"
        for v in prop_viols
    ), f"Missing unparented hp violation: {prop_viols}"

    # 3. B03: s03_kentongan_bulb desync across sound.yaml (0.0s), bursts [1.4, 5.2, 9.2], rig peaks [1.1, 4.9, 8.9]
    sync = res["action_sync_check"]
    assert sync["pass"] is False
    assert any(d.get("shot") == "s03_kentongan_bulb" and d.get("target") == "sfx" for d in sync["drifts"]), sync
    assert any(
        d.get("shot") == "s03_kentongan_bulb" and d.get("target") == "rig:pak_darmo" and d.get("drift_sec") == 0.3
        for d in sync["drifts"]
    ), sync

    # 4. P-M5 / B03: unwired variants declared in story.yaml
    vp = res["variants_pose_check"]
    assert vp["pass"] is False
    unwired_names = {u["variant"] for u in vp["unwired_variants"]}
    assert {"hand_phone_R", "sitting_legs", "closeup_head", "hand_kentongan_stick"}.issubset(unwired_names), vp

    # 5. A09: empty/missing intent across shots
    assert any("intent" in msg for msg in res["missing_continuity_data"]), res["missing_continuity_data"]


def test_a09_continuity_manifest_contract_missing_data_reuse_and_cli(tmp_path: pathlib.Path) -> None:
    ep, blocking, rig_anim = _make_valid_continuity_ep(tmp_path / "valid")
    res_ok = validate_continuity_manifest(ep, require_assets=True)
    assert res_ok["pass"] is True, f"Expected clean manifest PASS, got: {res_ok}"
    assert res_ok["status"] == "PASS"
    assert res_ok["missing_continuity_data"] == []

    # CLI check-continuity & review --check-continuity PASS on clean episode
    env = dict(os.environ, PCHKM_STORIES_DIR=str(ep.story_dir.parent))
    p_cc_ok = subprocess.run(
        [sys.executable, "pchkm.py", "check-continuity", ep.slug, ep.ep_name, "--require-assets"],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert p_cc_ok.returncode == 0, p_cc_ok.stdout + p_cc_ok.stderr
    assert json.loads(p_cc_ok.stdout)["pass"] is True

    p_rev_ok = subprocess.run(
        [sys.executable, "pchkm.py", "review", ep.slug, ep.ep_name, "--check-continuity"],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert p_rev_ok.returncode == 0, p_rev_ok.stdout + p_rev_ok.stderr
    rev_json = json.loads(p_rev_ok.stdout)
    assert rev_json["qc"]["technical"]["status"] == "PASS"
    assert rev_json["continuity_check"]["pass"] is True

    # Test deterministic rejections on single-field mutations (missing data / contract violations cannot PASS!)
    def run_mutated(name: str, mutator) -> dict:
        ep_m, blk_m, rig_m = _make_valid_continuity_ep(tmp_path / f"mut_{name}")
        mutator(ep_m, blk_m, rig_m)
        (ep_m.dir / "blocking.yaml").write_text(yaml.safe_dump(blk_m, sort_keys=False), encoding="utf-8")
        (ep_m.dir / "rig_anim.yaml").write_text(yaml.safe_dump(rig_m, sort_keys=False), encoding="utf-8")
        (ep_m.dir / "script.yaml").write_text(yaml.safe_dump(ep_m.script, sort_keys=False), encoding="utf-8")
        (ep_m.story_dir / "story.yaml").write_text(yaml.safe_dump(ep_m.story, sort_keys=False), encoding="utf-8")
        reloaded = load_episode(ep_m.slug, ep_m.ep_name, stories_root=ep_m.story_dir.parent)
        return validate_continuity_manifest(reloaded)

    # M1: missing intent blocks PASS
    r_intent = run_mutated("no_intent", lambda _e, b, _r: b["shots"][0].pop("intent"))
    assert r_intent["pass"] is False and any("intent" in m for m in r_intent["missing_continuity_data"])

    # M2: unstructured string reveal OR null timing when type != none blocks PASS
    r_rev_str = run_mutated("rev_str", lambda _e, b, _r: b["shots"][1].__setitem__("reveal", "object-reveal"))
    assert r_rev_str["pass"] is False and any("reveal" in e for e in r_rev_str["errors"])
    r_rev_null = run_mutated(
        "rev_null", lambda _e, b, _r: b["shots"][1].__setitem__("reveal", {"type": "object-reveal", "timing": None})
    )
    assert r_rev_null["pass"] is False and any("reveal.timing" in m for m in r_rev_null["missing_continuity_data"])

    # M3: prop missing location blocks PASS; state change without action/transition: implied blocks PASS
    r_prop_miss = run_mutated(
        "prop_miss", lambda e, _b, _r: e.script["parts"][0]["beats"][0]["props"][0].pop("location")
    )
    assert r_prop_miss["pass"] is False and any("location" in m for m in r_prop_miss["missing_continuity_data"])
    def drop_action_change_prop(e, _b, _r):
        e.script["parts"][0]["beats"][1]["action"] = ""
        e.script["parts"][0]["beats"][1]["transition"] = "cut"
    r_prop_jump = run_mutated("prop_jump", drop_action_change_prop)
    assert r_prop_jump["pass"] is False and any("gelas_kopi" in err for err in r_prop_jump["errors"])

    # M4: scene transition without location_time blocks PASS
    r_lt_miss = run_mutated(
        "lt_miss", lambda e, _b, _r: e.script["parts"][0]["beats"][1].pop("location_time")
    )
    assert r_lt_miss["pass"] is False and any("location_time" in m for m in r_lt_miss["missing_continuity_data"])

    # M5: non-consecutive identical shot reuse rejected unless marked callback!
    def add_unlogged_reuse(e, b, r):
        shot3 = copy.deepcopy(b["shots"][0])
        shot3["id"] = "s03_reuse"
        shot3["beats"] = ["b001"]
        shot3["intent"] = "exposition"  # identical visual spec as s01 without callback!
        b["shots"].append(shot3)
        r["shots"]["s03_reuse"] = copy.deepcopy(r["shots"]["s01_teras"])
    r_reuse_bad = run_mutated("reuse_bad", add_unlogged_reuse)
    assert r_reuse_bad["pass"] is False and len(r_reuse_bad["reuse_violations"]) == 1

    def add_logged_callback(_e, b, r):
        shot3 = copy.deepcopy(b["shots"][0])
        shot3["id"] = "s03_callback"
        shot3["beats"] = ["b001"]
        shot3["intent"] = "callback"
        shot3["callback_of"] = "s01_teras"
        b["shots"].append(shot3)
        r["shots"]["s03_callback"] = copy.deepcopy(r["shots"]["s01_teras"])
    r_reuse_ok = run_mutated("reuse_ok", add_logged_callback)
    assert r_reuse_ok["pass"] is True

    # M6: unknown physical character in characters_in_scene blocks PASS (while narrator without turnaround passed above!)
    r_unknown_char = run_mutated(
        "unknown_char",
        lambda e, _b, _r: e.script["parts"][0]["beats"][0].__setitem__("characters_in_scene", ["hantu_asing"]),
    )
    assert r_unknown_char["pass"] is False and any("hantu_asing" in m for m in r_unknown_char["missing_continuity_data"])

    # Verify CLI exits 1 on defective continuity episode (review --check-continuity)
    ep_bad, blk_bad, _ = _make_valid_continuity_ep(tmp_path / "cli_bad")
    blk_bad["shots"][0].pop("intent")
    (ep_bad.dir / "blocking.yaml").write_text(yaml.safe_dump(blk_bad, sort_keys=False), encoding="utf-8")
    env_bad = dict(os.environ, PCHKM_STORIES_DIR=str(ep_bad.story_dir.parent))
    p_cli_bad = subprocess.run(
        [sys.executable, "pchkm.py", "review", ep_bad.slug, ep_bad.ep_name, "--check-continuity"],
        cwd=REPO_ROOT, env=env_bad, capture_output=True, text=True, check=False,
    )
    assert p_cli_bad.returncode == 1
    assert json.loads(p_cli_bad.stdout)["qc"]["technical"]["status"] == "NEEDS_FIX"


def test_b03_pose_variants_expression_track_action_events_and_hash(tmp_path: pathlib.Path) -> None:
    # 1. Pose & orientation transform
    sit_tx = resolve_pose_transform({"pose": "sitting"})
    assert sit_tx["pose"] == "sitting" and sit_tx["z_offset"] == -0.28 and "thigh_L_deg" in sit_tx["leg_defaults"]
    back_tx = resolve_pose_transform({"pose": "back", "rot_z_deg": 175.0, "flip_x": True})
    assert back_tx["rot_z_deg"] == 175.0 and back_tx["flip_x"] is True
    with pytest.raises(ValueError):
        resolve_pose_transform({"pose": "floating"})

    # 2. Story variants resolution
    vars_resolved = resolve_character_variants(
        {"part_variants": {"arm_lower_R": "hand_phone_R"}, "variants": ["sitting_legs"]},
        story_char_cfg={
            "variants": {
                "hand_phone_R": "characters/bayu/variants/hand_phone_R.png",
                "sitting_legs": "characters/bayu/variants/sitting_legs.png",
            }
        },
        story_dir=tmp_path,
    )
    assert vars_resolved["arm_lower_R"]["variant"] == "hand_phone_R"
    assert vars_resolved["pelvis"]["variant"] == "sitting_legs"
    assert vars_resolved["arm_lower_R"]["file"].endswith("hand_phone_R.png")

    # 3. Expression track + blink priority + legacy tense_after_sec fallback
    anim_expr = {
        "blink_windows": [[0.8, 0.95]],
        "expression_track": [[0.0, "neutral"], [1.2, "tense"], [2.5, "neutral"]],
    }
    assert resolve_expression_at_time(anim_expr, 0.5, {"neutral", "blink", "tense"}) == "neutral"
    assert resolve_expression_at_time(anim_expr, 0.85, {"neutral", "blink", "tense"}) == "blink"
    assert resolve_expression_at_time(anim_expr, 1.5, {"neutral", "blink", "tense"}) == "tense"
    assert resolve_expression_at_time(anim_expr, 2.8, {"neutral", "blink", "tense"}) == "neutral"
    assert resolve_expression_at_time({"tense_after_sec": 2.0}, 2.5, {"neutral", "tense"}) == "tense"

    # 4. Shared action_events -> rig keyframes + prop impulse bursts + <= 0.15s sync check
    ev = [{"id": "hit_bell", "actor": "darmo", "time_sec": 1.4, "rig_part": "arm_upper_L_deg", "target_prop": "prop_bell"}]
    compiled_tracks = apply_action_events_to_tracks({}, ev, "darmo")
    pts = dict(compiled_tracks["arm_upper_L_deg"])
    assert 1.4 in pts and pts[1.4] == 26.0
    bursts = compile_prop_impulse_bursts("prop_bell", None, ev)
    assert len(bursts) == 1 and bursts[0][0] == 1.4

    blk_sync = {
        "scenes": {"s": {"layers": [{"id": "prop_bell", "wind_sway": {"bursts": bursts}}]}},
        "shots": [{"id": "s01", "scene": "s", "beats": ["b001"], "duration_sec": 4.0, "action_events": ev}],
    }
    rig_sync = {
        "shots": {
            "s01": {
                "characters": [{
                    "name": "darmo",
                    "attached_props": [{"id": "stick", "socket": "arm_lower_L", "asset": "a.png"}],
                    "anim": {"tracks": compiled_tracks},
                }]
            }
        }
    }
    snd_ok = {"sfx": {"b001": {"file": "sfx_bell", "at": 1.4}}}
    assert validate_action_events_sync(blk_sync, rig_sync, snd_ok)["pass"] is True

    snd_drift = {"sfx": {"b001": {"file": "sfx_bell", "at": 1.7}}}  # 0.30s drift (> 0.15s!)
    res_drift = validate_action_events_sync(blk_sync, rig_sync, snd_drift)
    assert res_drift["pass"] is False and res_drift["drifts"][0]["drift_sec"] == 0.3

    # 5. build_job_payload & compute_shot_hash include attached_props + resolved_variants
    ep, _, _ = _make_valid_continuity_ep(tmp_path / "payload_ep")
    p1, _ = build_job_payload(ep.dir, "s02_dapur")
    h1 = compute_shot_hash(p1)
    assert p1["characters"][0]["resolved_variants"]["arm_lower_R"]["variant"] == "hand_mug_R"
    assert p1["stage"]["action_events"][0]["id"] == "set_mug_down"

    # Mutating attached prop PNG invalidates shot hash deterministically
    prop_asset = pathlib.Path(p1["characters"][0]["attached_props"][0]["asset"])
    prop_asset.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x99" * 32)
    h2 = compute_shot_hash(p1)
    assert h2 != h1


def test_b04_attached_props_sockets_prop_prompts_and_z0_z1_sky_blend(tmp_path: pathlib.Path) -> None:
    # 1. Generic attached_props socket normalization & flashlight_variant compat check
    norm = normalize_attached_props(
        {"attached_props": [{"id": "prop_hp", "socket": "arm_lower_R", "asset": "assets/hp.png", "size_m": [0.08, 0.15]}]},
        base_dir=tmp_path,
    )
    assert norm[0]["socket"] == "arm_lower_R" and norm[0]["size_m"] == [0.08, 0.15]
    with pytest.raises(ValueError, match="socket"):
        normalize_attached_props({"attached_props": [{"id": "bad", "socket": "knee_cap", "asset": "a.png"}]})
    assert "flashlight_variant" in (REPO_ROOT / "engine/puppet_rig.py").read_text(encoding="utf-8")

    # 2. Metric prop scale validator passes realistic scale & rejects oversized mug or unparented phone
    blk_ok = {
        "scenes": {"sc": {"layers": [{"id": "prop_gelas_kopi", "width_m": 0.09, "height_m": 0.12}]}},
        "shots": [{"id": "s01", "scene": "sc"}],
    }
    assert validate_prop_scales_and_sockets(blk_ok)["pass"] is True

    blk_big_mug = {
        "scenes": {"sc": {"layers": [{"id": "prop_gelas_kopi", "width_m": 0.16, "height_m": 0.22}]}},
        "shots": [{"id": "s01", "scene": "sc"}],
    }
    assert validate_prop_scales_and_sockets(blk_big_mug)["pass"] is False

    # 3. Style-locked prop prompts with metric scale hint + anti-vector negative rules
    ep, _, _ = _make_valid_continuity_ep(tmp_path / "prompts_ep")
    pp = build_prop_prompts(ep, props=[{"id": "prop_hp_keranda", "description": "Old glowing dark cracked smartphone", "width_m": 0.08, "height_m": 0.15}])
    assert len(pp) == 1
    assert "matte cardstock" in pp[0]["prompt"].lower()
    assert "8cm wide x 15cm tall" in pp[0]["prompt"]
    assert "flat 2D vector UI" in pp[0]["prompt"]
    exp_md = tmp_path / "prompts_out.md"
    exp_info = export_episode_prompts(ep, "Teras pos ronda", out_md=exp_md)
    assert exp_info["prop_prompts"] >= 1 and "Properti Khusus" in exp_md.read_text(encoding="utf-8")

    # 4. Z0/Z1 atmospheric sky blend vs Z2-Z5 tactile crisp papercraft edge profile
    z0_prof = compute_layer_blend_profile({"id": "z0_sky_clouds", "is_sky_backdrop": True, "emission_strength": 1.02})
    z1_prof = compute_layer_blend_profile({"id": "z1_horizon_hills", "cardstock_mm": 3.0})
    z3_prof = compute_layer_blend_profile({"id": "z3_pos_ronda_main", "cardstock_mm": 4.0})
    assert z0_prof["atmospheric_edge_blend"] is True and z0_prof["preserve_crisp_edge"] is False
    assert z0_prof["emission_strength"] <= 0.92 and z0_prof["cardstock_mm"] == 0.0
    assert z1_prof["atmospheric_edge_blend"] is True and z1_prof["cardstock_mm"] == 0.0
    assert z3_prof["atmospheric_edge_blend"] is False and z3_prof["preserve_crisp_edge"] is True and z3_prof["cardstock_mm"] == 4.0


def test_qc_status_semantics_not_applicable_vs_needs_fix_and_empty_stage(tmp_path: pathlib.Path) -> None:
    """P0 QC semantics: distinguish PASS, NOT_APPLICABLE, NOT_CHECKED, and NEEDS_FIX; reject obsolete/empty stages."""
    from pipeline.continuity import validate_action_events_sync, validate_continuity_manifest
    from tests.test_phase2 import _make_sample_episode

    # 1. Zero action events -> NOT_APPLICABLE (never false PASS).
    res_na = validate_action_events_sync({"shots": [{"id": "s01", "duration_sec": 3.0}]}, rig_anim={"shots": {}}, sound={})
    assert res_na["status"] == "NOT_APPLICABLE"
    assert res_na["events_checked"] == 0

    # 2. When narrative marks requires_action_event: true with 0 action_events -> NEEDS_FIX.
    ep = _make_sample_episode(tmp_path / "qc_sem")
    ep.beats[0].raw["requires_action_event"] = True
    blk_bad = {
        "episode": 1,
        "scenes": {"kamar": {"layers": [{"id": "z0", "asset": "x.png"}]}},
        "shots": [{"id": "s01", "scene": "kamar", "beats": [ep.beats[0].id], "duration_sec": 3.0, "shot_type": "wide", "eyeline": "camera", "intent": "establish", "reveal": {"type": "none", "timing": None}}],
    }
    (ep.dir / "blocking.yaml").write_text(yaml.safe_dump(blk_bad, sort_keys=False), encoding="utf-8")
    (ep.dir / "rig_anim.yaml").write_text("episode: 1\nrig_fps: 12\nshots:\n  s01:\n    characters: []\n", encoding="utf-8")
    rep = validate_continuity_manifest(ep)
    assert rep["action_sync_check"]["status"] == "NEEDS_FIX"
    assert rep["status"] == "NEEDS_FIX"

    # 3. Obsolete `stage_layers` in blocking -> NEEDS_FIX.
    ep.beats[0].raw.pop("requires_action_event", None)
    blk_obs = {
        "episode": 1,
        "scenes": {"kamar": {"stage_layers": [{"id": "z0", "asset": "x.png"}]}},
        "shots": [{"id": "s01", "scene": "kamar", "beats": [ep.beats[0].id], "duration_sec": 3.0, "shot_type": "wide", "eyeline": "camera", "intent": "establish", "reveal": {"type": "none", "timing": None}}],
    }
    (ep.dir / "blocking.yaml").write_text(yaml.safe_dump(blk_obs, sort_keys=False), encoding="utf-8")
    rep_obs = validate_continuity_manifest(ep)
    assert rep_obs["status"] == "NEEDS_FIX"
    assert any("stage_layers" in e for e in rep_obs["errors"])
