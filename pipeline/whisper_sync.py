"""Whisper word-timing subtitle alignment (A06), RMS post-pause onset check, and TTS integrity (A07).

Design principles:
- Transcripts are cached by audio SHA-256 so repeated checks do not re-transcribe unchanged files.
- If Whisper is unavailable or produces an ambiguous transcript, fallback/review flags are raised;
  this module NEVER silently alters script text or hides unverified proportional fallbacks.
- A07 checks content similarity, missing/extra words, single-take repetitions/false starts, and
  ambiguity in addition to word-count ratio bounds (0.6-1.6).
"""

from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
import pathlib
import re
import subprocess
import wave
from collections import Counter
from typing import Any, Callable

import numpy as np

from .common import Beat, Episode, strip_inline_tags

WORD_RE = re.compile(r"[0-9a-zA-Z\u00c0-\u00ff]+")
DEFAULT_RMS_THRESH_DB = -38.0
_FASTER_WHISPER_MODELS: dict[str, Any] = {}


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _tokenize(text: str) -> list[str]:
    return WORD_RE.findall((text or "").lower())


def _chunk_caption_words(text: str, max_line_chars: int = 28, max_lines: int = 2) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_line_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return ["\n".join(lines[i : i + max_lines]) for i in range(0, len(lines), max_lines)]


def _decode_audio_f32_16k(audio_path: pathlib.Path) -> np.ndarray:
    """Decode WAV/MP3/media to 16 kHz mono float32 PCM via ffmpeg (avoids PyAV metadata_errors mismatch)."""
    pcm = subprocess.check_output(
        [
            "ffmpeg", "-v", "error", "-i", str(audio_path),
            "-f", "f32le", "-ar", "16000", "-ac", "1", "pipe:1",
        ],
        stderr=subprocess.PIPE,
    )
    return np.frombuffer(pcm, dtype=np.float32)


def _default_whisper_transcribe(audio_path: pathlib.Path) -> dict[str, Any]:
    """Run local faster-whisper or openai-whisper if installed, else return unavailable status."""
    try:
        from faster_whisper import WhisperModel  # type: ignore

        model_name = os.environ.get("PCHKM_WHISPER_MODEL", "base").strip() or "base"
        model = _FASTER_WHISPER_MODELS.get(model_name)
        if model is None:
            model = WhisperModel(model_name, device="cpu", compute_type="int8")
            _FASTER_WHISPER_MODELS[model_name] = model
        audio_input = _decode_audio_f32_16k(audio_path)
        segments, _ = model.transcribe(audio_input, language="id", word_timestamps=True)
        words: list[dict[str, Any]] = []
        texts: list[str] = []
        for seg in segments:
            texts.append(getattr(seg, "text", "").strip())
            for w in getattr(seg, "words", None) or []:
                words.append({
                    "word": str(getattr(w, "word", "")).strip(),
                    "start": float(getattr(w, "start", 0.0)),
                    "end": float(getattr(w, "end", 0.0)),
                    "probability": float(getattr(w, "probability", 1.0)),
                })
        return {
            "available": True,
            "engine": "faster-whisper",
            "model": model_name,
            "text": " ".join(t for t in texts if t).strip(),
            "words": words,
            "ambiguous": False,
        }
    except ImportError:
        pass
    except Exception as exc:
        return {
            "available": False,
            "engine": "faster-whisper",
            "text": "",
            "words": [],
            "ambiguous": True,
            "error": str(exc),
        }

    try:
        import whisper  # type: ignore

        model = whisper.load_model("tiny")
        res = model.transcribe(str(audio_path), language="id", word_timestamps=True)
        words = []
        for seg in res.get("segments") or []:
            for w in seg.get("words") or []:
                words.append({
                    "word": str(w.get("word", "")).strip(),
                    "start": float(w.get("start", 0.0)),
                    "end": float(w.get("end", 0.0)),
                    "probability": float(w.get("probability", 1.0)),
                })
        return {
            "available": True,
            "engine": "openai-whisper",
            "text": str(res.get("text", "")).strip(),
            "words": words,
            "ambiguous": False,
        }
    except ImportError:
        return {
            "available": False,
            "engine": "none",
            "text": "",
            "words": [],
            "ambiguous": True,
            "error": "whisper_not_installed",
        }
    except Exception as exc:
        return {
            "available": False,
            "engine": "openai-whisper",
            "text": "",
            "words": [],
            "ambiguous": True,
            "error": str(exc),
        }


