"""Deterministic Indonesian horror story format & 3-layer de-slop checker (RULES.md Section 3).

Checks:
1. Story-driven duration guidance (A01: One-Shot ~280-320w & Serial ~1100-1300w logged as non-blocking notes).
2. Zero em dashes (U+2014) and zero double hyphens (--) anywhere in script/styles.
3. Indonesian banned horror cliches & generic AI-slop patterns (negative parallelism,
   3+ forced staccato lines, leaked meta labels HOOK:/ACT 2:/**bold**).
4. Pacing rules: passive monologue runs > 25s without action/dialog/shot change,
   forbidden `visual: black` or `text_card` in Shorts, slow-style cap (<= 3 per part),
   and Serial differentiation flags (`shorts_only` on Part 2-4, `long_only` for 16:9).
5. Verdict gate: APPROVE | CONCERNS | REJECT (plus non-blocking `notes`).
"""

from __future__ import annotations

import re
from typing import Any

from .channel import validate_channel_voice_locks
from .common import Episode, count_words, strip_inline_tags
from .gemini_tts import validate_slow_style_caps

BANNED_CLICHES_ID = [
    r"bulu\s+kuduk(?:ku)?\s+merinding",
    r"sekujur\s+tubuh(?:ku)?\s+(?:membeku|merinding|bergetar)",
    r"darah(?:ku)?\s+berdesir",
    r"jantung(?:ku)?\s+serasa\s+berhenti",
    r"hening\s+yang\s+mencekam",
    r"suasana\s+mistis\s+yang\s+kental",
    r"aura\s+(?:mistis|gelap)\s+yang\s+(?:kental|menyelimuti)",
    r"kabut\s+tebal\s+menyelimuti",
    r"\bentah\s+mengapa\b",
    r"\bentah\s+dari\s+mana\s+asalnya\b",
    r"\bada\s+hantu\b",
    r"\bini\s+baru\s+permulaan\b",
    r"\bternyata\s+(?:cuma|hanya)\s+mimpi\b",
]

AI_SLOP_PATTERNS = [
    ("negative_parallelism", r"\bbukan\s+(?:cuma|hanya)\b[^.!?\n]{2,50}\b(?:tapi|melainkan)\b"),
    ("triple_negation_slop", r"\btak\s+ada\b[^.!?\n]{1,30},\s*tak\s+ada\b[^.!?\n]{1,30},\s*(?:hanya|cuma)\b"),
    ("meta_label_leak", r"(?:^|\s)(?:HOOK|ACT\s*\d|TWIST|SCENE|REVEAL|CLIMAX)\s*:"),
    ("markdown_leak", r"\*\*[^*]+\*\*|__[^_]+__"),
]


