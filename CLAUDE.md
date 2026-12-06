# CLAUDE.md: Kontrak Kerja Agent untuk PCHKM

Panduan kerja ini wajib dibaca oleh coding agent sebelum mengubah kode, naskah, aset, atau konfigurasi di repo `sabilillahabi/PCHKM`.

## 1. Sumber Kebenaran
- Kontrak produksi utama: [RULES.md](RULES.md).
- Fase pembangunan: [ROADMAP.md](ROADMAP.md).
- Konfigurasi brand channel: [channels/kemenyan-malam.yaml](channels/kemenyan-malam.yaml).
- Referensi visual terkunci: `assets/style_refs/ref_graveyard_couple.jpg` dan `assets/style_refs/style_lock.json`.
- Panduan teknis per domain: `docs/01-story-and-deslop.md` sampai `docs/05-youtube-and-publish.md` serta `docs/lessons.md`.

## 2. Batas Keras Repo & Keamanan
- **Hanya edit & push ke `sabilillahabi/PCHKM`.** Jangan pernah menyentuh, memodifikasi, atau push ke repo referensi eksternal apa pun.
- **Jangan pernah mencetak `.env` atau API key** ke terminal, log, commit, atau pesan ke user.
- **Media episode tidak boleh masuk `main`.** Audio, aset modular generate, `.blend` cache, dan file MP4/PNG episode diabaikan di `.gitignore`. Jangan gunakan `git add -f` pada media produksi. Pengecualian tunggal adalah `assets/style_refs/ref_graveyard_couple.jpg` dan `style_lock.json`.

## 3. Aturan Eksekusi & Render
- **Satu pekerjaan berat dalam satu waktu:** Jangan menjalankan dua proses render Blender / FFmpeg atau render + TTS batch secara paralel di mesin yang sama.
- **Jangan membunuh proses Blender/FFmpeg lewat pipe sembarangan:** Jalankan perintah Blender/FFmpeg langsung tanpa pipe shell saat background/panjang, dan tunggu selesai atau hentikan bersih agar tidak meninggalkan proses yatim yang berebut CPU.
- **Settings Blender Cycles wajib:** `transparent_max_bounces >= 24`, `use_persistent_data = True`, bersihkan objek helper kamera (seperti wireframe frustum overview) segera setelah render overview selesai agar tidak menghalangi `MainCamera`. Cek ketersediaan OpenImageDenoiser sebelum mengaktifkan `use_denoising = True` (build apt Ubuntu tanpa OIDN akan gagal jika dipaksa `True`).
- **Standar keluaran video:** Selalu 24 FPS Hybrid **CFR** (`-r 24 -vsync cfr`, GOP 48, H.264 High `yuv420p`, AAC 48 kHz). Dilarang Ken Burns 2D atau Wan 2.2 / ComfyUI / Flow Video.

## 4. Aturan Kualitas & Kejujuran
- **Jangan pernah mengarang angka:** Setiap durasi, wpm, LUFS, true peak, FPS, resolusi, ukuran file, atau hash SHA-256 yang dilaporkan wajib berasal langsung dari output skrip, `ffprobe`, atau `sha256sum`.
- **Nol em dash (`U+2014`) dan anti-slop:** Jangan gunakan karakter em dash di naskah, judul, deskripsi, subtitle, maupun dokumentasi repo. Audit dengan `grep -rn` sebelum commit.
- **Wajib inspeksi visual & mute review:** Sebelum menyatakan aset/shot selesai, periksa langsung gambar hasil slice (`rig_anchors` overlay), pose/skeleton karakter (kedua tangan terbaca natural, sambungan pinggul/bahu rapat, atmosfer menyatu), serta contact sheet tanpa subtitle.
- **Komunikasi dengan Bil:** Gunakan bahasa Indonesia santai (`gua` / `lu`), ringkas, langsung ke inti (apa yang selesai, lokasi file, hal yang butuh keputusan), dan jujur soal kompromi teknis. Untuk instruksi teknis ke Aboy, tulis dalam bahasa Inggris teknis yang jelas.
