"""Dual-aspect (16:9 & 9:16) 24 FPS smooth 3D camera rig and self-cleaning 3D overview renderer.

Implements RULES.md Sections 2.1 & 2.3 and Lesson #4:
- Camera animates smoothly at 24 FPS ("on ones") over the 12 FPS ("on twos") stop-motion stage.
- Separate native 16:9 and 9:16 cameras share the same 3D diorama without 2D cropping.
- render_stage_overview() builds temporary camera frustum markers, renders the 3D stage overview,
  and ALWAYS removes every helper object immediately afterward so MainCamera is never occluded.
"""

from __future__ import annotations

import math
import pathlib
from typing import Any

try:
    import bpy
    from mathutils import Vector
except ImportError:  # Allows pure-Python overscan validation & unit testing outside Blender.
    bpy = None  # type: ignore[assignment]
    Vector = None  # type: ignore[assignment]

CAMERA_EASINGS = frozenset({"smoothstep", "linear", "hold", "ease_in", "ease_out", "snap_push"})
CAMERA_SIDES = frozenset({"front", "reverse", "ots_left", "ots_right", "side_left", "side_right"})
SHOT_TYPES = frozenset({
    "establishing", "wide", "medium", "close-up",
    "extreme-close-up", "insert", "over-the-shoulder",
})
EYELINES = frozenset({
    "camera", "off-camera-left", "off-camera-right",
    "down", "up", "at-subject", "away",
})
SHOT_INTENTS = frozenset({
    "establish", "reveal", "reaction", "transition",
    "suspense-hold", "exposition", "scare", "callback",
})
REVEAL_TYPES = frozenset({
    "none", "turn-and-smile", "entrance",
    "object-reveal", "identity-reveal", "name-reveal",
})


def _eval_easing(u: float, mode: str = "smoothstep") -> float:
    """Evaluate camera interpolation curve on normalized u in [0, 1]."""
    m = str(mode or "smoothstep").strip().lower()
    if m not in CAMERA_EASINGS:
        raise ValueError(f"Mode easing kamera '{mode}' tidak valid (harus {sorted(CAMERA_EASINGS)}).")
    c = max(0.0, min(1.0, float(u)))
    if m == "linear":
        return c
    if m == "smoothstep":
        return c * c * (3.0 - 2.0 * c)
    if m == "hold":
        return 0.0 if c < 1.0 - 1e-9 else 1.0
    if m == "ease_in":
        return c ** 3
    if m == "ease_out":
        return 1.0 - (1.0 - c) ** 3
    # snap_push: aggressive fast push that settles cleanly onto target beat
    return 1.0 - (1.0 - c) ** 5


def _lerp_vec3(a: list[float], b: list[float], alpha: float) -> list[float]:
    return [round(float(a[i]) + (float(b[i]) - float(a[i])) * alpha, 6) for i in range(3)]


