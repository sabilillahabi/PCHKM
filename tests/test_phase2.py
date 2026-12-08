"""Comprehensive Phase 2 unit & integration tests for PCHKM audio, story de-slop, YouTube QA, mux, and overscan."""

from __future__ import annotations

import pathlib
import subprocess
import wave

import numpy as np
import yaml

from engine.camera_rig import validate_camera_overscan
from engine.opening_audio_check import check_opening_audio
from pipeline.channel import validate_channel_voice_locks, watermark_drawtext_filter
from pipeline.common import Beat, Episode, KeyRing, count_words, load_episode, strip_inline_tags
from pipeline.covers import build_part_cover_9x16, build_thumbnail_16x9
from pipeline.gemini_tts import build_interaction_payload, validate_slow_style_caps, verify_voices_against_catalog
from pipeline.mux import mux_final_video
from pipeline.prompts import build_character_prompts, build_diorama_prompts
from pipeline.repace import recommend_tempo, repace_episode
from pipeline.review import build_mute_contact_sheet, review_video_file
from pipeline.sound import audit_sound_licenses, mix_episode_audio, validate_sound_config
from pipeline.story_check import check_story
from pipeline.timeline import build_timeline, write_srt
from pipeline.youtube_check import check_upload_cadence, check_youtube_packaging, score_opening_hook

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _write_tone_wav(path: pathlib.Path, duration_sec: float = 1.5, freq_hz: float = 220.0, amp: float = 0.25, lead_silence: float = 0.0) -> None:
    """Create a real 48 kHz mono PCM WAV file for deterministic FFmpeg integration tests."""
    sr = 48000
    n_total = int(sr * duration_sec)
    n_sil = int(sr * lead_silence)
    t = np.arange(max(0, n_total - n_sil), dtype=np.float32) / sr
    tone = (amp * np.sin(2.0 * np.pi * freq_hz * t) * 32767.0).astype(np.int16)
    samples = np.concatenate([np.zeros(min(n_sil, n_total), dtype=np.int16), tone])[:n_total]
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())


