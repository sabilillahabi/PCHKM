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
import resource
import shutil
import subprocess
import tempfile
import time
from typing import Any, Callable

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


def _resolve_asset(
    base_dir: pathlib.Path,
    rel_or_abs: str,
    *,
    story_dir: pathlib.Path | None = None,
) -> str:
    p = pathlib.Path(rel_or_abs)
    if p.is_absolute():
        return str(p)
    cand = (base_dir / p).resolve()
    if cand.exists():
        return str(cand)
    if story_dir is not None:
        scand = (story_dir / p).resolve()
        if scand.exists():
            return str(scand)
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
    render_mode: str = "final",
    device: str = "auto",
    color_mode: str = "RGB",
) -> tuple[dict[str, Any], pathlib.Path]:
    """Compile YAML configs in episode_dir into an absolute-path JSON job payload."""
    rmode = str(render_mode or "final").strip().lower()
    if rmode not in {"final", "preview"}:
        raise ValueError(f"render_mode '{render_mode}' tidak valid (harus 'final' atau 'preview').")
    stride = max(1, int(frame_stride))
    if rmode == "final" and stride != 1:
        raise ValueError(
            "Standar final PCHKM terkunci 24 FPS CFR kamera on-ones (--stride 1); `--stride > 1` hanya untuk `--mode preview`."
        )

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

    story_dir = episode_dir.parent.parent
    scene_id = shot["scene"]
    if "stage_layers" in scene_cfg:
        raise ValueError(
            f"Scene '{scene_id}' di {episode_dir / 'blocking.yaml'} memakai key usang 'stage_layers'. "
            "Gunakan schema aktif 'ground' dan 'layers' agar environment termuat ke Blender."
        )

    layer_overrides = shot.get("layer_overrides") or {}
    stage_payload: dict[str, Any] = {
        "lights": lights_merged,
        "fog_planes": scene_cfg.get("fog_planes", []),
        "action_events": shot_action_events,
        "layers": [],
    }
    if "ground" in scene_cfg:
        g = dict(scene_cfg["ground"])
        g["asset"] = _resolve_asset(episode_dir, g["asset"], story_dir=story_dir)
        if not pathlib.Path(g["asset"]).is_file():
            raise ValueError(
                f"Scene '{scene_id}' ground asset tidak ditemukan: {g['asset']}"
            )
        stage_payload["ground"] = g
    hidden_layers: list[str] = []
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
            hidden_layers.append(str(lc["id"]))
            continue
        lc["asset"] = _resolve_asset(episode_dir, lc["asset"], story_dir=story_dir)
        if not pathlib.Path(lc["asset"]).is_file():
            raise ValueError(
                f"Scene '{scene_id}' layer '{lc.get('id', '?')}' asset tidak ditemukan: {lc['asset']}"
            )
        if "pos_track" in lc and lc["pos_track"] is not None:
            from engine.scene_builder import validate_pos_track
            lc["pos_track"] = validate_pos_track(lc["pos_track"], layer_id=str(lc.get("id", "?")))
        stage_payload["layers"].append(lc)

    if not stage_payload["layers"] and not bool(scene_cfg.get("intentional_empty_stage")):
        raise ValueError(
            f"Scene '{scene_id}' memiliki 0 layer aktif (stage kosong tanpa 'intentional_empty_stage: true'). "
            "Tambahkan 'layers' atau tandai 'intentional_empty_stage: true' dengan alasan kreatif."
        )

    from engine.puppet_rig import normalize_attached_props, resolve_character_variants

    shot_anim = rig_anim.get("shots", {}).get(shot_id, {})
    chars_payload = []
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

    payload: dict[str, Any] = {
        "shot_id": shot_id,
        "scene_id": str(shot["scene"]),
        "aspect": aspect,
        "fps": fps,
        "duration_sec": duration,
        "total_frames": total_frames,
        "rig_step": max(1, fps // rig_fps),
        "cam_step": max(1, fps // cam_fps),
        "frame_stride": stride,
        "render_mode": rmode,
        "device_pref": str(device or "auto").strip().lower(),
        "color_mode": str(color_mode or "RGB").strip().upper(),
        "samples": samples,
        "res_x": res_x,
        "res_y": res_y,
        "transparent_max_bounces": int(rprof.get("transparent_max_bounces", 28)),
        "use_denoising": bool(rprof.get("use_denoising", False)),
        "fast_cpu_mode": bool(fast_cpu_mode),
        "analytic_lighting": bool(rprof.get("analytic_lighting", False)),
        "hidden_layers": hidden_layers,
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


def _current_rss_mb() -> float:
    return round(float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) / 1024.0, 2)


def _frames_expected(total_frames: int, frame_stride: int) -> int:
    stride = max(1, int(frame_stride))
    return len(range(0, max(1, int(total_frames)), stride))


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
    render_mode: str = "final",
    device: str = "auto",
    color_mode: str = "RGB",
    cache_dir: pathlib.Path | None = None,
    telemetry_out: pathlib.Path | None = None,
    blender_cmd_runner: Callable[[list[str], dict[str, Any]], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Render a shot via Blender (with SHA-256 shot cache, strict final stride=1, and B05 telemetry)."""
    wall_t0 = time.perf_counter()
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
        render_mode=render_mode,
        device=device,
        color_mode=color_mode,
    )

    from engine.camera_rig import validate_camera_overscan

    overscan_issues = validate_camera_overscan(
        payload["stage"].get("layers", []),
        payload["camera"],
        aspect=aspect,
        duration_sec=float(payload.get("duration_sec", 4.0)),
    )

    shot_hash = compute_shot_hash(payload)
    cdir = cache_dir or (REPO_ROOT / ".cache/shots")
    cdir.mkdir(parents=True, exist_ok=True)
    cached_mp4 = cdir / f"{shot_id}_{aspect}_{shot_hash}.mp4"
    final_mp4 = out_dir / f"{shot_id}_{aspect}.mp4"
    dur_min = max(1e-6, float(payload.get("duration_sec", 4.0)) / 60.0)
    n_frames = _frames_expected(int(payload["total_frames"]), int(payload["frame_stride"]))

    if not stills_only and not force and cached_mp4.exists():
        shutil.copy2(cached_mp4, final_mp4)
        wall_sec = round(time.perf_counter() - wall_t0, 4)
        tel = {
            "shot_id": shot_id,
            "cache_hit": True,
            "blender_invoked": False,
            "render_mode": payload["render_mode"],
            "frame_stride": payload["frame_stride"],
            "device": payload["device_pref"],
            "color_mode": payload["color_mode"],
            "total_frames": n_frames,
            "blender_boot_sec": 0.0,
            "render_sec": 0.0,
            "encode_sec": 0.0,
            "wall_sec": wall_sec,
            "sec_per_frame": 0.0,
            "sec_per_output_min": round(wall_sec / dur_min, 3),
            "peak_rss_mb": _current_rss_mb(),
        }
        if telemetry_out is not None:
            telemetry_out.parent.mkdir(parents=True, exist_ok=True)
            telemetry_out.write_text(json.dumps(tel, indent=2) + "\n", encoding="utf-8")
        return {
            "cache_hit": True,
            "hash": shot_hash,
            "mp4": str(final_mp4),
            "overscan_issues": overscan_issues,
            "telemetry": tel,
        }

    blender_bin = os.environ.get("PCHKM_BLENDER_BIN", "blender")
    runner = REPO_ROOT / "engine/blender_runner.py"

    with tempfile.TemporaryDirectory(prefix=f"pchkm_{shot_id}_") as tmp:
        tmp_path = pathlib.Path(tmp)
        frames_dir = tmp_path / "frames"
        runner_tel_path = tmp_path / "runner_telemetry.json"
        if not stills_only:
            payload["frames_dir"] = str(frames_dir)
        payload["telemetry_out"] = str(runner_tel_path)
        job_json = tmp_path / "job.json"
        job_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        cmd = [blender_bin, "--background", "--python", str(runner), "--", str(job_json)]
        b_t0 = time.perf_counter()
        if blender_cmd_runner is not None:
            runner_ret = blender_cmd_runner(cmd, payload)
        else:
            proc = subprocess.run(cmd, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"Blender failed (rc={proc.returncode}):\n{proc.stderr[-1200:]}\n{proc.stdout[-800:]}")
            runner_ret = None
        blender_wall = time.perf_counter() - b_t0

        rtel: dict[str, Any] = {}
        if runner_tel_path.exists():
            rtel = json.loads(runner_tel_path.read_text(encoding="utf-8"))
        elif isinstance(runner_ret, dict):
            rtel = runner_ret

        blender_boot_sec = round(float(rtel.get("blender_boot_sec", 0.0)), 4)
        render_sec = round(float(rtel.get("render_sec", max(0.0, blender_wall - blender_boot_sec))), 4)
        peak_rss = float(rtel.get("peak_rss_mb", _current_rss_mb()))

        result: dict[str, Any] = {
            "cache_hit": False,
            "hash": shot_hash,
            "overscan_issues": overscan_issues,
            "stills": [s["out_path"] for s in payload["stills"]],
        }
        if overview_out is not None:
            result["overview"] = str(overview_out)

        encode_sec = 0.0
        if not stills_only:
            enc_t0 = time.perf_counter()
            stride = max(1, int(payload.get("frame_stride", 1)))
            src_fps = float(payload["fps"]) / float(stride)
            probe_info = encode_cfr_mp4(frames_dir, cached_mp4, fps=int(payload["fps"]), src_fps=src_fps)
            encode_sec = round(time.perf_counter() - enc_t0, 4)
            shutil.copy2(cached_mp4, final_mp4)
            probe_info["path"] = str(final_mp4)
            result["video"] = probe_info

        wall_sec = round(time.perf_counter() - wall_t0, 4)
        telemetry = {
            "shot_id": shot_id,
            "cache_hit": False,
            "blender_invoked": True,
            "render_mode": payload["render_mode"],
            "frame_stride": payload["frame_stride"],
            "device": payload["device_pref"],
            "color_mode": payload["color_mode"],
            "total_frames": n_frames,
            "blender_boot_sec": blender_boot_sec,
            "render_sec": render_sec,
            "encode_sec": encode_sec,
            "wall_sec": wall_sec,
            "sec_per_frame": round(render_sec / max(1, n_frames), 4),
            "sec_per_output_min": round(wall_sec / dur_min, 3),
            "peak_rss_mb": peak_rss,
        }
        if telemetry_out is not None:
            telemetry_out.parent.mkdir(parents=True, exist_ok=True)
            telemetry_out.write_text(json.dumps(telemetry, indent=2) + "\n", encoding="utf-8")
        result["telemetry"] = telemetry
        return result


def group_shots_by_scene(blocking: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Group shot IDs by shared scene name so Blender reuses loaded diorama & use_persistent_data."""
    groups: dict[str, list[str]] = {}
    for s in blocking.get("shots") or []:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        sc = str(s.get("scene", "default"))
        groups.setdefault(sc, []).append(str(s["id"]))
    return list(groups.items())


def render_episode_batched(
    episode_dir: pathlib.Path,
    aspect: str = "16x9",
    samples: int = 20,
    res_scale: float = 0.5,
    force: bool = False,
    fast_cpu_mode: bool = False,
    frame_stride: int = 1,
    render_mode: str = "final",
    device: str = "auto",
    color_mode: str = "RGB",
    cache_dir: pathlib.Path | None = None,
    blender_cmd_runner: Callable[[list[str], dict[str, Any]], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Render all shots in episode_dir, batching cache-miss shots that share a scene (B05)."""
    ep_t0 = time.perf_counter()
    blocking = yaml.safe_load((episode_dir / "blocking.yaml").read_text(encoding="utf-8"))
    cdir = cache_dir or (REPO_ROOT / ".cache/shots")
    cdir.mkdir(parents=True, exist_ok=True)

    shot_results: dict[str, dict[str, Any]] = {}
    misses_by_scene: dict[str, list[dict[str, Any]]] = {}
    total_dur_sec = 0.0
    total_frames_all = 0
    cache_hits = 0

    for sc_id, shot_ids in group_shots_by_scene(blocking):
        for sid in shot_ids:
            payload, out_dir = build_job_payload(
                episode_dir,
                shot_id=sid,
                aspect=aspect,
                samples=samples,
                res_scale=res_scale,
                fast_cpu_mode=fast_cpu_mode,
                frame_stride=frame_stride,
                render_mode=render_mode,
                device=device,
                color_mode=color_mode,
            )
            shot_hash = compute_shot_hash(payload)
            cached_mp4 = cdir / f"{sid}_{aspect}_{shot_hash}.mp4"
            final_mp4 = out_dir / f"{sid}_{aspect}.mp4"
            total_dur_sec += float(payload.get("duration_sec", 4.0))
            n_frames = _frames_expected(int(payload["total_frames"]), int(payload["frame_stride"]))
            total_frames_all += n_frames

            if not force and cached_mp4.exists():
                t_hit0 = time.perf_counter()
                shutil.copy2(cached_mp4, final_mp4)
                cache_hits += 1
                shot_results[sid] = {
                    "shot_id": sid,
                    "scene_id": sc_id,
                    "cache_hit": True,
                    "hash": shot_hash,
                    "mp4": str(final_mp4),
                    "frames": n_frames,
                    "copy_sec": round(time.perf_counter() - t_hit0, 4),
                }
            else:
                misses_by_scene.setdefault(sc_id, []).append({
                    "payload": payload,
                    "hash": shot_hash,
                    "cached_mp4": cached_mp4,
                    "final_mp4": final_mp4,
                    "frames": n_frames,
                })

    blender_invocations = 0
    total_boot_sec = 0.0
    total_render_sec = 0.0
    total_encode_sec = 0.0
    peak_rss = _current_rss_mb()

    blender_bin = os.environ.get("PCHKM_BLENDER_BIN", "blender")
    runner = REPO_ROOT / "engine/blender_runner.py"

    for sc_id, entries in misses_by_scene.items():
        scene_raw = blocking["scenes"][sc_id]
        scene_events = [
            ev
            for ent in entries
            for ev in (ent["payload"].get("stage", {}).get("action_events") or [])
        ]
        batch_stage: dict[str, Any] = {
            "lights": dict(scene_raw.get("lights") or {}),
            "fog_planes": list(scene_raw.get("fog_planes") or []),
            "action_events": scene_events,
            "layers": [],
        }
        story_dir = episode_dir.parent.parent
        if "ground" in scene_raw:
            g = dict(scene_raw["ground"])
            g["asset"] = _resolve_asset(episode_dir, g["asset"], story_dir=story_dir)
            batch_stage["ground"] = g
        for lyr in scene_raw.get("layers") or []:
            lc = dict(lyr)
            lc["visible"] = True
            lc["asset"] = _resolve_asset(episode_dir, lc["asset"], story_dir=story_dir)
            batch_stage["layers"].append(lc)

        with tempfile.TemporaryDirectory(prefix=f"pchkm_batch_{sc_id}_") as tmp:
            tmp_path = pathlib.Path(tmp)
            batch_shots: list[dict[str, Any]] = []
            for ent in entries:
                sp = dict(ent["payload"])
                sp_frames = tmp_path / f"frames_{sp['shot_id']}"
                sp["frames_dir"] = str(sp_frames)
                ent["frames_dir"] = sp_frames
                batch_shots.append(sp)

            runner_tel_path = tmp_path / "batch_telemetry.json"
            first_p = entries[0]["payload"]
            batch_job = {
                "batch_mode": True,
                "scene_id": sc_id,
                "fps": first_p["fps"],
                "rig_step": first_p["rig_step"],
                "samples": first_p["samples"],
                "res_x": first_p["res_x"],
                "res_y": first_p["res_y"],
                "transparent_max_bounces": first_p["transparent_max_bounces"],
                "use_denoising": first_p["use_denoising"],
                "fast_cpu_mode": first_p["fast_cpu_mode"],
                "analytic_lighting": first_p["analytic_lighting"],
                "device_pref": first_p["device_pref"],
                "color_mode": first_p["color_mode"],
                "stage": batch_stage,
                "shots": batch_shots,
                "telemetry_out": str(runner_tel_path),
            }
            job_json = tmp_path / "batch_job.json"
            job_json.write_text(json.dumps(batch_job, indent=2), encoding="utf-8")

            cmd = [blender_bin, "--background", "--python", str(runner), "--", str(job_json)]
            blender_invocations += 1
            b_t0 = time.perf_counter()
            if blender_cmd_runner is not None:
                runner_ret = blender_cmd_runner(cmd, batch_job)
            else:
                proc = subprocess.run(cmd, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                if proc.returncode != 0:
                    raise RuntimeError(f"Blender batch gagal (rc={proc.returncode}):\n{proc.stderr[-1200:]}")
                runner_ret = None
            b_wall = time.perf_counter() - b_t0

            rtel: dict[str, Any] = {}
            if runner_tel_path.exists():
                rtel = json.loads(runner_tel_path.read_text(encoding="utf-8"))
            elif isinstance(runner_ret, dict):
                rtel = runner_ret

            b_boot = float(rtel.get("blender_boot_sec", 0.0))
            b_rend = float(rtel.get("render_sec", max(0.0, b_wall - b_boot)))
            total_boot_sec += b_boot
            total_render_sec += b_rend
            peak_rss = max(peak_rss, float(rtel.get("peak_rss_mb", peak_rss)))

            for ent in entries:
                sid = ent["payload"]["shot_id"]
                enc_t0 = time.perf_counter()
                stride = max(1, int(ent["payload"]["frame_stride"]))
                src_fps = float(ent["payload"]["fps"]) / float(stride)
                vinfo = encode_cfr_mp4(ent["frames_dir"], ent["cached_mp4"], fps=int(ent["payload"]["fps"]), src_fps=src_fps)
                total_encode_sec += time.perf_counter() - enc_t0
                shutil.copy2(ent["cached_mp4"], ent["final_mp4"])
                vinfo["path"] = str(ent["final_mp4"])
                shot_results[sid] = {
                    "shot_id": sid,
                    "scene_id": sc_id,
                    "cache_hit": False,
                    "hash": ent["hash"],
                    "mp4": str(ent["final_mp4"]),
                    "frames": ent["frames"],
                    "video": vinfo,
                }

    ordered_results = [shot_results[str(s["id"])] for s in (blocking.get("shots") or []) if str(s.get("id")) in shot_results]
    wall_sec = round(time.perf_counter() - ep_t0, 4)
    dur_min = max(1e-6, total_dur_sec / 60.0)
    miss_frames = sum(r["frames"] for r in ordered_results if not r["cache_hit"])

    telemetry = {
        "wall_sec": wall_sec,
        "blender_boot_sec": round(total_boot_sec, 4),
        "render_sec": round(total_render_sec, 4),
        "encode_sec": round(total_encode_sec, 4),
        "sec_per_frame": round(total_render_sec / max(1, miss_frames), 4) if miss_frames else 0.0,
        "sec_per_output_min": round(wall_sec / dur_min, 3),
        "cache_hit": cache_hits == len(ordered_results) and len(ordered_results) > 0,
        "peak_rss_mb": peak_rss,
        "total_frames": total_frames_all,
        "render_mode": render_mode,
        "frame_stride": frame_stride,
        "device": device,
        "color_mode": str(color_mode).upper(),
    }
    return {
        "episode_dir": str(episode_dir),
        "aspect": aspect,
        "render_mode": render_mode,
        "frame_stride": frame_stride,
        "shots_total": len(ordered_results),
        "cache_hits": cache_hits,
        "cache_misses": len(ordered_results) - cache_hits,
        "blender_invocations": blender_invocations,
        "results": ordered_results,
        "telemetry": telemetry,
    }


def run_render_benchmark(
    episode_dir: pathlib.Path,
    aspect: str = "16x9",
    samples: int = 20,
    res_scale: float = 0.5,
    preview_stride: int = 2,
    device: str = "auto",
    cache_dir: pathlib.Path | None = None,
    out_json: pathlib.Path | None = None,
    blender_cmd_runner: Callable[[list[str], dict[str, Any]], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Run B05 benchmark matrix: cold per-shot vs scene-batched final vs cache hit vs preview."""
    blocking = yaml.safe_load((episode_dir / "blocking.yaml").read_text(encoding="utf-8"))
    shot_ids = [str(s["id"]) for s in (blocking.get("shots") or []) if s.get("id")]

    with tempfile.TemporaryDirectory(prefix="pchkm_bench_") as tmp:
        root_cache = cache_dir or pathlib.Path(tmp)
        cold_cache = root_cache / "cold"
        batch_cache = root_cache / "batched"
        prev_cache = root_cache / "preview"

        # 1. Cold per-shot (legacy: 1 Blender process per shot)
        cold_t0 = time.perf_counter()
        cold_runs = [
            render_shot(
                episode_dir,
                shot_id=sid,
                aspect=aspect,
                samples=samples,
                res_scale=res_scale,
                force=True,
                frame_stride=1,
                render_mode="final",
                device=device,
                color_mode="RGB",
                cache_dir=cold_cache,
                blender_cmd_runner=blender_cmd_runner,
            )
            for sid in shot_ids
        ]
        cold_wall = round(time.perf_counter() - cold_t0, 4)
        cold_boot = round(sum(r["telemetry"]["blender_boot_sec"] for r in cold_runs), 4)
        cold_render = round(sum(r["telemetry"]["render_sec"] for r in cold_runs), 4)
        cold_encode = round(sum(r["telemetry"]["encode_sec"] for r in cold_runs), 4)
        cold_frames = sum(r["telemetry"]["total_frames"] for r in cold_runs)
        cold_dur_sec = sum(float(s.get("duration_sec", 4.0)) for s in (blocking.get("shots") or []) if s.get("id"))
        cold_dur_min = max(1e-6, cold_dur_sec / 60.0)
        cold_peak_rss = max((float(r["telemetry"].get("peak_rss_mb", 0.0)) for r in cold_runs), default=_current_rss_mb())

        # 2. Scene-batched final (1 Blender process per scene, persistent data, RGB PNG)
        batched_miss = render_episode_batched(
            episode_dir,
            aspect=aspect,
            samples=samples,
            res_scale=res_scale,
            force=False,
            frame_stride=1,
            render_mode="final",
            device=device,
            color_mode="RGB",
            cache_dir=batch_cache,
            blender_cmd_runner=blender_cmd_runner,
        )

        # 3. Scene-batched final cache hit (second run)
        batched_hit = render_episode_batched(
            episode_dir,
            aspect=aspect,
            samples=samples,
            res_scale=res_scale,
            force=False,
            frame_stride=1,
            render_mode="final",
            device=device,
            color_mode="RGB",
            cache_dir=batch_cache,
            blender_cmd_runner=blender_cmd_runner,
        )

        # 4. Preview mode (stride=2 explicitly allowed only for preview!)
        preview_run = render_episode_batched(
            episode_dir,
            aspect=aspect,
            samples=max(4, samples // 2),
            res_scale=min(0.5, res_scale),
            force=False,
            frame_stride=max(2, int(preview_stride)),
            render_mode="preview",
            device=device,
            color_mode="RGB",
            cache_dir=prev_cache,
            blender_cmd_runner=blender_cmd_runner,
        )

        bw = max(1e-6, float(batched_miss["telemetry"]["wall_sec"]))
        cw = max(1e-6, float(cold_wall))
        report = {
            "episode_dir": str(episode_dir),
            "shots": len(shot_ids),
            "final_standard": {"fps": 24, "cfr": True, "camera_stride": 1, "rig_fps": 12, "color_mode": "RGB"},
            "cold_per_shot": {
                "blender_invocations": len(shot_ids),
                "wall_sec": cold_wall,
                "blender_boot_sec": cold_boot,
                "render_sec": cold_render,
                "encode_sec": cold_encode,
                "total_frames": cold_frames,
                "cache_hit": False,
                "sec_per_frame": round(cold_render / max(1, cold_frames), 4),
                "sec_per_output_min": round(cold_wall / cold_dur_min, 3),
                "peak_rss_mb": cold_peak_rss,
            },
            "scene_batched": {
                "blender_invocations": batched_miss["blender_invocations"],
                **batched_miss["telemetry"],
            },
            "cache_hit": {
                "blender_invocations": batched_hit["blender_invocations"],
                "cache_hits": batched_hit["cache_hits"],
                **batched_hit["telemetry"],
            },
            "preview": {
                "blender_invocations": preview_run["blender_invocations"],
                **preview_run["telemetry"],
            },
            "speedup_batched_vs_cold": round(cw / bw, 3),
        }
        if out_json is not None:
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report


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
    parser.add_argument("--mode", choices=["final", "preview"], default="final")
    parser.add_argument("--stride", type=int, default=1, help="Render every Nth frame (2 allowed only in --mode preview)")
    parser.add_argument("--device", choices=["auto", "cpu", "gpu", "optix", "cuda"], default="auto")
    parser.add_argument("--color-mode", choices=["RGB", "RGBA"], default="RGB")
    parser.add_argument("--telemetry-out", type=pathlib.Path, default=None)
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
        render_mode=args.mode,
        device=args.device,
        color_mode=args.color_mode,
        telemetry_out=args.telemetry_out.resolve() if args.telemetry_out else None,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