def _normalize_camera_keyframes(cam_cfg: dict[str, Any], duration_sec: float = 4.0) -> list[dict[str, Any]]:
    default_easing = str(cam_cfg.get("easing", "smoothstep"))
    default_lens = float(cam_cfg.get("lens_mm", 38.0))
    raw_kfs = cam_cfg.get("keyframes")
    if isinstance(raw_kfs, list) and raw_kfs:
        kfs: list[dict[str, Any]] = []
        base_pos = [float(v) for v in cam_cfg.get("start_pos", [-0.15, -3.4, 1.28])]
        base_look = [float(v) for v in cam_cfg.get("start_look_at", cam_cfg.get("look_at", [0.0, 2.2, 1.20]))]
        base_focus = [float(v) for v in cam_cfg.get("focus_pos", base_look)]
        for raw in raw_kfs:
            if not isinstance(raw, dict):
                continue
            pos = [float(v) for v in raw.get("pos", base_pos)]
            look = [float(v) for v in raw.get("look_at", base_look)]
            focus = [float(v) for v in raw.get("focus_pos", base_focus)]
            kfs.append({
                "t": float(raw["time_sec"]),
                "pos": pos,
                "look_at": look,
                "lens_mm": float(raw.get("lens_mm", default_lens)),
                "focus_pos": focus,
                "easing": raw.get("easing"),
            })
        kfs.sort(key=lambda k: k["t"])
        return kfs

    start_pos = [float(v) for v in cam_cfg.get("start_pos", [-0.15, -3.4, 1.28])]
    end_pos = [float(v) for v in cam_cfg.get("end_pos", start_pos)]
    start_look = [float(v) for v in cam_cfg.get("start_look_at", cam_cfg.get("look_at", [0.15, 2.2, 1.20]))]
    end_look = [float(v) for v in cam_cfg.get("end_look_at", start_look)]
    start_focus = [float(v) for v in cam_cfg.get("focus_pos", [0.0, 1.85, 1.25])]
    end_focus = [float(v) for v in cam_cfg.get("end_focus_pos", start_focus)]
    end_lens = float(cam_cfg.get("end_lens_mm", default_lens))
    dur = max(0.001, float(duration_sec))
    return [
        {"t": 0.0, "pos": start_pos, "look_at": start_look, "lens_mm": default_lens, "focus_pos": start_focus, "easing": default_easing},
        {"t": dur, "pos": end_pos, "look_at": end_look, "lens_mm": end_lens, "focus_pos": end_focus, "easing": default_easing},
    ]


def evaluate_camera_at_time(
    cam_cfg: dict[str, Any],
    t_sec: float,
    duration_sec: float = 4.0,
) -> dict[str, Any]:
    """Evaluate camera position, look_at, lens_mm, focus_pos, and orientation at t_sec (B02)."""
    kfs = _normalize_camera_keyframes(cam_cfg, duration_sec=duration_sec)
    default_easing = str(cam_cfg.get("easing", "smoothstep"))
    t = float(t_sec)

    if t <= kfs[0]["t"]:
        cur = kfs[0]
        pos, look, lens_mm, focus = list(cur["pos"]), list(cur["look_at"]), float(cur["lens_mm"]), list(cur["focus_pos"])
    elif t >= kfs[-1]["t"]:
        cur = kfs[-1]
        pos, look, lens_mm, focus = list(cur["pos"]), list(cur["look_at"]), float(cur["lens_mm"]), list(cur["focus_pos"])
    else:
        pos, look, lens_mm, focus = list(kfs[-1]["pos"]), list(kfs[-1]["look_at"]), float(kfs[-1]["lens_mm"]), list(kfs[-1]["focus_pos"])
        for i in range(len(kfs) - 1):
            k0, k1 = kfs[i], kfs[i + 1]
            if k0["t"] <= t <= k1["t"]:
                span = k1["t"] - k0["t"]
                raw_u = (t - k0["t"]) / span if span > 1e-9 else 1.0
                mode = str(k0["easing"] or k1["easing"] or default_easing)
                alpha = _eval_easing(raw_u, mode)
                pos = _lerp_vec3(k0["pos"], k1["pos"], alpha)
                look = _lerp_vec3(k0["look_at"], k1["look_at"], alpha)
                focus = _lerp_vec3(k0["focus_pos"], k1["focus_pos"], alpha)
                lens_mm = round(float(k0["lens_mm"]) + (float(k1["lens_mm"]) - float(k0["lens_mm"])) * alpha, 4)
                break

    dx, dy, dz = look[0] - pos[0], look[1] - pos[1], look[2] - pos[2]
    horiz = math.hypot(dx, dy)
    yaw_deg = round(math.degrees(math.atan2(dx, dy)), 3) if horiz > 1e-6 else 0.0
    pitch_deg = round(math.degrees(math.atan2(dz, max(1e-6, horiz))), 3)
    return {
        "pos": pos,
        "look_at": look,
        "lens_mm": lens_mm,
        "focus_pos": focus,
        "yaw_deg": yaw_deg,
        "pitch_deg": pitch_deg,
    }


