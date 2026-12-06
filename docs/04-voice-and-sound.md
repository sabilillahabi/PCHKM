# 04: Gemini 3.8 Expressive TTS, Tempo, Momen Hening & Sound Design

Panduan audio lengkap untuk `PCHKM`, mengadaptasi pipeline audio teruji dari `horror-pipeline` dengan upgrade **Gemini 3.8 Flash TTS** dan voice lock **`Varo`**.

---

## 1. Engine & Brand Voice Lock (`kemenyan-malam.yaml`)

- **Model wajib:** `gemini-3.8-flash-tts` (bahasa `id-ID`). Dilarang menggunakan `edge-tts` untuk produksi rilis.
- **Verifikasi Katalog Live:** Sebelum batch generate, `pipeline/gemini_tts.py` memverifikasi setiap nama voice terhadap katalog aktif `GET /v1beta/voices` agar tidak ada error voice hilang.
- **Kunci Suara Brand:**
  - Narator pria: **`Varo`** (LOCKED oleh Bil).
  - Narator wanita: **`Aoede`** (LOCKED).
  - Outro channel (khusus video panjang 16:9): **`Vindemiatrix`** (dilarang dipakai tokoh cerita).
- **Suara Tokoh & Entitas Terpisah:**
  - Setiap dialog tokoh lain dan suara bisikan/entitas **wajib memakai voice Gemini berbeda** dari narator (maksimal 4 peran bersuara per one-shot agar penonton langsung membedakan siapa bicara).
  - Efek perspektif (`phone`, `echo`, `whisper`, `behind_door`) ditambahkan **setelah** raw take kering terdengar jelas kata demi katanya dan aktingnya lulus cek.

---

## 2. Memaksimalkan Ekspresi & Akting di Gemini 3.8 Flash TTS

Gemini 3.8 membaca teks masukan secara ketat (*verbatim*). Karena itu arahan akting tidak boleh dicampur ke kalimat narasi:

1. **Structured `speech_metadata.style` per Beat:**
   - Kirim arahan akting emosional lewat `speech_metadata` (`speaker` + `style`).
   - Buat arahan spesifik sesuai momen adegan agar narasi terasa hidup:
     - *Waspada / membuka misteri:* "Suara rendah, dekat dengan mikrofon, tenang tapi waspada, ada ketegangan yang ditahan."
     - *Tegang memburu:* "Tempo sedikit rapat, napas pendek tertahan, suara sedikit serak karena panik yang ditekan."
     - *Bisikan dekat telinga:* "Berbisik dingin sangat pelan dekat telinga, napas terdengar halus, artikulasi tetap jelas."
     - *Datar tapi janggal (warga/entitas):* "Sopan dan tenang secara nada, tapi terasa hampa dan sedikit terlambat merespons."
2. **Inline Vocal Tags Resmi Gemini 3.8:**
   - Sisipkan tag vokal titik-waktu langsung di teks TTS saat dibutuhkan adegan: `<gasp>`, `<sigh>`, `<breath>`, `<short pause>`.
   - Contoh: `"<breath> Langkah di belakangku berhenti tepat saat aku menoleh."` atau `"<gasp> Pintu kamar itu sudah terbuka separuh."`
   - **Aturan Wajib Subtitle (`.srt`):** `pipeline/timeline.py` **wajib otomatis membersihkan seluruh tag `<...>`** menggunakan regex sebelum merender `.srt` dan membakar subtitle ke video. Tag tidak boleh pernah tampil ke penonton.
3. **Two-Speaker Dialogue Native:**
   - Untuk pertukaran cepat 2 tokoh dalam 1 adegan, gunakan mode two-speaker Gemini 3.8 agar transisi giliran bicara dan intonasi balasan terdengar alami.
4. **Pemisahan Aturan Ekspresi vs Tempo Pelan:**
   - Perubahan emosi/akting (`style` yang tidak memperlambat tempo) **boleh dipakai sering** di `styles.yaml` agar video hidup dan tidak monoton.
   - Yang dibatasi ketat **maksimal 3 baris per part** hanyalah arahan yang secara eksplisit memperlambat tempo (*"sangat lambat"*, *"pelan sekali"*, *"jeda panjang"*), karena terlalu banyak baris lambat membuat kecepatan jatuh ke ~85 wpm dan memicu swipe di Shorts.

---

