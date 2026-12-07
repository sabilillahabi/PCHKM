#!/usr/bin/env python3
"""PCHKM unified production CLI (Phase 1 + Phase 2 complete).

Commands:
  check-repo      Validate repo invariants (0 em dashes, YAML syntax, locked style SHA-256)
  check           Run story de-slop + channel voice lock + sound + YouTube packaging checks
  check-continuity Validate A09 continuity manifest, B03 action sync, and B04 prop scale/sockets
  prompts         Export 2-step character prompts (Turnaround -> Sheet A/B) + 6-layer diorama prompts
  tts             Synthesize expressive Gemini 3.8 Flash TTS (Varo/Aoede/cast)
  verify-tts      Verify TTS WAV or final mix integrity against approved script (A07)
  repace          Pitch-preserving tempo adjustment (<= 1.25) toward ~115 wpm + tts.locked
  slice-diorama   Anti-halo #FFFFFF cutout for a single diorama layer
  slice-kit       Slice a 2x2 #FFFFFF modular foliage/prop sheet
  decompose-char  Decompose standing turnaround into 13 articulated rig parts + QA overlays
  render          Render shot via Blender 24 FPS Hybrid engine with SHA-256 shot cache + overscan guard
  bench           Run B05 render performance benchmark matrix (cold vs scene-batched vs cache vs preview)
  sound           Build -14 LUFS master audio stem mix with silent beats & causal SFX
  mux             Concatenate shots + audio + clean SRT + watermark into CFR 24 fps MP4
  covers          Generate 16:9 hook thumbnail and/or minimal 9:16 part cover
  review          Run Three-Layer QC gate (Technical/Creative/Market) & mute contact sheet
  release-check   Enforce blocking Technical + Creative hash-bound release gate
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

    sub.add_parser("check-repo", help="Validate repo rules (0 em dash, YAML syntax, style_lock SHA-256)")

    p_chk = sub.add_parser("check", help="Check story de-slop, voice locks, sound contract, and YouTube packaging")
    p_chk.add_argument("story")
    p_chk.add_argument("ep")

    p_cc = sub.add_parser("check-continuity", help="Validate A09 continuity manifest, B03 action sync, and B04 props/sockets")
    p_cc.add_argument("story")
    p_cc.add_argument("ep")
    p_cc.add_argument("--blocking", type=pathlib.Path, default=None)
    p_cc.add_argument("--rig-anim", type=pathlib.Path, default=None)
    p_cc.add_argument("--require-assets", action="store_true")

    p_pr = sub.add_parser("prompts", help="Generate 2-step character + 6-layer diorama prompts")
    p_pr.add_argument("story")
    p_pr.add_argument("ep")
    p_pr.add_argument("--location", default="rural Central Java mossy stone graveyard at night")
    p_pr.add_argument("--out", type=pathlib.Path, default=None)
    p_pr.add_argument("--from-blocking", action="store_true", help="Generate diorama prompts per stage in blocking.yaml")

    p_tts = sub.add_parser("tts", help="Synthesize Gemini 3.8 Flash Expressive TTS")
    p_tts.add_argument("story")
    p_tts.add_argument("ep")
    p_tts.add_argument("--beats", default=None, help="Comma-separated beat IDs")
    p_tts.add_argument("--plan", action="store_true")
    p_tts.add_argument("--force", action="store_true")

    p_rep = sub.add_parser("repace", help="Repace TTS audio toward ~115 wpm (max tempo 1.25)")
    p_rep.add_argument("story")
    p_rep.add_argument("ep")
    p_rep.add_argument("--tempo", type=float, default=1.2)
    p_rep.add_argument("--max-gap", type=float, default=0.8)
    p_rep.add_argument("--beats", default=None)
    p_rep.add_argument("--sample", default=None)
    p_rep.add_argument("--verify-tts", action="store_true", default=True, help="A07 Whisper integrity gate (wajib aktif sebelum tts.locked)")

    p_vt = sub.add_parser("verify-tts", help="Verify TTS WAV or final mix integrity against approved script (A07)")
    p_vt.add_argument("story")
    p_vt.add_argument("ep")
    p_vt.add_argument("--beats", default=None)
    p_vt.add_argument("--mix", type=pathlib.Path, default=None)
    p_vt.add_argument("--mode", choices=["shorts", "long"], default="shorts")
    p_vt.add_argument("--part", type=int, default=None)

    p_sd = sub.add_parser("slice-diorama", help="Anti-halo #FFFFFF cutout for a single diorama layer")
    p_sd.add_argument("src", type=pathlib.Path)
    p_sd.add_argument("out", type=pathlib.Path)
    p_sd.add_argument("--erode", type=int, default=2)

    p_sk = sub.add_parser("slice-kit", help="Slice a 2x2 #FFFFFF modular foliage/prop sheet")
    p_sk.add_argument("src", type=pathlib.Path)
    p_sk.add_argument("out_dir", type=pathlib.Path)
    p_sk.add_argument("--names", nargs=4, required=True)
    p_sk.add_argument("--erode", type=int, default=2)

    p_dc = sub.add_parser("decompose-char", help="Decompose standing turnaround into articulated rig parts")
    p_dc.add_argument("turnaround", type=pathlib.Path)
    p_dc.add_argument("out_parts_dir", type=pathlib.Path)
    p_dc.add_argument("anchors_out", type=pathlib.Path)
    p_dc.add_argument("--name", default="bayu")
    p_dc.add_argument("--height", type=float, default=1.72)
    p_dc.add_argument("--flashlight-hand", choices=["left", "right", "none"], default="left")
    p_dc.add_argument("--qa-dir", type=pathlib.Path, default=None)

    p_rd = sub.add_parser("render", help="Render shot via Blender 24 FPS Hybrid engine with SHA-256 cache")
    p_rd.add_argument("story")
    p_rd.add_argument("ep")
    p_rd.add_argument("--shot", required=True)
    p_rd.add_argument("--aspect", choices=["16x9", "9x16"], default="16x9")
    p_rd.add_argument("--samples", type=int, default=20)
    p_rd.add_argument("--scale", type=float, default=0.5)
    p_rd.add_argument("--stills-only", action="store_true")
    p_rd.add_argument("--overview", type=pathlib.Path, default=None)
    p_rd.add_argument("--force", action="store_true")
    p_rd.add_argument("--fast-cpu", action="store_true")
    p_rd.add_argument("--mode", choices=["final", "preview"], default="final")
    p_rd.add_argument("--stride", type=int, default=1)
    p_rd.add_argument("--device", choices=["auto", "cpu", "gpu", "optix", "cuda"], default="auto")
    p_rd.add_argument("--color-mode", choices=["RGB", "RGBA"], default="RGB")
    p_rd.add_argument("--telemetry-out", type=pathlib.Path, default=None)

    p_bn = sub.add_parser("bench", help="Benchmark cold per-shot vs scene-batched vs cache hit vs preview (B05)")
    p_bn.add_argument("story")
    p_bn.add_argument("ep")
    p_bn.add_argument("--aspect", choices=["16x9", "9x16"], default="16x9")
    p_bn.add_argument("--samples", type=int, default=20)
    p_bn.add_argument("--scale", type=float, default=0.5)
    p_bn.add_argument("--preview-stride", type=int, default=2)
    p_bn.add_argument("--device", choices=["auto", "cpu", "gpu", "optix", "cuda"], default="auto")
    p_bn.add_argument("--out-json", type=pathlib.Path, default=None)

    p_snd = sub.add_parser("sound", help="Mix episode master audio WAV (-14 LUFS, silent cuts, SFX)")
    p_snd.add_argument("story")
    p_snd.add_argument("ep")
    p_snd.add_argument("--mode", choices=["shorts", "long"], default="shorts")
    p_snd.add_argument("--part", type=int, default=None)

    p_mux = sub.add_parser("mux", help="Mux shot clips + master audio + clean SRT + watermark to CFR 24 MP4")
    p_mux.add_argument("story")
    p_mux.add_argument("ep")
    p_mux.add_argument("--shots", nargs="+", type=pathlib.Path, required=True)
    p_mux.add_argument("--audio", type=pathlib.Path, required=True)
    p_mux.add_argument("--out", type=pathlib.Path, required=True)
    p_mux.add_argument("--aspect", choices=["16x9", "9x16"], default="9x16")
    p_mux.add_argument("--srt", type=pathlib.Path, default=None)
    p_mux.add_argument("--allow-av-drift", action="store_true", help="Disable strict AV duration & reuse guard")
    p_mux.add_argument("--callbacks", type=int, nargs="*", default=None, help="Logged callback clip indices")

    p_cov = sub.add_parser("covers", help="Build 16:9 thumbnail and/or minimal 9:16 part cover")
    p_cov.add_argument("--still", type=pathlib.Path, required=True)
    p_cov.add_argument("--out", type=pathlib.Path, required=True)
    p_cov.add_argument("--kind", choices=["thumb16", "cover9"], required=True)
    p_cov.add_argument("--text", required=True, help="Hook text (thumb16) or Episode title (cover9)")
    p_cov.add_argument("--part-label", default="PART 1")

    for sub_name, help_msg in (
        ("review", "Run Three-Layer QC gate & mute contact sheet"),
        ("release-check", "Enforce full Technical + Creative hash-bound release gate"),
    ):
        p_rev = sub.add_parser(sub_name, help=help_msg)
        p_rev.add_argument("story")
        p_rev.add_argument("ep")
        p_rev.add_argument("--video", type=pathlib.Path, default=None)
        p_rev.add_argument("--audio", type=pathlib.Path, default=None)
        p_rev.add_argument("--subtitle", type=pathlib.Path, default=None)
        p_rev.add_argument("--subtitle-report", type=pathlib.Path, default=None)
        p_rev.add_argument("--creative-qc", type=pathlib.Path, default=None)
        p_rev.add_argument("--market-qc", type=pathlib.Path, default=None)
        p_rev.add_argument("--maker", default="agoy")
        p_rev.add_argument("--release-gate", action="store_true", help="Require full Technical + Creative PASS for exit 0")
        p_rev.add_argument("--check-freeze", action="store_true")
        p_rev.add_argument("--check-av-sync", action="store_true")
        p_rev.add_argument("--check-continuity", action="store_true")
        p_rev.add_argument("--out-json", type=pathlib.Path, default=None)
        p_rev.add_argument("--long", action="store_true", help="Review as 16:9 Long-form (disables 2:55 Short cap)")

    args = parser.parse_args()
    if args.cmd == "check-repo":
        return cmd_check_repo(args)

    if args.cmd == "check":
        from pipeline.common import load_episode
        from pipeline.review import review_episode
        ep = load_episode(args.story, args.ep)
        rep = review_episode(ep, video_mp4=None)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if rep["pass"] else 1

    if args.cmd == "check-continuity":
        from pipeline.common import load_episode
        from pipeline.continuity import validate_continuity_manifest
        ep = load_episode(args.story, args.ep)
        rep = validate_continuity_manifest(
            ep,
            blocking_path=args.blocking,
            rig_anim_path=args.rig_anim,
            require_assets=args.require_assets,
        )
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if rep["pass"] else 1

    if args.cmd == "prompts":
        from pipeline.common import load_episode
        from pipeline.prompts import export_episode_prompts
        ep = load_episode(args.story, args.ep)
        out_md = args.out or (ep.dir / "prompts_modular.md")
        print(json.dumps(export_episode_prompts(ep, args.location, out_md=out_md, from_blocking=args.from_blocking), indent=2))
        return 0

    if args.cmd == "tts":
        from pipeline.common import load_episode
        from pipeline.gemini_tts import synthesize_episode
        ep = load_episode(args.story, args.ep)
        bf = {x.strip() for x in args.beats.split(",") if x.strip()} if args.beats else None
        print(json.dumps(synthesize_episode(ep, beat_filter=bf, plan_only=args.plan, force=args.force), indent=2))
        return 0

    if args.cmd == "repace":
        from pipeline.common import load_episode
        from pipeline.repace import repace_episode
        ep = load_episode(args.story, args.ep)
        bf = {x.strip() for x in args.beats.split(",") if x.strip()} if args.beats else None
        print(json.dumps(repace_episode(
            ep,
            tempo=args.tempo,
            max_gap=args.max_gap,
            beat_filter=bf,
            sample_beat=args.sample,
            verify_integrity=True,
        ), indent=2))
        return 0

    if args.cmd == "verify-tts":
        from pipeline.common import load_episode
        from pipeline.whisper_sync import validate_episode_tts_integrity, validate_mix_against_script
        ep = load_episode(args.story, args.ep)
        if args.mix is not None:
            res = validate_mix_against_script(ep, args.mix, mode=args.mode, part_num=args.part)
        else:
            bf = {x.strip() for x in args.beats.split(",") if x.strip()} if args.beats else None
            targets = [b for b in ep.beats if b.text.strip() and (bf is None or b.id in bf)]
            res = validate_episode_tts_integrity(ep, beats=targets)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["pass"] else 1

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
            args.turnaround, args.out_parts_dir, args.anchors_out,
            char_name=args.name, height_m=args.height,
            flashlight_hand=args.flashlight_hand, qa_dir=args.qa_dir,
        )
        print(json.dumps({"character": res["character"], "parts": len(res["parts"]), "anchors": str(args.anchors_out)}, indent=2))
        return 0

    if args.cmd == "render":
        from engine.render_shot import render_shot
        from pipeline.common import load_episode
        ep = load_episode(args.story, args.ep)
        res = render_shot(
            ep.dir.resolve(), shot_id=args.shot, aspect=args.aspect, samples=args.samples,
            res_scale=args.scale, stills_only=args.stills_only,
            overview_out=args.overview.resolve() if args.overview else None,
            force=args.force, fast_cpu_mode=args.fast_cpu,
            frame_stride=args.stride, render_mode=args.mode,
            device=args.device, color_mode=args.color_mode,
            telemetry_out=args.telemetry_out.resolve() if args.telemetry_out else None,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "bench":
        from engine.render_shot import run_render_benchmark
        from pipeline.common import load_episode
        ep = load_episode(args.story, args.ep)
        res = run_render_benchmark(
            ep.dir.resolve(),
            aspect=args.aspect,
            samples=args.samples,
            res_scale=args.scale,
            preview_stride=args.preview_stride,
            device=args.device,
            out_json=args.out_json.resolve() if args.out_json else None,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "sound":
        from pipeline.common import load_episode
        from pipeline.sound import mix_episode_audio
        from pipeline.timeline import build_timeline, write_srt
        ep = load_episode(args.story, args.ep)
        segs = build_timeline(ep, mode=args.mode, part_num=args.part)
        suffix = f"_p{args.part}" if args.part else f"_{args.mode}"
        write_srt(segs, ep.output_dir / f"captions{suffix}.srt")
        res = mix_episode_audio(ep, segs, ep.output_dir / f"mix{suffix}.wav")
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "mux":
        from pipeline.common import load_episode
        from pipeline.mux import mux_final_video
        ep = load_episode(args.story, args.ep)
        callbacks = set(args.callbacks) if args.callbacks else None
        res = mux_final_video(
            ep,
            args.shots,
            args.audio,
            args.out,
            aspect=args.aspect,
            srt_path=args.srt,
            strict_av_sync=not args.allow_av_drift,
            allowed_callbacks=callbacks,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "covers":
        from pipeline.covers import build_part_cover_9x16, build_thumbnail_16x9
        if args.kind == "thumb16":
            res = build_thumbnail_16x9(args.still, args.out, hook_text=args.text)
        else:
            res = build_part_cover_9x16(args.still, args.out, title=args.text, part_label=args.part_label)
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd in {"review", "release-check"}:
        from pipeline.common import load_episode
        from pipeline.review import review_episode

        def _read_qc_file(p: pathlib.Path | None) -> dict | None:
            if p is None or not p.exists():
                return None
            loaded = yaml.safe_load(p.read_text(encoding="utf-8"))
            return loaded if isinstance(loaded, dict) else {"status": "INVALID"}

        is_release = (args.cmd == "release-check") or bool(args.release_gate)
        ep = load_episode(args.story, args.ep)
        creative_qc = _read_qc_file(args.creative_qc)
        market_qc = _read_qc_file(args.market_qc)
        rep = review_episode(
            ep,
            video_mp4=args.video,
            is_short=not args.long,
            audio_path=args.audio,
            subtitle_path=args.subtitle,
            creative_qc=creative_qc,
            market_qc=market_qc,
            maker=args.maker,
            check_av_sync=is_release or args.check_av_sync,
            check_freeze=is_release or args.check_freeze,
            subtitle_timing_report=args.subtitle_report,
            check_continuity=is_release or args.check_continuity,
            release_gate=is_release,
        )
        out_str = json.dumps(rep, indent=2, ensure_ascii=False)
        if args.out_json is not None:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(out_str + "\n", encoding="utf-8")
        print(out_str)
        if is_release:
            return 0 if rep["release_gate"]["ready_to_publish"] else 1
        return 0 if rep["qc"]["technical"]["status"] == "PASS" else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