def compute_camera_card_yaw_deg(
    cam_pos: list[float],
    look_at: list[float],
    layer_rot_z_deg: float = 0.0,
) -> float:
    """Compute angle in degrees between horizontal camera view ray and the card's front viewing normal."""
    vx = float(look_at[0]) - float(cam_pos[0])
    vy = float(look_at[1]) - float(cam_pos[1])
    norm = math.hypot(vx, vy)
    if norm <= 1e-6:
        return 0.0
    vx /= norm
    vy /= norm
    r = math.radians(float(layer_rot_z_deg))
    cx = -math.sin(r)
    cy = math.cos(r)
    dot = max(-1.0, min(1.0, vx * cx + vy * cy))
    return round(math.degrees(math.acos(dot)), 3)


def validate_camera_overscan(
    stage_layers: list[dict[str, Any]],
    cam_cfg: dict[str, Any],
    aspect: str = "16x9",
    min_overscan_ratio: float = 1.25,
    checked_prefixes: tuple[str, ...] = ("z0", "z1", "z2"),
    duration_sec: float = 4.0,
) -> list[dict[str, Any]]:
    """Check whether horizontal backdrop/midground layers cover camera frustum across keyframes/angles.

    Supports both 2-point cameras looking along +Y and multi-keyframe / OTS / reverse rotated stages.
    """
    sensor_w = 36.0 if aspect == "16x9" else (36.0 * (9.0 / 16.0))
    raw_kfs = cam_cfg.get("keyframes")
    if isinstance(raw_kfs, list) and raw_kfs:
        sample_points = [(f"kf_{i}", float(kf["time_sec"])) for i, kf in enumerate(raw_kfs)]
    else:
        dur = max(0.001, float(duration_sec))
        sample_points = [("start_pos", 0.0), ("end_pos", dur)]

    sampled_states = [(tag, evaluate_camera_at_time(cam_cfg, ts, duration_sec=duration_sec)) for tag, ts in sample_points]

    violations: list[dict[str, Any]] = []
    for lyr in stage_layers:
        if lyr.get("visible", True) is False:
            continue
        lid = str(lyr.get("id", "")).lower()
        if not any(lid.startswith(p) for p in checked_prefixes):
            continue
        pos = lyr.get("pos", [0.0, float(lyr.get("z_depth_y", 8.0)), 0.0])
        lx, ly = float(pos[0]), float(pos[1])
        width_m = float(lyr.get("width_m", 0.0))
        piv_u = float(lyr.get("pivot_uv", [0.5, 0.0])[0])
        rot_r = math.radians(float(lyr.get("rot_z_deg", 0.0)))
        flip_sign = -1.0 if lyr.get("flip_x") else 1.0
        ux = math.cos(rot_r) * flip_sign
        uy = math.sin(rot_r) * flip_sign

        x_l = lx + (-piv_u * width_m) * ux
        y_l = ly + (-piv_u * width_m) * uy
        x_r = lx + ((1.0 - piv_u) * width_m) * ux
        y_r = ly + ((1.0 - piv_u) * width_m) * uy

        for tag, st in sampled_states:
            cx, cy = float(st["pos"][0]), float(st["pos"][1])
            tx, ty = float(st["look_at"][0]), float(st["look_at"][1])
            fx, fy = tx - cx, ty - cy
            fnorm = math.hypot(fx, fy)
            if fnorm <= 1e-6:
                fx, fy = 0.0, 1.0
            else:
                fx /= fnorm
                fy /= fnorm
            # Screen-right horizontal vector perpendicular to forward view
            rx, ry = fy, -fx

            depth = (lx - cx) * fx + (ly - cy) * fy
            if depth <= 0.1:
                continue

            hfov_half_tan = (sensor_w * 0.5) / float(st["lens_mm"])
            frustum_w = 2.0 * depth * hfov_half_tan
            req_half = frustum_w * 0.5 * min_overscan_ratio

            u_l = (x_l - cx) * rx + (y_l - cy) * ry
            u_r = (x_r - cx) * rx + (y_r - cy) * ry
            span_lo, span_hi = min(u_l, u_r), max(u_l, u_r)
            if span_lo > -req_half + 1e-6 or span_hi < req_half - 1e-6:
                violations.append({
                    "layer": lyr.get("id"),
                    "camera_point": tag,
                    "aspect": aspect,
                    "frustum_width_m": round(frustum_w, 2),
                    "required_width_m": round(frustum_w * min_overscan_ratio, 2),
                    "actual_width_m": round(width_m, 2),
                    "left_edge_m": round(span_lo, 2),
                    "right_edge_m": round(span_hi, 2),
                })
    return violations


