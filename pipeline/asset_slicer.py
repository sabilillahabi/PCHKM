"""Anti-halo #FFFFFF asset slicing, diorama cutout, and turnaround rig decomposition.

Supports three production workflows locked in RULES.md and docs/02-visual-papercraft.md:
1. cutout_diorama_layer(): Removes #FFFFFF backdrop via border flood-fill + alpha erosion
   + outer-pixel dark defringe so dark nocturnal scenes never exhibit white pixel halos.
2. slice_parts_sheet(): Extracts separated components from a 2x2 / grid / multi-piece
   #FFFFFF sheet (foreground foliage kits, Sheet A upper, Sheet B lower) with anti-halo.
3. decompose_turnaround_character(): Extracts a standing 3/4 view from a Master Turnaround,
   segments anatomically calibrated limbs with rounded overlapping joint caps (neck,
   shoulders, elbows, hips, knees, ankles), adds optional handheld flashlight prop and
   eye-blink / tense face variants, exports rig_anchors.json, and renders QA overlays.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def remove_white_bg_antihalo(
    bgr: np.ndarray,
    white_thresh: int = 236,
    sat_thresh: int = 34,
    erode_px: int = 2,
    defringe_px: int = 2,
    remove_interior_white_holes: bool = False,
    hole_white_thresh: int = 244,
    hole_min_area: int = 200,
) -> np.ndarray:
    """Convert BGR image on #FFFFFF background to clean BGRA with zero white halo.

    Uses 4-edge flood-fill so bright colors inside the subject (eyes, teeth, shirt highlights)
    are preserved unless `remove_interior_white_holes=True` (for archways / tree gaps).
    """
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    val = hsv[:, :, 2]
    sat = hsv[:, :, 1]
    is_bg_candidate = (val >= white_thresh) & (sat <= sat_thresh)

    # Flood-fill connected background candidates starting from all 4 image edges.
    bg_mask = np.zeros((h + 2, w + 2), dtype=np.uint8)
    work = is_bg_candidate.astype(np.uint8)
    seeds: list[tuple[int, int]] = []
    for x in range(w):
        if work[0, x]:
            seeds.append((x, 0))
        if work[h - 1, x]:
            seeds.append((x, h - 1))
    for y in range(h):
        if work[y, 0]:
            seeds.append((0, y))
        if work[y, w - 1]:
            seeds.append((w - 1, y))

    for sx, sy in seeds:
        if bg_mask[sy + 1, sx + 1] == 0 and work[sy, sx] == 1:
            cv2.floodFill(work, bg_mask, (sx, sy), 2, flags=4 | (255 << 8))

    bg = (bg_mask[1:-1, 1:-1] > 0)

    # Optionally clear pure white / bright-grey interior holes (such as gaps between branches, grass, or arm-torso).
    if remove_interior_white_holes:
        inner_white = ((val >= hole_white_thresh) & (sat <= 28) & (~bg)).astype(np.uint8)
        n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(inner_white, connectivity=4)
        for i in range(1, n_lbl):
            if stats[i, cv2.CC_STAT_AREA] >= hole_min_area:
                bg |= (lbls == i)

    fg_alpha = (~bg).astype(np.uint8) * 255

    # Erode silhouette by 1-2 px to eliminate anti-aliased white border fringes.
    if erode_px > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * erode_px + 1, 2 * erode_px + 1))
        fg_alpha = cv2.erode(fg_alpha, k, iterations=1)

    # Slight 0.6px anti-aliased feather on outer boundary so cut-paper edges stay crisp, not jagged.
    alpha_f = cv2.GaussianBlur(fg_alpha.astype(np.float32), (3, 3), 0.55)
    alpha_u8 = np.clip(np.rint(alpha_f), 0, 255).astype(np.uint8)
    alpha_u8[fg_alpha == 0] = 0

    # Defringe outer 1-2 px by replacing overly bright residual rim pixels with nearest interior color.
    out_bgr = bgr.copy()
    if defringe_px > 0:
        inner_k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * defringe_px + 1, 2 * defringe_px + 1))
        solid_inner = cv2.erode((alpha_u8 > 220).astype(np.uint8), inner_k, iterations=1)
        rim = (alpha_u8 > 0) & (solid_inner == 0)
        if np.any(rim) and np.any(solid_inner > 0):
            inpaint_mask = ((solid_inner == 0) & (alpha_u8 > 0)).astype(np.uint8) * 255
            filled = cv2.inpaint(out_bgr, inpaint_mask, inpaintRadius=defringe_px + 1, flags=cv2.INPAINT_TELEA)
            rim_luma = cv2.cvtColor(out_bgr, cv2.COLOR_BGR2GRAY)
            fill_luma = cv2.cvtColor(filled, cv2.COLOR_BGR2GRAY)
            bright_halo = rim & (rim_luma > fill_luma + 8)
            out_bgr[bright_halo] = (0.20 * out_bgr[bright_halo] + 0.80 * filled[bright_halo]).astype(np.uint8)

    bgra = np.dstack([out_bgr, alpha_u8])
    return bgra


def save_bgra_png(bgra: np.ndarray, out_path: pathlib.Path, crop_tight: bool = False, pad: int = 4) -> tuple[int, int]:
    """Save BGRA numpy array as RGBA PNG, optionally tightly cropped to alpha bbox."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if crop_tight:
        ys, xs = np.where(bgra[:, :, 3] > 8)
        if len(xs) > 0:
            h, w = bgra.shape[:2]
            x0 = max(0, int(xs.min()) - pad)
            y0 = max(0, int(ys.min()) - pad)
            x1 = min(w, int(xs.max()) + pad + 1)
            y1 = min(h, int(ys.max()) + pad + 1)
            bgra = bgra[y0:y1, x0:x1]
    rgba = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGBA)
    im = Image.fromarray(rgba, mode="RGBA")
    im.save(out_path, optimize=True)
    return im.size


