"""2-step modular prompt generator (Master Turnaround -> 2 Parts Sheets + 6-layer Overscan Diorama).

Generates ready-to-use image prompts grounded in RULES.md Sections 1.3 & 2.2:
- Diorama layers Z0..Z5 with Javanese culture lock, full-bleed anti-frame, and 16:9 horizontal overscan.
- Character Step A: Full-body Master Turnaround (front 3/4, side profile, back 3/4) on #FFFFFF.
- Character Step B: 2 spacious neutral-pose Parts Sheets anchored to the Turnaround
  (Sheet A: head + expressions + full-shoulder torso with hip-covering hem + straight left/right arms;
   Sheet B: pelvis + separate left/right thighs, calves, and feet) + on-demand prop/closeup prompts.
"""

from __future__ import annotations

import pathlib
from typing import Any

import yaml

from .common import Episode

DEFAULT_STYLE_DIORAMA = (
    "Dark semi-realistic digital painting fused with tactile 3D layered papercraft cardstock diorama, "
    "dense richly layered matte painted heavy cardstock scenery with scalloped layered paper clouds and "
    "crisp cut-paper edges, muted desaturated nocturnal charcoal-slate and olive-moss palette backlit "
    "by pale misty amber horizon glow, soft physical paper cast shadows, cinematic fog. Rural Central "
    "Java, Indonesia; authentic Javanese architecture, kijing stone graves, and kamboja foliage. "
    "Full-bleed edge-to-edge scene viewed from inside the world, wide horizontal 16:9 overscan, "
    "no outer frame, no border, no wooden frame, no puppet rods, no sticks, no readable text."
)

DEFAULT_STYLE_PARTS = (
    "Dark semi-realistic digital painting with matte painted cardstock paper texture matching the "
    "locked reference palette, realistic serious Indonesian adult human proportions and facial anatomy "
    "(not cute cartoon, not dot eyes, not wayang silhouette), crisp cut-paper silhouette edges, smoothly "
    "rounded overlapping joint ends (rounded neck, full natural shoulders, elbow, wrist, hip, knee, and "
    "ankle caps so joints never leave gaps or look pasted when bent), flat even studio lighting with "
    "zero cast shadow onto the backdrop. Isolated cleanly on a pure solid flat white background "
    "(#FFFFFF) with wide generous empty spacing between separate parts, zero overlap, no rods, no "
    "sticks, no labels, no text."
)

DEFAULT_NEGATIVE = (
    "cute cartoon, chibi, anime, dot eyes, button eyes, wayang kulit silhouette, sharp pointy wayang "
    "nose, wooden puppet rods, tuding, sticks, strings, wooden diorama box frame, outer border, "
    "shadowbox frame, glossy 3D plastic, European gothic graveyard, Western architecture, readable "
    "text, watermark, gore."
)

PROP_NEGATIVE_EXTRA = (
    "flat 2D vector UI, clean digital smartphone mockup graphics, glossy clip-art, cartoon sticker, "
    "neon wireframe, stock vector icon."
)


def build_character_prompts(ep: Episode) -> list[dict[str, str]]:
    """Generate Step A (Turnaround) + Step B (Sheet A Upper & Sheet B Lower) prompts per character."""
    style_parts = str(ep.story.get("style_block_parts") or DEFAULT_STYLE_PARTS).strip()
    neg = str(ep.story.get("negative_block") or DEFAULT_NEGATIVE).strip()
    ref = str(ep.story.get("style_reference", "assets/style_refs/ref_graveyard_couple.jpg"))
    out: list[dict[str, str]] = []

    for ch in ep.story.get("characters") or []:
        name = str(ch.get("name", "char"))
        desc = str(ch.get("character_block", "")).strip()
        if not desc:
            continue

        out.append({
            "id": f"{name}_stepA_turnaround",
            "anchor_images": ref,
            "aspect": "16:9",
            "prompt": (
                f"Character turnaround reference sheet of ONE figure: {desc}. Show THREE full-body views "
                f"standing side by side at identical height on a pure solid flat white background (#FFFFFF): "
                f"(1) Front three-quarter view facing slightly right, (2) Side profile view, (3) Back three-quarter view. "
                f"Neutral relaxed standing posture with BOTH arms hanging naturally and clearly visible at sides. "
                f"{style_parts} --no {neg}"
            ),
        })

        out.append({
            "id": f"{name}_stepB_sheetA_upper",
            "anchor_images": f"{ref}, {ch.get('turnaround', f'characters/{name}/turnaround.png')}",
            "aspect": "16:9",
            "prompt": (
                f"Modular 2D papercraft puppet UPPER BODY parts sheet matching the attached character turnaround "
                f"exactly ({desc}). Pure solid flat white background (#FFFFFF) with wide generous empty white spacing "
                f"and ZERO overlap between pieces. Top row: (1) head neutral expression with rounded neck base, "
                f"(2) head tense alarmed expression, (3) full torso with broad natural shoulders and untucked shirt "
                f"hem covering hips. Bottom row: FOUR STRAIGHT UNBENT vertical arm segments (NOT pre-bent L-shape): "
                f"(4) left upper arm with rounded shoulder cap, (5) left forearm + hand, (6) right upper arm with "
                f"rounded shoulder cap, (7) right forearm + hand. {style_parts} --no {neg}"
            ),
        })

        out.append({
            "id": f"{name}_stepB_sheetB_lower",
            "anchor_images": f"{ref}, {ch.get('turnaround', f'characters/{name}/turnaround.png')}",
            "aspect": "16:9",
            "prompt": (
                f"Modular 2D papercraft puppet LOWER BODY parts sheet matching the attached character turnaround "
                f"exactly ({desc}). Pure solid flat white background (#FFFFFF) with wide generous empty white spacing "
                f"and ZERO overlap. Top row: (1) trouser pelvis/hip block with rounded upper & hip edges, (2) left "
                f"thigh with rounded hip/knee caps, (3) right thigh with rounded hip/knee caps. Bottom row: (4) left "
                f"calf/shin with rounded knee/ankle caps, (5) right calf/shin, (6) left boot/foot, (7) right boot/foot. "
                f"NEVER merge both legs into one rigid piece. {style_parts} --no {neg}"
            ),
        })

    return out