def validate_shot_camera_rig(
    shot_cfg: dict[str, Any],
    scene_cfg: dict[str, Any],
    max_flat_card_yaw_deg: float = 35.0,
) -> dict[str, Any]:
    """Validate mandatory intent, structured reveal, keyframes/easing, overscan, and flat-card yaw <= 35 deg."""
    sid = str(shot_cfg.get("id", "unknown"))
    errors: list[str] = []
    warnings: list[str] = []
    overscan_issues: list[dict[str, Any]] = []
    max_yaw_seen = 0.0

    intent = shot_cfg.get("intent")
    if not intent or str(intent) not in SHOT_INTENTS:
        errors.append(f"{sid}: `intent` wajib diisi dengan enum terkunci ({sorted(SHOT_INTENTS)}), bukan {intent!r}.")

    shot_type = shot_cfg.get("shot_type")
    if shot_type is not None and str(shot_type) not in SHOT_TYPES:
        errors.append(f"{sid}: `shot_type` '{shot_type}' tidak valid.")

    eyeline = shot_cfg.get("eyeline")
    if eyeline is not None and str(eyeline) not in EYELINES:
        errors.append(f"{sid}: `eyeline` '{eyeline}' tidak valid.")

    camera_side = shot_cfg.get("camera_side")
    if camera_side is not None and str(camera_side) not in CAMERA_SIDES:
        errors.append(f"{sid}: `camera_side` '{camera_side}' tidak valid ({sorted(CAMERA_SIDES)}).")

    reveal = shot_cfg.get("reveal")
    if reveal is not None:
        if not isinstance(reveal, dict):
            errors.append(f"{sid}: `reveal` wajib berupa object {{type, timing}}.")
        else:
            rtype = reveal.get("type")
            rtiming = reveal.get("timing")
            if rtype not in REVEAL_TYPES:
                errors.append(f"{sid}: `reveal.type` '{rtype}' tidak valid.")
            elif rtype == "none" and rtiming is not None:
                errors.append(f"{sid}: `reveal.timing` harus null saat `reveal.type == 'none'`.")
            elif rtype != "none" and (not isinstance(rtiming, str) or not rtiming.strip()):
                errors.append(f"{sid}: `reveal.timing` wajib non-empty saat `reveal.type == '{rtype}'`.")

    dur = float(shot_cfg.get("duration_sec", 4.0))
    base_layers = [dict(l) for l in (scene_cfg.get("layers") or []) if isinstance(l, dict)]
    overrides = shot_cfg.get("layer_overrides") or {}
    merged_layers: list[dict[str, Any]] = []
    for lyr in base_layers:
        mc = dict(lyr)
        ov = overrides.get(mc.get("id"))
        if isinstance(ov, dict):
            mc.update(ov)
        if mc.get("visible", True) is False:
            continue
        merged_layers.append(mc)

    cams = shot_cfg.get("cameras") or {}
    for ckey, cam_cfg in cams.items():
        if not isinstance(cam_cfg, dict):
            errors.append(f"{sid} {ckey}: konfigurasi kamera harus mapping.")
            continue
        if "easing" in cam_cfg and str(cam_cfg["easing"]).lower() not in CAMERA_EASINGS:
            errors.append(f"{sid} {ckey}: easing '{cam_cfg['easing']}' tidak valid.")

        kfs = cam_cfg.get("keyframes")
        if kfs is not None:
            if not isinstance(kfs, list) or len(kfs) < 2:
                errors.append(f"{sid} {ckey}: `keyframes` minimal punya 2 titik.")
            else:
                prev_t = -1e-6
                for ki, kf in enumerate(kfs):
                    try:
                        kt = float(kf["time_sec"])
                    except Exception:
                        errors.append(f"{sid} {ckey} keyframe[{ki}]: `time_sec` tidak valid.")
                        continue
                    if kt < prev_t:
                        errors.append(f"{sid} {ckey} keyframe[{ki}]: time_sec {kt} tidak urut naik.")
                    prev_t = kt
                    if "easing" in kf and str(kf["easing"]).lower() not in CAMERA_EASINGS:
                        errors.append(f"{sid} {ckey} keyframe[{ki}]: easing '{kf['easing']}' tidak valid.")

        aspect = "9x16" if "9x16" in str(ckey) or "portrait" in str(ckey) else "16x9"
        ov_issues = validate_camera_overscan(merged_layers, cam_cfg, aspect=aspect, duration_sec=dur)
        if ov_issues:
            overscan_issues.extend(ov_issues)
            errors.append(f"{sid} {ckey}: melanggar overscan horizontal ({len(ov_issues)} layer).")

        # Flat-card yaw guard: forbid orbiting past 35 deg around flat 2.5D cards unless stage card is rotated!
        sample_ts = [float(kf["time_sec"]) for kf in kfs] if isinstance(kfs, list) and kfs else [0.0, dur]
        for ts in sample_ts:
            st = evaluate_camera_at_time(cam_cfg, ts, duration_sec=dur)
            cx, cy = float(st["pos"][0]), float(st["pos"][1])
            tx, ty = float(st["look_at"][0]), float(st["look_at"][1])
            fx, fy = tx - cx, ty - cy
            fnorm = math.hypot(fx, fy)
            if fnorm <= 1e-6:
                continue
            fx /= fnorm
            fy /= fnorm
            for lyr in merged_layers:
                lid = str(lyr.get("id", "")).lower()
                if lid.startswith("z0") or lyr.get("allow_wide_orbit"):
                    continue
                pos = lyr.get("pos", [0.0, float(lyr.get("z_depth_y", 4.0)), 0.0])
                depth = (float(pos[0]) - cx) * fx + (float(pos[1]) - cy) * fy
                if depth <= 0.1:
                    continue
                yaw = compute_camera_card_yaw_deg(st["pos"], st["look_at"], float(lyr.get("rot_z_deg", 0.0)))
                max_yaw_seen = max(max_yaw_seen, yaw)
                if yaw > max_flat_card_yaw_deg:
                    errors.append(
                        f"{sid} {ckey}: sudut kamera terhadap flat card '{lyr.get('id')}' mencapai {yaw:.1f} deg "
                        f"(> {max_flat_card_yaw_deg:.1f} deg); wajib gunakan stage reverse/OTS terpisah (B02)."
                    )

    return {
        "shot_id": sid,
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "overscan_issues": overscan_issues,
        "max_card_yaw_deg": round(max_yaw_seen, 2),
    }


