"""Unified Three-Layer QC & Release Gate for PCHKM (V3 Locked Shared Schema).

Implements docs/06-shared-schema.md & RULES.md Section 6:
- Three independent sections: `technical`, `creative`, `market` (lowercase keys).
- Locked status values: PASS, PENDING_REVIEW, NEEDS_FIX, NOT_EVALUATED (Market only).
- Mandatory finding fields: timestamp, severity (critical|major|minor), evidence, decision, reviewer (!= maker).
- Hash-bound QC PASS: every PASS binds to `bundle_sha256` over final media/audio/subtitle/manifests.
- Any change in outputs invalidates QC PASS back to PENDING_REVIEW and blocks publish.
- Tracks total production lead time from approved script to ready-to-publish.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import tempfile
from typing import Any

import yaml
from PIL import Image, ImageDraw

from engine.opening_audio_check import check_opening_audio

from .common import Episode, measure_loudness, probe_duration, probe_video_stream, run_cmd
from .encode import validate_final_loudness
from .sound import validate_sound_config
from .story_check import check_story
from .youtube_check import check_youtube_packaging

SHORTS_HARD_MAX_SEC = 175.0
LUFS_TARGET = -14.0
LUFS_TOL = 1.0
TP_MAX_DBTP = -1.5

SCHEMA_VERSION = "v3-locked"
QC_SECTIONS = ("technical", "creative", "market")
QC_STATUSES = ("PASS", "PENDING_REVIEW", "NEEDS_FIX", "NOT_EVALUATED")
FINDING_SEVERITIES = ("critical", "major", "minor")
REQUIRED_FINDING_FIELDS = ("timestamp", "severity", "evidence", "decision", "reviewer")


def sha256_file(path: pathlib.Path) -> str:
    """Return lowercase SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def compute_artifact_hashes(
    ep: Episode,
    video_mp4: pathlib.Path | None = None,
    audio_path: pathlib.Path | None = None,
    subtitle_path: pathlib.Path | None = None,
    subtitle_timing_report: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Hash present final outputs and episode manifests into a deterministic bundle SHA-256."""
    files: dict[str, str] = {}
    rep_p = subtitle_timing_report or (subtitle_path.with_suffix(".timing.json") if subtitle_path is not None else None)
    media_candidates: list[tuple[str, pathlib.Path | None]] = [
        ("video_mp4", video_mp4),
        ("audio_mix", audio_path),
        ("subtitle", subtitle_path),
        ("subtitle_timing", rep_p),
    ]
    for key, p in media_candidates:
        if p is not None and p.exists() and p.is_file():
            files[key] = sha256_file(p)

    manifest_candidates: list[tuple[str, pathlib.Path]] = [
        ("story.yaml", ep.story_dir / "story.yaml"),
        ("script.yaml", ep.dir / "script.yaml"),
        ("styles.yaml", ep.dir / "styles.yaml"),
        ("sound.yaml", ep.dir / "sound.yaml"),
        ("blocking.yaml", ep.dir / "blocking.yaml"),
        ("rig_anim.yaml", ep.dir / "rig_anim.yaml"),
        ("publish.md", ep.dir / "publish.md"),
    ]
    for key, p in manifest_candidates:
        if p.exists() and p.is_file():
            files[key] = sha256_file(p)

    bundle_payload = json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")
    bundle_sha256 = hashlib.sha256(bundle_payload).hexdigest()
    return {
        "files": files,
        "bundle_sha256": bundle_sha256,
    }


def make_finding(
    timestamp: str,
    severity: str,
    evidence: str,
    decision: str = "",
    reviewer: str = "pchkm-technical-auto",
) -> dict[str, Any]:
    """Create a schema-compliant finding dictionary."""
    if severity not in FINDING_SEVERITIES:
        raise ValueError(f"Severity tidak valid '{severity}'; wajib salah satu dari {FINDING_SEVERITIES}.")
    return {
        "timestamp": str(timestamp),
        "severity": severity,
        "evidence": str(evidence),
        "decision": str(decision),
        "reviewer": str(reviewer),
    }


def validate_finding(finding: dict[str, Any], maker: str | None = None) -> list[str]:
    """Validate mandatory finding schema, exact severity casing, and reviewer != maker."""
    errs: list[str] = []
    if not isinstance(finding, dict):
        return ["Finding harus berupa object/mapping."]
    for field in REQUIRED_FINDING_FIELDS:
        if field not in finding:
            errs.append(f"Finding kekurangan field wajib '{field}'.")
    if errs:
        return errs

    ts = str(finding.get("timestamp") or "").strip()
    if not ts:
        errs.append("Finding `timestamp` tidak boleh kosong.")
    sev = finding.get("severity")
    if sev not in FINDING_SEVERITIES:
        errs.append(f"Finding `severity` tidak valid ({sev!r}); wajib exact lowercase {FINDING_SEVERITIES}.")
    ev = str(finding.get("evidence") or "").strip()
    if not ev:
        errs.append("Finding `evidence` tidak boleh kosong.")
    if finding.get("decision") is None:
        errs.append("Finding `decision` tidak boleh null (gunakan string kosong jika belum diputuskan).")
    rev = str(finding.get("reviewer") or "").strip()
    if not rev:
        errs.append("Finding `reviewer` tidak boleh kosong.")
    elif maker and rev.lower() == maker.strip().lower():
        errs.append(f"Finding `reviewer` ({rev}) tidak boleh sama dengan pembuat video ({maker}).")
    return errs


def _parse_iso_dt(value: Any) -> datetime.datetime | None:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt


def compute_lead_time(lead_time: dict[str, Any] | None) -> dict[str, Any]:
    """Compute total production lead time from approved script timestamp to ready-to-publish."""
    src = lead_time if isinstance(lead_time, dict) else {}
    approved_raw = src.get("script_approved_at")
    ready_raw = src.get("ready_to_publish_at")
    approved_dt = _parse_iso_dt(approved_raw)
    ready_dt = _parse_iso_dt(ready_raw)

    total_sec: float | None = None
    total_hours: float | None = None
    if approved_dt is not None and ready_dt is not None:
        delta = (ready_dt - approved_dt).total_seconds()
        total_sec = round(delta, 2)
        total_hours = round(delta / 3600.0, 3)

    return {
        "script_approved_at": approved_raw if isinstance(approved_raw, str) else None,
        "ready_to_publish_at": ready_raw if isinstance(ready_raw, str) else None,
        "total_lead_time_sec": total_sec,
        "total_lead_time_hours": total_hours,
    }


def evaluate_release_gate(
    qc: dict[str, Any],
    current_bundle_sha256: str,
    maker: str | None = None,
) -> dict[str, Any]:
    """Enforce V3 release gate: missing/pending/needs_fix/invalid/stale-hash blocks publish."""
    reasons: list[str] = []

    if not isinstance(qc, dict):
        return {
            "ready_to_publish": False,
            "reasons": ["QC report tidak valid atau kosong."],
            "section_statuses": {},
        }

    for sec_name in ("technical", "creative"):
        sec = qc.get(sec_name)
        if not isinstance(sec, dict):
            reasons.append(f"Section `{sec_name}` hilang (missing QC memblokir publish).")
            continue

        status = sec.get("status")
        if status not in QC_STATUSES:
            reasons.append(f"Section `{sec_name}` punya status tidak valid ({status!r}); memblokir publish.")
            continue
        if status == "NOT_EVALUATED":
            reasons.append(f"Section `{sec_name}` berstatus `NOT_EVALUATED` (tidak sah untuk {sec_name}); memblokir publish.")
            continue

        findings = sec.get("findings")
        if findings is None:
            findings = []
        if not isinstance(findings, list):
            reasons.append(f"Section `{sec_name}.findings` harus berupa list.")
            continue

        if sec_name == "creative":
            top_rev = str(sec.get("reviewer") or "").strip()
            if not top_rev:
                reasons.append("Section `creative.reviewer` kosong (wajib independent reviewer != maker).")
            elif maker and top_rev.lower() == maker.strip().lower():
                reasons.append(f"Section `creative.reviewer` ({top_rev}) tidak boleh sama dengan maker ({maker}).")

        for idx, f in enumerate(findings):
            ferrs = validate_finding(f, maker=maker)
            for fe in ferrs:
                reasons.append(f"{sec_name}.findings[{idx}]: {fe}")
            if status == "PASS" and isinstance(f, dict) and not str(f.get("decision") or "").strip():
                reasons.append(
                    f"{sec_name}.findings[{idx}] masih belum punya `decision`; status tidak boleh `PASS`."
                )

        if sec_name == "technical" and status == "PASS":
            unresolved = [
                (idx, f.get("severity"))
                for idx, f in enumerate(findings)
                if isinstance(f, dict) and f.get("severity") in {"critical", "major"}
            ]
            if unresolved:
                sec["recorded_status"] = "PASS"
                sec["status"] = "NEEDS_FIX"
                for u_idx, u_sev in unresolved:
                    reasons.append(
                        f"technical.findings[{u_idx}] masih berisi kegagalan teknis ({u_sev}); "
                        f"Technical PASS ditolak tanpa override meskipun decision terisi."
                    )
                continue

        if status == "PASS":
            recorded_hash = sec.get("bound_bundle_sha256")
            if not recorded_hash or recorded_hash != current_bundle_sha256:
                sec["recorded_status"] = "PASS"
                sec["status"] = "PENDING_REVIEW"
                sec["hash_valid"] = False
                inv_msg = (
                    f"QC `{sec_name}` dibatalkan ke PENDING_REVIEW karena `bound_bundle_sha256` "
                    f"({recorded_hash}) tidak cocok dengan output saat ini ({current_bundle_sha256})."
                )
                findings.append(
                    make_finding(
                        timestamp="00:00",
                        severity="major",
                        evidence=inv_msg,
                        decision="",
                        reviewer="pchkm-release-gate",
                    )
                )
                sec["findings"] = findings
                reasons.append(inv_msg)
            else:
                sec["hash_valid"] = True
        else:
            reasons.append(f"Section `{sec_name}` berstatus `{status}` (wajib `PASS` sebelum publish).")

    market = qc.get("market")
    if market is not None:
        if not isinstance(market, dict):
            reasons.append("Section `market` harus berupa object/mapping.")
        else:
            m_status = market.get("status")
            if m_status not in QC_STATUSES:
                reasons.append(f"Section `market` punya status tidak valid ({m_status!r}); memblokir publish.")

    section_statuses = {
        k: (qc[k].get("status") if isinstance(qc.get(k), dict) else "MISSING")
        for k in QC_SECTIONS
    }
    return {
        "ready_to_publish": len(reasons) == 0,
        "reasons": reasons,
        "section_statuses": section_statuses,
    }


def _load_optional_yaml_mapping(path: pathlib.Path | None) -> dict[str, Any] | None:
    if path is None or not path.exists():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"status": "INVALID"}
    return data


def build_mute_contact_sheet(
    mp4_path: pathlib.Path,
    out_png: pathlib.Path,
    samples: int = 9,
    cols: int = 3,
    thumb_w: int = 420,
) -> pathlib.Path:
    """Extract evenly spaced video frames into a dark contact sheet for mandatory mute visual QA."""
    dur = max(0.2, probe_duration(mp4_path))
    times = [round((dur * (i + 0.5)) / samples, 3) for i in range(samples)]
    with tempfile.TemporaryDirectory(prefix="pchkm_sheet_") as tmp:
        tmp_p = pathlib.Path(tmp)
        imgs: list[tuple[float, Image.Image]] = []
        for idx, ts in enumerate(times):
            fp = tmp_p / f"s_{idx:02d}.png"
            run_cmd(
                ["ffmpeg", "-y", "-ss", f"{ts:.3f}", "-i", str(mp4_path), "-frames:v", "1", str(fp)],
                f"contact frame {idx}",
            )
            im = Image.open(fp).convert("RGB")
            th = int(round(im.height * (thumb_w / im.width)))
            imgs.append((ts, im.resize((thumb_w, th), Image.Resampling.LANCZOS)))

        rows = (len(imgs) + cols - 1) // cols
        cell_w = thumb_w + 16
        cell_h = imgs[0][1].height + 34
        sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (16, 20, 24))
        draw = ImageDraw.Draw(sheet)
        for idx, (ts, im) in enumerate(imgs):
            r, c = divmod(idx, cols)
            ox, oy = c * cell_w + 8, r * cell_h + 24
            sheet.paste(im, (ox, oy))
            draw.text((ox, oy - 18), f"t = {ts:05.2f}s (mute QA)", fill=(224, 214, 184))
        out_png.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_png, optimize=True)
    return out_png


def review_video_file(
    mp4_path: pathlib.Path,
    is_short: bool = True,
    check_freeze: bool = False,
    allowed_freeze_windows: list[tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """Run deterministic technical checks (CFR 24, <=2:55 Shorts cap, LUFS/TP all formats, 0-3s audio, freeze)."""
    failures: list[str] = []
    vinfo = probe_video_stream(mp4_path)
    dur = probe_duration(mp4_path)
    loud = measure_loudness(mp4_path)
    opening = check_opening_audio(mp4_path)

    if vinfo.get("r_frame_rate") != "24/1" or vinfo.get("avg_frame_rate") != "24/1":
        failures.append(
            f"Video bukan CFR 24 fps: r_frame_rate={vinfo.get('r_frame_rate')}, avg={vinfo.get('avg_frame_rate')}."
        )
    if vinfo.get("pix_fmt") != "yuv420p":
        failures.append(f"pix_fmt bukan yuv420p: {vinfo.get('pix_fmt')}.")
    if is_short and dur > SHORTS_HARD_MAX_SEC:
        failures.append(f"Durasi Short {dur:.2f}s melebihi batas keras {SHORTS_HARD_MAX_SEC:.0f}s (2:55).")
    if abs(loud["lufs"] - LUFS_TARGET) > LUFS_TOL:
        failures.append(f"Loudness {loud['lufs']:.2f} LUFS di luar target -14.0 +/- 1.0 LUFS.")
    if loud["true_peak_dbtp"] > TP_MAX_DBTP:
        failures.append(f"True peak {loud['true_peak_dbtp']:.2f} dBTP melampaui batas <= -1.5 dBTP.")
    if not opening["pass"]:
        failures.extend(opening["reasons"])

    freezes: list[dict[str, Any]] = []
    if check_freeze:
        from .mux import detect_unintended_freezes

        freezes = detect_unintended_freezes(
            mp4_path, min_freeze_sec=2.0, allowed_windows=allowed_freeze_windows
        )
        for fr in freezes:
            failures.append(
                f"Unintended freeze terdeteksi ({fr['start_sec']:.2f}s..{fr['end_sec']:.2f}s, {fr['duration_sec']:.2f}s)."
            )

    return {
        "file": str(mp4_path),
        "duration_sec": round(dur, 3),
        "video": vinfo,
        "loudness": loud,
        "opening_audio": opening,
        "freezes": freezes,
        "failures": failures,
        "pass": len(failures) == 0,
    }


def review_episode(
    ep: Episode,
    video_mp4: pathlib.Path | None = None,
    is_short: bool = True,
    make_contact_sheet: bool = True,
    audio_path: pathlib.Path | None = None,
    subtitle_path: pathlib.Path | None = None,
    creative_qc: dict[str, Any] | None = None,
    market_qc: dict[str, Any] | None = None,
    maker: str = "agoy",
    lead_time: dict[str, Any] | None = None,
    check_av_sync: bool = False,
    check_freeze: bool = False,
    allowed_freeze_windows: list[tuple[float, float]] | None = None,
    subtitle_timing_report: pathlib.Path | None = None,
    check_continuity: bool = False,
    release_gate: bool = False,
) -> dict[str, Any]:
    """Run permanent Three-Layer QC across technical, creative, and market layers with hash-bound PASS."""
    if release_gate:
        check_av_sync = True
        check_freeze = True
        check_continuity = True

    story_rep = check_story(ep)
    yt_rep = check_youtube_packaging(ep)
    sound_errs = validate_sound_config(ep)

    video_rep: dict[str, Any] | None = None
    contact_sheet_path: str | None = None
    sub_rep: dict[str, Any] | None = None
    av_sync_rep: dict[str, Any] | None = None
    cont_rep: dict[str, Any] | None = None
    tech_findings: list[dict[str, Any]] = []
    has_needs_fix = False
    has_pending = False

    if video_mp4 is not None:
        if video_mp4.exists():
            video_rep = review_video_file(
                video_mp4,
                is_short=is_short,
                check_freeze=check_freeze,
                allowed_freeze_windows=allowed_freeze_windows,
            )
            if make_contact_sheet:
                cs_out = ep.output_dir / f"{video_mp4.stem}_mute_contact.png"
                build_mute_contact_sheet(video_mp4, cs_out)
                contact_sheet_path = str(cs_out)
        else:
            has_needs_fix = True
            tech_findings.append(
                make_finding(
                    timestamp="00:00",
                    severity="critical",
                    evidence=f"File video final tidak ditemukan: {video_mp4}",
                    decision="",
                    reviewer="pchkm-technical-auto",
                )
            )
    elif release_gate:
        has_needs_fix = True
        tech_findings.append(
            make_finding(
                timestamp="00:00",
                severity="critical",
                evidence="Release gate mewajibkan bukti video final (--video); missing evidence tidak boleh PASS.",
                decision="",
                reviewer="pchkm-technical-auto",
            )
        )

    if audio_path is not None:
        if not audio_path.exists():
            has_needs_fix = True
            tech_findings.append(
                make_finding(
                    timestamp="00:00",
                    severity="critical",
                    evidence=f"File audio mix tidak ditemukan: {audio_path}",
                    decision="",
                    reviewer="pchkm-technical-auto",
                )
            )
        elif release_gate:
            loud_rep = validate_final_loudness(audio_path)
            if not loud_rep["pass"]:
                has_needs_fix = True
                for lr in loud_rep.get("reasons") or ["Audio mix gagal validasi loudness A08."]:
                    tech_findings.append(
                        make_finding(
                            timestamp="00:00",
                            severity="critical",
                            evidence=f"audio_mix loudness error: {lr}",
                            decision="",
                            reviewer="pchkm-technical-auto",
                        )
                    )
    elif release_gate:
        has_needs_fix = True
        tech_findings.append(
            make_finding(
                timestamp="00:00",
                severity="critical",
                evidence="Release gate mewajibkan bukti audio mix final (--audio); missing evidence tidak boleh PASS.",
                decision="",
                reviewer="pchkm-technical-auto",
            )
        )

    if subtitle_path is not None:
        if not subtitle_path.exists():
            has_needs_fix = True
            tech_findings.append(
                make_finding(
                    timestamp="00:00",
                    severity="critical",
                    evidence=f"File subtitle tidak ditemukan: {subtitle_path}",
                    decision="",
                    reviewer="pchkm-technical-auto",
                )
            )
        else:
            from .timeline import verify_subtitle_timing

            sub_rep = verify_subtitle_timing(
                subtitle_path,
                timing_report_path=subtitle_timing_report,
                require_timing_report=release_gate,
            )
            for serr in sub_rep.get("errors") or []:
                has_needs_fix = True
                tech_findings.append(
                    make_finding(
                        timestamp="00:00",
                        severity="critical",
                        evidence=f"subtitle_check error: {serr}",
                        decision="",
                        reviewer="pchkm-technical-auto",
                    )
                )
            if sub_rep.get("unverified_fallback"):
                has_pending = True
                tech_findings.append(
                    make_finding(
                        timestamp="00:00",
                        severity="major",
                        evidence="; ".join(sub_rep.get("warnings") or ["Proportional subtitle fallback wajib diverifikasi."]),
                        decision="",
                        reviewer="pchkm-technical-auto",
                    )
                )
    elif release_gate:
        has_needs_fix = True
        tech_findings.append(
            make_finding(
                timestamp="00:00",
                severity="critical",
                evidence="Release gate mewajibkan bukti subtitle final (--subtitle); missing evidence tidak boleh PASS.",
                decision="",
                reviewer="pchkm-technical-auto",
            )
        )

    if check_av_sync:
        from .mux import validate_blocking_vs_timeline

        av_sync_rep = validate_blocking_vs_timeline(ep, mode="shorts" if is_short else "long")
        for aerr in av_sync_rep.get("errors") or []:
            has_needs_fix = True
            tech_findings.append(
                make_finding(
                    timestamp="00:00",
                    severity="critical",
                    evidence=f"av_sync error: {aerr}",
                    decision="",
                    reviewer="pchkm-technical-auto",
                )
            )

    if check_continuity:
        from .continuity import validate_continuity_manifest

        cont_rep = validate_continuity_manifest(ep)
        if cont_rep.get("missing_continuity_data") or not cont_rep.get("prop_check", {}).get("pass", True):
            has_needs_fix = True
        for cf in cont_rep.get("findings") or []:
            sev = str(cf.get("severity", "major"))
            if sev == "critical":
                has_needs_fix = True
            elif sev == "major":
                has_pending = True
            tech_findings.append(
                make_finding(
                    timestamp=str(cf.get("timestamp", "00:00")),
                    severity=sev,
                    evidence=f"continuity ({sev}): {cf.get('evidence', '')}",
                    decision=str(cf.get("decision", "")),
                    reviewer=str(cf.get("reviewer", "pchkm-continuity-auto")),
                )
            )

    for rej in story_rep.get("rejects") or []:
        has_needs_fix = True
        tech_findings.append(
            make_finding(
                timestamp="00:00",
                severity="critical",
                evidence=f"story_check reject: {rej}",
                decision="",
                reviewer="pchkm-technical-auto",
            )
        )

    for err in yt_rep.get("errors") or []:
        has_needs_fix = True
        tech_findings.append(
            make_finding(
                timestamp="00:00",
                severity="critical",
                evidence=f"youtube_check error: {err}",
                decision="",
                reviewer="pchkm-technical-auto",
            )
        )

    for serr in sound_errs:
        has_needs_fix = True
        tech_findings.append(
            make_finding(
                timestamp="00:00",
                severity="critical",
                evidence=f"sound error: {serr}",
                decision="",
                reviewer="pchkm-technical-auto",
            )
        )

    if video_rep is not None:
        for vf in video_rep.get("failures") or []:
            has_needs_fix = True
            tech_findings.append(
                make_finding(
                    timestamp="00:00",
                    severity="critical",
                    evidence=f"video_check failure: {vf}",
                    decision="",
                    reviewer="pchkm-technical-auto",
                )
            )

    for concern in story_rep.get("concerns") or []:
        has_pending = True
        tech_findings.append(
            make_finding(
                timestamp="00:00",
                severity="major",
                evidence=f"story_check concern: {concern}",
                decision="",
                reviewer="pchkm-technical-auto",
            )
        )

    hashes = compute_artifact_hashes(
        ep,
        video_mp4=video_mp4,
        audio_path=audio_path,
        subtitle_path=subtitle_path,
        subtitle_timing_report=subtitle_timing_report,
    )
    bundle_sha256 = hashes["bundle_sha256"]

    if has_needs_fix:
        tech_status = "NEEDS_FIX"
    elif has_pending:
        tech_status = "PENDING_REVIEW"
    else:
        tech_status = "PASS"

    technical_section: dict[str, Any] = {
        "status": tech_status,
        "bound_bundle_sha256": bundle_sha256 if tech_status == "PASS" else None,
        "findings": tech_findings,
        "warnings": list(yt_rep.get("warnings") or []),
        "notes": list(story_rep.get("notes") or []),
    }

    loaded_creative = creative_qc if creative_qc is not None else _load_optional_yaml_mapping(ep.dir / "qc_creative.yaml")
    if loaded_creative is None:
        creative_section: dict[str, Any] = {
            "status": "PENDING_REVIEW",
            "reviewer": "",
            "bound_bundle_sha256": None,
            "findings": [
                make_finding(
                    timestamp="00:00",
                    severity="major",
                    evidence="Creative QC belum dijalankan atau qc_creative.yaml belum tersedia.",
                    decision="",
                    reviewer="pchkm-release-gate",
                )
            ],
        }
    else:
        creative_section = dict(loaded_creative)
        if "findings" not in creative_section or creative_section["findings"] is None:
            creative_section["findings"] = []
        else:
            creative_section["findings"] = [dict(f) if isinstance(f, dict) else f for f in creative_section["findings"]]

    loaded_market = market_qc if market_qc is not None else _load_optional_yaml_mapping(ep.dir / "qc_market.yaml")
    market_section: dict[str, Any] = {
        "status": "NOT_EVALUATED",
        "audience_hypothesis": "",
        "packaging_hypothesis": "",
        "metrics": {
            "ctr": None,
            "retention": None,
            "avd": None,
            "completion": None,
            "engagement": None,
            "returning_viewers": None,
            "comments": None,
            "format": None,
            "source": None,
            "period": None,
            "sample_size": None,
        },
        "findings": [],
    }
    if loaded_market is not None:
        for k, v in loaded_market.items():
            if k == "metrics" and isinstance(v, dict):
                market_section["metrics"].update(v)
            else:
                market_section[k] = v

    qc: dict[str, Any] = {
        "technical": technical_section,
        "creative": creative_section,
        "market": market_section,
    }
    release_gate = evaluate_release_gate(qc, current_bundle_sha256=bundle_sha256, maker=maker)

    lt_input = lead_time if lead_time is not None else ep.script.get("production_lead_time")
    production_lead_time = compute_lead_time(lt_input)

    return {
        "schema_version": SCHEMA_VERSION,
        "episode": f"{ep.slug}/{ep.ep_name}",
        "maker": maker,
        "artifact_hashes": hashes["files"],
        "bundle_sha256": bundle_sha256,
        "production_lead_time": production_lead_time,
        "qc": qc,
        "release_gate": release_gate,
        "pass": qc["technical"]["status"] == "PASS",
        "ready_to_publish": release_gate["ready_to_publish"],
        "story_check": story_rep,
        "youtube_check": yt_rep,
        "sound_errors": sound_errs,
        "video_check": video_rep,
        "subtitle_check": sub_rep,
        "av_sync_check": av_sync_rep,
        "continuity_check": cont_rep,
        "mute_contact_sheet": contact_sheet_path,
    }
