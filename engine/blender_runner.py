"""Headless Blender entry point invoked by engine/render_shot.py.

Usage:
    blender --background --python engine/blender_runner.py -- /path/to/job.json
"""

from __future__ import annotations

import json
import os
import sys

# Ensure repo root is on sys.path inside Blender's embedded Python.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import bpy

from engine.camera_rig import create_animated_camera, render_stage_overview
from engine.puppet_rig import animate_puppet_12fps, build_puppet_rig
from engine.scene_builder import apply_analytic_practical_lighting, build_stage_from_config, configure_cycles, reset_scene


def main() -> None:
    if "--" not in sys.argv:
        raise SystemExit("Missing '-- <job.json>' argument")
    job_path = sys.argv[sys.argv.index("--") + 1]
    with open(job_path, "r", encoding="utf-8") as fh:
        job = json.load(fh)

    fps = int(job.get("fps", 24))
    total_frames = int(job.get("total_frames", 96))
    rig_step = int(job.get("rig_step", 2))       # 2 => 12 FPS on-twos
    cam_step = int(job.get("cam_step", 1))       # 1 => 24 FPS on-ones (Hybrid!)
    samples = int(job.get("samples", 24))
    res_x = int(job.get("res_x", 960))
    res_y = int(job.get("res_y", 540))
    analytic_lighting = bool(job.get("analytic_lighting", False))

    scene = reset_scene()
    configure_cycles(
        scene,
        samples=samples,
        transparent_max_bounces=int(job.get("transparent_max_bounces", 28)),
        use_denoising=bool(job.get("use_denoising", False)),
        fps=fps,
        res_x=res_x,
        res_y=res_y,
        fast_cpu_mode=bool(job.get("fast_cpu_mode", False)),
    )
    if analytic_lighting:
        scene.view_settings.exposure = 0.02
    scene.frame_start = 0
    scene.frame_end = total_frames - 1

    # 1. Build 5-6 layer diorama stage, lights, wind foliage, and fog planes.
    created = build_stage_from_config(
        scene,
        job["stage"],
        total_frames=total_frames,
        rig_step=rig_step,
        analytic_lighting=analytic_lighting,
    )

    # 2. Build & animate all articulated characters (12 FPS on-twos).
    for c_entry in job.get("characters", []):
        with open(c_entry["anchors_path"], "r", encoding="utf-8") as afh:
            anchors = json.load(afh)
        rig = build_puppet_rig(scene, anchors, c_entry)
        animate_puppet_12fps(scene, rig, c_entry.get("anim", {}), total_frames=total_frames, rig_step=rig_step)

    if analytic_lighting:
        apply_analytic_practical_lighting(created.get("_analytic_sources", []))

    # 3. Create native camera for requested aspect ratio (24 FPS on-ones).
    cam = create_animated_camera(scene, "MainCamera", job["camera"], total_frames=total_frames, cam_step=cam_step)
    if samples <= 1:
        cam.data.dof.use_dof = False
    scene.camera = cam

    # 4. Execute render task(s): stills, animation frame sequence, and/or overview (always LAST!).
    for still in job.get("stills", []):
        f_idx = int(still["frame"])
        scene.frame_set(f_idx)
        scene.render.resolution_x = int(still.get("res_x", res_x))
        scene.render.resolution_y = int(still.get("res_y", res_y))
        scene.cycles.samples = int(still.get("samples", samples))
        scene.render.filepath = still["out_path"]
        bpy.ops.render.render(write_still=True)

    anim_out = job.get("frames_dir")
    if anim_out:
        os.makedirs(anim_out, exist_ok=True)
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
        scene.cycles.samples = samples
        frame_start = int(job.get("render_start", 0))
        frame_end = int(job.get("render_end", total_frames - 1))
        stride = max(1, int(job.get("frame_stride", 1)))
        out_idx = 0
        for f in range(frame_start, frame_end + 1, stride):
            scene.frame_set(f)
            scene.render.filepath = os.path.join(anim_out, f"f_{out_idx:04d}.png")
            bpy.ops.render.render(write_still=True)
            out_idx += 1

    # Overview render always runs LAST and cleans up every helper object automatically.
    ov = job.get("overview")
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


if __name__ == "__main__":
    main()
