# PCHKM: Papercraft Horror Kemenyan Malam

Pipeline produksi video horor Indonesia untuk channel **Kemenyan Malam** dengan gaya visual **dark semi-realistic 2.5D/3D layered papercraft cardstock diorama**, digerakkan oleh **Blender 4.x Python (`bpy`)** pada **24 FPS Hybrid (CFR)**, dipadukan dengan **Gemini 3.8 Flash TTS** (`Varo` / `Aoede` / `Vindemiatrix`), sound design sinematik, filter de-slop naratif, dan QA YouTube otomatis.

Kontrak keras produksi ada di [RULES.md](RULES.md). Peta fase pembangunan ada di [ROADMAP.md](ROADMAP.md).

---

## Arsitektur Visual 3 Tahap (Nol Ken Burns, Nol Wan 2.2 / ComfyUI)

1. **Tahap 1: 3D Blocking (`blocking.yaml`)**
   Susun panggung 3D di Blender sebelum generate gambar: 5 sampai 6 lapis kedalaman Z (`Z0` langit/awan kertas, `Z1` bukit/pohon jauh penutup horizon, `Z2` midground belakang, `Z3` midground utama, `Z4` zona karakter + lantai + semak rendah, `Z5` foreground sudut), plane kabut, pencahayaan ufuk/bulan/senter, serta jalur kamera 3D terpisah untuk `16:9` dan `9:16`.
2. **Tahap 2: Modular Assets & Master-Anchored Character Sheets (`#FFFFFF`)**
   Generate terpisah latar diorama padat (5-6 layer), aset gerak latar (ranting/daun kamboja, kabut, asap), dan karakter lewat alur 2 langkah: **Master Turnaround utuh** (`depan`, `kiri`, `kanan`, `belakang`) -> **2 lembar Parts Sheet pose netral lega** (*Sheet A*: kepala/ekspresi + torso bahu penuh & hem bawah baju + lengan kiri/kanan; *Sheet B*: pelvis + paha/betis/telapak kaki kiri/kanan terpisah) ditambah varian prop/postur/Close-Up Head Rig sesuai storyboard. Dipotong otomatis oleh `pipeline/asset_slicer.py` dengan erosi alpha anti-halo.
3. **Tahap 3: 24 FPS Hybrid Stop-Motion Rig & Render (`engine/render_shot.py`)**
   Rakit karakter memakai parent-child / Armature skeleton (kedua tangan terbaca natural, sambungan bahu/siku/pinggul/lutut rapat, rim light & ambient matching menyatu dengan latar, bayangan kertas fisik). Animasi rig karakter, daun, senter, dan kabut berjalan pada **12 FPS ("on twos")** sementara kamera 3D bergerak halus di **24 FPS ("on ones")**, dikemas ke MP4 **CFR 24.000 fps** (GOP 48, H.264 High `yuv420p`, AAC 48 kHz).

---

## Prasyarat Sistem

- **Python 3.12+** (`pip install -r requirements.txt`)
- **Blender 4.x** (`blender --background --python ...`)
- **FFmpeg 6.1+** (dukungan `ffprobe`, `libx264`, `aac`, `loudnorm`, `silenceremove`)
- **Gemini API Key** (untuk `gemini-3.8-flash-tts`, simpan di `.env` berdasarkan `.env.example`)

```bash
cp .env.example .env
pip install -r requirements.txt
```

---

## Struktur Direktori

