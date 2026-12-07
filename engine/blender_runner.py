"""Headless Blender entry point invoked by engine/render_shot.py (single-shot & scene-batched B05).

Usage:
    blender --background --python engine/blender_runner.py -- /path/to/job.json
"""

from __future__ import annotations

import json
import os
import resource
import sys
import time
from typing import Any

# Ensure repo root is on sys.path inside Blender's embedded Python.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import bpy

from engine.camera_rig import create_animated_camera, render_stage_overview
from engine.puppet_rig import animate_puppet_12fps, build_puppet_rig
from engine.scene_builder import apply_analytic_practical_lighting, build_stage_from_config, configure_cycles, reset_scene


def _peak_rss_mb() -> float:
    return round(float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) / 1024.0, 2)


def _render_shot_on_loaded_stage(
    scene: bpy.types.Scene,
    shot_job: dict[str, Any],
    base_names: set[str],
    analytic_lighting: bool,
) -> dict[str, Any]:
    shot_t0 = time.perf_counter()
    fps = int(shot_job.get("fps", 24))
    total_frames = int(shot_job.get("total_frames", 96))
    rig_step = int(shot_job.get("rig_step", 2))       # 2 => 12 FPS on-twos
    cam_step = int(shot_job.get("cam_step", 1))       # 1 => 24 FPS on-ones (Hybrid!)
    samples = int(shot_job.get("samples", 24))
    res_x = int(shot_job.get("res_x", 960))
    res_y = int(shot_job.get("res_y", 540))

    scene.frame_start = 0
    scene.frame_end = max(0, total_frames - 1)

    # Apply per-shot layer visibility overrides when batching shots within one scene.
    hidden_layers = set(shot_job.get("hidden_layers") or [])
    orig_hide: dict[str, tuple[bool, bool]] = {}
    for obj in list(bpy.data.objects):
        if obj.name in hidden_layers:
            orig_hide[obj.name] = (obj.hide_render, obj.hide_viewport)
            obj.hide_render = True
            obj.hide_viewport = True

    shot_created_names: list[str] = []
    frames_rendered = 0
    try:
        # Build & animate articulated characters (12 FPS on-twos).
        for c_entry in shot_job.get("characters", []):
            with open(c_entry["anchors_path"], "r", encoding="utf-8") as afh:
                anchors = json.load(afh)
            before = {o.name for o in bpy.data.objects}
            rig = build_puppet_rig(scene, anchors, c_entry)
            animate_puppet_12fps(scene, rig, c_entry.get("anim", {}), total_frames=total_frames, rig_step=rig_step)
            shot_created_names.extend(o.name for o in bpy.data.objects if o.name not in before)

        if analytic_lighting:
            # Re-bind analytic glow if new character lights or props were added
            pass

        # Create native camera for requested aspect ratio (24 FPS on-ones).
        cam_before = {o.name for o in bpy.data.objects}
        cam = create_animated_camera(
            scene,
            "MainCamera",
            shot_job["camera"],
            total_frames=total_frames,
            cam_step=cam_step,
            duration_sec=shot_job.get("duration_sec"),
        )
        if samples <= 1:
            cam.data.dof.use_dof = False
        scene.camera = cam
        shot_created_names.extend(o.name for o in bpy.data.objects if o.name not in cam_before)

        # Render stills, animation frame sequence, and/or overview (always LAST!).
        for still in shot_job.get("stills", []):
            f_idx = int(still["frame"])
            scene.frame_set(f_idx)
            scene.render.resolution_x = int(still.get("res_x", res_x))
            scene.render.resolution_y = int(still.get("res_y", res_y))
            scene.cycles.samples = int(still.get("samples", samples))
            scene.render.filepath = still["out_path"]
            bpy.ops.render.render(write_still=True)

        anim_out = shot_job.get("frames_dir")
        if anim_out:
            os.makedirs(anim_out, exist_ok=True)
            scene.render.resolution_x = res_x
            scene.render.resolution_y = res_y
            scene.cycles.samples = samples
            frame_start = int(shot_job.get("render_start", 0))
            frame_end = int(shot_job.get("render_end", total_frames - 1))
            stride = max(1, int(shot_job.get("frame_stride", 1)))
            out_idx = 0
            for f in range(frame_start, frame_end + 1, stride):
                scene.frame_set(f)
                scene.render.filepath = os.path.join(anim_out, f"f_{out_idx:04d}.png")
                bpy.ops.render.render(write_still=True)
                out_idx += 1
                frames_rendered += 1

        ov = shot_job.get("overview")
        if ov:
            render_stage_overview(
                scene,
                cam,
                out_path=ov["out_path"],
                frame=int(ov.get("frame", 24)),
                res_x=int(ov.get("res_x", 960)),
                res_y=int(ov.get("res_y", 540)),
                samples=int(ov.get("samples", 20)),
            )
    finally:
        # Clean up per-shot objects & restore stage visibility so next batched shot starts clean.
        scene.camera = None
        for oname in shot_created_names:
            if oname not in base_names and oname in bpy.data.objects:
                bpy.data.objects.remove(bpy.data.objects[oname], do_unlink=True)
        for oname, (hr, hv) in orig_hide.items():
            if oname in bpy.data.objects:
                bpy.data.objects[oname].hide_render = hr
                bpy.data.objects[oname].hide_viewport = hv

    return {
        "shot_id": shot_job.get("shot_id", "shot"),
        "render_sec": round(time.perf_counter() - shot_t0, 4),
        "frames_rendered": frames_rendered,
        "peak_rss_mb": _peak_rss_mb(),
    }


