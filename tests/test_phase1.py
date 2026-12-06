"""Phase 1 unit tests for PCHKM anti-halo asset slicer and shot renderer cache."""

from __future__ import annotations

import json
import pathlib

import numpy as np
import yaml

from engine.render_shot import compute_shot_hash
from pipeline.asset_slicer import remove_white_bg_antihalo

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_remove_white_bg_antihalo_clears_white_backdrop_and_keeps_dark_subject() -> None:
    """Pure #FFFFFF border becomes alpha=0 while interior dark cardstock stays opaque."""
    img = np.full((80, 80, 3), 255, dtype=np.uint8)
    # Dark charcoal-slate subject square in center
    img[20:60, 20:60] = (34, 42, 46)
    bgra = remove_white_bg_antihalo(img, erode_px=2, defringe_px=2)

    assert bgra.shape == (80, 80, 4)
    # Corners must be 100% transparent
    assert int(bgra[0, 0, 3]) == 0
    assert int(bgra[79, 79, 3]) == 0
    # Solid interior must be 100% opaque
    assert int(bgra[40, 40, 3]) == 255
    # Eroded outer edge pixels must not retain bright white halo (>180 luma)
    opaque = bgra[:, :, 3] > 20
    max_opaque_luma = int(bgra[opaque, :3].max())
    assert max_opaque_luma < 120


def test_compute_shot_hash_is_deterministic_and_sensitive() -> None:
    """Identical payloads produce identical hash; changing any shot param invalidates cache."""
    base = {
        "shot_id": "s01",
        "fps": 24,
        "rig_step": 2,
        "cam_step": 1,
        "stage": {"layers": []},
        "characters": [],
        "camera": {"lens_mm": 36.0},
    }
    h1 = compute_shot_hash(base)
    h2 = compute_shot_hash(dict(base))
    assert h1 == h2 and len(h1) == 16

    changed = dict(base)
    changed["camera"] = {"lens_mm": 40.0}
    h3 = compute_shot_hash(changed)
    assert h3 != h1


def test_all_repo_yamls_and_style_lock_valid() -> None:
    """Every tracked YAML config and style_lock.json parses cleanly without em dashes."""
    lock = json.loads((REPO_ROOT / "assets/style_refs/style_lock.json").read_text(encoding="utf-8"))
    assert lock["render_lock"]["fps"] == 24
    assert lock["render_lock"]["cfr"] is True
    assert lock["render_lock"]["transparent_max_bounces_min"] >= 24

    for yf in sorted(REPO_ROOT.rglob("*.yaml")):
        raw = yf.read_text(encoding="utf-8")
        assert "\u2014" not in raw, f"Em dash found in {yf}"
        data = yaml.safe_load(raw)
        assert isinstance(data, dict) and data
