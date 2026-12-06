"""Gemini 3.8 Flash Expressive TTS engine for PCHKM.

Upgrades carried over and enhanced from horror-pipeline:
- Model locked to `gemini-3.8-flash-tts` (`id-ID`).
- Enforces channel brand voice locks (`Varo` male / `Aoede` female / `Vindemiatrix` outro only).
- Live catalog verification via `GET /v1beta/voices` before synthesizing any audio.
- Sends per-beat acting style via structured `speech_metadata` annotations while keeping text
  verbatim (supports Gemini 3.8 inline vocal tags <gasp>, <sigh>, <breath>, <short pause>).
- Supports native two-speaker dialogue turns when beats share `two_speaker_group`.
- Separates expressive style overrides (unlimited) from slow-tempo overrides (max 3 per part).
- Respects `tts.locked: true` so repaced clips are never overwritten.
- Applies perspective FX (phone, echo, whisper, behind_door) AFTER dry raw WAV synthesis.
"""

from __future__ import annotations

import base64
import difflib
import json
import os
import pathlib
import re
import time
import urllib.error
import urllib.request
import wave
from typing import Any

from .channel import load_channel, validate_channel_voice_locks
from .common import (
    DEFAULT_PACE,
    Beat,
    Episode,
    KeyRing,
    PipelineError,
    atomic_out,
    count_words,
    gemini_api_keys,
    is_slow_style,
    probe_duration,
    run_cmd,
    sha16,
)

DEFAULT_MODEL = "gemini-3.8-flash-tts"
API_BASE = "https://generativelanguage.googleapis.com/v1beta"
PCM_RATE = 24000
REQUEST_TIMEOUT = 180.0
MAX_SLOW_PER_PART = 3

FINAL_AUDIO_FMT = "aformat=sample_rates=48000:sample_fmts=s16:channel_layouts=mono"
EFFECT_FILTERS: dict[str, str] = {
    "none": "",
    "phone": "highpass=f=320,lowpass=f=3200,acompressor=threshold=-20dB:ratio=4",
    "echo": "apad=pad_dur=0.65,aecho=0.82:0.65:55|125:0.35|0.20",
    "whisper": "highpass=f=240,acompressor=threshold=-24dB:ratio=3,aecho=0.85:0.5:35:0.18",
    "behind_door": "lowpass=f=2100,apad=pad_dur=0.45,aecho=0.8:0.55:45|100:0.25|0.14",
}


class DailyQuotaError(Exception):
    """Raised when the current Gemini API key hits its daily RPD ceiling."""


def speaker_voice_cfg(ep: Episode, speaker_name: str) -> dict[str, Any]:
    voices = {str(k).lower(): (v or {}) for k, v in (ep.story.get("gemini_voices") or {}).items()}
    cfg = voices.get(speaker_name.lower())
    if not cfg or not cfg.get("voice"):
        raise PipelineError(f"gemini_voices.{speaker_name}.voice belum diisi di story.yaml")
    return cfg


def build_style_instruction(ep: Episode, beat: Beat) -> tuple[str, bool]:
    """Compose acting style metadata for a beat and report whether it counts as a slow-tempo line."""
    cfg = speaker_voice_cfg(ep, beat.speaker)
    base_style = str(cfg.get("style") or "").strip()
    pace = str(ep.story.get("gemini_pace", DEFAULT_PACE) or "").strip()
    entry = ep.beat_style_entry(beat.key)
    beat_style = str(entry.get("style") or "").strip()
    slow = bool(entry.get("slow", False)) or is_slow_style(beat_style)
    lang = str(ep.story.get("gemini_language", "id-ID"))

    parts = [f"Bahasa Indonesia ({lang}).", base_style]
    if not slow and pace:
        parts.append(pace)
    if beat_style:
        parts.append(beat_style)
    return " ".join(p for p in parts if p).strip(), slow


