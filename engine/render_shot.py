"""Shot renderer orchestrator with SHA-256 shot cache and CFR 24.000 fps FFmpeg muxing.

Reads blocking.yaml + rig_anim.yaml, compiles a self-contained JSON payload for Blender's
embedded Python (avoiding third-party package issues inside Blender), invokes Blender
directly (never through a shell pipe), encodes strict CFR 24 fps H.264 High yuv420p MP4,
and verifies frame rate via ffprobe.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
from typing import Any

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ENGINE_FILES = [
    REPO_ROOT / "engine/scene_builder.py",
    REPO_ROOT / "engine/puppet_rig.py",
    REPO_ROOT / "engine/camera_rig.py",
    REPO_ROOT / "engine/blender_runner.py",
]


def _file_sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_asset(base_dir: pathlib.Path, rel_or_abs: str) -> str:
    p = pathlib.Path(rel_or_abs)
    if p.is_absolute():
        return str(p)
    cand = (base_dir / p).resolve()
    if cand.exists():
        return str(cand)
    return str((REPO_ROOT / p).resolve())


def compute_shot_hash(payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 cache key over shot spec, referenced PNG assets, and engine code."""
    h = hashlib.sha256()
    spec_copy = json.dumps(payload, sort_keys=True)
    h.update(spec_copy.encode("utf-8"))

    # Include engine script hashes so code updates automatically invalidate stale shot cache.
    for ef in ENGINE_FILES:
        if ef.exists():
            h.update(_file_sha256(ef).encode("ascii"))

    # Include hashes of all referenced visual assets.
    asset_paths: set[pathlib.Path] = set()
    g = payload.get("stage", {}).get("ground")
    if g and g.get("asset"):
        asset_paths.add(pathlib.Path(g["asset"]))
    for lyr in payload.get("stage", {}).get("layers", []):
        if lyr.get("asset"):
            asset_paths.add(pathlib.Path(lyr["asset"]))
    for ch in payload.get("characters", []):
        for ap_item in ch.get("attached_props") or []:
            if isinstance(ap_item, dict) and ap_item.get("asset"):
                asset_paths.add(pathlib.Path(ap_item["asset"]))
        for rv in (ch.get("resolved_variants") or {}).values():
            if isinstance(rv, dict) and rv.get("file"):
                rv_p = pathlib.Path(rv["file"])
                if rv_p.is_file():
                    asset_paths.add(rv_p)
        for sv_p in (ch.get("story_variants") or {}).values():
            if sv_p:
                sp = pathlib.Path(sv_p)
                if sp.is_file():
                    asset_paths.add(sp)
        ap = pathlib.Path(ch["anchors_path"])
        if ap.exists():
            asset_paths.add(ap)
            anc = json.loads(ap.read_text(encoding="utf-8"))
            for pinfo in anc.get("parts", {}).values():
                asset_paths.add(pathlib.Path(pinfo["file"]))
                if "flashlight_variant" in pinfo:
                    asset_paths.add(pathlib.Path(pinfo["flashlight_variant"]["file"]))
                for vp in pinfo.get("variants", {}).values():
                    asset_paths.add(pathlib.Path(vp))

    for ap in sorted(asset_paths):
        if ap.is_file():
            h.update(_file_sha256(ap).encode("ascii"))

    return h.hexdigest()[:16]


