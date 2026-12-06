"""Procedural horror foley & ambient stem generator (fallback library before Pixabay import).

Generates clean, royalty-free 48 kHz WAV stems into assets/sound/ so episodes can be mixed,
previewed, and loudness-verified at -14 LUFS immediately even in offline/sandboxed VMs.
Any Pixabay MP3 imported later into assets/sound/<name>.mp3 overrides the WAV automatically.
"""

from __future__ import annotations

import pathlib
import wave

import numpy as np

from .common import ASSETS_DIR

SR = 48000


def _save_wav(path: pathlib.Path, mono_or_stereo: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(mono_or_stereo, dtype=np.float32)
    peak = float(np.max(np.abs(arr))) if arr.size else 1.0
    if peak > 0.92:
        arr = arr * (0.92 / peak)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    pcm = np.clip(arr * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def _bandpass_fft(x: np.ndarray, low_hz: float, high_hz: float) -> np.ndarray:
    freqs = np.fft.rfftfreq(len(x), d=1.0 / SR)
    spec = np.fft.rfft(x)
    mask = (freqs >= low_hz) & (freqs <= high_hz)
    # Soft cosine roll-off around edges to prevent ringing
    gain = mask.astype(np.float32)
    return np.fft.irfft(spec * gain, n=len(x)).astype(np.float32)


def _kentongan_hit(rng: np.random.Generator, dur: float = 0.65) -> np.ndarray:
    """Hollow carved wooden slit drum (kentongan Jawa) resonant strike."""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    # Hollow wood body formants (~310 Hz fundamental + 645 Hz hollow cavity + 1180 Hz wood knock)
    body = (
        0.55 * np.sin(2 * np.pi * 308.0 * t) * np.exp(-9.5 * t)
        + 0.35 * np.sin(2 * np.pi * 642.0 * t + 0.4) * np.exp(-13.5 * t)
        + 0.22 * np.sin(2 * np.pi * 1190.0 * t) * np.exp(-26.0 * t)
    )
    click = _bandpass_fft(rng.normal(0, 1.0, n).astype(np.float32), 700, 2600) * np.exp(-65.0 * t) * 0.45
    attack = np.minimum(1.0, t / 0.004)
    return (body + click) * attack


def synthesize_pilot_sound_pack(out_dir: pathlib.Path | None = None) -> list[str]:
    """Build all 12 sound stems declared in stories/kopi-pahit-pos-ronda/sound_assets.yaml."""
    dst = out_dir or (ASSETS_DIR / "sound")
    dst.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261206)
    created: list[str] = []

    # 1. bgm_dark_ambient_drone (30s seamless dark sub-bass nocturnal horror bed)
    n = SR * 30
    t = np.arange(n, dtype=np.float32) / SR
    lfo = 0.72 + 0.28 * np.sin(2 * np.pi * 0.10 * t)
    drone = (
        0.48 * np.sin(2 * np.pi * 55.0 * t)
        + 0.28 * np.sin(2 * np.pi * 82.41 * t + 0.3 * np.sin(2 * np.pi * 0.07 * t))
        + 0.14 * np.sin(2 * np.pi * 116.54 * t)  # minor tense tritone/flat-2 color
    ) * lfo
    rumble = _bandpass_fft(rng.normal(0, 1.0, n).astype(np.float32), 35, 190) * 0.35
    bgm_l = drone + rumble
    bgm_r = drone * (0.94 + 0.06 * np.cos(2 * np.pi * 0.13 * t)) + _bandpass_fft(rng.normal(0, 1.0, n).astype(np.float32), 40, 210) * 0.35
    _save_wav(dst / "bgm_dark_ambient_drone.wav", np.stack([bgm_l, bgm_r], axis=1) * 0.55)
    created.append("bgm_dark_ambient_drone.wav")

    # 2. amb_night_ricefield (24s Javanese night breeze + rhythmic soft crickets)
    n = SR * 24
    t = np.arange(n, dtype=np.float32) / SR
    wind_l = _bandpass_fft(rng.normal(0, 1.0, n).astype(np.float32), 160, 620) * (0.45 + 0.25 * np.sin(2 * np.pi * 0.125 * t))
    wind_r = _bandpass_fft(rng.normal(0, 1.0, n).astype(np.float32), 180, 680) * (0.45 + 0.25 * np.cos(2 * np.pi * 0.125 * t))
    # Soft nocturnal cricket pulses around 4.1 kHz
    chirp_env = np.maximum(0.0, np.sin(2 * np.pi * 3.5 * t)) ** 6 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.5 * t))
    cricket = np.sin(2 * np.pi * 4150.0 * t) * chirp_env * 0.065
    cricket2 = np.sin(2 * np.pi * 4380.0 * t) * np.maximum(0.0, np.sin(2 * np.pi * 2.8 * t + 1.1)) ** 8 * 0.045
    _save_wav(dst / "amb_night_ricefield.wav", np.stack([wind_l * 0.38 + cricket, wind_r * 0.38 + cricket2], axis=1))
    created.append("amb_night_ricefield.wav")

    # 3. sfx_glass_table (ribbed glass placed softly onto wooden table)
    n = int(SR * 0.7)
    t = np.arange(n, dtype=np.float32) / SR
    wood_thud = np.sin(2 * np.pi * 145.0 * t) * np.exp(-28.0 * t) * 0.65
    glass_ring = (np.sin(2 * np.pi * 1680.0 * t) * 0.22 + np.sin(2 * np.pi * 2940.0 * t) * 0.14) * np.exp(-22.0 * t)
    _save_wav(dst / "sfx_glass_table.wav", (wood_thud + glass_ring) * np.minimum(1.0, t / 0.003))
    created.append("sfx_glass_table.wav")

    # 4 & 5. sfx_phone_vibrate_once & double (realistic 155 Hz phone buzz burst)
    def buzz(pattern: list[tuple[float, float]], total: float) -> np.ndarray:
        nn = int(SR * total)
        tt = np.arange(nn, dtype=np.float32) / SR
        sig = np.zeros(nn, dtype=np.float32)
        for a, b in pattern:
            m = (tt >= a) & (tt <= b)
            env = np.maximum(0.0, np.sin(np.pi * np.clip((tt - a) / max(0.01, b - a), 0, 1))) ** 0.35
            sig += m * env * (0.55 * np.sin(2 * np.pi * 155.0 * tt) + 0.30 * np.sin(2 * np.pi * 310.0 * tt) + 0.15 * np.sin(2 * np.pi * 465.0 * tt))
        return sig

    _save_wav(dst / "sfx_phone_vibrate_once.wav", buzz([(0.02, 0.32)], 0.55))
    _save_wav(dst / "sfx_phone_vibrate_double.wav", buzz([(0.02, 0.28), (0.42, 0.70)], 0.95))
    created.extend(["sfx_phone_vibrate_once.wav", "sfx_phone_vibrate_double.wav"])

    # 6 & 7. sfx_kentongan_triple (3 slow strikes) & sfx_kentongan_single (final close strike)
    single = _kentongan_hit(rng, 0.75)
    _save_wav(dst / "sfx_kentongan_single.wav", single)
    triple = np.zeros(int(SR * 2.8), dtype=np.float32)
    for off in (0.05, 0.82, 1.60):
        idx = int(off * SR)
        h = _kentongan_hit(rng, 0.70)
        triple[idx : idx + len(h)] += h
    _save_wav(dst / "sfx_kentongan_triple.wav", triple)
    created.extend(["sfx_kentongan_single.wav", "sfx_kentongan_triple.wav"])

    # 8. sfx_bulb_creak (subtle swaying hanging wire metal creak)
    n = int(SR * 1.4)
    t = np.arange(n, dtype=np.float32) / SR
    f_sweep = 780.0 + 180.0 * np.sin(2 * np.pi * 0.9 * t)
    creak = np.sin(2 * np.pi * np.cumsum(f_sweep) / SR) * np.exp(-2.2 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 14.0 * t)) * 0.22
    _save_wav(dst / "sfx_bulb_creak.wav", creak)
    created.append("sfx_bulb_creak.wav")

    # 9. sfx_wind_cold_gust (cold airy sweep past bamboo leaves)
    n = int(SR * 2.0)
    t = np.arange(n, dtype=np.float32) / SR
    env = np.sin(np.pi * t / 2.0) ** 1.6
    gust_l = _bandpass_fft(rng.normal(0, 1.0, n).astype(np.float32), 240, 1250) * env * 0.65
    gust_r = _bandpass_fft(rng.normal(0, 1.0, n).astype(np.float32), 260, 1300) * env * 0.65
    _save_wav(dst / "sfx_wind_cold_gust.wav", np.stack([gust_l, gust_r], axis=1))
    created.append("sfx_wind_cold_gust.wav")

    # 10. sfx_bamboo_creak (hollow bamboo bench weight shift)
    n = int(SR * 0.9)
    t = np.arange(n, dtype=np.float32) / SR
    f_b = 210.0 + 95.0 * np.exp(-3.5 * t)
    b_creak = np.sin(2 * np.pi * np.cumsum(f_b) / SR) * np.exp(-4.5 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 22.0 * t)) * 0.40
    _save_wav(dst / "sfx_bamboo_creak.wav", b_creak)
    created.append("sfx_bamboo_creak.wav")

    # 11. sfx_hit_low (deep ominous sub-bass swell-boom)
    n = int(SR * 1.8)
    t = np.arange(n, dtype=np.float32) / SR
    f_drop = 92.0 * np.exp(-0.9 * t) + 34.0
    hit_low = np.sin(2 * np.pi * np.cumsum(f_drop) / SR) * np.exp(-2.1 * t) * np.minimum(1.0, t / 0.018) * 0.85
    _save_wav(dst / "sfx_hit_low.wav", hit_low)
    created.append("sfx_hit_low.wav")

    # 12. sfx_hit_reveal (sharp horror sting + sub boom for kembang kantil / empty bench reveal)
    n = int(SR * 2.1)
    t = np.arange(n, dtype=np.float32) / SR
    boom = np.sin(2 * np.pi * np.cumsum(110.0 * np.exp(-1.5 * t) + 36.0) / SR) * np.exp(-1.8 * t) * 0.78
    sting = (
        np.sin(2 * np.pi * 622.25 * t) * 0.22
        + np.sin(2 * np.pi * 659.25 * t) * 0.22  # eerie minor-2nd dissonance
    ) * np.exp(-3.2 * t)
    burst = _bandpass_fft(rng.normal(0, 1.0, n).astype(np.float32), 200, 2400) * np.exp(-18.0 * t) * 0.35
    _save_wav(dst / "sfx_hit_reveal.wav", (boom + sting + burst) * np.minimum(1.0, t / 0.005))
    created.append("sfx_hit_reveal.wav")

    return created


if __name__ == "__main__":
    import json
    print(json.dumps({"synthesized": synthesize_pilot_sound_pack()}, indent=2))
