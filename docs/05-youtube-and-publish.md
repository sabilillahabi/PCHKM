# 05: Strategi YouTube, Retensi, Packaging, SEO & Engagement

Panduan distribusi dan optimasi YouTube untuk `PCHKM` (disintesis dari audit data YouTube Studio Kemenyan Malam + `youtube-agent-skill` + `youtube-agentic-ai-studio`).

---

## 1. Retensi Shorts (9:16) & Diferensiasi Long-Form (16:9)

Data audit YouTube Studio Kemenyan Malam membuktikan: setiap part didistribusikan mandiri oleh algoritma Shorts, sehingga kegagalan di 3 detik pertama atau menit ke-1 langsung membunuh distribusi.

### Checklist Retensi Shorts (Target Stayed >= 75%, APV >= 85%)
1. **Hook 0-3 Detik Mandiri (Visual + Audio):**
   - Frame pertama langsung visual papercraft bernyawa (dilarang layar hitam, kartu teks "PART 2", atau intro logo).
   - Audio langsung masuk di 0-3 detik pertama (`opening_audio_check.py`).
   - Kalimat pertama langsung melempar anomali atau taruhan konkret tanpa mengandaikan penonton sudah menonton part sebelumnya.
2. **Midpoint Re-hook (Menit 1:00-1:20):**
   - Titik rawan drop penonton di Shorts horor. Wajib ada perubahan energi nyata: suara entitas baru, kejadian fisik di rig, atau 1-2 detik hening total diikuti SFX hit.
3. **Perubahan State & Progresi Visual Bermakna (`A04`):**
   - Tidak ada monolog jalan kaki datar >25 detik tanpa perkembangan aksi, ekspresi, informasi, atau framing. Tidak ada batas kaku `3-4 detik` per shot; perubahan tiap 3-4 detik hanya panduan referensi, dan *intentional hold* (`suspense-hold`) diperbolehkan selama disengaja dan tercatat.
4. **Ending Potong Ketat (0,5-0,8 Detik):**
   - Potong video 0,5-0,8 detik setelah kata terakhir + SFX hit puncak. Tanpa layar "Bersambung", tanpa ekor hening panjang agar penonton terdorong *rewatch* atau langsung ke kolom komentar.

### Diferensiasi Long-Form (16:9)
Kompilasi 100% dari Shorts gagal total di Browse YouTube karena penonton lama tidak punya alasan menonton ulang dan penonton baru tidak tertarik dengan label "EPISODE X". Long-form wajib berbeda lewat 3 komponen:
1. **Cold Open Eksklusif 15-25 detik (`long_only: true`):** Potongan momen paling mencekam / misteri utama sebelum cerita dimulai.
2. **Buang Hook Jembatan (`shorts_only: true`):** Transisi antar-bab mengalir mulus layaknya film pendek.
3. **Adegan / Epilog Eksklusif 1-2 Menit (`long_only: true`):** Memberi potongan fakta baru atau sudut pandang lanjutan yang tidak ada di versi Shorts.

---

## 2. Packaging: Judul & Thumbnail Sebagai 1 Unit

Judul dan thumbnail tidak boleh mengulang informasi yang sama. Keduanya bekerja berpasangan: **Thumbnail memicu rasa penasaran visual, Judul mengunci pertanyaan/taruhannya**.

### Aturan Judul
- **Panjang optimal:** **<= 60 karakter** (maksimal 70 karakter agar tidak terpotong di layar HP; batas teknis 100).
- **Subjek/konflik utama di 3 kata pertama.**
- **Format:** Premis misteri sudut pandang "aku" yang memancing pertanyaan *kenapa / siapa / apa*.
- **Kapitalisasi:** Sentence case / Title case natural; maksimal 1-2 kata ALL CAPS untuk penekanan (dilarang ALL CAPS seluruh judul).
- **Larangan keras:**
  - **Jangan bocorkan twist atau jawaban di judul** (contoh buruk yang pernah gagal: *"Mbah Karto Akhirnya Menyebut Namanya: Sumirah"* -> Stayed anjlok ke 35,48%).
  - Dilarang gaya *Colon-Reveal* generik AI ("Rahasia Kelam: ...", "Teror Tengah Malam: ...").
  - Dilarang em dash (`U+2014`) di judul.