def validate_slow_style_caps(ep: Episode) -> list[str]:
    """Ensure slow-tempo directives stay <= 3 per part while allowing unlimited expression shifts."""
    per_part: dict[int, list[str]] = {}
    for b in ep.beats:
        if not b.text.strip():
            continue
        _, slow = build_style_instruction(ep, b)
        if slow:
            per_part.setdefault(b.part, []).append(b.id)
    errors: list[str] = []
    for p_num, ids in sorted(per_part.items()):
        if len(ids) > MAX_SLOW_PER_PART:
            errors.append(
                f"Part {p_num} memiliki {len(ids)} baris tempo pelan ({', '.join(ids)}); "
                f"batas maksimal {MAX_SLOW_PER_PART} per part agar wpm tidak jatuh ke ~85."
            )
    return errors


def fetch_live_voices(api_key: str, cache_path: pathlib.Path | None = None) -> list[dict[str, Any]]:
    """Query Gemini live voice catalog (GET /v1beta/voices)."""
    voices: list[dict[str, Any]] = []
    token: str | None = None
    while True:
        url = f"{API_BASE}/voices?pageSize=1000" + (f"&pageToken={token}" if token else "")
        req = urllib.request.Request(url, headers={"x-goog-api-key": api_key})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:400]
            raise PipelineError(f"Gagal mengambil katalog voice Gemini (HTTP {exc.code}): {body}") from exc
        voices.extend(data.get("voices") or [])
        token = data.get("nextPageToken") or data.get("next_page_token")
        if not token:
            break
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(voices, indent=2, ensure_ascii=False), encoding="utf-8")
    return voices


def _voice_short_name(v: dict[str, Any]) -> str:
    return str(v.get("displayName") or v.get("display_name") or v.get("id", "")).split("/")[-1]


def verify_voices_against_catalog(ep: Episode, voices: list[dict[str, Any]]) -> dict[str, str]:
    """Verify every speaking character's voice exists in the live Gemini voice catalog."""
    catalog_map: dict[str, str] = {}
    for v in voices:
        sname = _voice_short_name(v)
        vid = str(v.get("id", ""))
        catalog_map[sname.lower()] = sname
        if vid:
            catalog_map[vid.lower()] = sname
            catalog_map[vid.split("/")[-1].lower()] = sname

    speakers = sorted({b.speaker for b in ep.beats if b.text.strip()})
    resolved: dict[str, str] = {}
    missing: list[str] = []
    all_names = sorted(set(catalog_map.values()))
    for spk in speakers:
        want = str(speaker_voice_cfg(ep, spk)["voice"]).strip()
        hit = catalog_map.get(want.lower())
        if hit:
            resolved[spk] = hit
        else:
            close = difflib.get_close_matches(want, all_names, n=3, cutoff=0.5)
            hint = f" (mirip: {', '.join(close)})" if close else ""
            missing.append(f"{spk}='{want}'{hint}")
    if missing:
        raise PipelineError("Voice tidak ditemukan di katalog live Gemini: " + "; ".join(missing))
    return resolved


def build_interaction_payload(
    ep: Episode,
    beats: list[Beat],
    model: str = DEFAULT_MODEL,
) -> dict[str, Any]:
    """Build Gemini 3.8 Flash TTS request payload (single-speaker or native two-speaker dialogue)."""
    speakers_ordered: list[str] = []
    for b in beats:
        if b.speaker not in speakers_ordered:
            speakers_ordered.append(b.speaker)
    if len(speakers_ordered) > 2:
        raise PipelineError(f"Maksimal 2 pembicara per request two-speaker dialogue (ditemukan {speakers_ordered}).")

    multi = len(speakers_ordered) == 2
    speech_config = []
    for spk in speakers_ordered:
        vname = str(speaker_voice_cfg(ep, spk)["voice"])
        entry: dict[str, Any] = {"voice": vname}
        if multi:
            entry["speaker"] = spk
        speech_config.append(entry)

    input_items = []
    for b in beats:
        style, _ = build_style_instruction(ep, b)
        meta: dict[str, Any] = {"type": "speech_metadata", "style": style}
        if multi:
            meta["speaker"] = b.speaker
        input_items.append({
            "type": "text",
            "text": b.text,
            "annotations": [meta],
        })

    return {
        "model": model,
        "input": input_items,
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": speech_config},
    }