def validate_sequence_camera_axis(shots: list[dict[str, Any]]) -> list[str]:
    """Warn on unmotivated 180-degree camera axis crosses across consecutive shots on the same scene (B02)."""
    axis_warnings: list[str] = []
    opposite_pairs = {
        ("ots_left", "ots_right"),
        ("ots_right", "ots_left"),
        ("side_left", "side_right"),
        ("side_right", "side_left"),
        ("front", "reverse"),
        ("reverse", "front"),
    }
    prev_scene: str | None = None
    prev_side: str | None = None
    prev_id: str | None = None
    for shot in shots:
        if not isinstance(shot, dict):
            continue
        sid = str(shot.get("id", ""))
        sc = str(shot.get("scene", ""))
        side = shot.get("camera_side")
        if prev_scene and sc == prev_scene and prev_side and side:
            if (prev_side, str(side)) in opposite_pairs and not shot.get("axis_cross_justified"):
                axis_warnings.append(
                    f"Potensi 180-deg axis jump pada scene '{sc}': {prev_id} ({prev_side}) -> {sid} ({side}) "
                    f"tanpa `axis_cross_justified: true`."
                )
        prev_scene = sc
        prev_side = str(side) if side else None
        prev_id = sid
    return axis_warnings


def validate_multistage_scenes(
    blocking: dict[str, Any],
    base_dir: pathlib.Path | None = None,
    require_assets: bool = False,
    max_flat_card_yaw_deg: float = 35.0,
) -> dict[str, Any]:
    """Validate multi-stage blocking scenes, per-shot camera rigs, and 180-deg sequence axis (B01 + B02)."""
    errors: list[str] = []
    warnings: list[str] = []
    scenes = blocking.get("scenes") or {}
    shots = blocking.get("shots") or []

    if not isinstance(scenes, dict) or not scenes:
        return {
            "pass": False,
            "scene_count": 0,
            "shots_checked": len(shots),
            "errors": ["blocking.yaml belum mendefinisikan `scenes:`."],
            "warnings": [],
            "axis_warnings": [],
            "shot_reports": [],
        }

    for sc_id, sc in scenes.items():
        if not isinstance(sc, dict):
            errors.append(f"Scene '{sc_id}' harus mapping.")
            continue
        if not sc.get("lights"):
            errors.append(f"Scene '{sc_id}' wajib mendefinisikan blok `lights:`.")
        layers = sc.get("layers") or sc.get("stage_layers") or []
        if not layers:
            errors.append(f"Scene '{sc_id}' tidak punya `layers:`.")
        elif require_assets and base_dir is not None:
            for lyr in layers:
                asset_rel = str((lyr or {}).get("asset") or "").strip()
                if not asset_rel:
                    continue
                p = pathlib.Path(asset_rel)
                if not p.is_absolute() and not (base_dir / p).exists() and not (pathlib.Path(__file__).resolve().parent.parent / p).exists():
                    errors.append(f"Scene '{sc_id}' layer '{lyr.get('id')}': aset tidak ditemukan ({asset_rel}).")

    shot_reports: list[dict[str, Any]] = []
    for shot in shots:
        if not isinstance(shot, dict):
            continue
        sid = str(shot.get("id", "unknown"))
        sc_id = str(shot.get("scene", ""))
        sc_cfg = scenes.get(sc_id)
        if not isinstance(sc_cfg, dict):
            errors.append(f"Shot '{sid}' merujuk scene tidak dikenal '{sc_id}'.")
            continue
        srep = validate_shot_camera_rig(shot, sc_cfg, max_flat_card_yaw_deg=max_flat_card_yaw_deg)
        shot_reports.append(srep)
        errors.extend(srep["errors"])
        warnings.extend(srep["warnings"])

    axis_warnings = validate_sequence_camera_axis(shots)
    warnings.extend(axis_warnings)

    return {
        "pass": len(errors) == 0,
        "scene_count": len(scenes),
        "shots_checked": len(shot_reports),
        "errors": errors,
        "warnings": warnings,
        "axis_warnings": axis_warnings,
        "shot_reports": shot_reports,
    }


