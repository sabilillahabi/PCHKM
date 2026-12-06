# ROADMAP.md: Papercraft Horror Kemenyan Malam (PCHKM)

Urutan kerja dibangun dari prasyarat ke capstone pilot episode. Setiap fase memiliki gerbang verifikasi yang harus lulus sebelum naik ke fase berikutnya.

---

## Fase 0: Fondasi Repo, Kontrak Aturan & Style Lock (Selesai)
Tujuan: mengunci seluruh aturan visual, cerita, audio, dan YouTube di dalam repo sebelum menulis kode pipeline.

- [x] `RULES.md` final (style lock dari gambar referensi, Blender 24 FPS Hybrid, kepadatan 5-6 layer, aturan postur/kedua tangan karakter, `Varo` + Gemini 3.8 expressive TTS, de-slop, YouTube retention/SEO).
- [x] `assets/style_refs/ref_graveyard_couple.jpg` + `assets/style_refs/style_lock.json` (SHA-256).
- [x] `channels/kemenyan-malam.yaml` (voice lock `Varo` / `Aoede` / `Vindemiatrix`, watermark, struktur episode).
- [x] `CLAUDE.md`, `README.md`, `.gitignore`, `.env.example`, `requirements.txt`.
- [x] Dokumentasi modular `docs/01` sampai `docs/05` + `docs/lessons.md`.
- [x] Template cerita `stories/_template/` (`story.yaml`, `script.yaml`, `sound.yaml`, `blocking.yaml`, `rig_anim.yaml`).

---

## Fase 1: Demo V2 di Dalam Repo `PCHKM` (Selesai & ACC Bil)
Tujuan: menyelesaikan seluruh temuan major dari Demo V1 langsung menggunakan modul inti `engine/` dan `pipeline/asset_slicer.py` sebelum produksi episode penuh.

- [x] Bangun `pipeline/asset_slicer.py` (NumPy/OpenCV flood-fill `#FFFFFF`, erosi anti-halo 1-2px, deteksi komponen, dekomposisi turnaround dengan rounded joint caps, ekspor `rig_anchors.json` + debug skeleton overlay).
- [x] Bangun modul inti `engine/` (Blender 4.x `bpy`) + `pchkm.py` CLI awal + unit tests (`tests/test_phase1.py`):
  - `scene_builder.py` (6 lapis Z0-Z5 tumpang tindih menutup horizon, ambient depth-haze + rim light agar karakter menyatu dengan latar, cardstock backing 3-4mm, `transparent_max_bounces >= 24`, fog 4-edge fade lembut).
  - `puppet_rig.py` (parent-child penuh 13 part: pelvis, torso bahu penuh & hem penutup pinggul, lengan kiri & kanan terpisah dengan off-hand terlihat natural, paha/betis/telapak kaki terpisah, kepala + swappable ekspresi & kedip mata, volumetric flashlight cone + spotlight).
  - `camera_rig.py`, `blender_runner.py` & `render_shot.py` (**24 FPS Hybrid CFR**: rig/daun/senter 12 FPS on-twos, kamera 24 FPS on-ones; SHA-256 shot cache; auto-cleanup kamera overview; guard overscan 16:9 `>= 1.25x` frustum; verifikasi otomatis `ffprobe`).
- [x] Uji Demo V2 (`stories/demo-v2/`): Master Turnaround Bayu -> 13 part artikulasi + Skeleton QA Overlay + diorama kuburan Jawa padat 6 lapis + render 24 FPS Hybrid CFR (`16:9` & `9:16`) terverifikasi `ffprobe` (`24/1`, 96 frame).
- [x] Inspeksi visual Demo V2 & ACC Bil (termasuk penguncian aturan overscan 16:9 sebelum dolly masuk).

---

## Fase 2: Porting Fondasi Audio, Story De-Slop & YouTube QA Gates (Selesai)
Tujuan: menyatukan pondasi audio teruji dari `horror-pipeline` dengan gate cerita (`oh-story`) dan YouTube (`youtube-agent-skill` / `YAAS`).

