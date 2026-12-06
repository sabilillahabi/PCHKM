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
├── RULES.md                    # Kontrak keras visual, rig, cerita, audio, dan YouTube
├── ROADMAP.md                  # Peta pembangunan Fase 0 sampai Fase 3
├── CLAUDE.md                   # Aturan kerja coding agent di repo ini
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
│   └── lessons.md                     # Pelajaran teknis YouTube Studio & Demo V1
├── stories/
│   └── _template/                     # Template starter episode & konfigurasi
├── engine/                            # Modul Blender Python (dibangun di Fase 1)
├── pipeline/                          # Modul TTS, slicer, sound, QA, CLI (dibangun di Fase 1-2)
└── tests/                             # Unit & integration tests (dibangun di Fase 2)
```

---

## Target Perintah CLI (`pchkm.py`, Fase 1-2)

```bash
python3 pchkm.py check <story> <ep>              # Cek schema, de-slop naskah, audio & YouTube rules
python3 pchkm.py tts <story> <ep>                # Generate Gemini 3.8 Flash TTS (Varo + cast)
python3 pchkm.py repace <story> <ep>             # Sesuaikan tempo ke target ~115 wpm (110-130)
python3 pchkm.py prompts <story> <ep>            # Cetak prompt 2 langkah (Turnaround, Parts, Diorama)
python3 pchkm.py slice <story> <ep>              # Potong Parts Sheet #FFFFFF + ekspor rig_anchors.json
python3 pchkm.py block <story> <ep>              # Render preview 3D Blocking & skeleton QA overlay
python3 pchkm.py render <story> <ep>             # Render 24 FPS Hybrid CFR (16:9 & 9:16) + shot cache
python3 pchkm.py build <story> <ep>              # Mix -14 LUFS, subtitle bersih <tags>, watermark, MP4
python3 pchkm.py review <story> <ep>             # QA otomatis (LUFS, TP, wpm, 0-3s audio, CFR, contact sheet)
```

---

## Dokumentasi Modular

- [RULES.md](RULES.md): Aturan induk produksi (wajib lulus sebelum rilis).
- [docs/01-story-and-deslop.md](docs/01-story-and-deslop.md): Alur horor, fair-play clues, filter de-slop 3 lapis, dan adversarial review 4 lensa.
- [docs/02-visual-papercraft.md](docs/02-visual-papercraft.md): Spesifikasi estetika papercraft, diorama 5-6 layer, dan alur 2 langkah karakter + anti-halo slicing.
- [docs/03-3d-blocking-and-rig.md](docs/03-3d-blocking-and-rig.md): Panggung Blender `bpy`, skeleton rigor, 24 FPS Hybrid CFR, Cycles settings, dan SHA-256 shot cache.
- [docs/04-voice-and-sound.md](docs/04-voice-and-sound.md): Gemini 3.8 Flash TTS (`Varo`), style & inline vocal tags, repace, momen hening total, dan mixing -14 LUFS.
- [docs/05-youtube-and-publish.md](docs/05-youtube-and-publish.md): Retensi Shorts/Long-form, packaging Title+Thumbnail 1 unit, SEO, cadence, dan pinned comment.
- [docs/lessons.md](docs/lessons.md): Catatan kegagalan nyata yang tidak boleh diulang.