def _point_camera_at(cam_obj: bpy.types.Object, target_xyz: tuple[float, float, float]) -> None:
    direction = Vector(target_xyz) - cam_obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_quat.to_euler()


def _smoothstep(u: float) -> float:
    return _eval_easing(u, "smoothstep")


def create_animated_camera(
    scene: bpy.types.Scene,
    name: str,
    cam_cfg: dict[str, Any],
    total_frames: int,
    cam_step: int = 1,
    duration_sec: float | None = None,
) -> bpy.types.Object:
    """Create and animate a 3D camera smoothly at 24 FPS (cam_step=1) with multi-keyframe/easing support."""
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = float(cam_cfg.get("lens_mm", 38.0))
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 100.0

    # Cinematic shallow-medium depth of field focused on the character Z4 stage.
    cam_data.dof.use_dof = bool(cam_cfg.get("use_dof", True))
    cam_data.dof.aperture_fstop = float(cam_cfg.get("dof_fstop", 4.0))

    cam_obj = bpy.data.objects.new(name, cam_data)
    scene.collection.objects.link(cam_obj)

    fps = float(scene.render.fps)
    denom = max(1, total_frames - 1)
    dur = float(duration_sec) if duration_sec is not None else max(0.001, denom / max(1.0, fps))

    for f in range(0, total_frames, cam_step):
        t = (f / denom) * dur if denom > 0 else 0.0
        st = evaluate_camera_at_time(cam_cfg, t, duration_sec=dur)
        pos = st["pos"]
        look = st["look_at"]
        focus_pos = Vector(st["focus_pos"])

        cam_obj.location = (float(pos[0]), float(pos[1]), float(pos[2]))
        cam_data.lens = float(st["lens_mm"])
        _point_camera_at(cam_obj, (float(look[0]), float(look[1]), float(look[2])))
        cam_data.dof.focus_distance = (focus_pos - cam_obj.location).length

        cam_obj.keyframe_insert(data_path="location", frame=f)
        cam_obj.keyframe_insert(data_path="rotation_euler", frame=f)
        cam_data.keyframe_insert(data_path="lens", frame=f)
        cam_data.dof.keyframe_insert(data_path="focus_distance", frame=f)

    if cam_obj.animation_data and cam_obj.animation_data.action:
        interp = "CONSTANT" if cam_step > 1 else "LINEAR"
        for fc in cam_obj.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = interp

    return cam_obj


