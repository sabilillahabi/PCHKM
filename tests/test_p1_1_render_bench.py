from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
from typing import Any

import pytest
import yaml
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.render_shot import (
    build_job_payload,
    group_shots_by_scene,
    render_episode_batched,
    render_shot,
    run_render_benchmark,
)
from engine.scene_builder import select_render_device_config


def _write_png(path: pathlib.Path, size: tuple[int, int] = (128, 72), rgba: tuple[int, int, int, int] = (20, 30, 40, 255)) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", size, rgba).save(path, format="PNG")
    return path


def _make_scene_layers(asset_dir: pathlib.Path, r_base: int) -> list[dict[str, Any]]:
    layers: list[dict[str, Any]] = []
    for z_idx in range(6):
        png_path = _write_png(
            asset_dir / f"z{z_idx}.png",
            size=(128, 72),
            rgba=(r_base + z_idx * 10, 20 + z_idx * 5, 45, 255),
        )
        layers.append(
            {
                "id": f"z{z_idx}",
                "asset": str(png_path.resolve()),
                "pos": [0.0, float(2.0 + z_idx * 2.0), 0.0],
                "width_m": 24.0,
                "height_m": 12.0,
            }
        )
    return layers


def _create_min_episode(tmp_path: pathlib.Path, *, multi_scene: bool = False) -> pathlib.Path:
    story_dir = tmp_path / "story_bench"
    episode_dir = story_dir / "episodes" / "ep01"
    episode_dir.mkdir(parents=True, exist_ok=True)

    pos_layers = _make_scene_layers(story_dir / "assets" / "scenes" / "scn_pos", r_base=10)
    scenes: dict[str, Any] = {
        "scn_pos": {
            "name": "Pos Ronda",
            "layers": pos_layers,
        }
    }
    if multi_scene:
        jalan_layers = _make_scene_layers(story_dir / "assets" / "scenes" / "scn_jalan", r_base=40)
        scenes["scn_jalan"] = {
            "name": "Jalan Desa",
            "layers": jalan_layers,
        }

    story_cfg = {
        "story_id": "story-bench",
        "title": "Story Bench",
        "fps": 24,
        "rig_fps": 12,
        "characters": [],
        "props": {},
    }
    (story_dir / "story.yaml").write_text(yaml.safe_dump(story_cfg, sort_keys=False), encoding="utf-8")

    shots = [
        {
            "id": "sh01",
            "scene": "scn_pos",
            "duration_sec": 0.5,
            "cameras": {
                "landscape_16x9": {
                    "start_pos": [0.0, -4.0, 1.3],
                    "end_pos": [0.0, -3.8, 1.3],
                    "look_at": [0.0, 2.0, 1.2],
                    "lens_mm": 35,
                    "easing": "smoothstep",
                }
            },
            "props": [],
        },
        {
            "id": "sh02",
            "scene": "scn_jalan" if multi_scene else "scn_pos",
            "duration_sec": 0.5,
            "cameras": {
                "landscape_16x9": {
                    "start_pos": [0.0, -4.0, 1.3],
                    "end_pos": [0.0, -3.8, 1.3],
                    "look_at": [0.0, 2.0, 1.2],
                    "lens_mm": 35,
                    "easing": "smoothstep",
                }
            },
            "props": [],
        },
    ]

    (episode_dir / "blocking.yaml").write_text(
        yaml.safe_dump(
            {
                "episode": "ep01",
                "render_profile": {"fps": 24, "rig_fps": 12, "camera_fps": 24},
                "scenes": scenes,
                "shots": shots,
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (episode_dir / "sound.yaml").write_text(
        yaml.safe_dump(
            {
                "episode": "ep01",
                "shots": [
                    {"id": "sh01", "duration_sec": 0.5, "dialogue": []},
                    {"id": "sh02", "duration_sec": 0.5, "dialogue": []},
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (episode_dir / "rig_anim.yaml").write_text(
        yaml.safe_dump(
            {
                "episode": "ep01",
                "fps": 12,
                "shots": {
                    "sh01": {"characters": []},
                    "sh02": {"characters": []},
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (episode_dir / "script.yaml").write_text(
        yaml.safe_dump({"episode": "ep01", "title": "Test Bench", "beats": []}, sort_keys=False),
        encoding="utf-8",
    )
    return episode_dir


def _make_fake_blender_runner(call_log: list[dict[str, Any]], boot_sec: float = 0.08, frame_sec: float = 0.002):
    def _runner(cmd: list[str], job: dict[str, Any]) -> dict[str, Any]:
        time.sleep(boot_sec)
        shot_jobs = job["shots"] if job.get("batch_mode") else [job]
        total_batch_frames = 0
        for s_idx, s in enumerate(shot_jobs):
            frames_dir = pathlib.Path(s["frames_dir"])
            frames_dir.mkdir(parents=True, exist_ok=True)
            total_frames = int(s["total_frames"])
            stride = int(s.get("frame_stride", 1))
            color_mode = str(s.get("color_mode", "RGB"))
            pil_mode = "RGBA" if color_mode == "RGBA" else "RGB"
            n_frames = len(range(0, total_frames, stride))
            total_batch_frames += n_frames
            for f_idx in range(n_frames):
                img = Image.new(pil_mode, (64, 36), (40 + f_idx * 5, 60 + s_idx * 30, 90))
                img.save(frames_dir / f"f_{f_idx:04d}.png", format="PNG")
        time.sleep(frame_sec * total_batch_frames)
        telemetry = {
            "blender_boot_sec": boot_sec,
            "render_sec": frame_sec * total_batch_frames,
            "peak_rss_mb": 42.5,
            "batch_mode": bool(job.get("batch_mode")),
            "shots_rendered": [s["shot_id"] for s in shot_jobs],
        }
        telemetry_out = job.get("telemetry_out")
        if telemetry_out:
            t_path = pathlib.Path(telemetry_out)
            t_path.parent.mkdir(parents=True, exist_ok=True)
            t_path.write_text(json.dumps(telemetry), encoding="utf-8")
        call_log.append(
            {
                "cmd": list(cmd),
                "batch_mode": bool(job.get("batch_mode")),
                "shot_ids": [s["shot_id"] for s in shot_jobs],
            }
        )
        return telemetry

    return _runner


def test_final_stride_guard_and_rgb_defaults(tmp_path: pathlib.Path) -> None:
    ep_dir = _create_min_episode(tmp_path)

    job, _ = build_job_payload(ep_dir, "sh01")
    assert job["color_mode"] == "RGB"
    assert job["render_mode"] == "final"
    assert job["frame_stride"] == 1

    with pytest.raises(ValueError, match="stride|final|on-ones"):
        build_job_payload(ep_dir, "sh01", frame_stride=2, render_mode="final")

    with pytest.raises(ValueError, match="stride|final|on-ones"):
        render_shot(ep_dir, "sh01", frame_stride=2, render_mode="final")

    preview_job, _ = build_job_payload(ep_dir, "sh01", frame_stride=2, render_mode="preview")
    assert preview_job["render_mode"] == "preview"
    assert preview_job["frame_stride"] == 2
    assert preview_job["color_mode"] == "RGB"

    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "engine/render_shot.py"),
            str(ep_dir),
            "--shot",
            "sh01",
            "--mode",
            "final",
            "--stride",
            "2",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    combined = (proc.stderr + proc.stdout).lower()
    assert "final" in combined or "stride" in combined

    bench_help = subprocess.run(
        [sys.executable, str(ROOT / "pchkm.py"), "bench", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bench_help.returncode == 0


def test_gpu_device_priority_and_scene_grouping() -> None:
    optix_cfg = select_render_device_config("auto", available_backends=["CUDA", "OPTIX"])
    assert optix_cfg["device"] == "GPU"
    assert optix_cfg["compute_backend"] == "OPTIX"
    assert optix_cfg["fallback_to_cpu"] is False

    cuda_cfg = select_render_device_config("auto", available_backends=["HIP", "CUDA"])
    assert cuda_cfg["device"] == "GPU"
    assert cuda_cfg["compute_backend"] == "CUDA"
    assert cuda_cfg["fallback_to_cpu"] is False

    auto_cpu = select_render_device_config("auto", available_backends=[])
    assert auto_cpu["device"] == "CPU"
    assert auto_cpu["fallback_to_cpu"] is False

    explicit_gpu_fallback = select_render_device_config("gpu", available_backends=[])
    assert explicit_gpu_fallback["device"] == "CPU"
    assert explicit_gpu_fallback["fallback_to_cpu"] is True

    optix_fallback = select_render_device_config("optix", available_backends=["CUDA"])
    assert optix_fallback["device"] == "CPU"
    assert optix_fallback["fallback_to_cpu"] is True

    forced_cpu = select_render_device_config("cpu", available_backends=["OPTIX", "CUDA"])
    assert forced_cpu["device"] == "CPU"

    blocking_same_scene = {
        "shots": [
            {"id": "sh01", "scene": "scn_pos"},
            {"id": "sh02", "scene": "scn_pos"},
        ]
    }
    assert group_shots_by_scene(blocking_same_scene) == [("scn_pos", ["sh01", "sh02"])]

    blocking_multi_scene = {
        "shots": [
            {"id": "sh01", "scene": "scn_pos"},
            {"id": "sh02", "scene": "scn_pos"},
            {"id": "sh03", "scene": "scn_jalan"},
        ]
    }
    assert group_shots_by_scene(blocking_multi_scene) == [
        ("scn_pos", ["sh01", "sh02"]),
        ("scn_jalan", ["sh03"]),
    ]


def test_batched_render_cache_telemetry_and_benchmark(tmp_path: pathlib.Path) -> None:
    ep_dir = _create_min_episode(tmp_path, multi_scene=False)
    out_json = tmp_path / "bench_report.json"

    call_log: list[dict[str, Any]] = []
    runner = _make_fake_blender_runner(call_log, boot_sec=0.08, frame_sec=0.002)

    bench = run_render_benchmark(
        ep_dir,
        aspect="16x9",
        samples=16,
        res_scale=0.5,
        preview_stride=2,
        device="auto",
        cache_dir=tmp_path / "cache",
        out_json=out_json,
        blender_cmd_runner=runner,
    )

    assert out_json.exists()
    saved = json.loads(out_json.read_text(encoding="utf-8"))
    for key in ("cold_per_shot", "scene_batched", "cache_hit", "preview"):
        assert key in saved

    cold = bench["cold_per_shot"]
    batched = bench["scene_batched"]
    cached = bench["cache_hit"]
    preview = bench["preview"]

    assert cold["blender_invocations"] == 2
    assert batched["blender_invocations"] == 1
    assert batched["wall_sec"] < cold["wall_sec"]
    assert cached["blender_invocations"] == 0
    assert cached["cache_hit"] is True
    assert preview["render_mode"] == "preview"
    assert preview["frame_stride"] == 2
    assert bench["speedup_batched_vs_cold"] > 1.0

    required_keys = {
        "wall_sec",
        "blender_boot_sec",
        "render_sec",
        "encode_sec",
        "sec_per_frame",
        "sec_per_output_min",
        "cache_hit",
        "peak_rss_mb",
    }
    assert required_keys.issubset(set(cold.keys()))
    assert required_keys.issubset(set(batched.keys()))
    assert required_keys.issubset(set(cached.keys()))
    assert required_keys.issubset(set(preview.keys()))

    out_mp4s = sorted((ep_dir / "output").glob("*.mp4"))
    assert len(out_mp4s) >= 2
    for mp4 in out_mp4s:
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=r_frame_rate,avg_frame_rate,pix_fmt,codec_name",
                "-of",
                "json",
                str(mp4),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        stream = json.loads(probe.stdout)["streams"][0]
        assert stream["r_frame_rate"] == "24/1"
        assert stream["avg_frame_rate"] == "24/1"
        assert stream["pix_fmt"] == "yuv420p"
        assert stream["codec_name"] == "h264"

    batch_log: list[dict[str, Any]] = []
    batch_runner = _make_fake_blender_runner(batch_log, boot_sec=0.05, frame_sec=0.002)
    cache2 = tmp_path / "cache_direct"
    ep_dir2 = _create_min_episode(tmp_path / "ep2_root", multi_scene=False)

    res1 = render_episode_batched(
        ep_dir2,
        cache_dir=cache2,
        force=False,
        blender_cmd_runner=batch_runner,
    )
    assert len(batch_log) == 1
    assert res1["blender_invocations"] == 1
    assert res1["cache_hits"] == 0

    batch_log.clear()
    res2 = render_episode_batched(
        ep_dir2,
        cache_dir=cache2,
        force=False,
        blender_cmd_runner=batch_runner,
    )
    assert len(batch_log) == 0
    assert res2["blender_invocations"] == 0
    assert res2["cache_hits"] == 2