def cutout_diorama_layer(
    src_path: pathlib.Path,
    out_path: pathlib.Path,
    erode_px: int = 2,
    remove_interior_holes: bool = True,
    hole_min_area: int = 4,
    keep_full_canvas: bool = True,
    trim_bottom_white: bool = True,
) -> dict[str, Any]:
    """Convert a #FFFFFF diorama layer into a clean RGBA PNG."""
    bgr = cv2.imread(str(src_path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise FileNotFoundError(f"Could not read image: {src_path}")
    bgra = remove_white_bg_antihalo(
        bgr,
        white_thresh=226,
        sat_thresh=38,
        erode_px=erode_px,
        defringe_px=2,
        remove_interior_white_holes=remove_interior_holes,
        hole_white_thresh=208,
        hole_min_area=hole_min_area,
    )
    if trim_bottom_white and not keep_full_canvas:
        w, h = save_bgra_png(bgra, out_path, crop_tight=True, pad=4)
    else:
        w, h = save_bgra_png(bgra, out_path, crop_tight=False)
    return {"src": str(src_path), "out": str(out_path), "size": [w, h]}


def _drop_tiny_border_fragments(quad: np.ndarray, min_rel_area: float = 0.025) -> np.ndarray:
    """Remove stray corner fragments sliced from an adjacent quadrant."""
    out = quad.copy()
    fg = (out[:, :, 3] > 20).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if n_lbl <= 2:
        return out
    areas = [int(stats[i, cv2.CC_STAT_AREA]) for i in range(1, n_lbl)]
    max_area = max(areas)
    for i in range(1, n_lbl):
        if stats[i, cv2.CC_STAT_AREA] < max_area * min_rel_area:
            out[lbls == i, 3] = 0
    return out


def slice_grid_2x2(
    src_path: pathlib.Path,
    out_dir: pathlib.Path,
    names: list[str],
    erode_px: int = 2,
    remove_interior_holes: bool = True,
) -> list[dict[str, Any]]:
    """Slice a 2x2 #FFFFFF modular asset sheet (e.g., foreground foliage kit) into 4 clean PNGs."""
    assert len(names) == 4, "slice_grid_2x2 requires exactly 4 output names [TL, TR, BL, BR]"
    bgr = cv2.imread(str(src_path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise FileNotFoundError(f"Could not read sheet: {src_path}")
    bgra = remove_white_bg_antihalo(
        bgr,
        white_thresh=226,
        sat_thresh=38,
        erode_px=erode_px,
        defringe_px=2,
        remove_interior_white_holes=remove_interior_holes,
        hole_white_thresh=206,
        hole_min_area=4,
    )
    h, w = bgra.shape[:2]
    # Find clean split row & split col near center with minimal alpha.
    col_alpha = bgra[:, :, 3].sum(axis=0)
    row_alpha = bgra[:, :, 3].sum(axis=1)
    mid_x = int(w * 0.38 + np.argmin(col_alpha[int(w * 0.38) : int(w * 0.62)]))
    mid_y = int(h * 0.45 + np.argmin(row_alpha[int(h * 0.45) : int(h * 0.65)]))

    quads = [
        (names[0], bgra[0:mid_y, 0:mid_x]),
        (names[1], bgra[0:mid_y, mid_x:w]),
        (names[2], bgra[mid_y:h, 0:mid_x]),
        (names[3], bgra[mid_y:h, mid_x:w]),
    ]
    results = []
    for name, quad in quads:
        cleaned = _drop_tiny_border_fragments(quad, min_rel_area=0.025)
        out_path = out_dir / f"{name}.png"
        sw, sh = save_bgra_png(cleaned, out_path, crop_tight=True, pad=6)
        results.append({"name": name, "path": str(out_path), "size": [sw, sh]})
    return results


def _paint_rounded_cap(
    canvas_bgra: np.ndarray,
    center: tuple[float, float],
    radius_x: float,
    radius_y: float,
    sample_mask: np.ndarray,
    src_bgr: np.ndarray,
    angle_deg: float = 0.0,
    darken: float = 0.94,
) -> None:
    """Extend a limb/part end with a rounded cardstock cap painted from local garment/skin texture."""
    h, w = canvas_bgra.shape[:2]
    cap_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.ellipse(
        cap_mask,
        (int(round(center[0])), int(round(center[1]))),
        (max(2, int(round(radius_x))), max(2, int(round(radius_y)))),
        angle_deg,
        0,
        360,
        255,
        -1,
    )
    need_fill = (cap_mask > 0) & (canvas_bgra[:, :, 3] < 200)
    if not np.any(need_fill):
        return

    if np.any(sample_mask):
        med_color = np.median(src_bgr[sample_mask], axis=0) * darken
    else:
        valid = canvas_bgra[:, :, 3] > 200
        med_color = np.median(canvas_bgra[valid, :3], axis=0) * darken if np.any(valid) else np.array([50, 50, 50])

    rng = np.random.default_rng(int(center[0] * 31 + center[1] * 17))
    noise = rng.normal(0.0, 2.8, size=(h, w, 3))
    fill_bgr = np.clip(med_color.reshape(1, 1, 3) + noise, 0, 255).astype(np.uint8)

    eroded_cap = cv2.erode(cap_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=1)
    cap_rim = (cap_mask > 0) & (eroded_cap == 0) & (canvas_bgra[:, :, 3] < 200)

    canvas_bgra[need_fill, :3] = fill_bgr[need_fill]
    canvas_bgra[cap_rim, :3] = (fill_bgr[cap_rim] * 0.55).astype(np.uint8)
    canvas_bgra[need_fill, 3] = 255


def _build_flashlight_arm(
    arm_lower_bgra: np.ndarray,
    wrist_xy: tuple[float, float],
    hand_bottom_xy: tuple[float, float],
) -> tuple[np.ndarray, tuple[float, float]]:
    """Attach a dark matte papercraft metal flashlight held naturally by the character's hand.

    Returns (new_bgra, flashlight_tip_xy_in_new_image_coords).
    """
    h, w = arm_lower_bgra.shape[:2]
    pad_r = 120
    pad_b = 55
    pad_t = 35
    out = np.zeros((h + pad_t + pad_b, w + pad_r, 4), dtype=np.uint8)
    out[pad_t : pad_t + h, 0:w] = arm_lower_bgra

    gx = wrist_xy[0] + 4.0
    gy = wrist_xy[1] + (hand_bottom_xy[1] - wrist_xy[1]) * 0.48 + pad_t

    # Angle flashlight downward-right (+50 deg in image Y-down coords) at rest so when the
    # forearm bends forward-right (+52..+60 deg counter-clockwise in Blender), the beam aims
    # smoothly forward-horizontal into the graveyard gapura rather than straight up at the sky.
    angle = math.radians(50.0)
    dx, dy = math.cos(angle), math.sin(angle)
    nx, ny = -dy, dx

    def pt(along: float, perp: float) -> tuple[int, int]:
        return (int(round(gx + along * dx + perp * nx)), int(round(gy + along * dy + perp * ny)))

    body_pts = np.array(
        [
            pt(-24, -7.5),
            pt(36, -8.0),
            pt(48, -13.5),
            pt(60, -14.0),
            pt(60, 14.0),
            pt(48, 13.5),
            pt(36, 8.0),
            pt(-24, 7.5),
        ],
        dtype=np.int32,
    )

    flash_layer = np.zeros_like(out)
    cv2.fillPoly(flash_layer, [body_pts], (46, 44, 40, 255))
    top_hl = np.array([pt(-22, -6.5), pt(35, -7.0), pt(47, -11.5), pt(58, -12.0), pt(58, -6.0), pt(35, -2.5), pt(-22, -2.5)], dtype=np.int32)
    cv2.fillPoly(flash_layer, [top_hl], (82, 78, 72, 255))
    sw_pts = np.array([pt(14, -10.5), pt(22, -10.5), pt(22, -7.5), pt(14, -7.5)], dtype=np.int32)
    cv2.fillPoly(flash_layer, [sw_pts], (30, 30, 34, 255))
    lens_pts = np.array([pt(56, -11.5), pt(61, -11.5), pt(61, 11.5), pt(56, 11.5)], dtype=np.int32)
    cv2.fillPoly(flash_layer, [lens_pts], (182, 212, 228, 255))
    cv2.polylines(flash_layer, [body_pts], True, (18, 18, 20, 255), 2, cv2.LINE_AA)

    a_f = flash_layer[:, :, 3:4].astype(np.float32) / 255.0
    a_h = out[:, :, 3:4].astype(np.float32) / 255.0
    comp_rgb = flash_layer[:, :, :3].astype(np.float32) * a_f + out[:, :, :3].astype(np.float32) * (1.0 - a_f)
    comp_a = np.clip(a_f + a_h * (1.0 - a_f), 0.0, 1.0)
    out[:, :, :3] = np.clip(comp_rgb, 0, 255).astype(np.uint8)
    out[:, :, 3] = (comp_a[:, :, 0] * 255).astype(np.uint8)

    hand_region = arm_lower_bgra[max(0, int(wrist_xy[1])) :, :]
    skin_px = hand_region[hand_region[:, :, 3] > 200, :3]
    skin_col = tuple(int(c) for c in (np.median(skin_px, axis=0) if len(skin_px) else [85, 110, 145]))
    dark_skin = tuple(max(0, int(c * 0.58)) for c in skin_col)
    for idx, off_along in enumerate([-6, 1, 8, 15]):
        f_pts = np.array(
            [
                pt(off_along - 2.5, -8.5),
                pt(off_along + 2.8, -8.5),
                pt(off_along + 3.2, 6.5 if idx < 3 else 4.5),
                pt(off_along - 2.2, 6.5 if idx < 3 else 4.5),
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(out, [f_pts], (*skin_col, 255))
        cv2.polylines(out, [f_pts], True, (*dark_skin, 255), 1, cv2.LINE_AA)

    tip_xy = (gx + 62.0 * dx, gy + 62.0 * dy)
    return out, tip_xy


def _make_head_variants(head_bgra: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Generate clean eye-blink and tense-expression head variants calibrated on head+neck crop."""
    h, w = head_bgra.shape[:2]

    # Calibrated on Bayu's head+neck crop (head top ~y=0.02, eyes ~y=0.355, brows ~y=0.305).
    ey_y = int(h * 0.355)
    eye_l_x = int(w * 0.53)
    eye_r_x = int(w * 0.78)

    # Sample nearby upper-cheek skin color directly under the eyes.
    skin_patch = head_bgra[int(h * 0.42) : int(h * 0.49), int(w * 0.45) : int(w * 0.78)]
    valid = skin_patch[:, :, 3] > 200
    skin_med = np.median(skin_patch[valid, :3], axis=0) if np.any(valid) else np.array([92, 118, 148])
    lid_col = tuple(int(c * 0.90) for c in skin_med)
    lash_col = (24, 24, 28)

    # 1. Blink head: paint closed matte eyelids precisely over both eyes + crisp dark lash curve.
    blink = head_bgra.copy()
    for ex, rx in [(eye_l_x, max(7, int(w * 0.095))), (eye_r_x, max(6, int(w * 0.075)))]:
        ry = max(4, int(h * 0.032))
        cv2.ellipse(blink, (ex, ey_y), (rx, ry), 0, 0, 360, (*lid_col, 255), -1)
        cv2.ellipse(blink, (ex, ey_y + 1), (rx, max(2, ry // 2)), 0, 15, 165, (*lash_col, 255), 2, cv2.LINE_AA)

    # 2. Tense head: furrowed brow shadow + deeper under-eye crease (no nose smudge!).
    tense = head_bgra.copy()
    brow_y = int(h * 0.305)
    furrow_mask = np.zeros((h, w), dtype=np.float32)
    cv2.ellipse(furrow_mask, (int(w * 0.66), brow_y + 3), (int(w * 0.16), int(h * 0.028)), 0, 0, 360, 0.28, -1)
    cv2.ellipse(furrow_mask, (eye_l_x, ey_y + 6), (int(w * 0.10), int(h * 0.022)), 0, 0, 360, 0.18, -1)
    cv2.ellipse(furrow_mask, (eye_r_x, ey_y + 6), (int(w * 0.08), int(h * 0.022)), 0, 0, 360, 0.18, -1)
    furrow_mask = cv2.GaussianBlur(furrow_mask, (7, 7), 1.8)
    valid_face = (tense[:, :, 3] > 200).astype(np.float32)
    darken_factor = 1.0 - furrow_mask * valid_face
    tense[:, :, :3] = np.clip(tense[:, :, :3].astype(np.float32) * darken_factor[:, :, None], 0, 255).astype(np.uint8)
    # Crisp inner-brow knit lines right between eyebrows.
    cv2.line(tense, (int(w * 0.62), brow_y - 2), (int(w * 0.64), brow_y + 4), (32, 34, 40, 255), 1, cv2.LINE_AA)
    cv2.line(tense, (int(w * 0.69), brow_y - 2), (int(w * 0.67), brow_y + 4), (32, 34, 40, 255), 1, cv2.LINE_AA)

    return blink, tense


def decompose_turnaround_character(
    turnaround_path: pathlib.Path,
    out_parts_dir: pathlib.Path,
    anchors_out_path: pathlib.Path,
    char_name: str = "bayu",
    height_m: float = 1.72,
    view_index: int = 0,
    flashlight_hand: str = "left",
    qa_dir: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Decompose a neutral standing 3/4 turnaround view into seamlessly articulated papercraft parts."""
    bgr = cv2.imread(str(turnaround_path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise FileNotFoundError(f"Could not read turnaround image: {turnaround_path}")

    bgra_full = remove_white_bg_antihalo(bgr, white_thresh=236, sat_thresh=30, erode_px=1, defringe_px=2)

    fg = (bgra_full[:, :, 3] > 32).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    views = []
    for i in range(1, n_lbl):
        x, y, bw, bh, area = stats[i]
        if area > 10000:
            views.append((int(x), int(y), int(bw), int(bh), int(area)))
    views.sort(key=lambda v: v[0])
    if view_index >= len(views):
        raise ValueError(f"Requested view_index={view_index}, only found {len(views)} views")

    vx, vy, vw, vh, _ = views[view_index]
    pad = 12
    H_full, W_full = bgra_full.shape[:2]
    x0, y0 = max(0, vx - pad), max(0, vy - pad)
    x1, y1 = min(W_full, vx + vw + pad), min(H_full, vy + vh + pad)
    fig = bgra_full[y0:y1, x0:x1].copy()
    fh, fw = fig.shape[:2]

    # Remove enclosed pure-white gaps below the head (between arms/torso, between fingers, between thighs)
    # while leaving the face/eyes above y=22% completely untouched!
    hsv_fig = cv2.cvtColor(fig[:, :, :3], cv2.COLOR_BGR2HSV)
    body_white_holes = (hsv_fig[:, :, 2] >= 225) & (hsv_fig[:, :, 1] <= 26) & (fig[:, :, 3] > 0)
    body_white_holes[: int(0.22 * fh), :] = False
    if np.any(body_white_holes):
        # Dilate hole mask by 1px to remove white anti-aliased fringe along inner arm/finger gaps too.
        hk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        hole_clean = cv2.dilate(body_white_holes.astype(np.uint8), hk, iterations=1) > 0
        fig[hole_clean, 3] = 0

    fg_mask = fig[:, :, 3] > 32
    src_bgr = fig[:, :, :3].copy()

    def px(nx: float, ny: float) -> tuple[float, float]:
        return (nx * fw, ny * fh)

    J = {
        "neck":       px(0.525, 0.195),
        "shoulder_R": px(0.215, 0.240),
        "elbow_R":    px(0.155, 0.405),
        "wrist_R":    px(0.178, 0.515),
        "hand_end_R": px(0.185, 0.595),
        "shoulder_L": px(0.775, 0.242),
        "elbow_L":    px(0.855, 0.408),
        "wrist_L":    px(0.878, 0.515),
        "hand_end_L": px(0.880, 0.590),
        "waist":      px(0.515, 0.505),
        "pelvis":     px(0.515, 0.555),
        "hip_R":      px(0.365, 0.570),
        "knee_R":     px(0.330, 0.725),
        "ankle_R":    px(0.295, 0.900),
        "hip_L":      px(0.665, 0.570),
        "knee_L":     px(0.675, 0.725),
        "ankle_L":    px(0.695, 0.900),
    }

    yy, xx = np.mgrid[0:fh, 0:fw]

    # Arm separation curves:
    # - Right arm (screen-left): stays cleanly on the arm side of the white gap (no shirt edge sliver!).
    # - Left arm (screen-right): captures full upper-sleeve width (~0.715..0.94) so raised arm looks muscular/natural,
    #   never skinny, while forearm/hand stays cleanly outside hip/trouser gap below y=0.42.
    seam_R_x = np.interp(
        yy[:, 0],
        [0.18 * fh, 0.24 * fh, 0.36 * fh, 0.42 * fh, 0.50 * fh, 0.55 * fh, 0.62 * fh],
        [0.275 * fw, 0.242 * fw, 0.232 * fw, 0.212 * fw, 0.205 * fw, 0.238 * fw, 0.255 * fw],
    )
    seam_L_x = np.interp(
        yy[:, 0],
        [0.18 * fh, 0.24 * fh, 0.35 * fh, 0.415 * fh, 0.45 * fh, 0.54 * fh, 0.62 * fh],
        [0.710 * fw, 0.725 * fw, 0.735 * fw, 0.780 * fw, 0.808 * fw, 0.818 * fw, 0.808 * fw],
    )

    is_arm_R_zone = (xx <= seam_R_x[:, None]) & (yy >= int(0.18 * fh)) & (yy <= int(0.62 * fh))
    is_arm_L_zone = (xx >= seam_L_x[:, None]) & (yy >= int(0.18 * fh)) & (yy <= int(0.62 * fh))
    not_arms = (~is_arm_R_zone) & (~is_arm_L_zone)

    head_zone = (yy <= int(0.215 * fh)) & (xx >= int(0.32 * fw)) & (xx <= int(0.74 * fw))
    collar_cut = (yy > int(0.165 * fh)) & ((xx < int(0.415 * fw)) | (xx > int(0.640 * fw)))
    mask_head = fg_mask & head_zone & (~collar_cut)

    torso_left_x = np.interp(yy[:, 0], [0.15 * fh, 0.22 * fh, 0.34 * fh, 0.56 * fh],
                                       [0.34 * fw, 0.228 * fw, 0.242 * fw, 0.225 * fw])
    torso_right_x = np.interp(yy[:, 0], [0.15 * fh, 0.22 * fh, 0.34 * fh, 0.56 * fh],
                                        [0.68 * fw, 0.782 * fw, 0.794 * fw, 0.810 * fw])
    hem_y = np.interp(xx[0, :], [0.20 * fw, 0.35 * fw, 0.52 * fw, 0.70 * fw, 0.82 * fw],
                                [0.542 * fh, 0.550 * fh, 0.526 * fh, 0.552 * fh, 0.538 * fh])
    mask_torso = (
        fg_mask
        & (yy >= int(0.155 * fh))
        & (yy <= hem_y[None, :])
        & (xx >= torso_left_x[:, None])
        & (xx <= torso_right_x[:, None])
        & (~((yy < int(0.195 * fh)) & (xx > int(0.43 * fw)) & (xx < int(0.62 * fw))))
    )

    elbow_R_y = int(0.418 * fh)
    elbow_L_y = int(0.418 * fh)
    mask_arm_upper_R = fg_mask & is_arm_R_zone & (yy <= elbow_R_y)
    mask_arm_lower_R = fg_mask & is_arm_R_zone & (yy >= int(0.400 * fh))
    mask_arm_upper_L = fg_mask & is_arm_L_zone & (yy <= elbow_L_y)
    mask_arm_lower_L = fg_mask & is_arm_L_zone & (yy >= int(0.400 * fh))

    # Pelvis & thighs explicitly exclude both arm/hand zones so ZERO fingers ever bleed onto hips/legs!
    pelvis_left_x = int(0.235 * fw)
    pelvis_right_x = int(0.805 * fw)
    mask_pelvis = (
        fg_mask
        & not_arms
        & (yy >= int(0.515 * fh))
        & (yy <= int(0.618 * fh))
        & (xx >= pelvis_left_x)
        & (xx <= pelvis_right_x)
    )

    leg_mid_x = int(0.525 * fw)
    knee_y = int(0.728 * fh)
    ankle_y = int(0.902 * fh)
    mask_thigh_R = fg_mask & not_arms & (xx <= leg_mid_x) & (yy >= int(0.555 * fh)) & (yy <= knee_y + 8)
    mask_calf_R  = fg_mask & (xx <= leg_mid_x) & (yy >= knee_y - 6) & (yy <= ankle_y + 4)
    mask_foot_R  = fg_mask & (xx <= leg_mid_x) & (yy >= ankle_y - 6)

    mask_thigh_L = fg_mask & not_arms & (xx > leg_mid_x) & (yy >= int(0.555 * fh)) & (yy <= knee_y + 8)
    mask_calf_L  = fg_mask & (xx > leg_mid_x) & (yy >= knee_y - 6) & (yy <= ankle_y + 4)
    mask_foot_L  = fg_mask & (xx > leg_mid_x) & (yy >= ankle_y - 6)

    def extract_part(mask: np.ndarray) -> np.ndarray:
        part = np.zeros_like(fig)
        part[mask] = fig[mask]
        return part

    parts_canvas: dict[str, np.ndarray] = {
        "head_neutral": extract_part(mask_head),
        "torso":        extract_part(mask_torso),
        "pelvis":       extract_part(mask_pelvis),
        "arm_upper_R":  extract_part(mask_arm_upper_R),
        "arm_lower_R":  extract_part(mask_arm_lower_R),
        "arm_upper_L":  extract_part(mask_arm_upper_L),
        "arm_lower_L":  extract_part(mask_arm_lower_L),
        "thigh_R":      extract_part(mask_thigh_R),
        "calf_R":       extract_part(mask_calf_R),
        "foot_R":       extract_part(mask_foot_R),
        "thigh_L":      extract_part(mask_thigh_L),
        "calf_L":       extract_part(mask_calf_L),
        "foot_L":       extract_part(mask_foot_L),
    }

    # --- Add Rounded Overlapping Joint Caps so joints NEVER show gaps when bent ---
    _paint_rounded_cap(parts_canvas["head_neutral"], (J["neck"][0], J["neck"][1] + 10), 19, 14, mask_head & (yy > int(0.16 * fh)), src_bgr, darken=0.92)
    _paint_rounded_cap(parts_canvas["pelvis"], (J["waist"][0], J["waist"][1] + 12), fw * 0.24, 24, mask_pelvis, src_bgr, darken=0.90)
    _paint_rounded_cap(parts_canvas["arm_upper_R"], (J["shoulder_R"][0] + 4, J["shoulder_R"][1]), 19, 19, mask_arm_upper_R & (yy < int(0.30 * fh)), src_bgr, darken=0.94)
    _paint_rounded_cap(parts_canvas["arm_upper_L"], (J["shoulder_L"][0] - 4, J["shoulder_L"][1]), 19, 19, mask_arm_upper_L & (yy < int(0.30 * fh)), src_bgr, darken=0.94)
    _paint_rounded_cap(parts_canvas["arm_lower_R"], (J["elbow_R"][0], J["elbow_R"][1] - 2), 14, 18, mask_arm_lower_R & (yy < int(0.49 * fh)), src_bgr, darken=0.88)
    _paint_rounded_cap(parts_canvas["arm_lower_L"], (J["elbow_L"][0], J["elbow_L"][1] - 2), 14, 18, mask_arm_lower_L & (yy < int(0.49 * fh)), src_bgr, darken=0.88)
    _paint_rounded_cap(parts_canvas["thigh_R"], (J["hip_R"][0], J["hip_R"][1] - 4), 25, 22, mask_thigh_R & (yy < int(0.65 * fh)), src_bgr, darken=0.92)
    _paint_rounded_cap(parts_canvas["thigh_L"], (J["hip_L"][0], J["hip_L"][1] - 4), 25, 22, mask_thigh_L & (yy < int(0.65 * fh)), src_bgr, darken=0.92)
    _paint_rounded_cap(parts_canvas["thigh_R"], (J["knee_R"][0], J["knee_R"][1] + 2), 20, 17, mask_thigh_R & (yy > int(0.66 * fh)), src_bgr, darken=0.94)
    _paint_rounded_cap(parts_canvas["thigh_L"], (J["knee_L"][0], J["knee_L"][1] + 2), 20, 17, mask_thigh_L & (yy > int(0.66 * fh)), src_bgr, darken=0.94)
    _paint_rounded_cap(parts_canvas["calf_R"],  (J["knee_R"][0], J["knee_R"][1] - 2), 20, 18, mask_calf_R & (yy < int(0.80 * fh)), src_bgr, darken=0.94)
    _paint_rounded_cap(parts_canvas["calf_L"],  (J["knee_L"][0], J["knee_L"][1] - 2), 20, 18, mask_calf_L & (yy < int(0.80 * fh)), src_bgr, darken=0.94)
    _paint_rounded_cap(parts_canvas["foot_R"],  (J["ankle_R"][0], J["ankle_R"][1] - 4), 16, 13, mask_foot_R, src_bgr, darken=0.86)
    _paint_rounded_cap(parts_canvas["foot_L"],  (J["ankle_L"][0], J["ankle_L"][1] - 4), 16, 13, mask_foot_L, src_bgr, darken=0.86)

    # Also remove any stray tiny isolated fragments from pelvis/thigh/arm masks.
    for k_clean in ["pelvis", "thigh_R", "thigh_L", "arm_lower_R", "arm_lower_L"]:
        parts_canvas[k_clean] = _drop_tiny_border_fragments(parts_canvas[k_clean], min_rel_area=0.04)

    # Save each part tightly cropped and record exact pixel->meter anchor geometry relative to character ground origin!
    # Ground origin in figure pixels: horizontal midpoint between feet, bottom-most boot sole pixel.
    ys_fig, xs_fig = np.where(fg_mask)
    fig_top_y = float(ys_fig.min())
    fig_bot_y = float(ys_fig.max())
    fig_px_height = fig_bot_y - fig_top_y
    px_to_m = height_m / fig_px_height
    origin_x = 0.5 * (J["ankle_R"][0] + J["ankle_L"][0])
    origin_y = fig_bot_y

    # Pivot definition per part in figure pixel coords.
    part_pivots: dict[str, tuple[float, float]] = {
        "pelvis":       J["pelvis"],
        "torso":        J["waist"],
        "head_neutral": J["neck"],
        "arm_upper_R":  J["shoulder_R"],
        "arm_lower_R":  J["elbow_R"],
        "arm_upper_L":  J["shoulder_L"],
        "arm_lower_L":  J["elbow_L"],
        "thigh_R":      J["hip_R"],
        "calf_R":       J["knee_R"],
        "foot_R":       J["ankle_R"],
        "thigh_L":      J["hip_L"],
        "calf_L":       J["knee_L"],
        "foot_L":       J["ankle_L"],
    }

    # Parent hierarchy + Y-depth micro-offsets (meters; -Y is closer to camera, +Y is further back).
    # In Bayu's front 3/4 view facing right: R is closer to camera (screen-left), L is slightly behind (screen-right).
    # Torso sits in front of pelvis so flannel hem naturally overlaps trousers!
    part_meta_spec: dict[str, tuple[str | None, float]] = {
        "pelvis":       (None,          0.000),
        "thigh_L":      ("pelvis",     +0.010),
        "calf_L":       ("thigh_L",    +0.006),
        "foot_L":       ("calf_L",     +0.006),
        "thigh_R":      ("pelvis",     -0.006),
        "calf_R":       ("thigh_R",    -0.004),
        "foot_R":       ("calf_R",     +0.005),   # boot top tucks slightly behind trouser cuff
        "torso":        ("pelvis",     -0.014),   # shirt hem cleanly in front of pelvis!
        "head_neutral": ("torso",      +0.006),   # neck tucks cleanly behind shirt collar!
        "arm_upper_L":  ("torso",      +0.014),   # far-side shoulder behind torso edge, fully visible to right
        "arm_lower_L":  ("arm_upper_L",+0.005),   # forearm tucks smoothly into rolled cuff
        "arm_upper_R":  ("torso",      -0.014),   # near-side shoulder in front of torso edge, fully visible to left
        "arm_lower_R":  ("arm_upper_R",+0.005),   # forearm tucks smoothly into rolled cuff
    }

    out_parts_dir.mkdir(parents=True, exist_ok=True)
    parts_anchors: dict[str, Any] = {}

    for name, canvas in parts_canvas.items():
        ys, xs = np.where(canvas[:, :, 3] > 8)
        pad_p = 4
        cx0 = max(0, int(xs.min()) - pad_p)
        cy0 = max(0, int(ys.min()) - pad_p)
        cx1 = min(fw, int(xs.max()) + pad_p + 1)
        cy1 = min(fh, int(ys.max()) + pad_p + 1)
        cropped = canvas[cy0:cy1, cx0:cx1]
        out_png = out_parts_dir / f"{name}.png"
        pw, ph = save_bgra_png(cropped, out_png, crop_tight=False)

        piv_fx, piv_fy = part_pivots[name]
        # Pivot position in cropped image pixels (top-left = 0,0).
        piv_local_x = piv_fx - cx0
        piv_local_y = piv_fy - cy0
        # World rest coordinates of pivot relative to character ground origin (X right, Z up).
        world_x = (piv_fx - origin_x) * px_to_m
        world_z = (origin_y - piv_fy) * px_to_m

        parent, depth_y = part_meta_spec[name]
        parts_anchors[name] = {
            "file": str(out_png),
            "parent": parent,
            "depth_y_offset_m": depth_y,
            "size_px": [pw, ph],
            "size_m": [round(pw * px_to_m, 5), round(ph * px_to_m, 5)],
            "pivot_px": [round(piv_local_x, 2), round(piv_local_y, 2)],
            "pivot_uv": [round(piv_local_x / pw, 5), round(1.0 - (piv_local_y / ph), 5)],
            "rest_world_xz_m": [round(world_x, 5), round(world_z, 5)],
        }

        # Also create head_blink & head_tense using exact identical crop & pivot as head_neutral!
        if name == "head_neutral":
            blink_img, tense_img = _make_head_variants(cropped)
            for vname, vimg in [("head_blink", blink_img), ("head_tense", tense_img)]:
                vpath = out_parts_dir / f"{vname}.png"
                save_bgra_png(vimg, vpath, crop_tight=False)
                parts_anchors[name].setdefault("variants", {})[vname] = str(vpath)

        # Create flashlight variant on requested hand (default: left = screen-right aiming forward-right).
        if (flashlight_hand == "left" and name == "arm_lower_L") or (
            flashlight_hand == "right" and name == "arm_lower_R"
        ):
            w_key = "wrist_L" if flashlight_hand == "left" else "wrist_R"
            h_key = "hand_end_L" if flashlight_hand == "left" else "hand_end_R"
            wrist_local = (J[w_key][0] - cx0, J[w_key][1] - cy0)
            hand_local = (J[h_key][0] - cx0, J[h_key][1] - cy0)
            flash_arm, tip_px = _build_flashlight_arm(cropped, wrist_local, hand_local)
            f_path = out_parts_dir / f"{name}_flashlight.png"
            fw_i, fh_i = save_bgra_png(flash_arm, f_path, crop_tight=False)
            # Note pad_t = 35 was prepended to top in _build_flashlight_arm.
            f_piv_x = piv_local_x
            f_piv_y = piv_local_y + 35.0
            tip_dx_m = (tip_px[0] - f_piv_x) * px_to_m
            tip_dz_m = (f_piv_y - tip_px[1]) * px_to_m
            parts_anchors[name]["flashlight_variant"] = {
                "file": str(f_path),
                "size_px": [fw_i, fh_i],
                "size_m": [round(fw_i * px_to_m, 5), round(fh_i * px_to_m, 5)],
                "pivot_px": [round(f_piv_x, 2), round(f_piv_y, 2)],
                "pivot_uv": [round(f_piv_x / fw_i, 5), round(1.0 - (f_piv_y / fh_i), 5)],
                "beam_tip_offset_xz_m": [round(tip_dx_m, 5), round(tip_dz_m, 5)],
            }

    # Compute parent-relative local rest offsets for clean hierarchical parenting in Blender.
    for name, info in parts_anchors.items():
        parent = info["parent"]
        wx, wz = info["rest_world_xz_m"]
        if parent is None:
            info["local_offset_xz_m"] = [wx, wz]
        else:
            px_w, pz_w = parts_anchors[parent]["rest_world_xz_m"]
            info["local_offset_xz_m"] = [round(wx - px_w, 5), round(wz - pz_w, 5)]

    anchors = {
        "schema_version": 2,
        "character": char_name,
        "source_turnaround": str(turnaround_path),
        "height_m": height_m,
        "px_to_m": round(px_to_m, 6),
        "flashlight_hand": flashlight_hand,
        "parts": parts_anchors,
    }
    anchors_out_path.parent.mkdir(parents=True, exist_ok=True)
    anchors_out_path.write_text(json.dumps(anchors, indent=2), encoding="utf-8")

    # Render QA inspection images (Parts Contact Sheet + Skeleton Overlay on figure).
    if qa_dir is not None:
        qa_dir.mkdir(parents=True, exist_ok=True)
        _render_qa_overlays(fig, J, parts_anchors, qa_dir)

    return anchors


def decompose_sarung_character(
    turnaround_path: pathlib.Path,
    out_parts_dir: pathlib.Path,
    anchors_out_path: pathlib.Path,
    char_name: str = "pak_darmo",
    height_m: float = 1.68,
    view_index: int = 0,
    qa_dir: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Decompose a Javanese sarung/jarik standing turnaround view (e.g. Pak Darmo facing 3/4 left).

    Uses a unified articulated `pelvis` (full sarung fold) tucked cleanly beneath the batik shirt hem,
    paired with separate left/right arms (both fully visible!) and separate feet/sandals beneath the sarung.
    """
    bgr = cv2.imread(str(turnaround_path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise FileNotFoundError(f"Could not read turnaround image: {turnaround_path}")

    bgra_full = remove_white_bg_antihalo(bgr, white_thresh=236, sat_thresh=30, erode_px=1, defringe_px=2)
    fg = (bgra_full[:, :, 3] > 32).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    views = []
    for i in range(1, n_lbl):
        x, y, bw, bh, area = stats[i]
        if area > 10000:
            views.append((int(x), int(y), int(bw), int(bh), int(area), i))
    views.sort(key=lambda v: v[0])
    if view_index >= len(views):
        raise ValueError(f"Requested view_index={view_index}, only found {len(views)} views")

    vx, vy, vw, vh, _, comp_id = views[view_index]
    # Isolate ONLY the chosen connected component so adjacent turnaround views never bleed in!
    isolated = bgra_full.copy()
    isolated[lbls != comp_id, 3] = 0
    pad = 8
    H_full, W_full = isolated.shape[:2]
    x0, y0 = max(0, vx - pad), max(0, vy - pad)
    x1, y1 = min(W_full, vx + vw + pad), min(H_full, vy + vh + pad)
    fig = isolated[y0:y1, x0:x1].copy()
    fh, fw = fig.shape[:2]

    # Clear enclosed white gaps below head (between arms & torso/sarung)
    hsv_fig = cv2.cvtColor(fig[:, :, :3], cv2.COLOR_BGR2HSV)
    body_white = (hsv_fig[:, :, 2] >= 225) & (hsv_fig[:, :, 1] <= 26) & (fig[:, :, 3] > 0)
    body_white[: int(0.18 * fh), :] = False
    if np.any(body_white):
        hk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        fig[cv2.dilate(body_white.astype(np.uint8), hk, iterations=1) > 0, 3] = 0

    fg_mask = fig[:, :, 3] > 32
    src_bgr = fig[:, :, :3].copy()

    def px(nx: float, ny: float) -> tuple[float, float]:
        return (nx * fw, ny * fh)

    # Calibrated landmarks on Pak Darmo front 3/4 view (facing slightly LEFT).
    J = {
        "neck":       px(0.425, 0.165),
        "shoulder_R": px(0.175, 0.230),
        "elbow_R":    px(0.140, 0.365),
        "wrist_R":    px(0.115, 0.505),
        "shoulder_L": px(0.775, 0.230),
        "elbow_L":    px(0.815, 0.375),
        "wrist_L":    px(0.760, 0.505),
        "waist":      px(0.475, 0.515),
        "pelvis":     px(0.475, 0.555),
        "ankle_R":    px(0.340, 0.892),
        "ankle_L":    px(0.690, 0.900),
    }

    yy, xx = np.mgrid[0:fh, 0:fw]
    # Screen-left arm (R, far side) and screen-right arm (L, near side) traced directly to Pak Darmo grid.
    seam_R_x = np.interp(
        yy[:, 0],
        [0.16 * fh, 0.23 * fh, 0.33 * fh, 0.42 * fh, 0.52 * fh, 0.60 * fh],
        [0.195 * fw, 0.182 * fw, 0.175 * fw, 0.165 * fw, 0.158 * fw, 0.168 * fw],
    )
    seam_L_x = np.interp(
        yy[:, 0],
        [0.16 * fh, 0.23 * fh, 0.33 * fh, 0.42 * fh, 0.49 * fh, 0.59 * fh],
        [0.730 * fw, 0.745 * fw, 0.745 * fw, 0.768 * fw, 0.708 * fw, 0.675 * fw],
    )

    is_arm_R = (xx <= seam_R_x[:, None]) & (yy >= int(0.16 * fh)) & (yy <= int(0.60 * fh))
    is_arm_L = (xx >= seam_L_x[:, None]) & (yy >= int(0.16 * fh)) & (yy <= int(0.60 * fh))
    not_arms = (~is_arm_R) & (~is_arm_L)

    mask_head = fg_mask & (yy <= int(0.195 * fh)) & (xx >= int(0.22 * fw)) & (xx <= int(0.62 * fw)) & (
        ~((yy > int(0.145 * fh)) & ((xx < int(0.30 * fw)) | (xx > int(0.56 * fw))))
    )
    mask_torso = (
        fg_mask
        & (yy >= int(0.135 * fh))
        & (yy <= int(0.535 * fh))
        & (xx >= int(0.168 * fw))
        & (xx <= int(0.760 * fw))
        & (~((yy < int(0.175 * fh)) & (xx > int(0.32 * fw)) & (xx < int(0.53 * fw))))
    )
    mask_arm_upper_R = fg_mask & is_arm_R & (yy <= int(0.395 * fh))
    mask_arm_lower_R = fg_mask & is_arm_R & (yy >= int(0.320 * fh))
    mask_arm_upper_L = fg_mask & is_arm_L & (yy <= int(0.395 * fh))
    mask_arm_lower_L = fg_mask & is_arm_L & (yy >= int(0.330 * fh))

    # Full sarung body (`pelvis` slot) sits cleanly behind batik shirt hem and above sandals.
    # Keep right hip area filled behind hanging left hand so swinging the arm never reveals a hole!
    mask_pelvis = fg_mask & not_arms & (yy >= int(0.515 * fh)) & (yy <= int(0.888 * fh))
    mask_foot_R = fg_mask & (xx <= int(0.50 * fw)) & (yy >= int(0.884 * fh))
    mask_foot_L = fg_mask & (xx > int(0.50 * fw)) & (yy >= int(0.884 * fh))

    def extract_part(mask: np.ndarray) -> np.ndarray:
        part = np.zeros_like(fig)
        part[mask] = fig[mask]
        return part

    parts_canvas: dict[str, np.ndarray] = {
        "head_neutral": extract_part(mask_head),
        "torso":        extract_part(mask_torso),
        "pelvis":       extract_part(mask_pelvis),
        "arm_upper_R":  extract_part(mask_arm_upper_R),
        "arm_lower_R":  extract_part(mask_arm_lower_R),
        "arm_upper_L":  extract_part(mask_arm_upper_L),
        "arm_lower_L":  extract_part(mask_arm_lower_L),
        "foot_R":       extract_part(mask_foot_R),
        "foot_L":       extract_part(mask_foot_L),
    }

    # Fill subtle sarung hip behind hanging left hand so lifting left arm shows continuous cloth.
    _paint_rounded_cap(parts_canvas["pelvis"], (fw * 0.72, fh * 0.565), fw * 0.11, fh * 0.055, mask_pelvis & (yy < int(0.65 * fh)), src_bgr, darken=0.88)

    # Add rounded overlapping joint caps.
    _paint_rounded_cap(parts_canvas["head_neutral"], (J["neck"][0], J["neck"][1] + 9), 18, 14, mask_head & (yy > int(0.13 * fh)), src_bgr, darken=0.92)
    _paint_rounded_cap(parts_canvas["pelvis"], (J["waist"][0], J["waist"][1] + 12), fw * 0.26, 22, mask_pelvis & (yy < int(0.62 * fh)), src_bgr, darken=0.90)
    _paint_rounded_cap(parts_canvas["arm_upper_R"], (J["shoulder_R"][0] + 6, J["shoulder_R"][1]), 18, 20, mask_arm_upper_R, src_bgr, darken=0.93)
    _paint_rounded_cap(parts_canvas["arm_upper_L"], (J["shoulder_L"][0] - 6, J["shoulder_L"][1]), 18, 20, mask_arm_upper_L, src_bgr, darken=0.93)
    _paint_rounded_cap(parts_canvas["arm_lower_R"], (J["elbow_R"][0] + 2, J["elbow_R"][1] - 4), 16, 22, mask_arm_lower_R & (yy < int(0.45 * fh)), src_bgr, darken=0.90)
    _paint_rounded_cap(parts_canvas["arm_lower_L"], (J["elbow_L"][0], J["elbow_L"][1] - 4), 16, 22, mask_arm_lower_L & (yy < int(0.45 * fh)), src_bgr, darken=0.90)
    _paint_rounded_cap(parts_canvas["foot_R"], (J["ankle_R"][0], J["ankle_R"][1] - 6), 13, 12, mask_foot_R, src_bgr, darken=0.88)
    _paint_rounded_cap(parts_canvas["foot_L"], (J["ankle_L"][0], J["ankle_L"][1] - 6), 13, 12, mask_foot_L, src_bgr, darken=0.88)

    for k_c in ["pelvis", "arm_lower_R", "arm_lower_L", "foot_R", "foot_L"]:
        parts_canvas[k_c] = _drop_tiny_border_fragments(parts_canvas[k_c], min_rel_area=0.05)

    ys_fig, _ = np.where(fg_mask)
    fig_top_y, fig_bot_y = float(ys_fig.min()), float(ys_fig.max())
    px_to_m = height_m / (fig_bot_y - fig_top_y)
    origin_x = 0.5 * (J["ankle_R"][0] + J["ankle_L"][0])
    origin_y = fig_bot_y

    part_pivots = {
        "pelvis":       J["pelvis"],
        "torso":        J["waist"],
        "head_neutral": J["neck"],
        "arm_upper_R":  J["shoulder_R"],
        "arm_lower_R":  J["elbow_R"],
        "arm_upper_L":  J["shoulder_L"],
        "arm_lower_L":  J["elbow_L"],
        "foot_R":       J["ankle_R"],
        "foot_L":       J["ankle_L"],
    }
    # Facing LEFT: L (screen-right) is near-side (-Y), R (screen-left) is far-side (+Y).
    part_meta_spec: dict[str, tuple[str | None, float]] = {
        "pelvis":       (None,          0.000),
        "foot_R":       ("pelvis",     +0.008),
        "foot_L":       ("pelvis",     +0.006),
        "torso":        ("pelvis",     -0.014),
        "head_neutral": ("torso",      +0.006),
        "arm_upper_R":  ("torso",      +0.014),
        "arm_lower_R":  ("arm_upper_R",+0.005),
        "arm_upper_L":  ("torso",      -0.014),
        "arm_lower_L":  ("arm_upper_L",+0.005),
    }

    out_parts_dir.mkdir(parents=True, exist_ok=True)
    parts_anchors: dict[str, Any] = {}
    for name, canvas in parts_canvas.items():
        ys, xs = np.where(canvas[:, :, 3] > 8)
        cx0 = max(0, int(xs.min()) - 4)
        cy0 = max(0, int(ys.min()) - 4)
        cx1 = min(fw, int(xs.max()) + 5)
        cy1 = min(fh, int(ys.max()) + 5)
        cropped = canvas[cy0:cy1, cx0:cx1]
        out_png = out_parts_dir / f"{name}.png"
        pw, ph = save_bgra_png(cropped, out_png, crop_tight=False)

        piv_fx, piv_fy = part_pivots[name]
        piv_lx, piv_ly = piv_fx - cx0, piv_fy - cy0
        world_x = (piv_fx - origin_x) * px_to_m
        world_z = (origin_y - piv_fy) * px_to_m
        parent, depth_y = part_meta_spec[name]
        parts_anchors[name] = {
            "file": str(out_png),
            "parent": parent,
            "depth_y_offset_m": depth_y,
            "size_px": [pw, ph],
            "size_m": [round(pw * px_to_m, 5), round(ph * px_to_m, 5)],
            "pivot_px": [round(piv_lx, 2), round(piv_ly, 2)],
            "pivot_uv": [round(piv_lx / pw, 5), round(1.0 - (piv_ly / ph), 5)],
            "rest_world_xz_m": [round(world_x, 5), round(world_z, 5)],
        }

    for name, info in parts_anchors.items():
        parent = info["parent"]
        wx, wz = info["rest_world_xz_m"]
        if parent is None:
            info["local_offset_xz_m"] = [wx, wz]
        else:
            px_w, pz_w = parts_anchors[parent]["rest_world_xz_m"]
            info["local_offset_xz_m"] = [round(wx - px_w, 5), round(wz - pz_w, 5)]

    anchors = {
        "schema_version": 2,
        "character": char_name,
        "garment_type": "sarung",
        "source_turnaround": str(turnaround_path),
        "height_m": height_m,
        "px_to_m": round(px_to_m, 6),
        "flashlight_hand": "none",
        "parts": parts_anchors,
    }
    anchors_out_path.parent.mkdir(parents=True, exist_ok=True)
    anchors_out_path.write_text(json.dumps(anchors, indent=2), encoding="utf-8")

    if qa_dir is not None:
        qa_dir.mkdir(parents=True, exist_ok=True)
        # Render sarung parts contact sheet on dark nocturnal backdrop.
        items = [(pname, pathlib.Path(info["file"])) for pname, info in parts_anchors.items()]
        cols, rows = 3, 3
        cw, ch = 260, 260
        sheet = Image.new("RGBA", (cols * cw, rows * ch), (20, 26, 30, 255))
        sdraw = ImageDraw.Draw(sheet)
        for idx, (label, path) in enumerate(items):
            r_i, c_i = divmod(idx, cols)
            ox, oy = c_i * cw, r_i * ch
            sdraw.rectangle((ox + 2, oy + 2, ox + cw - 3, oy + ch - 3), outline=(55, 65, 70, 255))
            im = Image.open(path).convert("RGBA")
            im.thumbnail((cw - 24, ch - 44), Image.Resampling.LANCZOS)
            sheet.alpha_composite(im, (ox + (cw - im.width) // 2, oy + 28 + (ch - 38 - im.height) // 2))
            sdraw.text((ox + 10, oy + 8), label, fill=(224, 214, 184, 255))
        sheet.convert("RGB").save(qa_dir / "qa_parts_contact.png")

    return anchors


def _render_qa_overlays(
    fig_bgra: np.ndarray,
    joints: dict[str, tuple[float, float]],
    parts_anchors: dict[str, Any],
    qa_dir: pathlib.Path,
) -> None:
    """Save Skeleton Overlay + Dark-Night Parts Contact Sheet for mandatory pre-animation QA."""
    # 1. Skeleton Overlay on neutral standing figure (verifies exact joint & bone placement).
    skel = Image.fromarray(cv2.cvtColor(fig_bgra, cv2.COLOR_BGRA2RGBA), mode="RGBA")
    bg_dark = Image.new("RGBA", skel.size, (22, 28, 32, 255))
    skel = Image.alpha_composite(bg_dark, skel)
    draw = ImageDraw.Draw(skel)
    bones = [
        ("pelvis", "waist"),
        ("waist", "neck"),
        ("waist", "shoulder_R"),
        ("shoulder_R", "elbow_R"),
        ("elbow_R", "wrist_R"),
        ("waist", "shoulder_L"),
        ("shoulder_L", "elbow_L"),
        ("elbow_L", "wrist_L"),
        ("pelvis", "hip_R"),
        ("hip_R", "knee_R"),
        ("knee_R", "ankle_R"),
        ("pelvis", "hip_L"),
        ("hip_L", "knee_L"),
        ("knee_L", "ankle_L"),
    ]
    for a, b in bones:
        draw.line([joints[a], joints[b]], fill=(240, 210, 120, 230), width=3)
    for k, (jx, jy) in joints.items():
        if k.startswith("hand_end"):
            continue
        r = 5
        draw.ellipse((jx - r, jy - r, jx + r, jy + r), fill=(255, 80, 60, 255), outline=(255, 255, 255, 255))
    skel.convert("RGB").save(qa_dir / "qa_skeleton_overlay.png")

    # 2. Parts Contact Sheet against nocturnal charcoal backdrop (exposes any white halo immediately!).
    items: list[tuple[str, pathlib.Path]] = []
    for pname, info in parts_anchors.items():
        items.append((pname, pathlib.Path(info["file"])))
        if "flashlight_variant" in info:
            items.append((f"{pname}_flashlight", pathlib.Path(info["flashlight_variant"]["file"])))
        for vname, vpath in info.get("variants", {}).items():
            items.append((vname, pathlib.Path(vpath)))

    cols = 4
    rows = math.ceil(len(items) / cols)
    cell_w, cell_h = 260, 260
    sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), (20, 26, 30, 255))
    sdraw = ImageDraw.Draw(sheet)
    for idx, (label, path) in enumerate(items):
        r_i, c_i = divmod(idx, cols)
        ox, oy = c_i * cell_w, r_i * cell_h
        sdraw.rectangle((ox + 2, oy + 2, ox + cell_w - 3, oy + cell_h - 3), outline=(55, 65, 70, 255))
        im = Image.open(path).convert("RGBA")
        im.thumbnail((cell_w - 28, cell_h - 46), Image.Resampling.LANCZOS)
        px_x = ox + (cell_w - im.width) // 2
        px_y = oy + 28 + (cell_h - 40 - im.height) // 2
        sheet.alpha_composite(im, (px_x, px_y))
        sdraw.text((ox + 10, oy + 8), label, fill=(224, 214, 184, 255))
    sheet.convert("RGB").save(qa_dir / "qa_parts_contact.png")


def main() -> None:
    parser = argparse.ArgumentParser(description="PCHKM Anti-Halo Asset Slicer & Character Decomposer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cut = sub.add_parser("cutout", help="Cutout single diorama layer on #FFFFFF")
    p_cut.add_argument("src", type=pathlib.Path)
    p_cut.add_argument("out", type=pathlib.Path)
    p_cut.add_argument("--erode", type=int, default=2)
    p_cut.add_argument("--no-holes", action="store_true")

    p_grid = sub.add_parser("grid2x2", help="Slice 2x2 #FFFFFF modular asset sheet")
    p_grid.add_argument("src", type=pathlib.Path)
    p_grid.add_argument("out_dir", type=pathlib.Path)
    p_grid.add_argument("--names", nargs=4, required=True)
    p_grid.add_argument("--erode", type=int, default=2)

    p_dec = sub.add_parser("decompose", help="Decompose standing turnaround character into articulated rig parts")
    p_dec.add_argument("turnaround", type=pathlib.Path)
    p_dec.add_argument("out_parts_dir", type=pathlib.Path)
    p_dec.add_argument("anchors_out", type=pathlib.Path)
    p_dec.add_argument("--name", default="bayu")
    p_dec.add_argument("--height", type=float, default=1.72)
    p_dec.add_argument("--flashlight-hand", choices=["left", "right", "none"], default="left")
    p_dec.add_argument("--qa-dir", type=pathlib.Path, default=None)

    args = parser.parse_args()
    if args.cmd == "cutout":
        res = cutout_diorama_layer(args.src, args.out, erode_px=args.erode, remove_interior_holes=not args.no_holes)
        print(json.dumps(res, indent=2))
    elif args.cmd == "grid2x2":
        res = slice_grid_2x2(args.src, args.out_dir, names=args.names, erode_px=args.erode)
        print(json.dumps(res, indent=2))
    elif args.cmd == "decompose":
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


if __name__ == "__main__":
    main()
