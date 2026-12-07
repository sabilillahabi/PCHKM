"""Shared configuration, Episode data model, .env loader, KeyRing, and FFmpeg helpers for PCHKM."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import subprocess
from dataclasses import dataclass, field
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
CHANNELS_DIR = ROOT / "channels"
STORIES_DIR = ROOT / "stories"
AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac"}

DEFAULT_PACE = "Tempo tenang, mengalir alami sekitar 115 wpm, tidak terburu-buru namun tidak terseret."
INLINE_TAG_RE = re.compile(r"<[a-zA-Z0-9_\-\s]+>")
SLOW_STYLE_RE = re.compile(
    r"\b(sangat\s+lambat|pelan\s+sekali|jeda\s+panjang|sangat\s+pelan|lambat\s+sekali)\b",
    re.IGNORECASE,
)


class PipelineError(RuntimeError):
    """Actionable pipeline error with clear user-facing diagnostics."""


def strip_inline_tags(text: str) -> str:
    """Remove Gemini 3.8 inline vocal tags (<gasp>, <sigh>, <breath>, <short pause>) for SRT/word count."""
    cleaned = INLINE_TAG_RE.sub(" ", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def count_words(text: str) -> int:
    """Count spoken words after stripping Gemini inline vocal tags."""
    clean = strip_inline_tags(text)
    return len(re.findall(r"[0-9A-Za-zÀ-ÿ]+(?:[-'][0-9A-Za-zÀ-ÿ]+)*", clean))


def is_slow_style(style_text: str, explicit_slow: bool | None = None) -> bool:
    """Determine whether a styles.yaml override counts against the max-3 slow-lines-per-part cap."""
    if explicit_slow is not None:
        return bool(explicit_slow)
    return bool(SLOW_STYLE_RE.search(style_text or ""))


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def atomic_out(path: pathlib.Path) -> pathlib.Path:
    """Return a sibling temporary path preserving the target suffix for atomic os.replace()."""
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.with_name(f".{path.stem}.tmp{path.suffix}")


def read_env_file(env_path: pathlib.Path | None = None) -> dict[str, str]:
    """Parse KEY=VALUE pairs from ROOT/.env without ever echoing secrets."""
    p = env_path or (ROOT / ".env")
    out: dict[str, str] = {}
    if not p.exists():
        return out
    for raw in p.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        key = k.strip().removeprefix("export ").strip()
        val = v.strip().strip('"').strip("'")
        if key:
            out[key] = val
    return out


def _split_csv(val: str | None) -> list[str]:
    return [x.strip() for x in (val or "").split(",") if x.strip()]


def gemini_api_keys(env_path: pathlib.Path | None = None) -> list[str]:
    """Collect deduplicated Gemini API keys (.env overrides process environment)."""
    def collect(src: dict[str, str] | os._Environ[str]) -> list[str]:
        keys = _split_csv(src.get("GEMINI_API_KEYS")) + _split_csv(src.get("GEMINI_API_KEY"))
        return list(dict.fromkeys(keys))

    keys = collect(read_env_file(env_path)) or collect(os.environ)
    if not keys:
        raise PipelineError(
            f"GEMINI_API_KEY belum diisi. Tulis GEMINI_API_KEY=... atau GEMINI_API_KEYS=k1,k2 di {ROOT / '.env'}"
        )
    return keys


class KeyRing:
    """Rotates Gemini API keys on daily quota exhaustion while scrubbing keys from error strings."""

    def __init__(self, keys: list[str]):
        if not keys:
            raise PipelineError("KeyRing membutuhkan minimal 1 API key.")
        self.keys = list(keys)
        self.index = 0

    @property
    def key(self) -> str:
        return self.keys[self.index]

    @property
    def label(self) -> str:
        return f"key #{self.index + 1}/{len(self.keys)}"

    def scrub(self, text: str) -> str:
        out = text
        for k in self.keys:
            if k:
                out = out.replace(k, "***")
        return out

    def next(self) -> bool:
        if self.index + 1 >= len(self.keys):
            return False
        self.index += 1
        return True


def load_yaml(path: pathlib.Path) -> dict[str, Any]:
    if not path.exists():
        raise PipelineError(f"File YAML tidak ditemukan: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PipelineError(f"YAML tidak valid di {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise PipelineError(f"YAML harus berupa mapping di {path}")
    return data


def ffmpeg_major_version() -> int:
    """Detect installed FFmpeg major version (Lesson #22: ffmpeg 6 vs 7 filter_complex flag)."""
    out = subprocess.check_output(["ffmpeg", "-version"], text=True, stderr=subprocess.STDOUT)
    m = re.search(r"ffmpeg version\s+(?:n)?(\d+)\.", out)
    return int(m.group(1)) if m else 6


def filter_script_flag() -> str:
    """Return -filter_complex_script for FFmpeg 6 or -/filter_complex for FFmpeg 7+."""
    return "-/filter_complex" if ffmpeg_major_version() >= 7 else "-filter_complex_script"


def run_cmd(cmd: list[str], label: str = "command") -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise PipelineError(f"{label} gagal (rc={proc.returncode}):\n{proc.stderr[-1000:]}")
    return proc


def probe_duration(path: pathlib.Path) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        return float(proc.stdout.strip())
    except ValueError as exc:
        raise PipelineError(f"Gagal membaca durasi audio/video {path}: {proc.stderr[:250]}") from exc


def probe_video_stream(path: pathlib.Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,avg_frame_rate,pix_fmt,nb_frames,duration,codec_name",
            "-of", "json", str(path),
        ],
        text=True,
    )
    streams = json.loads(out).get("streams") or []
    if not streams:
        raise PipelineError(f"Tidak ada stream video di {path}")
    return streams[0]