def _make_sample_episode(tmp_path: pathlib.Path, narrator_voice: str = "Varo", extra_text: str = "") -> Episode:
    story_dir = tmp_path / "stories/uji-horor"
    ep_dir = story_dir / "episodes/ep01"
    ep_dir.mkdir(parents=True, exist_ok=True)

    story = {
        "title": "Kamar Kosong Belakang",
        "slug": "uji-horor",
        "format": "oneshot",
        "channel": "kemenyan-malam",
        "tts_engine": "gemini-3.8-flash-tts",
        "gemini_language": "id-ID",
        "gemini_voices": {
            "narrator": {"voice": narrator_voice, "style": "Suara rendah, intim, tegang tertahan."},
            "entitas": {"voice": "Achernar", "style": "Berbisik dingin dekat telinga."},
        },
        "characters": [
            {"name": "narrator", "character_block": "Young Javanese man in dark flannel", "effect": "none"},
            {"name": "entitas", "character_block": "Gaunt pale Javanese woman in faded kebaya", "effect": "whisper"},
        ],
    }

    # Build a clean ~290 word Indonesian one-shot script without cliches or em dashes.
    beats_data = [
        {
            "id": "b001", "speaker": "narrator", "shot": "s01", "pause_after": 0.35,
            "text": "<breath> Pukul satu lewat dua belas, suara sendok beradu di dapur rumah nenek terdengar jelas padahal rumah ini kosong sejak pemakaman sore tadi.",
        },
        {
            "id": "b002", "speaker": "narrator", "shot": "s02", "pause_after": 0.35,
            "text": "Aku menyalakan senter kecil dari laci kamar dan melangkah pelan ke lorong kayu. Mungkin kucing tetangga masuk lewat jendela belakang yang engselnya memang longgar sejak bulan lalu. " + extra_text,
        },
        {
            "id": "b003", "speaker": "narrator", "shot": "s03", "pause_after": 0.40,
            "text": "Di atas meja makan ada segelas kopi pahit tanpa gula yang masih mengepul tipis. Padahal di rumah ini tidak ada yang minum kopi pahit selain nenek, dan kompor sudah kumatikan sejak magrib.",
        },
        {
            "id": "b004", "speaker": "entitas", "shot": "s04", "pause_after": 0.45,
            "text": "<short pause> Pintunya belum dikunci, Nak. Tolong ambilkan gelas kopiku sebelum dingin.",
        },
        {
            "id": "b005", "speaker": "narrator", "shot": "s05", "pause_after": 0.40,
            "text": "<gasp> Aku menyorot pintu dapur yang masih terpalang kayu dari dalam. Di balik celah papan bawah, sepasang jari keriput menyentuh ujung sandal jepit kanan yang tadi kupakai ke makam.",
        },
        {
            "id": "b006", "speaker": "narrator", "shot": "s06", "pause_after": 0.35,
            "text": "Lampu teras mendadak padam dua kali, lalu lampu kamar nenek menyala sendiri. Aku mundur sampai punggungku menabrak dinding dingin sementara langkah pelan mulai menyusuri ubin dari arah sumur belakang.",
        },
        {
            "id": "b007", "speaker": "narrator", "shot": "s07", "pause_after": 0.35,
            "text": "Tangan kiriku meraba sakelar dinding tetapi plastik sakelar itu basah oleh tanah liat merah, persis tanah galian yang masih menempel di sepatuku sejak pulang dari bukit makam tadi sore.",
        },
        {
            "id": "b008", "speaker": "narrator", "shot": "s08", "pause_after": 0.35,
            "text": "Gelas kopi pahit tanpa gula di meja bergetar kecil lalu bergeser dua jari mendekati kursiku. Di permukaan cairan hitamnya memantul bayangan seseorang yang berdiri tepat di belakang bahuku.",
        },
        {
            "id": "b009", "speaker": "narrator", "shot": "s09", "pause_after": 0.35,
            "text": "Aku menunduk melihat sandal jepit kanan di kakiku sendiri yang masih basah oleh tanah kuburan. Di samping kakiku, sepasang telapak kaki pucat berdiri tanpa suara di atas ubin dingin, sementara bau kemenyan tipis mengambang dari arah kerah bajuku.",
        },
        {
            "id": "b010", "speaker": "narrator", "shot": "s10", "pause_after": 0.35,
            "text": "Lampu senter di tangan kiriku berkedip tiga kali sebelum mati total. Hanya cahaya bulan dari kisi jendela kayu yang menyinari gelas kopi itu, dan seseorang baru saja menempelkan bibirnya tepat di samping daun telingaku.",
        },
        {
            "id": "b011", "speaker": "entitas", "shot": "s11", "pause_after": 0.50,
            "text": "<sigh> Kenapa kamu bawa pulang sandal kiriku juga? Tadi kopi pahit tanpa gula ini kubuatkan buatmu.",
        },
    ]

    script = {
        "episode": 1,
        "title": "Kopi Pahit Jam Satu",
        "youtube_title": "Ada Gelas Kopi Hangat di Dapur Rumah Kosong Jam Satu",
        "thumbnail": {"beat": "b005", "text": "SIAPA YANG MENYEDUH?"},
        "tts": {"locked": False},
        "parts": [{"part": 1, "title": "Dapur", "beats": beats_data}],
    }
    styles = {
        "beats": {
            "b001": {"slow": False, "style": "Rendah dan langsung waspada."},
            "b004": {"slow": True, "style": "Berbisik pelan sangat dingin dekat telinga."},
            "b011": {"slow": True, "style": "Berbisik hampa dan lambat di akhir kalimat."},
        }
    }
    sound = {
        "music": {"file": "bgm_dark", "vol": -18, "duck_under_voice": -5, "fade_in": 0.5, "fade_out": 0.5, "mute_on_beats": ["b004"]},
        "audio_cuts": [{"beat": "b005", "at": "start", "duration_sec": 1.2, "reason": "Hening sebelum gasp", "resume_trigger": "sfx_hit"}],
        "ambience": [{"file": "amb_night", "from": "b001", "to": "b011", "vol": -16}],
        "sfx": {f"b0{i:02d}": {"file": "sfx_hit", "at": "start", "vol": -10} for i in range(1, 10)},
    }
    sound_assets = {
        "assets": [
            {"id": "bgm_dark", "kind": "music", "source": "pixabay", "license": "Pixabay Content License"},
            {"id": "amb_night", "kind": "ambience", "source": "pixabay", "license": "Pixabay Content License"},
            {"id": "sfx_hit", "kind": "sfx", "source": "pixabay", "license": "Pixabay Content License"},
        ]
    }
    publish_md = """# Publish
## 1. Judul & Thumbnail
- **Judul YouTube:**
  `Ada Gelas Kopi Hangat di Dapur Rumah Kosong Jam Satu`
- **Teks Thumbnail 16:9:**
  `SIAPA YANG MENYEDUH?`

## 2. Deskripsi YouTube
Suara sendok di dapur kosong jam satu malam membawa aku pada segelas kopi pahit yang masih mengepul.
Cerita horor Jawa pedesaan dalam animasi papercraft stop-motion Kemenyan Malam.

### Hashtag
- **YouTube Shorts (3):** `#KemenyanMalam #CeritaHoror #HororJawa`
- **YouTube Long-Form (5):** `#KemenyanMalam #CeritaHoror #HororJawa #PapercraftHorror #KisahMisteri`

## 3. Kolom Tag YouTube Studio
`kemenyan malam, cerita horor jawa, animasi papercraft horor, kisah misteri rumah nenek, horor pedesaan indonesia, cerita horor singkat, stop motion horor, kopi pahit tengah malam, pantangan desa jawa, horor lokal`

## 4. Pinned Comment
- **Pinned Comment:**
  `Menurutmu yang menaruh tanah liat di sakelar dinding itu nenek yang pulang, atau sosok yang menirukan suaranya?`
"""

    (story_dir / "story.yaml").write_text(yaml.safe_dump(story, sort_keys=False), encoding="utf-8")
    (story_dir / "sound_assets.yaml").write_text(yaml.safe_dump(sound_assets, sort_keys=False), encoding="utf-8")
    (ep_dir / "script.yaml").write_text(yaml.safe_dump(script, sort_keys=False), encoding="utf-8")
    (ep_dir / "styles.yaml").write_text(yaml.safe_dump(styles, sort_keys=False), encoding="utf-8")
    (ep_dir / "sound.yaml").write_text(yaml.safe_dump(sound, sort_keys=False), encoding="utf-8")
    (ep_dir / "publish.md").write_text(publish_md, encoding="utf-8")
    return load_episode("uji-horor", 1, stories_root=tmp_path / "stories")