### Aturan Thumbnail (16:9) & Cover Part (9:16)
- **Zero Keyword Overlap:** Kata kunci non-stopword di teks thumbnail tidak boleh diulang persis di judul (`youtube_check.py`).
- **Thumbnail 16:9:**
  - Satu konflik visual papercraft ber-kontras tinggi (maksimal 2 fokus mata: tokoh + ancaman/benda kunci).
  - Teks hook singkat **2 sampai 4 kata** (misal: `JANGAN DITERIMA`, `SIAPA DI GERBANG?`), bukan sekadar `"EPISODE 2"`.
  - Sisakan ruang gelap bersih di sisi teks agar kontras huruf terbaca jelas bahkan di ukuran thumbnail ponsel kecil.
- **Cover Part 9:16:**
  - Gaya minimal seragam di seluruh profil (shot medium papercraft + color grade konsisten + label part kecil bersih) agar grid Shorts/Reels tidak sesak.

---

## 3. SEO, Deskripsi, Chapter & Tag

Setiap episode wajib memiliki file `publish.md` yang lulus `pipeline/youtube_check.py`:
- **2 Baris Pertama Deskripsi (di atas lipatan `...lainnya`):** Wajib merangkum premis misteri yang menggugah rasa ingin tahu + memasukkan kata kunci pencarian natural (misal: *cerita horor Jawa*, *horor pedesaan*, *animasi papercraft horor*) tanpa menumpuk kata kunci secara kaku.
- **Chapter Timestamp (wajib untuk Long-Form 16:9):** Dimulai tepat dari `00:00` (minimal 3-5 bab yang nama babnya menggoda tanpa membocorkan twist).
- **Kolom Tag YouTube Studio:** **10 sampai 15 tag**, total gabungan **<= 500 karakter**. Komposisi: 6-8 tag inti channel/genre + 3-5 tag tema cerita + 2-4 tag spesifik hook episode/part.
- **Hashtag (di bagian bawah deskripsi):**
  - YouTube Shorts: **3 hashtag**.
  - YouTube Long-form: **5 hashtag**.
  - TikTok / IG Reels: **7 hashtag**.

---

## 4. Cadence Distribusi & Pemicu Interaksi Organik

- **Cadence Anti-Kanibalisme (Aturan Keras):**
  - Maksimal **1 Shorts per hari** dengan jeda **minimal 24 jam** (slot default **19:00 WIB**).
  - Dilarang keras mengunggah 2 Shorts pada hari yang sama (terbukti di audit Kemenyan Malam membuat salah satu video tertahan di 60-70 views meski Stayed >85%).
- **Related Video Routing:**
  - Shorts One-Shot -> tautkan *Related Video* ke Part 1 serial yang sedang aktif atau video Long-form terkuat.
  - Shorts Serial (Part 1-4) -> tautkan ke Part 1 selama serial berjalan, lalu alihkan ke video Long-form episode tersebut setelah Long-form tayang di hari Minggu.
- **Upload Lintas Platform:** Untuk Instagram dan Facebook, selalu unggah file 9:16 sebagai **Reels** (post video biasa di Facebook memotong 9:16 menjadi 4:5).
- **Pinned Comment Wajib (`<= 160 karakter`):**
  - Ditulis siap tempel di `publish.md`.
  - Berisi **pilihan teori spesifik** merujuk ke 1 detail ganjil yang sengaja disisakan di akhir cerita (contoh: *"Menurutmu yang mengetuk pintu jam 1 tadi Mbah Karto yang masih hidup, atau yang sudah dikubur sore harinya?"*).
  - **Dilarang gaya mengemis interaksi:** tidak boleh memakai kalimat *"seram nggak guys? jangan lupa like, komen, dan subscribe ya!"*.