```text
PCHKM/
├── RULES.md                    # Kontrak produksi visual, rig, cerita, audio, dan YouTube
├── ROADMAP.md                  # Peta pembangunan Fase 0 sampai Fase 3
├── IMPROVEMENT_PLAN.md         # Master Improvement Plan V3 (APPROVED WITH MINOR CORRECTIONS)
├── CLAUDE.md                   # Aturan kerja coding agent di repo ini
├── pchkm.py                    # CLI produksi terpadu PCHKM
├── channels/
│   └── kemenyan-malam.yaml     # Brand lock (Varo/Aoede/Vindemiatrix, watermark, 24 FPS Hybrid)
├── assets/
│   └── style_refs/
│       ├── ref_graveyard_couple.jpg   # Gambar referensi visual terkunci
│       └── style_lock.json            # Manifest SHA-256 & aturan warna/frame
├── docs/
│   ├── 01-story-and-deslop.md         # Struktur horor, de-slop 3 lapis, review 4 lensa
│   ├── 02-visual-papercraft.md        # Diorama 5-6 layer, Master Turnaround -> 2 Parts Sheets
│   ├── 03-3d-blocking-and-rig.md      # Arsitektur Blender bpy, 24 FPS Hybrid CFR, cache
│   ├── 04-voice-and-sound.md          # Gemini 3.8 TTS expressive, repace ~115 wpm, mix -14 LUFS
│   ├── 05-youtube-and-publish.md      # Hook 0-3s, midpoint re-hook, SEO, cadence, pinned comment
│   ├── 06-shared-schema.md            # Kontrak skema QC 3 lapis & kontinuitas lintas repo (LOCKED, V3)
│   └── lessons.md                     # Pelajaran teknis YouTube Studio & Demo V1
├── stories/
│   └── _template/                     # Template starter episode & konfigurasi
├── engine/                            # Modul Blender Python (2.5D-in-3D, camera, rig, runner)
├── pipeline/                          # Modul TTS, slicer, sound, QA, review, CLI
└── tests/                             # Unit & integration tests
```

---

## Profil Produksi (Batas Teknis vs Panduan Kreatif)

| Profil | Format & Aspek | Batas Teknis Keras (Wajib Lulus) | Panduan Kreatif (Fleksibel Ikuti Cerita) |
|---|---|---|---|
| `oneshot_9x16` | 1 cerita tuntas vertikal `1080x1920` | Durasi `<= 2:55` (`175s`), CFR `24/1` (`yuv420p`), final kamera on-ones (`--stride 1`) + rig on-twos berlaku sejak awal, `-14.0 +/- 1.0 LUFS`, `TP <= -1.5 dBTP`, 0-3s audio gate, Three-Layer QC (`technical` & `creative` `PASS`) | Referensi ~280-320 kata / ~2:30-2:50; formula & panjang shot mengikuti kebutuhan cerita (`suspense-hold` diizinkan) |
| `serial_part_9x16` | 3-4 part vertikal `1080x1920` | Tiap part `<= 2:55` (`175s`), CFR `24/1`, final kamera on-ones (`--stride 1`) + rig on-twos, `-14.0 +/- 1.0 LUFS`, `TP <= -1.5 dBTP`, cadence maks 1 Short / 24 jam, Three-Layer QC | Referensi ~1.100-1.300 kata total / 3-4 part; hook jembatan `shorts_only: true` pada Part 2+ |
| `longform_16x9` | Film/kompilasi panjang `1920x1080` | CFR `24/1`, final kamera on-ones (`--stride 1`) + rig on-twos, `-14.0 +/- 1.0 LUFS`, `TP <= -1.5 dBTP`, Chapter mulai `00:00`, non-kompilasi mentah (Cold Open + Epilog `long_only: true`), Three-Layer QC | Referensi ~1.300-1.600 kata; durasi bebas mengikuti kebutuhan cerita |

Mode render:
- `preview`: skala `0.5x`, samples rendah, `--stride 2` diperbolehkan khusus preview internal.
- `final`: skala `1.0x`, CFR `24/1`, kamera on-ones (`--stride 1`) dan karakter on-twos wajib berlaku sejak awal.

---

## Perintah CLI (`pchkm.py`)