- [x] `pipeline/common.py`, `pipeline/channel.py`, `pipeline/encode.py` (CFR 24 fps, GOP 48, H.264 High `yuv420p`, AAC 48 kHz, true-peak guard).
- [x] `pipeline/gemini_tts.py` (upgrade `gemini-3.8-flash-tts`: voice lock `Varo`/`Aoede`/`Vindemiatrix`, `speech_metadata.style` per beat, inline `<tags>`, two-speaker dialogue, `KeyRing` rotasi key, live catalog verification).
- [x] `pipeline/repace.py`, `pipeline/sound.py` (mix -14.0 LUFS / <= -1.5 dBTP dengan `alimiter level=disabled`, `mute_on_beats` + `audio_cuts`, tolak CC BY-SA), `pipeline/timeline.py` (otomatis strip `<tags>` pada `.srt`, margin vertikal 150/150).
- [x] `pipeline/story_check.py` (format check + de-slop Bahasa Indonesia deterministik + klise horor + larangan em dash & meta-label + `APPROVE/CONCERNS/REJECT`).
- [x] `pipeline/youtube_check.py` (hook 0-3s scorer ID, title/thumbnail 0-overlap check, SEO 100-pt score, tag <= 500 char, pinned comment <= 160 char, cadence 24h guard).
- [x] `pipeline/prompts.py` (generator prompt 2 langkah: Master Turnaround -> 2 lembar Parts Sheet + Diorama 6 lapis overscan 16:9).
- [x] `pipeline/mux.py`, `pipeline/review.py`, `engine/opening_audio_check.py`, `pipeline/covers.py`, `pchkm.py` CLI terpadu + unit & integration tests (`tests/test_phase1.py`, `tests/test_phase2.py`).

---

## Fase 3: Capstone Pilot One-Shot Short (Kopi Pahit di Pos Ronda, Selesai, Menunggu ACC Akhir Bil)
Tujuan: memproduksi 1 episode One-Shot Short vertikal 9:16 lengkap (2:30-2:50, <= 2:55) siap tayang.

- [x] Naskah one-shot 295 kata (`stories/kopi-pahit-pos-ronda/`) lolos `story_check.py` (`APPROVE`) + `youtube_check.py` (SEO `100/100`, Hook `100/100`) + Adversarial Review 4 Lensa -> ACC Bil.
- [x] Gemini 3.8 Flash TTS live (`Varo` + `Iapetus`, 14/14 beat) + repace (`122.7 wpm`, `tts.locked: true`, durasi `149.90s` / `2:30`) + `sound.yaml` (12 SFX + 2 silent beat 1.5s & 1.2s) + `mix_shorts.wav` (`-14.2 LUFS`, `-1.7 dBTP`, 0-3s audio gate `PASS`) + `captions_shorts.srt` (44 cue 2-baris bersih, 0 `<tags>` bocor).
- [x] Tahap 1 3D Blocking 14 shot (`blocking.yaml` + `rig_anim.yaml`, sinkron audio & lulus overscan 16:9 `0` pelanggaran).
- [x] Tahap 2 Modular Assets Pos Ronda & Pak Darmo (5 gambar 2K Google Flow dari Bil -> anti-halo slicing, dekomposisi sarung Pak Darmo `decompose_sarung_character`, panoramic Z2 sawah, bohlam ayun + lampu praktis AREA, kentongan 3x, HP keranda, gelas kopi/kantil, jejak tanah merah) -> Tahap 3 Render 14/14 shot Cycles (`12 FPS` on-twos -> strict CFR `24/1`) + `mux` `1080x1920` (`3.598` frame, `149.92s`, `-14.2 LUFS`, `-1.9 dBTP`, ASS PlayRes presisi + watermark) + Thumbnail 16:9 (`GELASNYA MASIH PANAS`) & Cover 9:16 + `pchkm.py review` `PASS` + inspeksi visual Mute Contact Sheet -> siap ACC akhir Bil.