def _extract_audio_bytes(resp: Any) -> bytes:
    def pull(obj: Any) -> bytes | None:
        if obj is None:
            return None
        data = obj.get("data") if isinstance(obj, dict) else getattr(obj, "data", None)
        if isinstance(data, (bytes, bytearray)):
            return bytes(data)
        if isinstance(data, str) and data:
            return base64.b64decode(data)
        return None

    b = pull(getattr(resp, "output_audio", None))
    if b:
        return b
    outputs = resp.get("outputs") if isinstance(resp, dict) else getattr(resp, "outputs", None)
    for item in outputs or []:
        itype = item.get("type") if isinstance(item, dict) else getattr(item, "type", None)
        if itype == "audio":
            b = pull(item)
            if b:
                return b
    raise PipelineError(f"Respon Gemini TTS tidak berisi audio: {str(resp)[:300]}")


def _write_pcm_or_wav(data: bytes, dst: pathlib.Path) -> None:
    tmp = atomic_out(dst)
    if data[:4] == b"RIFF":
        tmp.write_bytes(data)
    else:
        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(PCM_RATE)
            wf.writeframes(data)
    with wave.open(str(tmp), "rb") as wf:
        if wf.getnframes() == 0:
            raise PipelineError("Gemini mengembalikan klip audio kosong (0 frame).")
    os.replace(tmp, dst)


def apply_perspective_effect(raw_wav: pathlib.Path, out_wav: pathlib.Path, effect: str = "none") -> None:
    """Apply perspective FX (phone/echo/whisper/behind_door) AFTER dry raw take synthesis."""
    fx_chain = EFFECT_FILTERS.get(effect or "none")
    if fx_chain is None:
        raise PipelineError(f"Efek perspektif tidak dikenal: '{effect}'. Pilih: {sorted(EFFECT_FILTERS)}")
    chain = ",".join(x for x in (fx_chain, FINAL_AUDIO_FMT) if x)
    tmp = atomic_out(out_wav)
    run_cmd(["ffmpeg", "-y", "-i", str(raw_wav), "-af", chain, "-ac", "1", "-c:a", "pcm_s16le", str(tmp)], f"fx {effect}")
    os.replace(tmp, out_wav)


def _make_genai_client(api_key: str):
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise PipelineError("Paket 'google-genai' belum terpasang. Jalankan: pip install google-genai") from exc
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta", retry_options=types.HttpRetryOptions(attempts=1)),
    )


def synth_request(client: Any, payload: dict[str, Any], out_wav: pathlib.Path, max_attempts: int = 6) -> None:
    """Execute one Gemini 3.8 Flash TTS interaction request with retry & DailyQuota detection."""
    for attempt in range(max_attempts):
        try:
            resp = client.interactions.create(
                model=payload["model"],
                input=payload["input"],
                response_format=payload["response_format"],
                generation_config=payload["generation_config"],
                timeout=REQUEST_TIMEOUT,
            )
            _write_pcm_or_wav(_extract_audio_bytes(resp), out_wav)
            return
        except PipelineError:
            raise
        except Exception as exc:
            msg = str(exc)
            m_code = re.search(r"\b(429|500|502|503|504)\b", msg)
            code = int(m_code.group(1)) if m_code else (504 if "timeout" in msg.lower() else None)
            if code == 429 and re.search(r"per ?day|PerDay|daily", msg, re.IGNORECASE):
                raise DailyQuotaError(msg[:300]) from exc
            if code in (429, 500, 502, 503, 504) and attempt < max_attempts - 1:
                m_wait = re.search(r"retry(?:Delay)?\D{0,12}?(\d+(?:\.\d+)?)\s*s", msg, re.IGNORECASE)
                wait = float(m_wait.group(1)) if m_wait else min(90.0, 6.0 * (2 ** attempt))
                time.sleep(wait + 1.0)
                continue
            raise PipelineError(f"Gemini TTS gagal ({code}): {msg[:500]}") from exc