```bash
python3 pchkm.py check-repo                                  # Cek invariant repo (0 em dash, YAML valid, style_lock SHA-256)
python3 pchkm.py check <story> <ep>                          # Cek story de-slop, voice lock, sound, YouTube SEO & QC teknis awal
python3 pchkm.py check-continuity <story> <ep>               # Cek manifest kontinuitas A09, B03 action_events & B04 prop/socket
python3 pchkm.py prompts <story> <ep>                        # Ekspor prompt 2 langkah karakter + 6-layer diorama + properti
python3 pchkm.py tts <story> <ep>                            # Generate Gemini 3.8 Flash TTS (Varo/Aoede/cast)
python3 pchkm.py verify-tts <story> <ep>                     # Cek integritas WAV/mix vs naskah via Whisper (A07)
python3 pchkm.py repace <story> <ep>                         # Sesuaikan tempo menuju ~115 wpm (maks 1.25) + tts.locked
python3 pchkm.py slice-diorama <src> <out>                   # Potong 1 layer diorama #FFFFFF anti-halo
python3 pchkm.py slice-kit <src> <out_dir> --names n1 n2 n3 n4  # Potong lembar modular 2x2 #FFFFFF
python3 pchkm.py decompose-char <turnaround> <parts_dir> <anchors>  # Dekomposisi turnaround menjadi 13 part rig + QA overlay
python3 pchkm.py render <story> <ep> --shot <id>              # Render Blender 24 FPS Hybrid CFR dengan SHA-256 cache (`--mode final --stride 1`)
python3 pchkm.py bench <story> <ep>                          # Benchmark performa B05 (cold vs scene-batched vs cache vs preview)
python3 pchkm.py sound <story> <ep>                          # Mix master audio WAV (-14 LUFS, silent beats, SFX) + .srt
python3 pchkm.py mux <story> <ep> --shots ... --audio ... --out ...  # Gabung shot + audio + SRT + watermark ke MP4 CFR 24 fps
python3 pchkm.py covers --still <png> --out <jpg> --kind thumb16 --text "..."  # Buat thumbnail 16:9 / cover part 9:16
python3 pchkm.py review <story> <ep> [--video <mp4>]         # QA 3 lapis (Technical/Creative/Market) + mute contact sheet
python3 pchkm.py release-check <story> <ep> [--video <mp4>]  # Release gate ketat: wajib Technical + Creative PASS terikat hash
```

---

## Dokumentasi Modular

- [RULES.md](RULES.md): Aturan induk produksi (wajib lulus sebelum rilis).
- [IMPROVEMENT_PLAN.md](IMPROVEMENT_PLAN.md): Master Improvement Plan V3 & decision log perbaikan.
- [docs/01-story-and-deslop.md](docs/01-story-and-deslop.md): Alur horor, fair-play clues, filter de-slop 3 lapis, dan adversarial review 4 lensa.
- [docs/02-visual-papercraft.md](docs/02-visual-papercraft.md): Spesifikasi estetika papercraft, diorama 5-6 layer, dan alur 2 langkah karakter + anti-halo slicing.
- [docs/03-3d-blocking-and-rig.md](docs/03-3d-blocking-and-rig.md): Panggung Blender `bpy`, skeleton rigor, 24 FPS Hybrid CFR, Cycles settings, dan SHA-256 shot cache.
- [docs/04-voice-and-sound.md](docs/04-voice-and-sound.md): Gemini 3.8 Flash TTS (`Varo`), style & inline vocal tags, repace, momen hening total, dan mixing -14 LUFS.
- [docs/05-youtube-and-publish.md](docs/05-youtube-and-publish.md): Retensi Shorts/Long-form, packaging Title+Thumbnail 1 unit, SEO, cadence, dan pinned comment.
- [docs/06-shared-schema.md](docs/06-shared-schema.md): Kontrak bersama QC 3 lapis & field kontinuitas lintas repo (`LOCKED, V3`).
- [docs/lessons.md](docs/lessons.md): Catatan kegagalan nyata yang tidak boleh diulang.