def build_diorama_prompts(ep: Episode, location_desc: str) -> list[dict[str, str]]:
    """Generate dense 6-layer Z0..Z5 diorama prompts with 16:9 horizontal overscan & culture lock."""
    style_bg = str(ep.story.get("style_block") or DEFAULT_STYLE_DIORAMA).strip()
    neg = str(ep.story.get("negative_block") or DEFAULT_NEGATIVE).strip()
    ref = str(ep.story.get("style_reference", "assets/style_refs/ref_graveyard_couple.jpg"))

    layers = [
        ("z0_sky_clouds", "Empty nocturnal sky with multi-tiered curved scalloped heavy cardstock clouds backlit from lower center by pale misty amber horizon glow, NO trees, NO people.", False),
        ("z1_horizon_hills", f"Continuous horizontal silhouette band along bottom 55% showing rolling misty Javanese hills and dense tropical trees/bamboo behind {location_desc}, pure solid #FFFFFF sky above, NO people.", True),
        ("z2_mid_back", f"Wide rural Central Java far midground strip ({location_desc}) with mossy stone walls, distant structures/kijing graves, and framing kamboja trees spanning full width on pure solid #FFFFFF background, NO people.", True),
        ("z3_mid_main", f"Main architectural centerpiece of {location_desc} (eye-level straight-on theatrical diorama layer) with open center sightline on pure solid #FFFFFF background, NO people.", True),
        ("z4_ground", f"Top-angled dark nocturnal ground path texture for {location_desc} with damp soil, fallen leaves, and dense papercraft wild grass flanking left and right edges, NO people.", False),
        ("z5_foreground_kit", f"2x2 grid modular foreground cutout sheet on pure solid #FFFFFF background with wide spacing: TL overhanging left branch, TR overhanging right branch with aerial roots, BL dense low fern/grass foot cover, BR corner stone/shrub prop matching {location_desc}.", True),
    ]
    out = []
    for lid, desc, is_white_cut in layers:
        white_hint = " Isolated cleanly on PURE SOLID FLAT WHITE BACKGROUND (#FFFFFF), zero cast shadow onto white." if is_white_cut else ""
        out.append({
            "id": lid,
            "anchor_images": ref,
            "aspect": "16:9",
            "prompt": f"{desc}{white_hint} {style_bg} --no {neg}",
        })
    return out


def build_prop_prompts(ep: Episode, props: list[dict[str, Any]] | None = None) -> list[dict[str, str]]:
    """Generate style-locked matte papercraft prop prompts with explicit metric scale hints (B04)."""
    style_parts = str(ep.story.get("style_block_parts") or DEFAULT_STYLE_PARTS).strip()
    neg = f"{str(ep.story.get('negative_block') or DEFAULT_NEGATIVE).strip()}, {PROP_NEGATIVE_EXTRA}"
    ref = str(ep.story.get("style_reference", "assets/style_refs/ref_graveyard_couple.jpg"))

    items: list[dict[str, Any]] = list(props) if props is not None else list(ep.story.get("props") or [])
    if not items:
        bpath = ep.dir / "blocking.yaml"
        if bpath.exists():
            blocking = yaml.safe_load(bpath.read_text(encoding="utf-8")) or {}
            seen: set[str] = set()
            for sc in (blocking.get("scenes") or {}).values():
                if not isinstance(sc, dict):
                    continue
                for lyr in sc.get("layers") or []:
                    if not isinstance(lyr, dict):
                        continue
                    lid = str(lyr.get("id", ""))
                    if (lid.startswith("prop_") or lyr.get("category") == "prop") and lid not in seen:
                        seen.add(lid)
                        items.append(lyr)

    out: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        pid = str(item.get("id") or item.get("name") or "prop")
        label = str(item.get("description") or item.get("desc") or pid.replace("prop_", "").replace("_", " ")).strip()
        w_m = item.get("width_m")
        h_m = item.get("height_m")
        if w_m and h_m:
            size_hint = (
                f"Realistic metric hand/tabletop scale ({float(w_m) * 100.0:.0f}cm wide x "
                f"{float(h_m) * 100.0:.0f}cm tall), never oversized."
            )
        else:
            size_hint = "Realistic metric hand/tabletop scale proportional to an Indonesian adult hand, never oversized."

        out.append({
            "id": f"prop_{pid.removeprefix('prop_')}",
            "anchor_images": ref,
            "aspect": str(item.get("aspect", "1:1")),
            "prompt": (
                f"Single isolated horror prop asset in dark painted matte cardstock papercraft matching "
                f"the attached style reference exactly: {label}. {size_hint} "
                f"Hand-painted textured dark wood/ceramic/paper grain with weathered atmospheric shading, "
                f"NOT a flat vector UI graphic or glossy stock icon. Isolated cleanly on pure solid flat "
                f"white background (#FFFFFF) with wide spacing and crisp cut-paper edges. "
                f"{style_parts} --no {neg}"
            ),
        })
    return out