def test_demo_v2_blocking_passes_16x9_overscan_guard() -> None:
    """Demo V2 blocking.yaml must pass >= 1.25x 16:9 horizontal overscan with 0 violations."""
    blocking = yaml.safe_load(
        (REPO_ROOT / "stories/demo-v2/episodes/ep01/blocking.yaml").read_text(encoding="utf-8")
    )
    layers = blocking["scenes"]["graveyard_gate_v2"]["layers"]
    cam16 = blocking["shots"][0]["cameras"]["landscape_16x9"]
    violations = validate_camera_overscan(layers, cam16, aspect="16x9", min_overscan_ratio=1.25)
    assert violations == [], f"Demo V2 overscan violations: {violations}"

    # Verify the guard DOES catch a narrow stage layer before dolly-in.
    narrow_layers = [{"id": "z2_narrow", "pos": [0.0, 7.3, 0.0], "width_m": 6.0, "pivot_uv": [0.5, 0.0]}]
    assert len(validate_camera_overscan(narrow_layers, cam16, aspect="16x9")) > 0


def test_voice_locks_keyring_and_gemini_payload(tmp_path: pathlib.Path) -> None:
    ep_ok = _make_sample_episode(tmp_path, narrator_voice="Varo")
    assert validate_channel_voice_locks(ep_ok) == []
    assert validate_slow_style_caps(ep_ok) == []

    # Reject wrong male narrator voice and outro voice reuse
    ep_bad = _make_sample_episode(tmp_path / "bad", narrator_voice="Vindemiatrix")
    errs = validate_channel_voice_locks(ep_bad)
    assert len(errs) >= 2

    # KeyRing scrubs API keys cleanly
    ring = KeyRing(["SECRET_KEY_AAA", "SECRET_KEY_BBB"])
    assert "SECRET_KEY_AAA" not in ring.scrub("error with SECRET_KEY_AAA")
    assert ring.next() is True and ring.label == "key #2/2" and ring.next() is False

    # Two-speaker native payload builds cleanly
    p2 = build_interaction_payload(ep_ok, [ep_ok.beats[0], ep_ok.beats[3]])
    assert len(p2["generation_config"]["speech_config"]) == 2
    assert p2["input"][0]["annotations"][0]["speaker"] == "narrator"
    assert p2["input"][1]["annotations"][0]["speaker"] == "entitas"

    # Catalog verification resolves Varo + Achernar
    mock_catalog = [{"displayName": "Varo"}, {"displayName": "Achernar"}]
    resolved = verify_voices_against_catalog(ep_ok, mock_catalog)
    assert resolved["narrator"] == "Varo" and resolved["entitas"] == "Achernar"