def transcribe_audio_cached(
    audio_path: pathlib.Path,
    cache_dir: pathlib.Path | None = None,
    transcriber: Callable[[pathlib.Path], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Transcribe audio with SHA-256 disk caching (never modifies scripts)."""
    if not audio_path.exists():
        return {
            "available": False,
            "engine": "none",
            "text": "",
            "words": [],
            "ambiguous": True,
            "error": f"file_not_found: {audio_path}",
            "cache_hit": False,
        }

    sha = _sha256_file(audio_path)
    cdir = cache_dir or (audio_path.parent / ".whisper_cache")
    cpath = cdir / f"whisper_{sha[:16]}.json"
    if cpath.exists():
        try:
            cached = json.loads(cpath.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("audio_sha256") == sha and cached.get("available"):
                cached["cache_hit"] = True
                return cached
        except Exception:
            pass

    fn = transcriber or _default_whisper_transcribe
    raw = fn(audio_path)
    norm_words: list[dict[str, Any]] = []
    for w in raw.get("words") or []:
        norm_words.append({
            "word": str(w.get("word", "")).strip(),
            "start": float(w.get("start", 0.0)),
            "end": float(w.get("end", 0.0)),
            "probability": float(w.get("probability", 1.0)) if w.get("probability") is not None else 1.0,
        })

    out: dict[str, Any] = {
        "available": bool(raw.get("available", True)),
        "engine": str(raw.get("engine", "custom" if transcriber else "none")),
        "text": str(raw.get("text", "")).strip(),
        "words": norm_words,
        "ambiguous": bool(raw.get("ambiguous", False)),
        "error": raw.get("error"),
        "audio_sha256": sha,
        "cache_hit": False,
    }
    if out["available"]:
        cdir.mkdir(parents=True, exist_ok=True)
        cpath.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def _ngram_counts(tokens: list[str], n: int) -> Counter[tuple[str, ...]]:
    if len(tokens) < n:
        return Counter()
    return Counter(tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1))


def _detect_single_take_repetitions(ref_toks: list[str], hyp_toks: list[str]) -> list[str]:
    """Detect unscripted phrase repetitions, repeated words, and partial false starts in one WAV."""
    reps: list[str] = []
    ref_set = set(ref_toks)

    # 1. Unscripted n-gram repetitions (2..4 word phrases appearing more often than in reference script).
    for n in (4, 3, 2):
        r_ng = _ngram_counts(ref_toks, n)
        h_ng = _ngram_counts(hyp_toks, n)
        for ng, cnt in h_ng.items():
            allowed = max(1, r_ng.get(ng, 0))
            if cnt > allowed:
                phrase = " ".join(ng)
                if not any(phrase in existing for existing in reps):
                    reps.append(phrase)

    # 2. Adjacent duplicate words (>= 3 chars) not present in reference script.
    ref_adj = Counter((ref_toks[i], ref_toks[i + 1]) for i in range(len(ref_toks) - 1) if ref_toks[i] == ref_toks[i + 1])
    hyp_adj = Counter((hyp_toks[i], hyp_toks[i + 1]) for i in range(len(hyp_toks) - 1) if hyp_toks[i] == hyp_toks[i + 1])
    for pair, cnt in hyp_adj.items():
        if len(pair[0]) >= 3 and cnt > ref_adj.get(pair, 0):
            reps.append(f"{pair[0]} {pair[1]}")

    # 3. Cut-off false start prefix token (e.g., "batu n batu nisan" -> token "n" followed by longer word not in ref).
    for i in range(len(hyp_toks) - 1):
        cur, nxt = hyp_toks[i], hyp_toks[i + 1]
        if len(cur) < len(nxt) and nxt.startswith(cur) and cur not in ref_set:
            # Also handle broken stem followed by retry ("n" before "nisan", or "ba" before "batu").
            reps.append(f"false_start:{cur}->{nxt}")
        elif i + 2 < len(hyp_toks) and len(cur) <= 3 and cur not in ref_set and hyp_toks[i + 2].startswith(cur):
            reps.append(f"false_start:{cur}..->{hyp_toks[i + 2]}")

    return list(dict.fromkeys(reps))


def validate_tts_wav_integrity(
    beat: Beat,
    wav_path: pathlib.Path,
    transcriber: Callable[[pathlib.Path], dict[str, Any]] | None = None,
    cache_dir: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Validate one TTS WAV against its approved script beat (A07)."""
    if not wav_path.exists():
        return {
            "beat_id": beat.id,
            "wav": str(wav_path),
            "pass": False,
            "status": "NEEDS_FIX",
            "word_ratio": 0.0,
            "similarity": 0.0,
            "missing_words": [],
            "extra_words": [],
            "repetitions": [],
            "ambiguous": False,
            "reasons": [f"{beat.id}: file WAV tidak ditemukan ({wav_path})."],
        }

    tr = transcribe_audio_cached(wav_path, cache_dir=cache_dir, transcriber=transcriber)
    if not tr.get("available"):
        return {
            "beat_id": beat.id,
            "wav": str(wav_path),
            "pass": False,
            "status": "PENDING_REVIEW",
            "word_ratio": 0.0,
            "similarity": 0.0,
            "missing_words": [],
            "extra_words": [],
            "repetitions": [],
            "ambiguous": True,
            "reasons": [f"{beat.id}: transkripsi Whisper tidak tersedia/error ({tr.get('error')}); perlu verifikasi manual."],
        }

    clean_ref = strip_inline_tags(beat.text)
    hyp_text = tr.get("text") or " ".join(str(w.get("word", "")) for w in tr.get("words") or [])
    ref_toks = _tokenize(clean_ref)
    hyp_toks = _tokenize(hyp_text)

    if not ref_toks:
        return {
            "beat_id": beat.id,
            "wav": str(wav_path),
            "pass": True,
            "status": "PASS",
            "word_ratio": 1.0,
            "similarity": 1.0,
            "missing_words": [],
            "extra_words": [],
            "repetitions": [],
            "ambiguous": False,
            "reasons": [],
        }

    word_ratio = round(len(hyp_toks) / len(ref_toks), 3)
    similarity = round(difflib.SequenceMatcher(None, ref_toks, hyp_toks).ratio(), 3)

    ref_cnt = Counter(ref_toks)
    hyp_cnt = Counter(hyp_toks)
    missing_cnt = ref_cnt - hyp_cnt
    extra_cnt = hyp_cnt - ref_cnt
    missing_words = sorted(missing_cnt.elements())
    extra_words = sorted(extra_cnt.elements())
    missing_frac = sum(missing_cnt.values()) / len(ref_toks)
    extra_frac = (sum(extra_cnt.values()) / len(hyp_toks)) if hyp_toks else 1.0
    repetitions = _detect_single_take_repetitions(ref_toks, hyp_toks)

    probs = [float(w["probability"]) for w in tr.get("words") or [] if w.get("probability") is not None]
    mean_prob = (sum(probs) / len(probs)) if probs else 1.0
    ambiguous = bool(tr.get("ambiguous")) or (bool(probs) and mean_prob < 0.55)

    reasons: list[str] = []
    if not (0.6 <= word_ratio <= 1.6):
        reasons.append(f"{beat.id}: rasio jumlah kata {word_ratio:.2f} di luar batas 0.60-1.60.")
    if similarity < 0.65:
        reasons.append(f"{beat.id}: kecocokan isi transkrip terhadap naskah rendah (similarity={similarity:.2f} < 0.65).")
    if missing_frac > 0.25:
        reasons.append(f"{beat.id}: terlalu banyak kata hilang ({len(missing_words)}/{len(ref_toks)} = {missing_frac:.0%}).")
    if extra_frac > 0.30:
        reasons.append(f"{beat.id}: terlalu banyak kata tambahan/halusinasi ({len(extra_words)}/{max(1, len(hyp_toks))} = {extra_frac:.0%}).")
    if repetitions:
        reasons.append(f"{beat.id}: terdeteksi pengulangan/false start dalam satu take: {repetitions}.")

    if reasons:
        status = "NEEDS_FIX"
    elif ambiguous:
        status = "PENDING_REVIEW"
        reasons.append(f"{beat.id}: transkripsi Whisper ambigu (mean_prob={mean_prob:.2f}); wajib review manusia.")
    else:
        status = "PASS"

    return {
        "beat_id": beat.id,
        "wav": str(wav_path),
        "pass": status == "PASS",
        "status": status,
        "word_ratio": word_ratio,
        "similarity": similarity,
        "missing_words": missing_words,
        "extra_words": extra_words,
        "repetitions": repetitions,
        "ambiguous": ambiguous,
        "mean_probability": round(mean_prob, 3),
        "cache_hit": bool(tr.get("cache_hit", False)),
        "reasons": reasons,
    }


def validate_episode_tts_integrity(
    ep: Episode,
    beats: list[Beat] | None = None,
    transcriber: Callable[[pathlib.Path], dict[str, Any]] | None = None,
    cache_dir: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Verify every beat WAV against approved script text before allowing tts.locked: true (A07)."""
    targets = list(beats) if beats is not None else [b for b in ep.beats if b.text.strip()]
    results: list[dict[str, Any]] = []
    failed_beats: list[str] = []
    pending_beats: list[str] = []
    cdir = cache_dir or (ep.cache_dir / "whisper")

    for b in targets:
        res = validate_tts_wav_integrity(b, ep.audio_path(b.key), transcriber=transcriber, cache_dir=cdir)
        results.append(res)
        if res["status"] == "NEEDS_FIX":
            failed_beats.append(b.id)
        elif res["status"] == "PENDING_REVIEW":
            pending_beats.append(b.id)

    status = "NEEDS_FIX" if failed_beats else ("PENDING_REVIEW" if pending_beats else "PASS")
    return {
        "episode": f"{ep.slug}/{ep.ep_name}",
        "status": status,
        "pass": status == "PASS",
        "checked_beats": len(results),
        "failed_beats": failed_beats,
        "pending_beats": pending_beats,
        "results": results,
    }


def validate_mix_against_script(
    ep: Episode,
    mix_audio_path: pathlib.Path,
    mode: str = "shorts",
    part_num: int | None = None,
    transcriber: Callable[[pathlib.Path], dict[str, Any]] | None = None,
    cache_dir: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Validate final mixed audio track against active approved script beats (A07)."""
    beats = ep.part_beats(part_num, mode=mode) if part_num is not None else ep.active_beats(mode=mode)
    combined = " ".join(strip_inline_tags(b.text) for b in beats if b.text.strip())
    virtual_beat = Beat(
        id=f"mix_{mode}" + (f"_p{part_num}" if part_num is not None else ""),
        part=part_num or 1,
        part_title="Mix Final",
        speaker="narrator",
        text=combined,
    )
    cdir = cache_dir or (ep.cache_dir / "whisper")
    return validate_tts_wav_integrity(virtual_beat, mix_audio_path, transcriber=transcriber, cache_dir=cdir)


def _read_mono_audio(audio_path: pathlib.Path) -> tuple[np.ndarray, int]:
    """Read audio samples normalized to [-1.0, 1.0] float32 mono array."""
    if audio_path.suffix.lower() == ".wav":
        with wave.open(str(audio_path), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        elif sw == 1:
            arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        else:
            arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
        if ch > 1:
            arr = arr.reshape(-1, ch).mean(axis=1)
        return arr, sr

    sr = 16000
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(audio_path), "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    arr = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    return arr, sr


def detect_rms_speech_onset(
    audio_path: pathlib.Path,
    window_start: float,
    window_end: float,
    threshold_db: float = DEFAULT_RMS_THRESH_DB,
    frame_ms: float = 20.0,
    min_consecutive_frames: int = 2,
) -> float | None:
    """Detect first audible speech onset inside [window_start, window_end] using short-frame RMS."""
    if not audio_path.exists() or window_end <= window_start:
        return None
    samples, sr = _read_mono_audio(audio_path)
    i0 = max(0, int(round(max(0.0, window_start) * sr)))
    i1 = min(len(samples), int(round(window_end * sr)))
    seg = samples[i0:i1]
    step = max(1, int(round(sr * (frame_ms / 1000.0))))
    if len(seg) < step:
        return None

    consec = 0
    for idx in range(0, len(seg) - step + 1, step):
        frame = seg[idx : idx + step]
        rms = float(np.sqrt(np.mean(frame * frame)))
        db = 20.0 * math.log10(max(rms, 1e-7))
        if db >= threshold_db:
            consec += 1
            if consec >= min_consecutive_frames:
                onset_frame_idx = idx - (min_consecutive_frames - 1) * step
                return round(max(0.0, window_start) + (onset_frame_idx / sr), 3)
        else:
            consec = 0
    return None


def align_segments_with_whisper(
    segments: list[Any],
    audio_path: pathlib.Path | None = None,
    transcriber: Callable[[pathlib.Path], dict[str, Any]] | None = None,
    cache_dir: pathlib.Path | None = None,
    max_chars_per_line: int = 30,
) -> dict[str, Any]:
    """Align caption cues using measured Whisper word timings + RMS onset verification (A06)."""
    cdir = cache_dir or (audio_path.parent / ".whisper_cache" if audio_path else None)
    mix_tr: dict[str, Any] | None = None
    if audio_path is not None and audio_path.exists():
        cand = transcribe_audio_cached(audio_path, cache_dir=cdir, transcriber=transcriber)
        if cand.get("available") and cand.get("words"):
            mix_tr = cand

    aligned_cues: list[dict[str, Any]] = []
    whisper_beats: list[str] = []
    fallback_beats: list[str] = []
    max_rms_adj = 0.0

    for seg in segments:
        txt = strip_inline_tags(seg.clean_text).replace("\u2014", ", ").strip()
        if not txt:
            continue
        cues = _chunk_caption_words(txt, max_line_chars=max_chars_per_line, max_lines=2)
        if not cues:
            continue
        total_cue_words = sum(max(1, len(c.split())) for c in cues)

        seg_words: list[dict[str, Any]] = []
        probe_src: pathlib.Path | None = None
        probe_offset = 0.0

        if mix_tr is not None:
            for w in mix_tr["words"]:
                mid = 0.5 * (float(w["start"]) + float(w["end"]))
                if (seg.start_sec - 0.12) <= mid <= (seg.speech_end_sec + 0.12):
                    seg_words.append({
                        "word": w["word"],
                        "start": max(seg.start_sec, float(w["start"])),
                        "end": min(seg.speech_end_sec, max(float(w["start"]) + 0.04, float(w["end"]))),
                    })
            probe_src = audio_path
            probe_offset = 0.0
        elif getattr(seg, "audio_path", None) is not None and seg.audio_path.exists():
            seg_tr = transcribe_audio_cached(seg.audio_path, cache_dir=cdir, transcriber=transcriber)
            if seg_tr.get("available") and seg_tr.get("words"):
                for w in seg_tr["words"]:
                    ws = seg.start_sec + max(0.0, float(w["start"]))
                    we = min(seg.speech_end_sec, seg.start_sec + max(float(w["start"]) + 0.04, float(w["end"])))
                    if ws < seg.speech_end_sec:
                        seg_words.append({"word": w["word"], "start": ws, "end": max(ws + 0.04, we)})
                probe_src = seg.audio_path
                probe_offset = seg.start_sec

        has_enough_words = len(seg_words) >= max(1, int(math.ceil(0.5 * total_cue_words)))
        if has_enough_words:
            whisper_beats.append(seg.beat.id)
            w_idx = 0
            rem_cues = len(cues)
            prev_end = seg.start_sec
            for ci, cue in enumerate(cues):
                c_wc = max(1, len(cue.split()))
                if ci == rem_cues - 1:
                    w_slice = seg_words[w_idx:] or [seg_words[-1]]
                else:
                    take_max = max(1, len(seg_words) - w_idx - (rem_cues - 1 - ci))
                    take = min(c_wc, take_max)
                    w_slice = seg_words[w_idx : w_idx + take]
                    w_idx += take

                c_start = round(max(prev_end if ci > 0 else seg.start_sec, float(w_slice[0]["start"])), 3)
                c_end = round(min(seg.speech_end_sec, max(c_start + 0.08, float(w_slice[-1]["end"]))), 3)

                # Confirm speech onset via RMS after pause (beat start or >0.15s intra-beat gap).
                gap_before = c_start - prev_end
                if probe_src is not None and (ci == 0 or gap_before > 0.15):
                    win0 = max(0.0, (seg.start_sec if ci == 0 else prev_end) - probe_offset)
                    win1 = max(win0 + 0.05, min(seg.speech_end_sec, c_start + 0.8) - probe_offset)
                    onset_rel = detect_rms_speech_onset(probe_src, win0, win1)
                    if onset_rel is not None:
                        onset_abs = round(onset_rel + probe_offset, 3)
                        if onset_abs - c_start > 0.08:
                            adj = min(c_end - 0.06, max(c_start, onset_abs - 0.03))
                            if adj > c_start:
                                max_rms_adj = max(max_rms_adj, round(adj - c_start, 3))
                                c_start = round(adj, 3)

                aligned_cues.append({
                    "beat_id": seg.beat.id,
                    "start_sec": c_start,
                    "end_sec": max(round(c_start + 0.05, 3), c_end),
                    "text": cue,
                    "method": "whisper",
                })
                prev_end = max(c_end, c_start + 0.05)
        else:
            fallback_beats.append(seg.beat.id)
            span = max(0.2, seg.speech_end_sec - seg.start_sec)
            cur_t = seg.start_sec
            for ci, cue in enumerate(cues):
                frac = max(1, len(cue.split())) / total_cue_words
                end_t = seg.speech_end_sec if ci == len(cues) - 1 else min(seg.speech_end_sec, cur_t + span * frac)
                aligned_cues.append({
                    "beat_id": seg.beat.id,
                    "start_sec": round(cur_t, 3),
                    "end_sec": round(max(cur_t + 0.05, end_t), 3),
                    "text": cue,
                    "method": "proportional_fallback",
                })
                cur_t = end_t

    return {
        "cues": aligned_cues,
        "whisper_beats": whisper_beats,
        "fallback_beats": fallback_beats,
        "requires_manual_verification": len(fallback_beats) > 0,
        "max_rms_adjustment_sec": round(max_rms_adj, 3),
    }