def measure_loudness(path: pathlib.Path) -> dict[str, float]:
    """Measure Integrated LUFS and True Peak (dBTP) using FFmpeg ebur128 filter."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stderr = proc.stderr
    m_i = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", stderr)
    m_tp = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", stderr)
    if not m_i:
        raise PipelineError(f"Gagal mengukur loudness ebur128 untuk {path}")
    return {
        "lufs": float(m_i[-1]),
        "true_peak_dbtp": float(m_tp[-1]) if m_tp else -99.0,
    }


@dataclass
class Beat:
    id: str
    part: int
    part_title: str
    speaker: str
    text: str
    shot: str = ""
    pause_after: float = 0.35
    shorts_only: bool = False
    long_only: bool = False
    visual: str = "scene"
    effect: str | None = None
    two_speaker_group: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return self.id


@dataclass
class Episode:
    slug: str
    ep_name: str
    story_dir: pathlib.Path
    dir: pathlib.Path
    story: dict[str, Any]
    script: dict[str, Any]
    styles: dict[str, Any]
    sound: dict[str, Any] | None
    beats: list[Beat]

    @property
    def format(self) -> str:
        return str(self.story.get("format", "oneshot")).lower()

    @property
    def tts_locked(self) -> bool:
        return bool((self.script.get("tts") or {}).get("locked", False))

    @property
    def audio_dir(self) -> pathlib.Path:
        return self.dir / "audio/gemini"

    @property
    def cache_dir(self) -> pathlib.Path:
        return self.dir / "cache"

    @property
    def output_dir(self) -> pathlib.Path:
        return self.dir / "output"

    def audio_path(self, beat_key: str) -> pathlib.Path:
        return self.audio_dir / f"{beat_key}.wav"

    def by_key(self) -> dict[str, Beat]:
        return {b.key: b for b in self.beats}

    def part_beats(self, part_num: int, mode: str = "shorts") -> list[Beat]:
        out = []
        for b in self.beats:
            if b.part != part_num:
                continue
            if mode == "shorts" and b.long_only:
                continue
            if mode == "long" and b.shorts_only:
                continue
            out.append(b)
        return out

    def active_beats(self, mode: str = "shorts") -> list[Beat]:
        if mode == "shorts":
            return [b for b in self.beats if not b.long_only]
        if mode == "long":
            return [b for b in self.beats if not b.shorts_only]
        return list(self.beats)

    def beat_style_entry(self, beat_key: str) -> dict[str, Any]:
        raw = (self.styles.get("beats") or {}).get(beat_key)
        if isinstance(raw, str):
            return {"style": raw, "slow": is_slow_style(raw)}
        if isinstance(raw, dict):
            st = str(raw.get("style", ""))
            return {"style": st, "slow": is_slow_style(st, raw.get("slow"))}
        return {"style": "", "slow": False}

    def speaker_effect(self, beat: Beat) -> str:
        if beat.effect:
            return str(beat.effect)
        for ch in self.story.get("characters") or []:
            if str(ch.get("name", "")).lower() == beat.speaker.lower():
                return str(ch.get("effect") or "none")
        return "none"


def load_episode(slug: str, ep: str | int, stories_root: pathlib.Path | None = None) -> Episode:
    """Load story.yaml, script.yaml, optional styles.yaml & sound.yaml for an episode."""
    env_stories = os.environ.get("PCHKM_STORIES_DIR")
    sroot = stories_root or (pathlib.Path(env_stories) if env_stories else STORIES_DIR)
    story_dir = sroot / slug
    ep_name = f"ep{int(ep):02d}" if str(ep).isdigit() else str(ep)
    ep_dir = story_dir / "episodes" / ep_name

    story = load_yaml(story_dir / "story.yaml")
    script = load_yaml(ep_dir / "script.yaml")
    styles_path = ep_dir / "styles.yaml"
    styles = load_yaml(styles_path) if styles_path.exists() else {"beats": {}}
    sound_path = ep_dir / "sound.yaml"
    sound = load_yaml(sound_path) if sound_path.exists() else None

    beats: list[Beat] = []
    for p_idx, part in enumerate(script.get("parts") or [], 1):
        p_num = int(part.get("part", p_idx))
        p_title = str(part.get("title", f"Part {p_num}"))
        for raw_b in part.get("beats") or []:
            beats.append(
                Beat(
                    id=str(raw_b["id"]),
                    part=p_num,
                    part_title=p_title,
                    speaker=str(raw_b.get("speaker", "narrator")),
                    text=str(raw_b.get("text", "")),
                    shot=str(raw_b.get("shot", "")),
                    pause_after=float(raw_b.get("pause_after", 0.35)),
                    shorts_only=bool(raw_b.get("shorts_only", False)),
                    long_only=bool(raw_b.get("long_only", False)),
                    visual=str(raw_b.get("visual", "scene")),
                    effect=raw_b.get("effect"),
                    two_speaker_group=raw_b.get("two_speaker_group"),
                    raw=dict(raw_b),
                )
            )

    return Episode(
        slug=slug,
        ep_name=ep_name,
        story_dir=story_dir,
        dir=ep_dir,
        story=story,
        script=script,
        styles=styles,
        sound=sound,
        beats=beats,
    )