## 3. Tempo, Repace & Manajemen Kuota

- **Patokan tempo final:** **110-130 wpm** (target ideal **~115 wpm**, sudah tervalidasi oleh Bil di Juru Kunci Ep01).
- **Aturan otomatis `repace` (jangan generate ulang TTS hanya untuk ubah tempo):**
  - Jika rata-rata < 105 wpm -> jalankan `pchkm.py repace <story> <ep> --tempo 1.2 --max-gap 0.8`.
  - Jika rata-rata > 135 wpm -> jalankan `pchkm.py repace <story> <ep> --tempo 0.9 --max-gap 0.8`.
  - **Batas keras:** jangan pernah melewati tempo `1.25` (di atas itu suara terdengar terburu-buru / artifisial).
  - Setelah `repace` disetujui, set `tts.locked: true` di `script.yaml` agar perintah `tts` berikutnya tidak menimpa klip yang sudah dikunci.
- **Durasi nyata dari audio:** Selalu jalankan `tts` sebelum finalisasi blocking/build untuk mengecek durasi asli tiap part. Target durasi part **<= 2:52** (sisakan margin 3 detik di bawah batas keras **2:55**).
- **Batching & Rotasi Key:** Gabungkan beat berurutan dengan pembicara + style yang sama bila memungkinkan dan gunakan `KeyRing` multi-key dari `.env` untuk menghemat kuota free tier.

---

## 4. First-Frame Audio Gate & Momen Hening Total (Scare Contrast)

1. **First-Frame Audio Gate (0-3 detik):**
   - Detik `0.0` sampai `3.0` wajib langsung memuat sinyal audio bermakna (narasi segera masuk atau SFX pemicu yang jelas). Dilarang jeda hening panjang di frame 0 pada Shorts.
   - Diverifikasi otomatis oleh `engine/opening_audio_check.py`.
2. **Momen Hening Total 1-2 Detik:**
   - Wajib masukkan **1 sampai 2 momen hening total berdurasi 1-2 detik** di tiap episode/one-shot.
   - Deklarasikan di `sound.yaml` via `mute_on_beats` atau `audio_cuts[]` (mencantumkan `from_beat`, `duration_sec`, `reason`, dan `resume_trigger`).
   - Saat silent beat aktif, **BGM dan ambience dipotong penuh** tepat sebelum beat scare atau reveal puncak, lalu dibuka lagi secara tajam oleh SFX kausal (pintu terhentak, bisikan, langkah mendadak).

---

## 5. Lapisan Sound Design, Lisensi & Target Mix

- **`sound.yaml` wajib ada:** `pchkm.py build` menolak berjalan jika `sound.yaml` kosong atau tidak ditemukan.
- **Tiga lapisan wajib:**
  1. `music`: 1 BGM dark ambient utama dengan `duck_under_voice` saat narator/tokoh bicara.
  2. `ambience`: latar lingkungan sesuai scene (malam desa, hujan tipis, dalam rumah kayu, angin kuburan) dengan crossfade ~1.5 detik antar lokasi.
  3. `sfx`: **minimal 8 SFX per episode** (target ideal 12-15 SFX kausal yang sinkron dengan gerak rig di Blender: langkah tanah, engsel pintu, klik senter, gesekan daun, kentongan, detak/hit rendah).
- **Aturan Lisensi Aset Suara:**
  - Cari dan import aset yang belum ada di library (jangan di-skip!).
  - Utamakan **Pixabay** (bebas atribusi, aman monetisasi YouTube).
  - **Dilarang keras aset berlisensi CC BY-SA** (seperti sebagian file Wikimedia Commons). Catat sumber, URL, dan lisensi setiap file di `sound_assets.yaml`.
- **Single Master Mix & Standar Loudness:**
  - Mix audio satu kali menjadi `mix_story.wav` (atau normalisasi per part jika dipotong untuk Shorts/Reels agar tidak ada part yang jatuh ke -17 LUFS).
  - **Loudness akhir:** **-14.0 LUFS** (±1.0 LU).
  - **True Peak:** **<= -1.5 dBTP** (target safety `-2.5 dBTP` sebelum encode AAC karena AAC dapat menaikkan puncak ~1 dB).
  - **Bed Gap:** jarak bed saat jeda terhadap vokal **12-26 dB**, dan saat vokal berbicara bed wajib selalu **>= 6 dB** di bawah vokal.
