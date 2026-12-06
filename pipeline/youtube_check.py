"""YouTube packaging, 0-3s hook scorer, 0-overlap title/thumbnail audit, SEO 100-pt check, and cadence guard.

Enforces RULES.md Section 5 & docs/05-youtube-and-publish.md:
- Hook 0-3s independent opener scoring (first beat of every part).
- Title length (optimal <= 60 chars, hard max 70), no ALL CAPS, no em dash, no Colon-Reveal AI slop.
- Title + Thumbnail 1-Unit check: 0 non-stopword keyword overlap; thumbnail text 2-4 hook words.
- SEO 100-pt audit: top-2 description lines, 00:00 chapters (Long-form), 10-15 tags <= 500 chars, hashtags.
- Pinned comment <= 160 chars, specific theory question (?), zero begging ("like/subscribe/seram nggak").
- Upload cadence anti-cannibalism guard: max 1 Short per 24 hours.
"""

from __future__ import annotations

import datetime
import pathlib
import re
from typing import Any

from .common import Episode, count_words, strip_inline_tags

STOPWORDS_ID = {
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "aku", "ku", "dia", "nya", "ada", "pada",
    "untuk", "dengan", "tidak", "nggak", "gak", "tak", "sudah", "akan", "saat", "ketika", "atau",
    "tapi", "karena", "oleh", "kami", "kita", "mereka", "jadi", "hanya", "cuma", "bisa", "harus",
    "juga", "pun", "lagi", "satu", "dua", "tiga", "dalam", "atas", "bawah", "apa", "siapa",
}

PASSIVE_HOOK_STARTERS = [
    r"^(?:halo|hai|selamat\s+malam|teman-teman|guys)\b",
    r"^(?:waktu\s+itu|suatu\s+hari|dahulu\s+kala|beberapa\s+tahun\s+lalu|kisah\s+ini\s+dimulai)\b",
    r"^(?:nama(?:ku| saya)|perkenalkan)\b",
]

BEGGING_COMMENT_PATTERNS = [
    r"jangan\s+lupa\s+(?:like|komen|subscribe|share)",
    r"seram\s+(?:nggak|gak|tidak)\s*(?:guys|teman)",
    r"klik\s+(?:tombol\s+)?subscribe",
    r"like\s+dan\s+subscribe",
]

COLON_REVEAL_AI_RE = re.compile(
    r"^(?:rahasia|teror|misteri|kutukan|kisah|bayangan)\s+[A-Za-zÀ-ÿ\s]{1,25}:\s+",
    re.IGNORECASE,
)


def _content_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-zA-ZÀ-ÿ0-9]+", (text or "").lower())
    return {w for w in words if len(w) >= 3 and w not in STOPWORDS_ID}


def score_opening_hook(text: str) -> dict[str, Any]:
    """Score the 0-3s opening hook line (0-100) for independent Shorts feed retention."""
    clean = strip_inline_tags(text)
    wc = count_words(clean)
    score = 100
    notes: list[str] = []

    if wc == 0:
        return {"score": 0, "pass": False, "notes": ["Teks hook kosong."]}
    if wc > 24:
        score -= 20
        notes.append(f"Hook terlalu panjang ({wc} kata; target <= 22 kata agar tembus dalam 0-3 detik).")
    for pat in PASSIVE_HOOK_STARTERS:
        if re.search(pat, clean, re.IGNORECASE):
            score -= 40
            notes.append("Hook dibuka dengan salam/backstory pasif; langsung lempar anomali atau ancaman.")
            break
    if re.search(r"\b(jam|pukul|malam|pintu|suara|darah|kuburan|makam|kemenyan|ketuk|hilang|mati|mayat|bisik|jangan|senter|kamar)\b", clean, re.IGNORECASE):
        score = min(100, score + 5)
    else:
        score -= 15
        notes.append("Hook belum memuat kata konkret/ancaman/anomali indrawi yang langsung menggigit.")

    return {"score": max(0, score), "pass": score >= 70, "words": wc, "notes": notes}