def build_multistage_diorama_prompts(
    ep: Episode,
    blocking_path: pathlib.Path | None = None,
    fallback_location: str = "rural Central Java mossy stone graveyard at night",
) -> list[dict[str, str]]:
    """Generate 6-layer Z0..Z5 diorama prompts per stage defined in blocking.yaml (B01)."""
    bpath = blocking_path or (ep.dir / "blocking.yaml")
    scenes: dict[str, Any] = {}
    if bpath.exists():
        loaded = yaml.safe_load(bpath.read_text(encoding="utf-8")) or {}
        if isinstance(loaded, dict) and isinstance(loaded.get("scenes"), dict):
            scenes = loaded["scenes"]

    if not scenes:
        items = build_diorama_prompts(ep, fallback_location)
        for item in items:
            item["scene_id"] = "default"
        return items

    out: list[dict[str, str]] = []
    for scene_id, sc_cfg in scenes.items():
        if not isinstance(sc_cfg, dict):
            continue
        loc_desc = str(
            sc_cfg.get("location_desc") or sc_cfg.get("description") or str(scene_id).replace("_", " ")
        ).strip()
        role = str(sc_cfg.get("stage_role") or sc_cfg.get("camera_side") or "").lower()
        if "reverse" in role or "ots" in role or "reverse" in str(scene_id).lower():
            loc_desc += (
                ". Viewed as a dedicated reverse / over-the-shoulder backdrop stage facing the opposite sightline "
                "cleanly head-on (zero forced 2.5D card orbit)"
            )
        for item in build_diorama_prompts(ep, loc_desc):
            staged = dict(item)
            staged["scene_id"] = str(scene_id)
            staged["id"] = f"{scene_id}_{item['id']}"
            out.append(staged)
    return out


def export_episode_prompts(
    ep: Episode,
    location_desc: str,
    out_md: pathlib.Path | None = None,
    from_blocking: bool = False,
) -> dict[str, Any]:
    """Generate and optionally save all modular prompts for an episode to Markdown."""
    chars = build_character_prompts(ep)
    bpath = ep.dir / "blocking.yaml"
    scene_count = 1
    use_multi = bool(from_blocking)
    if bpath.exists():
        bdata = yaml.safe_load(bpath.read_text(encoding="utf-8")) or {}
        if isinstance(bdata, dict) and isinstance(bdata.get("scenes"), dict) and bdata["scenes"]:
            scene_count = len(bdata["scenes"])
            if scene_count >= 2:
                use_multi = True

    if use_multi:
        diorama = build_multistage_diorama_prompts(ep, fallback_location=location_desc)
        stage_count = len({d.get("scene_id", "default") for d in diorama}) or scene_count
    else:
        diorama = build_diorama_prompts(ep, location_desc)
        stage_count = 1

    props = build_prop_prompts(ep)
    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        lines = [f"# Modular Prompts: {ep.story.get('title', ep.slug)} ({ep.ep_name})\n"]
        lines.append("## 1. Karakter (Alur 2 Langkah: Master Turnaround -> 2 Parts Sheet)\n")
        for item in chars:
            lines.append(f"### `{item['id']}` ({item['aspect']})\n- Anchor: `{item['anchor_images']}`\n```\n{item['prompt']}\n```\n")
        lines.append("## 2. Diorama Padat 6 Lapis (Z0 sampai Z5, Overscan 16:9)\n")
        for item in diorama:
            lines.append(f"### `{item['id']}` ({item['aspect']})\n- Anchor: `{item['anchor_images']}`\n```\n{item['prompt']}\n```\n")
        if props:
            lines.append("## 3. Properti Khusus (Style-Locked Matte Cardstock Cutout)\n")
            for item in props:
                lines.append(f"### `{item['id']}` ({item['aspect']})\n- Anchor: `{item['anchor_images']}`\n```\n{item['prompt']}\n```\n")
        out_md.write_text("\n".join(lines), encoding="utf-8")
    return {
        "character_prompts": len(chars),
        "diorama_prompts": len(diorama),
        "stage_count": stage_count,
        "prop_prompts": len(props),
        "out_md": str(out_md) if out_md else None,
    }