def synthesize_episode(
    ep: Episode,
    beat_filter: set[str] | None = None,
    plan_only: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    """Run expressive Gemini 3.8 Flash TTS for an episode with lock checks, cache, and WPM summary."""
    channel_cfg = load_channel(str(ep.story.get("channel", "kemenyan-malam")))
    lock_errs = validate_channel_voice_locks(ep, channel_cfg) + validate_slow_style_caps(ep)
    if lock_errs:
        raise PipelineError("Validasi voice/style gagal:\n- " + "\n- ".join(lock_errs))

    if ep.tts_locked and not plan_only and not force:
        raise PipelineError(
            f"tts.locked = true di {ep.dir / 'script.yaml'}. Jangan generate ulang klip yang sudah di-repace "
            "(gunakan --force hanya jika benar-benar ingin merekam ulang)."
        )

    model = str(ep.story.get("tts_engine", DEFAULT_MODEL))
    if model == "gemini":
        model = DEFAULT_MODEL

    raw_dir = ep.audio_dir / "raw"
    meta_path = ep.audio_dir / "tts_cache.json"
    cache_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    targets = [b for b in ep.beats if b.text.strip() and (beat_filter is None or b.id in beat_filter)]
    jobs = []
    for b in targets:
        payload = build_interaction_payload(ep, [b], model=model)
        sig = sha16(json.dumps(payload, sort_keys=True) + f"|fx={ep.speaker_effect(b)}")
        raw_wav = raw_dir / f"{b.key}.wav"
        fin_wav = ep.audio_path(b.key)
        up_to_date = (not force) and fin_wav.exists() and raw_wav.exists() and cache_meta.get(b.key) == sig
        jobs.append({"beat": b, "payload": payload, "sig": sig, "raw": raw_wav, "fin": fin_wav, "skip": up_to_date})

    if plan_only:
        return {
            "mode": "plan",
            "model": model,
            "total_beats": len(jobs),
            "to_generate": sum(1 for j in jobs if not j["skip"]),
            "cached": sum(1 for j in jobs if j["skip"]),
            "voice_locks": "PASS",
        }

    ring = KeyRing(gemini_api_keys())
    try:
        voices = None
        last_err: Exception | None = None
        while True:
            try:
                voices = fetch_live_voices(ring.key, ep.cache_dir / "gemini_voices.json")
                break
            except PipelineError as exc:
                last_err = exc
                if not ring.next():
                    raise PipelineError(f"Gagal mengambil katalog voice dengan semua key ({len(ring.keys)}): {exc}") from None
        assert voices is not None
        verify_voices_against_catalog(ep, voices)

        raw_dir.mkdir(parents=True, exist_ok=True)
        client = _make_genai_client(ring.key)
        generated = 0
        for job in jobs:
            if job["skip"]:
                continue
            while True:
                try:
                    synth_request(client, job["payload"], job["raw"])
                    break
                except (DailyQuotaError, PipelineError) as exc:
                    msg = str(exc)
                    rotatable = isinstance(exc, DailyQuotaError) or bool(re.search(r"\b(400|401|403|429)\b", msg))
                    if rotatable and ring.next():
                        client = _make_genai_client(ring.key)
                        continue
                    raise PipelineError(msg) from None
            apply_perspective_effect(job["raw"], job["fin"], ep.speaker_effect(job["beat"]))
            cache_meta[job["beat"].key] = job["sig"]
            meta_path.write_text(json.dumps(cache_meta, indent=2), encoding="utf-8")
            generated += 1
    except PipelineError as exc:
        raise PipelineError(ring.scrub(str(exc))) from None

    # Print real duration & WPM summary per part from generated audio.
    part_stats: dict[int, dict[str, Any]] = {}
    for b in ep.beats:
        if not b.text.strip():
            continue
        p = ep.audio_path(b.key)
        dur = probe_duration(p) if p.exists() else 0.0
        st = part_stats.setdefault(b.part, {"words": 0, "speech_sec": 0.0, "total_sec": 0.0})
        st["words"] += count_words(b.text)
        st["speech_sec"] += dur
        st["total_sec"] += dur + b.pause_after
    for st in part_stats.values():
        st["wpm"] = round(st["words"] / (st["speech_sec"] / 60.0), 1) if st["speech_sec"] > 0 else 0.0
        st["speech_sec"] = round(st["speech_sec"], 2)
        st["total_sec"] = round(st["total_sec"], 2)

    return {"generated": generated, "total_beats": len(jobs), "part_stats": part_stats}