def test_inline_tag_stripping_in_srt_and_story_youtube_checks(tmp_path: pathlib.Path) -> None:
    ep = _make_sample_episode(tmp_path)
    assert "<breath>" not in strip_inline_tags(ep.beats[0].text)
    assert count_words("<gasp> Pintu itu terbuka.") == 3

    segs = build_timeline(ep, mode="shorts")
    srt_path = write_srt(segs, tmp_path / "out.srt")
    srt_text = srt_path.read_text(encoding="utf-8")
    assert "<breath>" not in srt_text and "<gasp>" not in srt_text and "<short pause>" not in srt_text and "<sigh>" not in srt_text

    # Clean story should APPROVE
    st = check_story(ep)
    assert st["verdict"] == "APPROVE", f"Unexpected story verdict: {st}"

    # Cliche + em dash story must REJECT
    ep_slop = _make_sample_episode(tmp_path / "slop", extra_text="Bulu kudukku merinding \u2014 entah mengapa.")
    st_slop = check_story(ep_slop)
    assert st_slop["verdict"] == "REJECT"
    assert any("em dash" in r for r in st_slop["rejects"])
    assert any("klise" in r for r in st_slop["rejects"])

    # YouTube packaging check passes on clean publish.md & catches 0-overlap / cadence violations
    yt = check_youtube_packaging(ep)
    assert yt["pass"] is True and yt["seo_score"] >= 90, f"Unexpected YT check: {yt}"
    assert score_opening_hook("Halo guys selamat malam teman-teman")["pass"] is False
    assert check_upload_cadence(["2026-12-06T19:00:00+07:00", "2026-12-07T19:00:00+07:00"])["pass"] is True
    assert check_upload_cadence(["2026-12-06T19:00:00+07:00", "2026-12-06T22:00:00+07:00"])["pass"] is False


def test_prompts_and_cc_by_sa_license_rejection(tmp_path: pathlib.Path) -> None:
    ep = _make_sample_episode(tmp_path)
    cp = build_character_prompts(ep)
    dp = build_diorama_prompts(ep, "Javanese stone graveyard")
    assert len(cp) == 6  # 2 chars * (turnaround + sheetA + sheetB)
    assert len(dp) == 6  # Z0..Z5

    bad_lic = tmp_path / "bad_sound_assets.yaml"
    bad_lic.write_text(
        yaml.safe_dump({"assets": [{"id": "sfx_rooster", "source": "wikimedia", "license": "CC BY-SA 4.0"}]}),
        encoding="utf-8",
    )
    errs = audit_sound_licenses(bad_lic)
    assert len(errs) == 1 and "CC BY-SA" in errs[0]