def parse_publish_md(publish_path: pathlib.Path) -> dict[str, Any]:
    """Extract structured packaging fields from publish.md."""
    if not publish_path.exists():
        return {"exists": False}
    raw = publish_path.read_text(encoding="utf-8")

    def extract_backtick_after(header_pat: str) -> str:
        m = re.search(header_pat + r"[^\n]*\n\s*`([^`]+)`", raw, re.IGNORECASE)
        return m.group(1).strip() if m else ""

    title = extract_backtick_after(r"Judul\s+YouTube")
    thumb_text = extract_backtick_after(r"Teks\s+Thumbnail")
    tags_raw = extract_backtick_after(r"Kolom\s+Tag")
    pinned = extract_backtick_after(r"Pinned\s+Comment")

    tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
    has_chapter_00 = bool(re.search(r"(?:^|\s)`?0?0:00`?", raw, re.MULTILINE))
    hashtags_shorts = re.findall(r"#[A-Za-z0-9_]+", extract_backtick_after(r"YouTube\s+Shorts"))
    hashtags_long = re.findall(r"#[A-Za-z0-9_]+", extract_backtick_after(r"YouTube\s+Long"))

    # Grab description section lines before ### Chapter or ### Hashtag.
    m_desc = re.search(r"##\s*2\.\s*Deskripsi[^\n]*\n(.*?)(?:\n###|\n##|\Z)", raw, re.DOTALL | re.IGNORECASE)
    desc_lines = [ln.strip() for ln in (m_desc.group(1).splitlines() if m_desc else []) if ln.strip()]

    return {
        "exists": True,
        "raw": raw,
        "title": title,
        "thumbnail_text": thumb_text,
        "tags": tags,
        "tags_total_chars": len(", ".join(tags)),
        "pinned_comment": pinned,
        "has_chapter_00": has_chapter_00,
        "hashtags_shorts": hashtags_shorts,
        "hashtags_long": hashtags_long,
        "description_top2": desc_lines[:2],
    }


