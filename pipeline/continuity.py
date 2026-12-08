"""Continuity Manifest Validator (A09), Metric Prop Scale & Socket Guard (B04), and Action Events Sync (B03).

Implements locked cross-repo contracts from docs/06-shared-schema.md:
- Validates all 10 continuity fields (character, wardrobe, props, posture, location_time,
  action/transition, shot_type, eyeline, mandatory intent per shot, structured reveal {type, timing}).
- Rejects missing relevant continuity data (missing data NEVER silently passes).
- Audits full-video identical clip/shot reuse unless explicitly logged as callback.
- Validates metric prop scale bounds + handheld rig attachment (B04) and <= 0.15s sync across
  rig tracks, prop impulses, and sound.yaml SFX (B03).
"""

from __future__ import annotations

import json
import pathlib
import re
from typing import Any

import yaml

from .common import Episode

PROP_STATES = frozenset({
    "in-hand", "on-ground", "on-table", "worn", "missing", "hidden",
    "offered", "open", "closed", "lit", "unlit", "damaged", "intact",
})
POSTURES = frozenset({
    "standing", "sitting", "walking", "lying", "crouching",
    "kneeling", "leaning", "running", "bowing", "reaching", "hugging",
})
TIME_OF_DAY = frozenset({"day", "dusk", "night", "dawn"})
TRANSITIONS = frozenset({"cut", "fade", "dissolve", "match-cut", "implied", "none"})
SHOT_TYPES = frozenset({
    "establishing", "wide", "medium", "close-up",
    "extreme-close-up", "insert", "over-the-shoulder",
})
EYELINES = frozenset({
    "camera", "off-camera-left", "off-camera-right",
    "down", "up", "at-subject", "away",
})
SHOT_INTENTS = frozenset({
    "establish", "reveal", "reaction", "transition",
    "suspense-hold", "exposition", "scare", "callback",
})
REVEAL_TYPES = frozenset({
    "none", "turn-and-smile", "entrance",
    "object-reveal", "identity-reveal", "name-reveal",
})
VALID_RIG_SOCKETS = frozenset({
    "arm_lower_L", "arm_lower_R", "arm_upper_L", "arm_upper_R",
    "torso", "head_neutral", "pelvis",
})
VALID_RIG_POSES = frozenset({"standing", "sitting", "back", "profile"})

DEFAULT_PROP_METRIC_BOUNDS_M: dict[str, dict[str, float]] = {
    "cup": {"max_width_m": 0.14, "max_height_m": 0.18},
    "phone": {"max_width_m": 0.11, "max_height_m": 0.19},
    "handheld_small": {"max_width_m": 0.22, "max_height_m": 0.35},
}

_CUP_TOKENS = frozenset({"gelas", "mug", "cup", "cangkir"})
_PHONE_TOKENS = frozenset({"hp", "phone", "ponsel", "smartphone"})
_HANDHELD_TOKENS = frozenset({"senter", "flashlight", "kunci", "tusuk", "konde", "korek", "pisau"})


def _make_cont_finding(
    severity: str,
    evidence: str,
    timestamp: str = "00:00",
    decision: str = "",
    reviewer: str = "pchkm-continuity-auto",
) -> dict[str, Any]:
    return {
        "timestamp": timestamp,
        "severity": severity,
        "evidence": evidence,
        "decision": decision,
        "reviewer": reviewer,
    }


def _prop_category(prop_id: str, cfg: dict[str, Any] | None = None) -> str | None:
    explicit = str((cfg or {}).get("category") or (cfg or {}).get("prop_type") or "").strip().lower()
    if explicit in DEFAULT_PROP_METRIC_BOUNDS_M:
        return explicit
    toks = set(re.split(r"[^a-z0-9]+", prop_id.lower()))
    if toks & _CUP_TOKENS:
        return "cup"
    if toks & _PHONE_TOKENS:
        return "phone"
    if toks & _HANDHELD_TOKENS or "tusuk_konde" in prop_id.lower():
        return "handheld_small"
    return None


def _is_handheld_unparented_candidate(prop_id: str, cfg: dict[str, Any]) -> bool:
    cat = _prop_category(prop_id, cfg)
    if cat == "phone":
        return True
    toks = set(re.split(r"[^a-z0-9]+", prop_id.lower()))
    return bool(toks & {"senter", "flashlight"})


def _collect_attached_prop_names(rig_anim: dict[str, Any] | None, shot_id: str) -> list[dict[str, Any]]:
    if not isinstance(rig_anim, dict):
        return []
    shot_anim = (rig_anim.get("shots") or {}).get(shot_id) or {}
    out: list[dict[str, Any]] = []
    for ch in shot_anim.get("characters") or []:
        cname = str(ch.get("name", ""))
        for ap in ch.get("attached_props") or []:
            entry = dict(ap) if isinstance(ap, dict) else {"id": str(ap)}
            entry.setdefault("_character", cname)
            out.append(entry)
    return out