def test_audio_repace_sound_mix_opening_gate_mux_covers_and_review_e2e(tmp_path: pathlib.Path) -> None:
    """Real FFmpeg end-to-end integration test across repace, sound -14 LUFS, opening gate, mux CFR 24, covers, and review."""
    ep = _make_sample_episode(tmp_path)
    sound_dir = tmp_path / "sound_lib"
    _write_tone_wav(sound_dir / "bgm_dark.wav", duration_sec=4.0, freq_hz=90.0, amp=0.18)
    _write_tone_wav(sound_dir / "amb_night.wav", duration_sec=4.0, freq_hz=140.0, amp=0.12)
    _write_tone_wav(sound_dir / "sfx_hit.wav", duration_sec=0.5, freq_hz=65.0, amp=0.45)

    # Synthesize fake TTS WAV clips for all 9 beats with distinct frequencies so SHA-256 hashes stay unique.
    for idx, b in enumerate(ep.beats):
        freq = 240.0 + idx * 14.0
        _write_tone_wav(ep.audio_dir / "raw" / f"{b.key}.wav", duration_sec=1.4, freq_hz=freq, amp=0.35, lead_silence=0.15)
        _write_tone_wav(ep.audio_path(b.key), duration_sec=1.4, freq_hz=freq, amp=0.35, lead_silence=0.15)

    # 1. Test repace recommendation & execution + tts.locked writer (with A07 gate active)
    t_rec, _ = recommend_tempo(92.0)
    assert t_rec == 1.2

    def _match_transcriber(wav_p: pathlib.Path) -> dict:
        target_b = next(x for x in ep.beats if x.key == wav_p.stem)
        clean = strip_inline_tags(target_b.text)
        toks = clean.split()
        words = [
            {"word": w, "start": round(0.05 + i * 0.04, 3), "end": round(0.08 + i * 0.04, 3), "probability": 0.96}
            for i, w in enumerate(toks)
        ]
        return {"available": True, "text": clean, "words": words}

    rep_partial = repace_episode(ep, tempo=1.2, max_gap=0.8, beat_filter={"b001", "b002"}, transcriber=_match_transcriber)
    assert rep_partial["done"] == 2 and rep_partial["locked"] is False and rep_partial["lock_blocked_reason"]
    assert load_episode("uji-horor", 1, stories_root=tmp_path / "stories").tts_locked is False

    rep_res = repace_episode(ep, tempo=1.2, max_gap=0.8, transcriber=_match_transcriber)
    assert rep_res["done"] == len(ep.beats) and rep_res["locked"] is True

    # 2. Test -14 LUFS stem mix with silent cuts
    segs = build_timeline(ep, mode="shorts")
    mix_wav = tmp_path / "mix_story.wav"
    mix_res = mix_episode_audio(ep, segs, mix_wav, sound_dir=sound_dir)
    assert -15.0 <= mix_res["lufs"] <= -13.0, f"Loudness out of range: {mix_res}"
    assert mix_res["true_peak_dbtp"] <= -1.5, f"Peak too hot: {mix_res}"

    # 3. Test First-Frame 0-3s Audio Gate (PASS on mix, FAIL on dead-air WAV)
    assert check_opening_audio(mix_wav)["pass"] is True
    silent_wav = tmp_path / "dead_open.wav"
    _write_tone_wav(silent_wav, duration_sec=3.5, freq_hz=220.0, amp=0.3, lead_silence=2.2)
    assert check_opening_audio(silent_wav)["pass"] is False

    # 4. Generate tiny synthetic CFR 24 fps shot clip via FFmpeg, mux with audio + SRT + watermark, and run review_video_file!
    shot_mp4 = tmp_path / "shot_01.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#1b2428:s=360x640:r=24:d=18",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "48", str(shot_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    srt_path = write_srt(segs, tmp_path / "clean.srt")
    final_mp4 = tmp_path / "final_9x16.mp4"
    mux_res = mux_final_video(ep, [shot_mp4], mix_wav, final_mp4, aspect="9x16", srt_path=srt_path, burn_watermark=True)
    assert mux_res["video"]["r_frame_rate"] == "24/1"

    vrev = review_video_file(final_mp4, is_short=True)
    assert vrev["pass"] is True, f"Video review failed: {vrev}"

    # 5. Test Mute Contact Sheet + Thumbnail 16:9 + Minimal Part Cover 9:16
    sheet = build_mute_contact_sheet(final_mp4, tmp_path / "mute_contact.png", samples=6, cols=3, thumb_w=180)
    assert sheet.exists() and sheet.stat().st_size > 2000

    src_still = REPO_ROOT / "assets/style_refs/ref_graveyard_couple.jpg"
    t16 = build_thumbnail_16x9(src_still, tmp_path / "thumb16.jpg", hook_text="SIAPA YANG MENYEDUH?")
    c9 = build_part_cover_9x16(src_still, tmp_path / "cover9.jpg", title="Kopi Pahit", part_label="PART 1")
    assert t16["size"] == [1280, 720] and c9["size"] == [1080, 1920]
    assert validate_sound_config(ep) == []
    assert watermark_drawtext_filter({"name": "Kemenyan Malam", "watermark": {"enabled": True, "opacity": 0.6}})
