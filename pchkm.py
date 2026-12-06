#!/usr/bin/env python3
"""PCHKM unified CLI (Phase 1: slice, render, check).

Usage examples:
  python3 pchkm.py slice-diorama <src_jpg> <out_png> [--erode 2]
  python3 pchkm.py slice-kit <src_jpg> <out_dir> --names a b c d
  python3 pchkm.py decompose-char <turnaround> <out_parts_dir> <anchors_json> --name bayu
  python3 pchkm.py render <story> <ep> --shot <shot_id> [--aspect 16x9|9x16] [--stills-only]
  python3 pchkm.py check-repo
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent


def cmd_check_repo(_args: argparse.Namespace) -> int:
    """Verify RULES.md repo invariants: 0 em dashes, valid YAML/JSON, locked style SHA-256."""
    em_hits: list[str] = []
    for p in sorted(REPO_ROOT.rglob("*")):
        if ".git" in p.parts or ".cache" in p.parts or "__pycache__" in p.parts or p.is_dir():
            continue
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".wav", ".mp3", ".blend"}:
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for idx, line in enumerate(txt.splitlines(), 1):
            if "\u2014" in line:
                em_hits.append(f"{p.relative_to(REPO_ROOT)}:{idx}")

    lock_path = REPO_ROOT / "assets/style_refs/style_lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    ref_info = lock["reference_image"]
    ref_path = REPO_ROOT / ref_info["path"]
    actual_sha = hashlib.sha256(ref_path.read_bytes()).hexdigest()
    sha_ok = actual_sha == ref_info["sha256"]

    yaml_files = sorted(REPO_ROOT.rglob("*.yaml"))
    yaml_errors: list[str] = []
    for yf in yaml_files:
        try:
            data = yaml.safe_load(yf.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not data:
                yaml_errors.append(f"{yf.relative_to(REPO_ROOT)}: empty or non-mapping")
        except Exception as exc:
            yaml_errors.append(f"{yf.relative_to(REPO_ROOT)}: {exc}")

    report = {
        "em_dash_hits": em_hits,
        "style_lock_sha256_ok": sha_ok,
        "yaml_checked": len(yaml_files),
        "yaml_errors": yaml_errors,
        "pass": (len(em_hits) == 0 and sha_ok and len(yaml_errors) == 0),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["pass"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(prog="pchkm.py", description="PCHKM Papercraft Horror Pipeline CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sd = sub.add_parser("slice-diorama", help="Anti-halo #FFFFFF cutout for a single diorama layer")
    p_sd.add_argument("src", type=pathlib.Path)
    p_sd.add_argument("out", type=pathlib.Path)
    p_sd.add_argument("--erode", type=int, default=2)

    p_sk = sub.add_parser("slice-kit", help="Slice a 2x2 #FFFFFF modular foliage/prop sheet")
    p_sk.add_argument("src", type=pathlib.Path)
    p_sk.add_argument("out_dir", type=pathlib.Path)
    p_sk.add_argument("--names", nargs=4, required=True)
    p_sk.add_argument("--erode", type=int, default=2)

    p_dc = sub.add_parser("decompose-char", help="Decompose standing turnaround character into articulated rig parts")
    p_dc.add_argument("turnaround", type=pathlib.Path)
    p_dc.add_argument("out_parts_dir", type=pathlib.Path)
    p_dc.add_argument("anchors_out", type=pathlib.Path)
    p_dc.add_argument("--name", default="bayu")
    p_dc.add_argument("--height", type=float, default=1.72)
    p_dc.add_argument("--flashlight-hand", choices=["left", "right", "none"], default="left")
    p_dc.add_argument("--qa-dir", type=pathlib.Path, default=None)

    p_rd = sub.add_parser("render", help="Render shot via Blender 24 FPS Hybrid engine with SHA-256 cache")
    p_rd.add_argument("story", help="Story slug under stories/")
    p_rd.add_argument("ep", help="Episode folder name (e.g. ep01)")
    p_rd.add_argument("--shot", required=True)
    p_rd.add_argument("--aspect", choices=["16x9", "9x16"], default="16x9")
    p_rd.add_argument("--samples", type=int, default=20)
    p_rd.add_argument("--scale", type=float, default=0.5)
    p_rd.add_argument("--stills-only", action="store_true")
    p_rd.add_argument("--overview", type=pathlib.Path, default=None)
    p_rd.add_argument("--force", action="store_true")
    p_rd.add_argument("--fast-cpu", action="store_true")

    sub.add_parser("check-repo", help="Validate repo rules (0 em dash, YAML syntax, style_lock SHA-256)")

    args = parser.parse_args()
    if args.cmd == "check-repo":
        return cmd_check_repo(args)
    if args.cmd == "slice-diorama":
        from pipeline.asset_slicer import cutout_diorama_layer
        print(json.dumps(cutout_diorama_layer(args.src, args.out, erode_px=args.erode), indent=2))
        return 0
    if args.cmd == "slice-kit":
        from pipeline.asset_slicer import slice_grid_2x2
        print(json.dumps(slice_grid_2x2(args.src, args.out_dir, names=args.names, erode_px=args.erode), indent=2))
        return 0
    if args.cmd == "decompose-char":
        from pipeline.asset_slicer import decompose_turnaround_character
        res = decompose_turnaround_character(
            args.turnaround,
            args.out_parts_dir,
            args.anchors_out,
            char_name=args.name,
            height_m=args.height,
            flashlight_hand=args.flashlight_hand,
            qa_dir=args.qa_dir,
        )
        print(json.dumps({"character": res["character"], "parts": len(res["parts"]), "anchors": str(args.anchors_out)}, indent=2))
        return 0
    if args.cmd == "render":
        from engine.render_shot import render_shot
        ep_dir = (REPO_ROOT / "stories" / args.story / "episodes" / args.ep).resolve()
        res = render_shot(
            ep_dir,
            shot_id=args.shot,
            aspect=args.aspect,
            samples=args.samples,
            res_scale=args.scale,
            stills_only=args.stills_only,
            overview_out=args.overview.resolve() if args.overview else None,
            force=args.force,
            fast_cpu_mode=args.fast_cpu,
        )
        print(json.dumps(res, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