def render_stage_overview(
    scene: bpy.types.Scene,
    main_cam: bpy.types.Object,
    out_path: str,
    frame: int = 24,
    res_x: int = 960,
    res_y: int = 540,
    samples: int = 20,
) -> None:
    """Render a 3/4 isometric perspective overview of the layered 3D stage, then clean up helpers."""
    prev_cam = scene.camera
    prev_rx, prev_ry = scene.render.resolution_x, scene.render.resolution_y
    prev_samples = scene.cycles.samples
    prev_frame = scene.frame_current

    helpers: list[bpy.types.Object] = []
    try:
        scene.frame_set(frame)
        # Build a clean subtle camera-body marker at MainCamera's location for spatial clarity.
        bpy.ops.mesh.primitive_cube_add(size=0.35, location=main_cam.location)
        cam_marker = bpy.context.active_object
        cam_marker.name = "_TempOverviewCamMarker"
        cam_marker.rotation_euler = main_cam.rotation_euler
        mmat = bpy.data.materials.new("_TempMarkerMat")
        mmat.use_nodes = True
        bsdf = mmat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.85, 0.62, 0.25, 1.0)
            bsdf.inputs["Emission Color"].default_value = (0.85, 0.62, 0.25, 1.0)
            bsdf.inputs["Emission Strength"].default_value = 0.8
        cam_marker.data.materials.append(mmat)
        cam_marker.visible_shadow = False
        helpers.append(cam_marker)

        # Create overview camera looking across Z0..Z5 from upper-right-front.
        ov_data = bpy.data.cameras.new("_TempOverviewCam")
        ov_data.lens = 26.0
        ov_cam = bpy.data.objects.new("_TempOverviewCam", ov_data)
        scene.collection.objects.link(ov_cam)
        ov_cam.location = (9.2, -5.8, 5.2)
        _point_camera_at(ov_cam, (0.0, 5.2, 1.6))
        helpers.append(ov_cam)

        scene.camera = ov_cam
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
        scene.cycles.samples = samples
        scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)
    finally:
        # CRITICAL (Lesson #4): unconditionally delete every temporary helper object!
        scene.camera = prev_cam
        scene.render.resolution_x = prev_rx
        scene.render.resolution_y = prev_ry
        scene.cycles.samples = prev_samples
        scene.frame_set(prev_frame)
        for hobj in helpers:
            if hobj and hobj.name in bpy.data.objects:
                bpy.data.objects.remove(hobj, do_unlink=True)