def check_youtube_packaging(ep: Episode, publish_path: pathlib.Path | None = None) -> dict[str, Any]:
    """Audit YouTube title, thumbnail 0-overlap, hooks, SEO 100-pt score, and pinned comment."""
    pub_p = publish_path or (ep.dir / "publish.md")
    pub = parse_publish_md(pub_p)

    errors: list[str] = []
    warnings: list[str] = []
    seo_score = 100

    title = pub.get("title") or str(ep.script.get("youtube_title", "")).strip()
    thumb = pub.get("thumbnail_text") or str((ep.script.get("thumbnail") or {}).get("text", "")).strip()

    # 1. Title audit
    if not title:
        errors.append("Judul YouTube kosong.")
        seo_score -= 25
    else:
        if "\u2014" in title:
            errors.append("Judul YouTube mengandung em dash (U+2014).")
        if len(title) > 70:
            errors.append(f"Judul terlalu panjang ({len(title)} kar; batas tampil penuh <= 70, optimal <= 60).")
            seo_score -= 15
        elif len(title) > 60:
            warnings.append(f"Judul {len(title)} kar (optimal <= 60 kar).")
            seo_score -= 5
        alpha = [c for c in title if c.isalpha()]
        if alpha and sum(1 for c in alpha if c.isupper()) / len(alpha) > 0.7:
            errors.append("Judul hampir seluruhnya ALL CAPS; pakai kapitalisasi natural (maks 1-2 kata penekanan).")
            seo_score -= 10
        if COLON_REVEAL_AI_RE.search(title):
            warnings.append("Judul menyerupai pola AI Colon-Reveal; pakai premis misteri POV 'aku'.")
            seo_score -= 8

    # 2. Thumbnail + Title 1-Unit check (0 keyword overlap, 2-4 words)
    if not thumb:
        warnings.append("Teks thumbnail 16:9 belum diisi.")
        seo_score -= 10
    else:
        tw = count_words(thumb)
        if not (2 <= tw <= 4):
            warnings.append(f"Teks thumbnail '{thumb}' terdiri dari {tw} kata (target 2-4 kata hook).")
            seo_score -= 8
        if re.fullmatch(r"episode\s*\d+", thumb.strip(), re.IGNORECASE):
            errors.append("Teks thumbnail tidak boleh sekadar 'EPISODE X'; gunakan hook konflik 2-4 kata.")
            seo_score -= 15
        overlap = _content_tokens(title) & _content_tokens(thumb)
        if overlap:
            errors.append(
                f"Overlap kata kunci antara Judul dan Thumbnail: {sorted(overlap)} (aturan wajib 0 overlap!)."
            )
            seo_score -= 15

    # 3. 0-3s Hook audit for every part
    part_hooks: dict[int, dict[str, Any]] = {}
    for p_num in sorted({b.part for b in ep.beats}):
        pbeats = ep.part_beats(p_num, mode="shorts")
        if pbeats:
            hs = score_opening_hook(pbeats[0].text)
            part_hooks[p_num] = hs
            if not hs["pass"]:
                errors.append(f"Hook 0-3s Part {p_num} lemah (skor {hs['score']}): {'; '.join(hs['notes'])}")

    # 4. publish.md SEO & Pinned Comment audit
    if not pub.get("exists"):
        warnings.append(f"publish.md belum ada di {pub_p}.")
        seo_score -= 20
    else:
        if "\u2014" in pub["raw"]:
            errors.append("publish.md mengandung em dash (U+2014).")
        tags = pub["tags"]
        if not (10 <= len(tags) <= 15):
            warnings.append(f"Jumlah tag = {len(tags)} (target 10-15 tag di kolom Tag Studio).")
            seo_score -= 10
        if pub["tags_total_chars"] > 500:
            errors.append(f"Total karakter tag = {pub['tags_total_chars']} (> batas 500 karakter YouTube).")
            seo_score -= 15
        if ep.format == "serial" and not pub["has_chapter_00"]:
            errors.append("Video panjang wajib memiliki Chapter dimulai tepat dari 00:00.")
            seo_score -= 10
        if not pub["description_top2"]:
            warnings.append("2 baris pertama deskripsi kosong.")
            seo_score -= 10

        pinned = pub["pinned_comment"]
        if not pinned:
            errors.append("Pinned comment wajib diisi di publish.md.")
            seo_score -= 10
        else:
            if len(pinned) > 160:
                errors.append(f"Pinned comment terlalu panjang ({len(pinned)} kar; wajib <= 160 kar).")
            if "?" not in pinned:
                warnings.append("Pinned comment sebaiknya berbentuk pertanyaan pilihan teori spesifik (mengandung '?').")
            for pat in BEGGING_COMMENT_PATTERNS:
                if re.search(pat, pinned, re.IGNORECASE):
                    errors.append("Pinned comment memakai gaya mengemis interaksi (like/subscribe/seram nggak).")
                    break

    return {
        "episode": f"{ep.slug}/{ep.ep_name}",
        "title": title,
        "title_chars": len(title),
        "thumbnail_text": thumb,
        "seo_score": max(0, seo_score),
        "part_hooks": part_hooks,
        "errors": errors,
        "warnings": warnings,
        "pass": len(errors) == 0,
    }


def check_upload_cadence(
    scheduled_iso_timestamps: list[str],
    min_gap_hours: float = 24.0,
) -> dict[str, Any]:
    """Enforce anti-cannibalism rule: max 1 Short per day with >= 24h gap (Lesson #43)."""
    parsed = sorted(datetime.datetime.fromisoformat(ts) for ts in scheduled_iso_timestamps)
    violations: list[str] = []
    for i in range(1, len(parsed)):
        diff_h = (parsed[i] - parsed[i - 1]).total_seconds() / 3600.0
        if diff_h < min_gap_hours:
            violations.append(
                f"Jarak upload terlalu rapat ({diff_h:.1f} jam < {min_gap_hours:.0f} jam): "
                f"{parsed[i - 1].isoformat()} -> {parsed[i].isoformat()}"
            )
    return {"pass": len(violations) == 0, "violations": violations}