def validate_prop_scales_and_sockets(
    blocking: dict[str, Any],
    rig_anim: dict[str, Any] | None = None,
    max_bounds: dict[str, dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Validate metric prop dimensions and handheld socket parenting across blocking & rig_anim (B04)."""
    bounds = dict(DEFAULT_PROP_METRIC_BOUNDS_M)
    if max_bounds:
        bounds.update(max_bounds)

    errors: list[str] = []
    warnings: list[str] = []
    violations: list[dict[str, Any]] = []
    seen_scale_keys: set[tuple[str, str]] = set()
    scenes = blocking.get("scenes") or {}

    def _check_scale(scope: str, prop_id: str, w: float | None, h: float | None, cfg: dict[str, Any]) -> None:
        cat = str(cfg.get("size_category") or "") or _prop_category(prop_id, cfg)
        if not cat or cat not in bounds:
            return
        lim = bounds[cat]
        mw = float(lim.get("max_width_m", 99.0))
        mh = float(lim.get("max_height_m", 99.0))
        oversized = (w is not None and w > mw) or (h is not None and h > mh)
        if oversized and (scope, prop_id) not in seen_scale_keys:
            seen_scale_keys.add((scope, prop_id))
            msg = (
                f"{scope} prop '{prop_id}' ({cat}) berukuran {w or 0.0:.2f}m x {h or 0.0:.2f}m "
                f"melebihi batas metrik {mw:.2f}m x {mh:.2f}m."
            )
            errors.append(msg)
            violations.append({
                "scope": scope,
                "prop_id": prop_id,
                "category": cat,
                "kind": "metric_scale",
                "width_m": w,
                "height_m": h,
                "max_width_m": mw,
                "max_height_m": mh,
            })

    # 1. Inspect base stage props per scene
    for scene_id, sc in scenes.items():
        if not isinstance(sc, dict):
            continue
        for lyr in sc.get("layers") or []:
            if not isinstance(lyr, dict):
                continue
            lid = str(lyr.get("id", ""))
            if not (lid.startswith("prop_") or lyr.get("category") == "prop" or _prop_category(lid, lyr)):
                continue
            _check_scale(
                f"scene:{scene_id}",
                lid,
                float(lyr["width_m"]) if "width_m" in lyr else None,
                float(lyr["height_m"]) if "height_m" in lyr else None,
                lyr,
            )

    # 2. Inspect effective merged props & unparented handheld layers per shot
    for shot in blocking.get("shots") or []:
        if not isinstance(shot, dict):
            continue
        sid = str(shot.get("id", ""))
        scene_id = str(shot.get("scene", ""))
        sc = scenes.get(scene_id) or {}
        base_layers = {str(l.get("id", "")): dict(l) for l in (sc.get("layers") or []) if isinstance(l, dict)}
        overrides = shot.get("layer_overrides") or {}
        shot_attached = _collect_attached_prop_names(rig_anim, sid)
        attached_ids = {str(ap.get("id", "")) for ap in shot_attached}
        attached_cats = {_prop_category(str(ap.get("id", "")) + "_" + str(ap.get("asset", "")), ap) for ap in shot_attached}

        all_ids = list(dict.fromkeys([*base_layers.keys(), *overrides.keys()]))
        for lid in all_ids:
            merged = dict(base_layers.get(lid) or {})
            ov = overrides.get(lid)
            if isinstance(ov, dict):
                merged.update(ov)
            if not (lid.startswith("prop_") or merged.get("category") == "prop" or _prop_category(lid, merged)):
                continue
            visible = merged.get("visible", True)
            if not visible:
                continue

            _check_scale(
                f"shot:{sid}",
                lid,
                float(merged["width_m"]) if "width_m" in merged else None,
                float(merged["height_m"]) if "height_m" in merged else None,
                merged,
            )

            # Handheld prop must use attached_props rig socket unless marked static/on_surface
            if _is_handheld_unparented_candidate(lid, merged):
                cat = _prop_category(lid, merged)
                is_static = bool(merged.get("static_prop") or merged.get("on_surface"))
                if not is_static and lid not in attached_ids and (cat not in attached_cats):
                    msg = (
                        f"shot:{sid} prop genggam '{lid}' tampil melayang sebagai stage layer tanpa socket "
                        f"`attached_props` di rig_anim.yaml."
                    )
                    errors.append(msg)
                    violations.append({
                        "scope": f"shot:{sid}",
                        "prop_id": lid,
                        "category": cat,
                        "kind": "unparented_handheld_prop",
                    })

    # 3. Validate rig attached_props socket definitions across rig_anim
    if isinstance(rig_anim, dict):
        for sid, sdata in (rig_anim.get("shots") or {}).items():
            if not isinstance(sdata, dict):
                continue
            for ch in sdata.get("characters") or []:
                if not isinstance(ch, dict):
                    continue
                cname = str(ch.get("name", "unknown"))
                for idx, ap in enumerate(ch.get("attached_props") or []):
                    if not isinstance(ap, dict):
                        errors.append(f"shot:{sid} {cname}.attached_props[{idx}] harus mapping.")
                        continue
                    ap_id = str(ap.get("id") or f"attached_{idx}")
                    socket = str(ap.get("socket", ""))
                    if socket not in VALID_RIG_SOCKETS:
                        msg = (
                            f"shot:{sid} {cname}.attached_props '{ap_id}' memakai socket invalid '{socket}' "
                            f"(harus salah satu dari {sorted(VALID_RIG_SOCKETS)})."
                        )
                        errors.append(msg)
                        violations.append({"scope": f"shot:{sid}", "prop_id": ap_id, "kind": "invalid_socket", "socket": socket})
                    if not str(ap.get("asset", "")).strip():
                        errors.append(f"shot:{sid} {cname}.attached_props '{ap_id}' belum mengisi path `asset`.")
                    size_m = ap.get("size_m")
                    if isinstance(size_m, (list, tuple)) and len(size_m) == 2:
                        _check_scale(f"rig:{sid}:{cname}", ap_id, float(size_m[0]), float(size_m[1]), ap)

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "violations": violations,
    }


def _resolve_sfx_times(sfx_entry: Any, shot_dur: float | None = None) -> list[float]:
    if not isinstance(sfx_entry, dict):
        return []
    at_times = sfx_entry.get("at_times")
    if isinstance(at_times, list) and at_times:
        return [float(x) for x in at_times]
    at = sfx_entry.get("at", "start")
    if at == "start":
        return [0.0]
    if at == "end":
        return [float(shot_dur)] if shot_dur is not None else []
    try:
        return [float(at)]
    except (TypeError, ValueError):
        return []


def _extract_arm_peak_times(char_entry: dict[str, Any], rig_part: str | None = None) -> list[float]:
    tracks = ((char_entry.get("anim") or {}).get("tracks")) or {}
    if not isinstance(tracks, dict):
        return []

    candidate_keys: list[str]
    if rig_part:
        candidate_keys = [rig_part, f"{rig_part}_deg"]
    else:
        candidate_keys = [k for k in tracks if k.startswith(("arm_upper_", "arm_lower_"))]

    peaks: list[float] = []
    for key in candidate_keys:
        pts = tracks.get(key)
        if not isinstance(pts, list) or len(pts) < 2:
            continue
        parsed = [(float(p[0]), float(p[1])) for p in pts if isinstance(p, (list, tuple)) and len(p) >= 2]
        if rig_part and key in tracks:
            # Explicit track: include interior inflection/local peak points
            for i in range(1, len(parsed) - 1):
                t_i, v_i = parsed[i]
                v_prev, v_next = parsed[i - 1][1], parsed[i + 1][1]
                if (v_i >= v_prev and v_i > v_next) or (v_i > v_prev and v_i >= v_next) or (v_i <= v_prev and v_i < v_next):
                    peaks.append(t_i)
        else:
            for i in range(1, len(parsed) - 1):
                t_i, v_i = parsed[i]
                v_prev, v_next = parsed[i - 1][1], parsed[i + 1][1]
                if (v_i >= v_prev and v_i > v_next) or (v_i > v_prev and v_i >= v_next):
                    peaks.append(t_i)
    return sorted(set(round(t, 4) for t in peaks))


def validate_action_events_sync(
    blocking: dict[str, Any],
    rig_anim: dict[str, Any] | None,
    sound: dict[str, Any] | None,
    max_impact_drift_sec: float = 0.15,
) -> dict[str, Any]:
    """Validate B03 semantic action_events (and legacy percussive bursts) against rig, prop, and SFX (<= 0.15s)."""
    errors: list[str] = []
    warnings: list[str] = []
    drifts: list[dict[str, Any]] = []
    events_checked = 0

    sfx_map = (sound or {}).get("sfx") or {}
    rig_shots = (rig_anim or {}).get("shots") or {}
    scenes = blocking.get("scenes") or {}
    top_events = blocking.get("action_events") or []

    for shot in blocking.get("shots") or []:
        if not isinstance(shot, dict):
            continue
        sid = str(shot.get("id", ""))
        shot_beats = [str(b) for b in (shot.get("beats") or [])]
        shot_dur = float(shot.get("duration_sec", 0.0)) if "duration_sec" in shot else None
        shot_rig = rig_shots.get(sid) or {}
        shot_chars = {str(c.get("name", "")): c for c in (shot_rig.get("characters") or []) if isinstance(c, dict)}

        explicit_events = list(shot.get("action_events") or [])
        for tev in top_events:
            if isinstance(tev, dict) and str(tev.get("shot", "")) == sid:
                explicit_events.append(tev)

        scene_cfg = scenes.get(str(shot.get("scene", ""))) or {}
        base_layers = {str(l.get("id", "")): dict(l) for l in (scene_cfg.get("layers") or []) if isinstance(l, dict)}
        overrides = shot.get("layer_overrides") or {}

        if explicit_events:
            for ev in explicit_events:
                if not isinstance(ev, dict):
                    continue
                ev_id = str(ev.get("id") or f"{sid}_ev")
                ev_times = [float(x) for x in ev["times_sec"]] if isinstance(ev.get("times_sec"), list) else (
                    [float(ev["time_sec"])] if "time_sec" in ev else []
                )
                if not ev_times:
                    errors.append(f"{sid} action_event '{ev_id}': wajib punya `time_sec` atau `times_sec`.")
                    continue
                events_checked += len(ev_times)

                actor_name = str(ev.get("actor", "")).strip()
                rig_part = ev.get("rig_part")
                target_prop = ev.get("target_prop")
                contact_required = bool(ev.get("contact_required", True))

                # 1. Check actor & rig track timing if explicit rig keyframes exist
                if actor_name:
                    ch_entry = shot_chars.get(actor_name)
                    if ch_entry is None:
                        errors.append(f"{sid} action_event '{ev_id}': aktor '{actor_name}' tidak ada di rig_anim.yaml.")
                    else:
                        if contact_required:
                            has_contact = (
                                bool(ch_entry.get("attached_props"))
                                or bool(ch_entry.get("part_variants"))
                                or bool(str(ev.get("contact_point", "")).strip())
                            )
                            if not has_contact:
                                errors.append(
                                    f"{sid} action_event '{ev_id}': kontak fisik wajib tetapi `{actor_name}` "
                                    f"belum memasang `attached_props`/`part_variants`/`contact_point`."
                                )
                        tracks = ((ch_entry.get("anim") or {}).get("tracks")) or {}
                        track_key = f"{rig_part}_deg" if rig_part and f"{rig_part}_deg" in tracks else rig_part
                        if track_key and track_key in tracks:
                            pts = sorted(float(p[0]) for p in tracks[track_key] if isinstance(p, (list, tuple)) and len(p) >= 2)
                            for et in ev_times:
                                if not pts:
                                    continue
                                nearest = min(abs(et - pt) for pt in pts)
                                if nearest > max_impact_drift_sec:
                                    errors.append(
                                        f"{sid} action_event '{ev_id}': rig '{actor_name}.{track_key}' melenceng "
                                        f"{nearest:.2f}s (> {max_impact_drift_sec:.2f}s) pada t={et:.2f}s."
                                    )
                                    drifts.append({"shot": sid, "event": ev_id, "target": "rig", "drift_sec": round(nearest, 3)})

                # 2. Check target prop bursts if explicitly configured on stage layer
                if target_prop:
                    merged_prop = dict(base_layers.get(str(target_prop)) or {})
                    if isinstance(overrides.get(target_prop), dict):
                        merged_prop.update(overrides[target_prop])
                    bursts = (merged_prop.get("wind_sway") or {}).get("bursts") or []
                    if bursts:
                        burst_starts = [float(b[0]) for b in bursts]
                        for et in ev_times:
                            nearest = min(abs(et - bt) for bt in burst_starts)
                            if nearest > max_impact_drift_sec:
                                errors.append(
                                    f"{sid} action_event '{ev_id}': impuls prop '{target_prop}' melenceng "
                                    f"{nearest:.2f}s (> {max_impact_drift_sec:.2f}s) pada t={et:.2f}s."
                                )
                                drifts.append({"shot": sid, "event": ev_id, "target": target_prop, "drift_sec": round(nearest, 3)})

                # 3. Check SFX sync
                sfx_beat = str(ev.get("sfx_beat") or (shot_beats[0] if shot_beats else ""))
                sfx_times_ev = ev.get("sfx_times_sec")
                if isinstance(sfx_times_ev, list):
                    sfx_times = [float(x) for x in sfx_times_ev]
                elif sfx_beat and sfx_beat in sfx_map:
                    sfx_times = _resolve_sfx_times(sfx_map[sfx_beat], shot_dur=shot_dur)
                else:
                    sfx_times = []
                    for bid in shot_beats:
                        if bid in sfx_map:
                            sfx_times.extend(_resolve_sfx_times(sfx_map[bid], shot_dur=shot_dur))

                if not sfx_times:
                    errors.append(f"{sid} action_event '{ev_id}': tidak ada pemicu SFX sound.yaml untuk beat {shot_beats}.")
                else:
                    for et in ev_times:
                        nearest = min(abs(et - st) for st in sfx_times)
                        if nearest > max_impact_drift_sec:
                            errors.append(
                                f"{sid} action_event '{ev_id}': SFX sound.yaml ({sfx_times}) melenceng "
                                f"{nearest:.2f}s (> {max_impact_drift_sec:.2f}s) dari aksi t={et:.2f}s."
                            )
                            drifts.append({"shot": sid, "event": ev_id, "target": "sfx", "drift_sec": round(nearest, 3)})
            continue

        # Legacy check when shot has wind_sway.bursts without explicit action_events (catches Kopi Pahit s03!)
        for lid, ov in overrides.items():
            if not isinstance(ov, dict):
                continue
            bursts = (ov.get("wind_sway") or {}).get("bursts") or []
            if not bursts:
                continue
            burst_starts = [float(b[0]) for b in bursts]
            events_checked += len(burst_starts)

            sfx_times: list[float] = []
            for bid in shot_beats:
                if bid in sfx_map:
                    sfx_times.extend(_resolve_sfx_times(sfx_map[bid], shot_dur=shot_dur))

            if sfx_times:
                # Every burst onset (or at least first burst vs sound.yaml trigger) must sync <= 0.15s
                drift_sfx = min(abs(burst_starts[0] - st) for st in sfx_times)
                if drift_sfx > max_impact_drift_sec:
                    errors.append(
                        f"{sid} prop '{lid}' wind_sway.bursts ({burst_starts}) tidak sinkron dengan SFX beat "
                        f"{shot_beats} ({sfx_times}): selisih {drift_sfx:.2f}s (> {max_impact_drift_sec:.2f}s)."
                    )
                    drifts.append({"shot": sid, "prop": lid, "target": "sfx", "drift_sec": round(drift_sfx, 3)})

            for cname, ch_entry in shot_chars.items():
                arm_peaks = _extract_arm_peak_times(ch_entry)
                if len(arm_peaks) < len(burst_starts):
                    continue
                for bs in burst_starts:
                    nearest = min(abs(bs - ap) for ap in arm_peaks)
                    if nearest > max_impact_drift_sec:
                        errors.append(
                            f"{sid} prop '{lid}' bursts {burst_starts} tidak sinkron dengan puncak lengan "
                            f"'{cname}' {arm_peaks}: selisih {nearest:.2f}s (> {max_impact_drift_sec:.2f}s)."
                        )
                        drifts.append({
                            "shot": sid, "prop": lid, "target": f"rig:{cname}", "drift_sec": round(nearest, 3)
                        })
                        break

    if errors:
        status = "NEEDS_FIX"
    elif events_checked == 0:
        status = "NOT_APPLICABLE"
    else:
        status = "PASS"

    return {
        "status": status,
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "events_checked": events_checked,
        "drifts": drifts,
    }


def _collect_shot_wired_variants(char_entry: dict[str, Any]) -> set[str]:
    wired: set[str] = set()
    pv = char_entry.get("part_variants") or {}
    if isinstance(pv, dict):
        for v in pv.values():
            if v:
                wired.add(str(v))
    vs = char_entry.get("variants")
    if isinstance(vs, list):
        for v in vs:
            if v:
                wired.add(str(v))
    elif isinstance(vs, dict):
        for v in vs.values():
            if v:
                wired.add(str(v))
    for ap in char_entry.get("attached_props") or []:
        if isinstance(ap, dict) and ap.get("variant"):
            wired.add(str(ap["variant"]))
    return wired


def validate_character_variants_and_poses(
    story: dict[str, Any],
    rig_anim: dict[str, Any] | None,
    blocking: dict[str, Any] | None = None,
    script: dict[str, Any] | None = None,
    story_dir: pathlib.Path | None = None,
    require_assets: bool = False,
) -> dict[str, Any]:
    """Validate story.yaml variant wiring, rig poses/orientation, expression_track, and posture alignment (B03)."""
    errors: list[str] = []
    warnings: list[str] = []
    unwired_variants: list[dict[str, str]] = []

    wired_by_char: dict[str, set[str]] = {}
    shots_rig = (rig_anim or {}).get("shots") or {}

    for sid, sdata in shots_rig.items():
        if not isinstance(sdata, dict):
            continue
        for ch in sdata.get("characters") or []:
            if not isinstance(ch, dict):
                continue
            cname = str(ch.get("name", ""))
            wired_by_char.setdefault(cname, set()).update(_collect_shot_wired_variants(ch))

            if "pose" in ch:
                pose = str(ch["pose"])
                if pose not in VALID_RIG_POSES:
                    errors.append(f"rig_anim {sid} {cname}: pose '{pose}' tidak valid (harus {sorted(VALID_RIG_POSES)}).")
            if "rot_z_deg" in ch and not isinstance(ch["rot_z_deg"], (int, float)):
                errors.append(f"rig_anim {sid} {cname}: rot_z_deg harus angka.")
            if "flip_x" in ch and not isinstance(ch["flip_x"], bool):
                errors.append(f"rig_anim {sid} {cname}: flip_x harus boolean.")

            anim = ch.get("anim") or {}
            if "expression_track" in anim:
                et = anim["expression_track"]
                if not isinstance(et, list) or not et:
                    errors.append(f"rig_anim {sid} {cname}: expression_track harus list non-kosong.")
                else:
                    prev_t = -1e-6
                    for idx, item in enumerate(et):
                        if isinstance(item, dict):
                            t_val = item.get("time_sec", item.get("t"))
                            expr_val = item.get("expression", item.get("expr"))
                        elif isinstance(item, (list, tuple)) and len(item) >= 2:
                            t_val, expr_val = item[0], item[1]
                        else:
                            errors.append(f"rig_anim {sid} {cname}: expression_track[{idx}] format invalid.")
                            continue
                        try:
                            t_num = float(t_val)
                        except (TypeError, ValueError):
                            errors.append(f"rig_anim {sid} {cname}: expression_track[{idx}] waktu tidak valid.")
                            continue
                        if t_num < prev_t:
                            errors.append(f"rig_anim {sid} {cname}: expression_track tidak urut waktu ({t_num} < {prev_t}).")
                        prev_t = t_num
                        if not str(expr_val or "").strip():
                            errors.append(f"rig_anim {sid} {cname}: expression_track[{idx}] ekspresi kosong.")

    # Check every declared variant in story.yaml is actually wired into rig_anim
    for ch_def in story.get("characters") or []:
        if not isinstance(ch_def, dict):
            continue
        cname = str(ch_def.get("name", ""))
        declared = ch_def.get("variants") or {}
        if not isinstance(declared, dict) or not declared:
            continue
        used = wired_by_char.get(cname, set())
        for vname, vrel in declared.items():
            if require_assets and story_dir is not None and vrel:
                vp = (story_dir / str(vrel)).resolve()
                if not vp.exists():
                    errors.append(f"story.yaml {cname}.variants.{vname}: aset tidak ditemukan ({vrel}).")
            if vname not in used and str(vrel) not in used:
                unwired_variants.append({"character": cname, "variant": str(vname)})
                errors.append(
                    f"story.yaml {cname}.variants.{vname} dideklarasikan tetapi belum terhubung di rig_anim.yaml (P-M5)."
                )

    # Cross-check beat posture vs rig pose if script & blocking are available
    if isinstance(script, dict) and isinstance(blocking, dict):
        shot_to_chars: dict[str, dict[str, dict]] = {}
        for sid, sdata in shots_rig.items():
            if isinstance(sdata, dict):
                shot_to_chars[sid] = {
                    str(c.get("name", "")): c for c in (sdata.get("characters") or []) if isinstance(c, dict)
                }
        for part in script.get("parts") or []:
            for beat in part.get("beats") or []:
                if not isinstance(beat, dict):
                    continue
                sid = str(beat.get("shot", ""))
                posture = beat.get("posture")
                if not sid or not posture or sid not in shot_to_chars:
                    continue
                pmap = posture if isinstance(posture, dict) else {str(beat.get("speaker", "")): posture}
                for ch_key, post_val in pmap.items():
                    ch_rig = shot_to_chars[sid].get(str(ch_key))
                    if ch_rig and "pose" in ch_rig:
                        rig_pose = str(ch_rig["pose"])
                        if post_val in VALID_RIG_POSES and rig_pose != post_val:
                            errors.append(
                                f"Postur beat {beat.get('id')} ({ch_key}={post_val}) bertentangan dengan "
                                f"pose rig di {sid} (pose={rig_pose})."
                            )

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "unwired_variants": unwired_variants,
    }


def _load_optional_yaml(path: pathlib.Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.exists():
        return None, None
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            return None, f"{path.name} harus berupa mapping YAML."
        return loaded, None
    except Exception as exc:
        return None, f"Gagal membaca {path.name}: {exc}"


def _shot_visual_fingerprint(shot: dict[str, Any], shot_rig: dict[str, Any] | None) -> str:
    if shot.get("reuse_clip") or shot.get("clip_path"):
        key = {"clip": str(shot.get("reuse_clip") or shot.get("clip_path"))}
    else:
        key = {
            "scene": shot.get("scene"),
            "cameras": shot.get("cameras"),
            "layer_overrides": shot.get("layer_overrides"),
            "lights_override": shot.get("lights_override"),
            "rig": shot_rig or {},
        }
    return json.dumps(key, sort_keys=True, ensure_ascii=False)


def validate_continuity_manifest(
    ep: Episode,
    blocking_path: pathlib.Path | None = None,
    rig_anim_path: pathlib.Path | None = None,
    require_assets: bool = False,
) -> dict[str, Any]:
    """Validate A09 10-field continuity manifest + B03/B04/reuse contracts on an Episode."""
    errors: list[str] = []
    warnings: list[str] = []
    missing_continuity_data: list[str] = []
    findings: list[dict[str, Any]] = []
    reuse_violations: list[dict[str, Any]] = []

    def add_issue(msg: str, severity: str = "critical", missing: bool = False, timestamp: str = "00:00") -> None:
        if missing and msg not in missing_continuity_data:
            missing_continuity_data.append(msg)
        if severity == "minor":
            warnings.append(msg)
        else:
            errors.append(msg)
        findings.append(_make_cont_finding(severity=severity, evidence=msg, timestamp=timestamp))

    b_path = blocking_path or (ep.dir / "blocking.yaml")
    r_path = rig_anim_path or (ep.dir / "rig_anim.yaml")
    blocking, b_err = _load_optional_yaml(b_path)
    rig_anim, r_err = _load_optional_yaml(r_path)

    if b_err:
        add_issue(b_err, severity="critical", missing=True)
    if blocking is None:
        add_issue(f"blocking.yaml tidak ditemukan ({b_path}); data kontinuitas shot hilang.", severity="critical", missing=True)
    if r_err:
        add_issue(r_err, severity="critical", missing=True)

    story_chars = {
        str(c.get("name", "")): c
        for c in (ep.story.get("characters") or [])
        if isinstance(c, dict) and c.get("name")
    }
    physical_char_names = [n for n in story_chars if n != "narrator"]
    voices = ep.story.get("gemini_voices") or {}

    if rig_anim is None and physical_char_names:
        add_issue(
            f"rig_anim.yaml tidak ditemukan ({r_path}) untuk karakter fisik {physical_char_names}.",
            severity="critical",
            missing=True,
        )

    shots = (blocking or {}).get("shots") or []
    shot_map = {str(s.get("id", "")): s for s in shots if isinstance(s, dict) and s.get("id")}
    rig_shots = (rig_anim or {}).get("shots") or {}

    # 1. Validate blocking.yaml shots (intent MANDATORY, shot_type, eyeline, structured reveal)
    seen_specs: dict[str, tuple[int, str, dict[str, Any] | None]] = {}
    beat_by_id = {b.id: b for b in ep.beats}

    for s_idx, shot in enumerate(shots):
        if not isinstance(shot, dict):
            add_issue(f"blocking.yaml shots[{s_idx}] harus mapping.", severity="critical")
            continue
        sid = str(shot.get("id") or f"shot_{s_idx}")

        intent = shot.get("intent")
        if not intent or not isinstance(intent, str) or not intent.strip():
            add_issue(f"{sid}: `intent` wajib diisi pada setiap shot.", severity="critical", missing=True)
        elif intent not in SHOT_INTENTS:
            add_issue(
                f"{sid}: `intent` '{intent}' di luar enum terkunci {sorted(SHOT_INTENTS)}.",
                severity="critical",
            )

        if "shot_type" in shot and shot["shot_type"] is not None:
            st = str(shot["shot_type"])
            if st not in SHOT_TYPES:
                add_issue(f"{sid}: `shot_type` '{st}' tidak valid ({sorted(SHOT_TYPES)}).", severity="critical")

        if "eyeline" in shot and shot["eyeline"] is not None:
            el = str(shot["eyeline"])
            if el not in EYELINES:
                add_issue(f"{sid}: `eyeline` '{el}' tidak valid ({sorted(EYELINES)}).", severity="critical")

        if "reveal" in shot and shot["reveal"] is not None:
            rev = shot["reveal"]
            if not isinstance(rev, dict):
                add_issue(f"{sid}: `reveal` harus berupa object {{type, timing}}, bukan {type(rev).__name__}.", severity="critical")
            else:
                rtype = rev.get("type")
                rtiming = rev.get("timing")
                if rtype not in REVEAL_TYPES:
                    add_issue(f"{sid}: `reveal.type` '{rtype}' tidak valid ({sorted(REVEAL_TYPES)}).", severity="critical")
                elif rtype == "none":
                    if rtiming is not None:
                        add_issue(f"{sid}: `reveal.timing` harus null saat `reveal.type == 'none'`.", severity="critical")
                else:
                    if not isinstance(rtiming, str) or not rtiming.strip():
                        add_issue(
                            f"{sid}: `reveal.timing` wajib diisi saat `reveal.type == '{rtype}'`.",
                            severity="critical",
                            missing=True,
                        )

        # Full-video identical clip/shot reuse check (non-consecutive + consecutive)
        s_beats = [str(bid) for bid in (shot.get("beats") or [])]
        shot_lt = None
        for bid in s_beats:
            if bid in beat_by_id and isinstance(beat_by_id[bid].raw.get("location_time"), dict):
                shot_lt = beat_by_id[bid].raw["location_time"]
                break
        fp = _shot_visual_fingerprint(shot, rig_shots.get(sid))
        if fp in seen_specs:
            first_idx, first_sid, first_lt = seen_specs[fp]
            is_callback = (shot.get("intent") == "callback") or bool(shot.get("callback_of"))
            if not is_callback:
                msg = (
                    f"{sid} identik dengan shot sebelumnya '{first_sid}' (index {first_idx} -> {s_idx}) "
                    f"tanpa `intent: callback` / `callback_of`."
                )
                add_issue(msg, severity="critical")
                reuse_violations.append({"shot_id": sid, "matches": first_sid, "reason": "unlogged_reuse"})
            elif first_lt and shot_lt and first_lt != shot_lt and not str(shot.get("callback_reason", "")).strip():
                msg = (
                    f"{sid} memakai callback lintas location_time ({first_lt} -> {shot_lt}) tanpa `callback_reason`."
                )
                add_issue(msg, severity="major")
                reuse_violations.append({"shot_id": sid, "matches": first_sid, "reason": "cross_location_time"})
        else:
            seen_specs[fp] = (s_idx, sid, shot_lt)

    # 2. Validate per-beat continuity across script.yaml
    scene_count = len((blocking or {}).get("scenes") or {})
    prev_wardrobe: dict[str, str] = {}
    for cname, cdef in story_chars.items():
        if cdef.get("wardrobe"):
            prev_wardrobe[cname] = str(cdef["wardrobe"])

    prev_props: dict[str, tuple[str, str, str]] = {}
    prev_postures: dict[str, str] = {}
    prev_scene: str | None = None

    for b in ep.beats:
        raw = b.raw or {}
        action_val = str(raw.get("action") or "").strip()
        trans_val = raw.get("transition")
        if trans_val is not None:
            if str(trans_val) not in TRANSITIONS:
                add_issue(f"{b.id}: `transition` '{trans_val}' tidak valid ({sorted(TRANSITIONS)}).", severity="critical")
        has_transition_reason = bool(action_val) or (str(trans_val or "") == "implied")

        # 2a. character / speaker / characters_in_scene
        if b.speaker == "narrator":
            if "narrator" not in voices:
                add_issue(f"{b.id}: speaker `narrator` belum punya definisi `gemini_voices.narrator`.", severity="critical", missing=True)
        elif b.speaker not in story_chars:
            add_issue(f"{b.id}: speaker '{b.speaker}' tidak terdaftar di `story.yaml` `characters:`.", severity="critical", missing=True)

        chars_in_scene = raw.get("characters_in_scene")
        if chars_in_scene is not None:
            if not isinstance(chars_in_scene, list):
                add_issue(f"{b.id}: `characters_in_scene` harus list.", severity="critical")
            else:
                for cname in chars_in_scene:
                    cn = str(cname)
                    if cn == "narrator":
                        continue
                    cdef = story_chars.get(cn)
                    if cdef is None:
                        add_issue(
                            f"{b.id}: karakter fisik '{cn}' di `characters_in_scene` tidak ada di `story.yaml`.",
                            severity="critical",
                            missing=True,
                        )
                    else:
                        has_ref = bool(cdef.get("turnaround") or cdef.get("parts_sheets"))
                        if not has_ref:
                            add_issue(
                                f"{b.id}: karakter fisik '{cn}' di `story.yaml` wajib punya `turnaround` atau `parts_sheets`.",
                                severity="critical",
                                missing=True,
                            )
                        elif require_assets:
                            ref_rel = cdef.get("turnaround")
                            if ref_rel and not (ep.story_dir / str(ref_rel)).exists():
                                add_issue(
                                    f"{b.id}: aset turnaround karakter '{cn}' tidak ditemukan ({ref_rel}).",
                                    severity="critical",
                                    missing=True,
                                )

        # Verify characters in rig_anim for this shot exist in story.yaml
        shot_rig = rig_shots.get(b.shot) or {}
        rig_char_names = {str(c.get("name", "")) for c in (shot_rig.get("characters") or []) if isinstance(c, dict)}
        for rcn in rig_char_names:
            cdef = story_chars.get(rcn)
            if cdef is None:
                add_issue(f"{b.id} ({b.shot}): karakter rig '{rcn}' tidak terdaftar di `story.yaml`.", severity="critical")
            elif not (cdef.get("turnaround") or cdef.get("parts_sheets")):
                add_issue(
                    f"{b.id} ({b.shot}): karakter rig '{rcn}' di `story.yaml` wajib punya `turnaround` atau `parts_sheets`.",
                    severity="critical",
                    missing=True,
                )

        # 2b. wardrobe
        w_raw = raw.get("wardrobe")
        if w_raw is not None:
            w_map = w_raw if isinstance(w_raw, dict) else {b.speaker: w_raw}
            for wk, wv in w_map.items():
                wk_s = str(wk)
                if wk_s != "narrator" and wk_s not in story_chars:
                    add_issue(f"{b.id}: wardrobe merujuk karakter tidak dikenal '{wk_s}'.", severity="critical")
                    continue
                norm_w = prev_wardrobe.get(wk_s, "default") if str(wv) == "default" else str(wv).strip()
                if not norm_w:
                    add_issue(f"{b.id}: wardrobe untuk '{wk_s}' kosong.", severity="critical", missing=True)
                    continue
                if wk_s in prev_wardrobe and norm_w != prev_wardrobe[wk_s] and not has_transition_reason:
                    add_issue(
                        f"{b.id}: wardrobe '{wk_s}' berubah ('{prev_wardrobe[wk_s]}' -> '{norm_w}') "
                        f"tanpa `action` atau `transition: implied`.",
                        severity="critical",
                    )
                prev_wardrobe[wk_s] = norm_w

        # 2c. props
        p_raw = raw.get("props")
        if p_raw is not None:
            if not isinstance(p_raw, list):
                add_issue(f"{b.id}: `props` harus list of objects.", severity="critical")
            else:
                for pidx, pitem in enumerate(p_raw):
                    if not isinstance(pitem, dict):
                        add_issue(f"{b.id}: `props[{pidx}]` harus object mapping.", severity="critical")
                        continue
                    pname = str(pitem.get("name") or "").strip()
                    pstate = str(pitem.get("state") or "").strip()
                    powner = str(pitem.get("owner") or "").strip()
                    ploc = str(pitem.get("location") or "").strip()
                    if not pname:
                        add_issue(f"{b.id}: `props[{pidx}]` kehilangan `name`.", severity="critical", missing=True)
                        continue
                    if not pstate:
                        add_issue(f"{b.id}: prop '{pname}' kehilangan `state`.", severity="critical", missing=True)
                    elif pstate not in PROP_STATES:
                        add_issue(f"{b.id}: prop '{pname}' punya `state` invalid '{pstate}'.", severity="critical")
                    if not powner:
                        add_issue(f"{b.id}: prop '{pname}' kehilangan `owner`.", severity="critical", missing=True)
                    elif powner not in story_chars and powner not in {"narrator", "none", "unknown"}:
                        add_issue(f"{b.id}: prop '{pname}' owner '{powner}' tidak dikenal.", severity="critical")
                    if not ploc:
                        add_issue(f"{b.id}: prop '{pname}' kehilangan `location`.", severity="critical", missing=True)

                    if pstate and powner and ploc:
                        cur_tuple = (pstate, powner, ploc)
                        if pname in prev_props and cur_tuple != prev_props[pname] and not has_transition_reason:
                            add_issue(
                                f"{b.id}: prop '{pname}' berubah state/owner/location "
                                f"{prev_props[pname]} -> {cur_tuple} tanpa `action` atau `transition: implied`.",
                                severity="critical",
                            )
                        prev_props[pname] = cur_tuple

        # 2d. posture
        post_raw = raw.get("posture")
        if post_raw is not None:
            pmap = post_raw if isinstance(post_raw, dict) else {b.speaker: post_raw}
            for pk, pv in pmap.items():
                pk_s = str(pk)
                pv_s = str(pv).strip()
                if pv_s not in POSTURES:
                    add_issue(f"{b.id}: `posture` '{pv_s}' untuk '{pk_s}' tidak valid ({sorted(POSTURES)}).", severity="critical")
                    continue
                if pk_s in prev_postures and pv_s != prev_postures[pk_s] and not has_transition_reason:
                    add_issue(
                        f"{b.id}: posture '{pk_s}' berubah ({prev_postures[pk_s]} -> {pv_s}) "
                        f"tanpa `action` atau `transition: implied`.",
                        severity="critical",
                    )
                prev_postures[pk_s] = pv_s

        # 2e. location_time
        cur_scene = str((shot_map.get(b.shot) or {}).get("scene") or "") or None
        lt_raw = raw.get("location_time")
        if lt_raw is not None:
            if not isinstance(lt_raw, dict):
                add_issue(f"{b.id}: `location_time` harus mapping {{location, time}}.", severity="critical")
            else:
                loc = str(lt_raw.get("location") or "").strip()
                tm = str(lt_raw.get("time") or "").strip()
                if not loc:
                    add_issue(f"{b.id}: `location_time.location` kosong.", severity="critical", missing=True)
                if tm not in TIME_OF_DAY:
                    add_issue(f"{b.id}: `location_time.time` '{tm}' tidak valid ({sorted(TIME_OF_DAY)}).", severity="critical")
        elif scene_count >= 2 and cur_scene and prev_scene and cur_scene != prev_scene:
            add_issue(
                f"{b.id}: berpindah scene ({prev_scene} -> {cur_scene}) tanpa data `location_time`.",
                severity="critical",
                missing=True,
            )
        if cur_scene:
            prev_scene = cur_scene

        # 2f. beat-level optional shot_type, eyeline, intent, reveal
        if raw.get("shot_type") is not None and str(raw["shot_type"]) not in SHOT_TYPES:
            add_issue(f"{b.id}: `shot_type` '{raw['shot_type']}' tidak valid.", severity="critical")
        if raw.get("eyeline") is not None and str(raw["eyeline"]) not in EYELINES:
            add_issue(f"{b.id}: `eyeline` '{raw['eyeline']}' tidak valid.", severity="critical")
        if raw.get("intent") is not None and str(raw["intent"]) not in SHOT_INTENTS:
            add_issue(f"{b.id}: `intent` '{raw['intent']}' tidak valid.", severity="critical")
        if raw.get("reveal") is not None:
            rev = raw["reveal"]
            if not isinstance(rev, dict):
                add_issue(f"{b.id}: `reveal` harus object {{type, timing}}.", severity="critical")
            else:
                rtype = rev.get("type")
                rtiming = rev.get("timing")
                if rtype not in REVEAL_TYPES:
                    add_issue(f"{b.id}: `reveal.type` '{rtype}' tidak valid.", severity="critical")
                elif rtype == "none" and rtiming is not None:
                    add_issue(f"{b.id}: `reveal.timing` harus null saat `type == 'none'`.", severity="critical")
                elif rtype != "none" and (not isinstance(rtiming, str) or not rtiming.strip()):
                    add_issue(f"{b.id}: `reveal.timing` wajib diisi saat `type != 'none'`.", severity="critical", missing=True)

    # 3. Prop scales & sockets (B04)
    prop_check = (
        validate_prop_scales_and_sockets(blocking, rig_anim=rig_anim)
        if blocking is not None
        else {"status": "NOT_CHECKED", "pass": False, "errors": ["blocking.yaml tidak tersedia untuk cek prop."], "warnings": [], "violations": []}
    )
    if "status" not in prop_check:
        prop_check["status"] = "NEEDS_FIX" if prop_check["errors"] else "PASS"
    for perr in prop_check["errors"]:
        add_issue(perr, severity="critical")

    # 3b. Stage schema check: reject obsolete `stage_layers` or accidental empty `layers`
    if blocking is not None and isinstance(blocking.get("scenes"), dict):
        for sc_id, sc_cfg in blocking["scenes"].items():
            if not isinstance(sc_cfg, dict):
                continue
            if "stage_layers" in sc_cfg:
                add_issue(
                    f"Scene '{sc_id}' memakai key usang 'stage_layers' (wajib 'layers' + 'ground').",
                    severity="critical",
                )
            elif not (sc_cfg.get("layers") or []) and not bool(sc_cfg.get("intentional_empty_stage")):
                add_issue(
                    f"Scene '{sc_id}' memiliki 0 layer aktif tanpa 'intentional_empty_stage: true'.",
                    severity="critical",
                )

    # 4. Semantic action_events / burst SFX sync (B03)
    action_sync_check = (
        validate_action_events_sync(blocking, rig_anim=rig_anim, sound=ep.sound)
        if blocking is not None
        else {"status": "NOT_CHECKED", "pass": False, "errors": [], "warnings": [], "events_checked": 0, "drifts": []}
    )
    req_action_beats = [
        b.id for b in ep.beats
        if bool((b.raw or {}).get("requires_action_event"))
    ]
    if req_action_beats and action_sync_check.get("events_checked", 0) == 0:
        msg = (
            f"Narasi membutuhkan interaksi properti pada beat {req_action_beats}, "
            "tetapi action_events kosong (status NEEDS_FIX, bukan NOT_APPLICABLE)."
        )
        action_sync_check["status"] = "NEEDS_FIX"
        action_sync_check["pass"] = False
        action_sync_check["errors"].append(msg)
    for aerr in action_sync_check["errors"]:
        add_issue(aerr, severity="critical")

    # 5. Character variants, poses & expression_track (B03)
    variants_pose_check = validate_character_variants_and_poses(
        ep.story,
        rig_anim=rig_anim,
        blocking=blocking,
        script=ep.script,
        story_dir=ep.story_dir,
        require_assets=require_assets,
    )
    for verr in variants_pose_check["errors"]:
        add_issue(verr, severity="critical")

    has_crit = any(f["severity"] == "critical" for f in findings)
    has_maj = any(f["severity"] == "major" for f in findings)
    if has_crit or missing_continuity_data or errors:
        status = "NEEDS_FIX"
    elif has_maj:
        status = "PENDING_REVIEW"
    else:
        status = "PASS"

    return {
        "episode": f"{ep.slug}/{ep.ep_name}",
        "status": status,
        "pass": status == "PASS",
        "shots_checked": len(shots),
        "beats_checked": len(ep.beats),
        "missing_continuity_data": missing_continuity_data,
        "errors": errors,
        "warnings": warnings,
        "findings": findings,
        "prop_check": prop_check,
        "action_sync_check": action_sync_check,
        "variants_pose_check": variants_pose_check,
        "reuse_violations": reuse_violations,
    }