def check_story(ep: Episode) -> dict[str, Any]:
    """Run deterministic format, pacing, and Indonesian de-slop checks on an episode."""
    rejects: list[str] = []
    concerns: list[str] = []
    notes: list[str] = []

    # 1. Channel voice locks & slow-style cap (<= 3 per part)
    rejects.extend(validate_channel_voice_locks(ep))
    rejects.extend(validate_slow_style_caps(ep))

    # 2. Story-driven duration guidance (A01): word counts & part counts are non-blocking notes.
    # Technical hard duration cap (<= 2:55 / 175s for Shorts) is enforced in pipeline/review.py.
    all_words = sum(count_words(b.text) for b in ep.beats)
    parts_seen = sorted({b.part for b in ep.beats})
    if ep.format == "oneshot":
        if not (240 <= all_words <= 360):
            notes.append(
                f"A01 guidance: total kata one-shot = {all_words} (referensi ~280-320 kata; durasi mengikuti cerita, batas teknis Shorts <= 2:55 di review)."
            )
        if len(parts_seen) > 1:
            rejects.append(f"Format oneshot hanya boleh 1 part (ditemukan {len(parts_seen)} part).")
    else:
        if not (950 <= all_words <= 1450):
            notes.append(f"A01 guidance: total kata serial = {all_words} (referensi ~1100-1300 kata).")
        if not (3 <= len(parts_seen) <= 4):
            notes.append(f"A01 guidance: serial biasanya 3-4 part per episode (ditemukan {len(parts_seen)} part).")
        # Serial differentiation check: Part 2+ should have shorts_only bridge, episode should have long_only.
        for p_num in parts_seen:
            pbeats = ep.part_beats(p_num, mode="shorts")
            if p_num >= 2 and pbeats and not pbeats[0].shorts_only:
                concerns.append(f"Part {p_num} ({pbeats[0].id}) belum ditandai `shorts_only: true` sebagai hook jembatan.")
        if not any(b.long_only for b in ep.beats):
            concerns.append("Serial belum memiliki beat `long_only: true` (Cold Open 15-25s / Epilog eksklusif 16:9).")

    # 3. Per-beat prose, anti-slop, em dash, Shorts visual black/text_card check
    neg_par_count = 0
    staccato_run = 0
    passive_narrator_sec = 0.0
    last_shot = None

    for b in ep.beats:
        raw_t = b.text or ""
        clean = strip_inline_tags(raw_t)

        if "\u2014" in raw_t or "--" in raw_t:
            rejects.append(f"{b.id}: mengandung em dash (U+2014) atau double hyphen (--). Ganti titik/koma/titik dua.")

        if not b.long_only and b.visual in {"black", "text_card"}:
            rejects.append(f"{b.id}: `visual: {b.visual}` dilarang di Shorts (hanya boleh di `long_only: true`).")

        for pat in BANNED_CLICHES_ID:
            m = re.search(pat, clean, re.IGNORECASE)
            if m:
                rejects.append(f"{b.id}: klise horor terlarang '{m.group(0)}'. Ganti dengan detail fisik konkret.")

        for label, pat in AI_SLOP_PATTERNS:
            m = re.search(pat, clean, re.IGNORECASE)
            if m:
                if label in {"meta_label_leak", "markdown_leak"}:
                    rejects.append(f"{b.id}: pola bocor {label} ('{m.group(0).strip()}').")
                elif label == "negative_parallelism":
                    neg_par_count += 1
                    if neg_par_count >= 2:
                        concerns.append(f"{b.id}: paralelisme negatif berulang ('{m.group(0).strip()}').")
                else:
                    concerns.append(f"{b.id}: pola AI-slop {label} ('{m.group(0).strip()}').")

        # Staccato detector: 3+ consecutive ultra-short beats (< 6 words each) by narrator.
        wc = count_words(clean)
        if 0 < wc <= 5 and b.speaker == "narrator":
            staccato_run += 1
            if staccato_run == 3:
                concerns.append(f"{b.id}: rangkaian 3+ kalimat staccato pendek berturut-turut; variasikan ritme alami.")
        else:
            staccato_run = 0

        # Passive monologue detector (>25s estimated by narrator on same shot without dialogue).
        est_sec = (wc / 115.0) * 60.0 + b.pause_after
        if b.speaker == "narrator" and (b.shot == last_shot or not b.shot):
            passive_narrator_sec += est_sec
            if passive_narrator_sec > 25.0:
                concerns.append(
                    f"{b.id}: monolog narator tanpa ganti shot/dialog mencapai ~{passive_narrator_sec:.1f}s (>25s)."
                )
                passive_narrator_sec = 0.0
        else:
            passive_narrator_sec = est_sec if b.speaker == "narrator" else 0.0
        last_shot = b.shot

    # Check styles.yaml for em dashes as well
    for bk, val in (ep.styles.get("beats") or {}).items():
        st = val.get("style", "") if isinstance(val, dict) else str(val or "")
        if "\u2014" in st:
            rejects.append(f"styles.yaml ({bk}): mengandung em dash (U+2014).")

    verdict = "REJECT" if rejects else ("CONCERNS" if concerns else "APPROVE")
    return {
        "episode": f"{ep.slug}/{ep.ep_name}",
        "format": ep.format,
        "total_words": all_words,
        "parts": len(parts_seen),
        "verdict": verdict,
        "rejects": rejects,
        "concerns": concerns,
        "notes": notes,
    }