def encode_cfr_mp4(
    frames_dir: pathlib.Path,
    out_mp4: pathlib.Path,
    fps: int = 24,
    crf: int = 19,
    src_fps: float | None = None,
) -> dict[str, Any]:
    """Encode PNG sequence to strict CFR 24.000 fps H.264 High yuv420p (GOP 48) and verify via ffprobe."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    in_fps = float(src_fps) if src_fps is not None else float(fps)
    cmd = [
        "ffmpeg",
        "-y",
        "-framerate", f"{in_fps:g}",
        "-i", str(frames_dir / "f_%04d.png"),
        "-r", str(fps),
        "-vsync", "cfr",
        "-c:v", "libx264",
        "-profile:v", "high",
        "-level", "4.1",
        "-pix_fmt", "yuv420p",
        "-g", str(fps * 2),
        "-keyint_min", str(fps * 2),
        "-sc_threshold", "0",
        "-crf", str(crf),
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    # Mandatory ffprobe verification (RULES.md Section 6: never fabricate numbers).
    probe = subprocess.check_output(
        [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,avg_frame_rate,pix_fmt,nb_frames,duration",
            "-of", "json",
            str(out_mp4),
        ],
        text=True,
    )
    info = json.loads(probe)["streams"][0]
    if info["r_frame_rate"] != f"{fps}/1" or info["avg_frame_rate"] != f"{fps}/1":
        raise RuntimeError(f"Non-CFR output detected: {info}")
    info["bytes"] = out_mp4.stat().st_size
    info["path"] = str(out_mp4)
    return info


def build_job_payload(
    episode_dir: pathlib.Path,
    shot_id: str,
    aspect: str = "16x9",
    samples: int = 20,
    res_scale: float = 0.5,
    stills_only: bool = False,
    overview_out: pathlib.Path | None = None,
    fast_cpu_mode: bool = False,
    frame_stride: int = 1,
) -> tuple[dict[str, Any], pathlib.Path]:
    """Compile YAML configs in episode_dir into an absolute-path JSON job payload."""
    blocking = yaml.safe_load((episode_dir / "blocking.yaml").read_text(encoding="utf-8"))
    rig_anim = yaml.safe_load((episode_dir / "rig_anim.yaml").read_text(encoding="utf-8"))

    shot = next((s for s in blocking["shots"] if s["id"] == shot_id), None)
    if shot is None:
        raise ValueError(f"Shot '{shot_id}' not found in {episode_dir / 'blocking.yaml'}")

    scene_cfg = blocking["scenes"][shot["scene"]]
    rprof = blocking.get("render_profile", {})
    fps = int(rprof.get("fps", 24))
    rig_fps = int(rprof.get("rig_fps", 12))
    cam_fps = int(rprof.get("camera_fps", 24))
    duration = float(shot.get("duration_sec", 4.0))
    total_frames = int(round(duration * fps))

    base_w, base_h = (1920, 1080) if aspect == "16x9" else (1080, 1920)
    res_x = max(16, (int(round(base_w * res_scale)) // 2) * 2)
    res_y = max(16, (int(round(base_h * res_scale)) // 2) * 2)

    cam_key = "landscape_16x9" if aspect == "16x9" else "portrait_9x16"
    cam_cfg = shot["cameras"][cam_key]

    lights_merged: dict[str, Any] = {}
    for k, v in (scene_cfg.get("lights") or {}).items():
        lights_merged[k] = dict(v) if isinstance(v, dict) else v
    for k, v in (shot.get("lights_override") or {}).items():
        if isinstance(v, dict) and isinstance(lights_merged.get(k), dict):
            lights_merged[k].update(v)
        else:
            lights_merged[k] = v

    shot_action_events = list(shot.get("action_events") or [])
    for tev in blocking.get("action_events") or []:
        if isinstance(tev, dict) and str(tev.get("shot", "")) == shot_id:
            shot_action_events.append(tev)

    layer_overrides = shot.get("layer_overrides") or {}
    stage_payload: dict[str, Any] = {
        "lights": lights_merged,
        "fog_planes": scene_cfg.get("fog_planes", []),
        "action_events": shot_action_events,
        "layers": [],
    }
    if "ground" in scene_cfg:
        g = dict(scene_cfg["ground"])
        g["asset"] = _resolve_asset(episode_dir, g["asset"])
        stage_payload["ground"] = g
    for lyr in scene_cfg.get("layers", []):
        lc = dict(lyr)
        ov = layer_overrides.get(lc["id"])
        if isinstance(ov, dict):
            for ok, oval in ov.items():
                if isinstance(oval, dict) and isinstance(lc.get(ok), dict):
                    merged_sub = dict(lc[ok])
                    merged_sub.update(oval)
                    lc[ok] = merged_sub
                else:
                    lc[ok] = oval
        if lc.get("visible", True) is False:
            continue
        lc["asset"] = _resolve_asset(episode_dir, lc["asset"])
        stage_payload["layers"].append(lc)

    from engine.puppet_rig import normalize_attached_props, resolve_character_variants

    shot_anim = rig_anim.get("shots", {}).get(shot_id, {})
    chars_payload = []
    story_dir = episode_dir.parent.parent
    story_yaml_p = story_dir / "story.yaml"
    story_data = yaml.safe_load(story_yaml_p.read_text(encoding="utf-8")) if story_yaml_p.exists() else {}
    story_chars_map = {
        str(c.get("name", "")): c
        for c in ((story_data or {}).get("characters") or [])
        if isinstance(c, dict) and c.get("name")
    }

    for ch in shot_anim.get("characters", []):
        cc = dict(ch)
        cname = str(cc.get("name", ""))
        cc["anchors_path"] = _resolve_asset(story_dir, ch["anchors"])
        story_ch = story_chars_map.get(cname)
        if isinstance(story_ch, dict) and isinstance(story_ch.get("variants"), dict):
            cc["story_variants"] = {
                str(vk): _resolve_asset(story_dir, str(vp))
                for vk, vp in story_ch["variants"].items()
                if vp
            }
        resolved_vars = resolve_character_variants(cc, story_char_cfg=story_ch, story_dir=story_dir)
        if resolved_vars:
            cc["resolved_variants"] = resolved_vars
        if cc.get("attached_props"):
            cc["attached_props"] = normalize_attached_props(cc, base_dir=story_dir)
        if shot_action_events:
            anim_copy = dict(cc.get("anim") or {})
            if "action_events" not in anim_copy:
                anim_copy["action_events"] = [
                    ev for ev in shot_action_events if not ev.get("actor") or str(ev["actor"]) == cname
                ]
            cc["anim"] = anim_copy
        chars_payload.append(cc)

    stride = max(1, int(frame_stride))
    payload: dict[str, Any] = {
        "shot_id": shot_id,
        "aspect": aspect,
        "fps": fps,
        "duration_sec": duration,
        "total_frames": total_frames,
        "rig_step": max(1, fps // rig_fps),
        "cam_step": max(1, fps // cam_fps),
        "frame_stride": stride,
        "samples": samples,
        "res_x": res_x,
        "res_y": res_y,
        "transparent_max_bounces": int(rprof.get("transparent_max_bounces", 28)),
        "use_denoising": bool(rprof.get("use_denoising", False)),
        "fast_cpu_mode": bool(fast_cpu_mode),
        "analytic_lighting": bool(rprof.get("analytic_lighting", False)),
        "shot_meta": {
            "intent": shot.get("intent"),
            "shot_type": shot.get("shot_type"),
            "eyeline": shot.get("eyeline"),
            "reveal": shot.get("reveal"),
            "camera_side": shot.get("camera_side"),
        },
        "stage": stage_payload,
        "characters": chars_payload,
        "camera": cam_cfg,
        "stills": [],
    }

    out_dir = episode_dir / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    if stills_only:
        still_frames = shot.get("qa_still_frames", [0, total_frames // 2, total_frames - 1])
        for sf in still_frames:
            payload["stills"].append({
                "frame": int(sf),
                "res_x": res_x,
                "res_y": res_y,
                "samples": samples,
                "out_path": str(out_dir / f"{shot_id}_{aspect}_still_f{int(sf):04d}.png"),
            })
    if overview_out is not None:
        payload["overview"] = {
            "frame": min(24, total_frames - 1),
            "res_x": 960,
            "res_y": 540,
            "samples": max(16, samples),
            "out_path": str(overview_out),
        }

    return payload, out_dir


def render_shot(
    episode_dir: pathlib.Path,
    shot_id: str,
    aspect: str = "16x9",
    samples: int = 20,
    res_scale: float = 0.5,
    stills_only: bool = False,
    overview_out: pathlib.Path | None = None,
    force: bool = False,
    fast_cpu_mode: bool = False,
    frame_stride: int = 1,
) -> dict[str, Any]:
    """Render a shot via Blender (with SHA-256 shot cache for MP4 animations)."""
    payload, out_dir = build_job_payload(
        episode_dir,
        shot_id=shot_id,
        aspect=aspect,
        samples=samples,
        res_scale=res_scale,
        stills_only=stills_only,
        overview_out=overview_out,
        fast_cpu_mode=fast_cpu_mode,
        frame_stride=frame_stride,
    )

    from engine.camera_rig import validate_camera_overscan

    overscan_issues = validate_camera_overscan(
        payload["stage"].get("layers", []),
        payload["camera"],
        aspect=aspect,
        duration_sec=float(payload.get("duration_sec", 4.0)),
    )

    shot_hash = compute_shot_hash(payload)
    cache_dir = REPO_ROOT / ".cache/shots"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_mp4 = cache_dir / f"{shot_id}_{aspect}_{shot_hash}.mp4"
    final_mp4 = out_dir / f"{shot_id}_{aspect}.mp4"

    if not stills_only and not force and cached_mp4.exists():
        shutil.copy2(cached_mp4, final_mp4)
        return {"cache_hit": True, "hash": shot_hash, "mp4": str(final_mp4), "overscan_issues": overscan_issues}

    blender_bin = os.environ.get("PCHKM_BLENDER_BIN", "blender")
    runner = REPO_ROOT / "engine/blender_runner.py"

    with tempfile.TemporaryDirectory(prefix=f"pchkm_{shot_id}_") as tmp:
        tmp_path = pathlib.Path(tmp)
        frames_dir = tmp_path / "frames"
        if not stills_only:
            payload["frames_dir"] = str(frames_dir)
        job_json = tmp_path / "job.json"
        job_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        cmd = [blender_bin, "--background", "--python", str(runner), "--", str(job_json)]
        proc = subprocess.run(cmd, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"Blender failed (rc={proc.returncode}):\n{proc.stderr[-1200:]}\n{proc.stdout[-800:]}")

        result: dict[str, Any] = {
            "cache_hit": False,
            "hash": shot_hash,
            "overscan_issues": overscan_issues,
            "stills": [s["out_path"] for s in payload["stills"]],
        }
        if overview_out is not None:
            result["overview"] = str(overview_out)

        if not stills_only:
            stride = max(1, int(payload.get("frame_stride", 1)))
            src_fps = float(payload["fps"]) / float(stride)
            probe_info = encode_cfr_mp4(frames_dir, cached_mp4, fps=int(payload["fps"]), src_fps=src_fps)
            shutil.copy2(cached_mp4, final_mp4)
            probe_info["path"] = str(final_mp4)
            result["video"] = probe_info

        return result


def main() -> None:
    parser = argparse.ArgumentParser(description="PCHKM Blender 24 FPS Hybrid Shot Renderer")
    parser.add_argument("episode_dir", type=pathlib.Path)
    parser.add_argument("--shot", required=True)
    parser.add_argument("--aspect", choices=["16x9", "9x16"], default="16x9")
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--scale", type=float, default=0.5, help="Resolution scale vs 1080p (0.5 = 960x540)")
    parser.add_argument("--stills-only", action="store_true")
    parser.add_argument("--overview", type=pathlib.Path, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--fast-cpu", action="store_true", help="Direct-light 1-bounce CPU preview optimization")
    parser.add_argument("--stride", type=int, default=1, help="Render every Nth frame (2 = 12 FPS on-twos encoded to CFR 24)")
    args = parser.parse_args()

    res = render_shot(
        args.episode_dir.resolve(),
        shot_id=args.shot,
        aspect=args.aspect,
        samples=args.samples,
        res_scale=args.scale,
        stills_only=args.stills_only,
        overview_out=args.overview.resolve() if args.overview else None,
        force=args.force,
        fast_cpu_mode=args.fast_cpu,
        frame_stride=args.stride,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
