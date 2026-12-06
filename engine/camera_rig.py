"""Dual-aspect (16:9 & 9:16) 24 FPS smooth 3D camera rig and self-cleaning 3D overview renderer.

Implements RULES.md Sections 2.1 & 2.3 and Lesson #4:
- Camera animates smoothly at 24 FPS ("on ones") over the 12 FPS ("on twos") stop-motion stage.
- Separate native 16:9 and 9:16 cameras share the same 3D diorama without 2D cropping.
- render_stage_overview() builds temporary camera frustum markers, renders the 3D stage overview,
  and ALWAYS removes every helper object immediately afterward so MainCamera is never occluded.
"""

from __future__ import annotations

import math
from typing import Any

try:
    import bpy
    from mathutils import Vector
except ImportError:  # Allows pure-Python overscan validation & unit testing outside Blender.
    bpy = None  # type: ignore[assignment]
    Vector = None  # type: ignore[assignment]


def validate_camera_overscan(
    stage_layers: list[dict[str, Any]],
    cam_cfg: dict[str, Any],
    aspect: str = "16x9",
    min_overscan_ratio: float = 1.25,
    checked_prefixes: tuple[str, ...] = ("z0", "z1", "z2"),
) -> list[dict[str, Any]]:
    """Check whether horizontal backdrop/midground layers exceed camera frustum width at start & end.

    Returns a list of violation dicts (empty list = PASS, zero stage edge visible before dolly-in).
    """
    lens_mm = float(cam_cfg.get("lens_mm", 38.0))
    sensor_w = 36.0 if aspect == "16x9" else (36.0 * (9.0 / 16.0))
    hfov_half_tan = (sensor_w * 0.5) / lens_mm

    cam_positions = [
        ("start_pos", cam_cfg.get("start_pos", [0.0, -3.5, 1.3])),
        ("end_pos", cam_cfg.get("end_pos", cam_cfg.get("start_pos", [0.0, -3.5, 1.3]))),
    ]
    violations: list[dict[str, Any]] = []
    for lyr in stage_layers:
        lid = str(lyr.get("id", "")).lower()
        if not any(lid.startswith(p) for p in checked_prefixes):
            continue
        pos = lyr.get("pos", [0.0, float(lyr.get("z_depth_y", 8.0)), 0.0])
        ly = float(pos[1])
        lx = float(pos[0])
        width_m = float(lyr.get("width_m", 0.0))
        piv_u = float(lyr.get("pivot_uv", [0.5, 0.0])[0])
        left_edge = lx - piv_u * width_m
        right_edge = lx + (1.0 - piv_u) * width_m

        for tag, cpos in cam_positions:
            cx, cy = float(cpos[0]), float(cpos[1])
            dist = ly - cy
            if dist <= 0.1:
                continue
            frustum_w = 2.0 * dist * hfov_half_tan
            req_half = frustum_w * 0.5 * min_overscan_ratio
            if left_edge > cx - req_half or right_edge < cx + req_half:
                violations.append({
                    "layer": lyr.get("id"),
                    "camera_point": tag,
                    "aspect": aspect,
                    "frustum_width_m": round(frustum_w, 2),
                    "required_width_m": round(frustum_w * min_overscan_ratio, 2),
                    "actual_width_m": round(width_m, 2),
                    "left_edge_m": round(left_edge, 2),
                    "right_edge_m": round(right_edge, 2),
                })
    return violations


def _point_camera_at(cam_obj: bpy.types.Object, target_xyz: tuple[float, float, float]) -> None:
    direction = Vector(target_xyz) - cam_obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_quat.to_euler()


def _smoothstep(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def create_animated_camera(
    scene: bpy.types.Scene,
    name: str,
    cam_cfg: dict[str, Any],
    total_frames: int,
    cam_step: int = 1,
) -> bpy.types.Object:
    """Create and animate a 3D camera with DOF smoothly at 24 FPS (cam_step=1)."""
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

    start_pos = [float(v) for v in cam_cfg.get("start_pos", [-0.15, -3.4, 1.28])]
    end_pos = [float(v) for v in cam_cfg.get("end_pos", [0.10, -2.75, 1.32])]
    start_look = [float(v) for v in cam_cfg.get("start_look_at", cam_cfg.get("look_at", [0.15, 2.2, 1.20]))]
    end_look = [float(v) for v in cam_cfg.get("end_look_at", start_look)]
    focus_pos = Vector([float(v) for v in cam_cfg.get("focus_pos", [0.0, 1.85, 1.25])])

    denom = max(1, total_frames - 1)
    for f in range(0, total_frames, cam_step):
        u = _smoothstep(f / denom)
        lx = start_pos[0] + (end_pos[0] - start_pos[0]) * u
        ly = start_pos[1] + (end_pos[1] - start_pos[1]) * u
        lz = start_pos[2] + (end_pos[2] - start_pos[2]) * u
        tx = start_look[0] + (end_look[0] - start_look[0]) * u
        ty = start_look[1] + (end_look[1] - start_look[1]) * u
        tz = start_look[2] + (end_look[2] - start_look[2]) * u

        cam_obj.location = (lx, ly, lz)
        _point_camera_at(cam_obj, (tx, ty, tz))
        cam_data.dof.focus_distance = (focus_pos - cam_obj.location).length

        cam_obj.keyframe_insert(data_path="location", frame=f)
        cam_obj.keyframe_insert(data_path="rotation_euler", frame=f)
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
