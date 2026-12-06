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

## Fase 1: Demo V2 di Dalam Repo `PCHKM` (Verifikasi Kualitas Visual & Rigging)
Tujuan: menyelesaikan seluruh temuan major dari Demo V1 langsung menggunakan modul inti `engine/` dan `pipeline/asset_slicer.py` sebelum produksi episode penuh.

- [ ] Bangun `pipeline/asset_slicer.py` (NumPy flood-fill `#FFFFFF`, erosi anti-halo 1-2px, deteksi komponen, ekspor `rig_anchors.json` + debug skeleton overlay).
- [ ] Bangun modul inti `engine/` (Blender 4.x `bpy`):
  - `scene_builder.py` (minimal 5-6 layer tumpang tindih menutup horizon, ambient depth-haze + rim light agar karakter menyatu dengan latar, cardstock edge 3-4mm, `transparent_max_bounces >= 24`, soft ground contact shadow).
  - `puppet_rig.py` (parent-child / Armature penuh: pelvis, torso bahu penuh, lengan kiri & kanan terpisah dengan off-hand terlihat natural, paha/betis/telapak kaki terpisah, kepala + swappable ekspresi & kedip mata, volumetric flashlight cone).
  - `camera_rig.py` & `render_shot.py` (**24 FPS Hybrid CFR**: rig/daun/senter 12 FPS on-twos, kamera 24 FPS on-ones; SHA-256 shot cache; auto-cleanup kamera overview).
- [ ] Uji Demo V2 (`stories/demo-v2/`):
  - Master Turnaround Bayu utuh -> 2 lembar Parts Sheet pose netral (Sheet A Upper/Head + Sheet B Lower/Legs) -> rakit & cek Skeleton QA Overlay.
  - Diorama kuburan Jawa padat 5-6 layer (tanpa garis horizon kosong).
  - Render 24 FPS Hybrid CFR (`16:9` & `9:16`) -> inspeksi visual & ACC Bil.

---

## Fase 2: Porting Fondasi Audio, Story De-Slop & YouTube QA Gates
Tujuan: menyatukan pondasi audio teruji dari `horror-pipeline` dengan gate cerita (`oh-story`) dan YouTube (`youtube-agent-skill` / `YAAS`).

- [ ] `pipeline/common.py`, `pipeline/channel.py`, `pipeline/encode.py` (CFR 24 fps, GOP 48, H.264 High `yuv420p`, AAC 48 kHz).
- [ ] `pipeline/gemini_tts.py` (upgrade `gemini-3.8-flash-tts`: voice `Varo`, `speech_metadata.style` per beat, inline `<tags>`, two-speaker dialogue, `KeyRing` rotasi key, live catalog verification).
- [ ] `pipeline/repace.py`, `pipeline/sound.py` (mix -14 LUFS / <= -1.5 dBTP, `mute_on_beats` + `audio_cuts`, Pixabay import non-CC BY-SA), `pipeline/timeline.py` (otomatis strip `<tags>` pada `.srt`).
- [ ] `pipeline/story_check.py` (format check + de-slop Bahasa Indonesia deterministik + degenerasi + larangan em dash & meta-label).
- [ ] `pipeline/youtube_check.py` (hook scorer ID, title/thumbnail 0-overlap check, SEO 100-pt score, tag <= 500 char, cadence guard).
- [ ] `pipeline/prompts.py` (generator prompt 2 langkah: Master Turnaround -> 2 lembar Parts Sheet + Diorama 5-6 layer + foliage).
- [ ] `pipeline/mux.py`, `pipeline/review.py`, `engine/opening_audio_check.py`, `pipeline/covers.py`, `pchkm.py` CLI terpadu + unit tests (`tests/`).

---

## Fase 3: Capstone Pilot One-Shot Short (End-to-End Produksi Nyata)
Tujuan: memproduksi 1 episode One-Shot Short vertikal 9:16 lengkap (2:30-2:50, <= 2:55) siap tayang.

- [ ] Naskah one-shot 280-320 kata lolos `story_check.py` + Adversarial Review 4 Lensa -> ACC Bil.
- [ ] Gemini 3.8 Flash TTS (`Varo` + entitas terpisah) + repace (~115 wpm) + `sound.yaml` (>= 8 SFX + 1-2 silent beat 1-2 dtk).
- [ ] Tahap 1 3D Blocking preview (15-20 dtk awal) -> Tahap 2 Modular Assets -> Tahap 3 Render 24 FPS Hybrid penuh.
- [ ] `pchkm.py review` PASS (-14 LUFS, opening audio 0-3s bersih, CFR 24 fps) + Mute Visibility Contact Sheet PASS + `publish.md` lolos `youtube_check.py` -> ACC akhir Bil.