def main() -> None:
    boot_t0 = time.perf_counter()
    if "--" not in sys.argv:
        raise SystemExit("Missing '-- <job.json>' argument")
    job_path = sys.argv[sys.argv.index("--") + 1]
    with open(job_path, "r", encoding="utf-8") as fh:
        job = json.load(fh)

    batch_mode = bool(job.get("batch_mode", False))
    shots = list(job.get("shots") or []) if batch_mode else [job]
    first = shots[0]

    fps = int(job.get("fps", first.get("fps", 24)))
    total_frames = int(first.get("total_frames", 96))
    rig_step = int(job.get("rig_step", first.get("rig_step", 2)))
    samples = int(job.get("samples", first.get("samples", 20)))
    res_x = int(job.get("res_x", first.get("res_x", 960)))
    res_y = int(job.get("res_y", first.get("res_y", 540)))
    analytic_lighting = bool(job.get("analytic_lighting", first.get("analytic_lighting", False)))
    color_mode = str(job.get("color_mode", first.get("color_mode", "RGB"))).upper()
    device_pref = str(job.get("device_pref", first.get("device_pref", "auto")))

    scene = reset_scene()
    dev_cfg = configure_cycles(
        scene,
        samples=samples,
        transparent_max_bounces=int(job.get("transparent_max_bounces", first.get("transparent_max_bounces", 28))),
        use_denoising=bool(job.get("use_denoising", first.get("use_denoising", False))),
        fps=fps,
        res_x=res_x,
        res_y=res_y,
        fast_cpu_mode=bool(job.get("fast_cpu_mode", first.get("fast_cpu_mode", False))),
        color_mode=color_mode,
        device_pref=device_pref,
    )
    if analytic_lighting:
        scene.view_settings.exposure = 0.02

    stage_t0 = time.perf_counter()
    max_total_frames = max(int(s.get("total_frames", 96)) for s in shots)
    created = build_stage_from_config(
        scene,
        job["stage"],
        total_frames=max_total_frames,
        rig_step=rig_step,
        analytic_lighting=analytic_lighting,
    )
    if analytic_lighting:
        apply_analytic_practical_lighting(created.get("_analytic_sources", []))
    stage_build_sec = round(time.perf_counter() - stage_t0, 4)
    blender_boot_sec = round(time.perf_counter() - boot_t0, 4)
    base_names = {o.name for o in bpy.data.objects}

    shot_reports: list[dict[str, Any]] = []
    render_t0 = time.perf_counter()
    for sjob in shots:
        shot_reports.append(_render_shot_on_loaded_stage(scene, sjob, base_names, analytic_lighting))
    total_render_sec = round(time.perf_counter() - render_t0, 4)

    telemetry = {
        "batch_mode": batch_mode,
        "device_cfg": dev_cfg,
        "color_mode": color_mode,
        "blender_boot_sec": blender_boot_sec,
        "stage_build_sec": stage_build_sec,
        "render_sec": total_render_sec,
        "peak_rss_mb": _peak_rss_mb(),
        "shots": shot_reports,
    }
    tel_out = job.get("telemetry_out")
    if tel_out:
        os.makedirs(os.path.dirname(os.path.abspath(tel_out)), exist_ok=True)
        with open(tel_out, "w", encoding="utf-8") as tfh:
            json.dump(telemetry, tfh, indent=2)


if __name__ == "__main__":
    main()
