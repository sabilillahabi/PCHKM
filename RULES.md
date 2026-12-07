# RULES.md: Papercraft Horror Kemenyan Malam (PCHKM)

Dokumen ini adalah kontrak keras produksi untuk semua episode (One-Shot Short 9:16, Serial Part 9:16, dan Long-Form 16:9) di repo `PCHKM`. Setiap naskah, aset visual, rig karakter, animasi Blender, audio, dan paket upload wajib lulus aturan di bawah sebelum dirilis.

---

## 1. Identitas Visual & Style Lock (Papercraft Horror)

### 1.1 Estetika Inti (Dikunci dari Referensi `assets/style_refs/ref_graveyard_couple.jpg`)
- **Gaya wajib:** Dark semi-realistic digital painting yang menyatu dengan tactile 2.5D/3D layered papercraft cardstock diorama, warna muted terdesaturasi, pencahayaan sinematik berkabut.
- **Proporsi & anatomi karakter:** Proporsi manusia dewasa Indonesia/Jawa dan wajah tetap **semi-realis serius** (struktur rahang, hidung, kelopak mata, kumis tipis, helai rambut, lipatan kain kemeja/daster pudar) dalam tekstur **matte painted cardstock** (kertas karton tebal berserat halus matte, tanpa kilau plastik).
- **Konstruksi layer fisik & kepadatan diorama:** Adegan wajib terasa penuh, padat, dan hidup dengan **5 sampai 6 lapis kedalaman Z yang saling menumpuk secara alami** (tidak boleh kosong, jarang, atau kaku):
  - `Z0`: Langit malam + awan kertas bergelombang bertingkat (2-3 lapis awan untuk parallax langit).
  - `Z1`: Bukit & barisan pepohonan jauh berkabut (wajib menutup penuh batas belakang lantai sehingga tidak pernah terlihat garis lurus horizon lantai datar).
  - `Z2`: Midground belakang (pagar/tembok tua, nisan jauh, pepohonan tengah, ruang belakang).
  - `Z3`: Midground utama (gapura batu berlumut, makam kijing Jawa, teras rumah joglo, pintu/dinding utama).
  - `Z4`: Zona karakter ber-sendi + properti aktif + semak/rumput rendah penutup tapak kaki + lantai tanah diorama yang menerima bayangan.
  - `Z5`: Foreground sudut atas (ranting/daun kamboja goyang angin) dan sudut bawah (semak, batu, kijing, atau kusen) sebagai bingkai alami tanpa kotak luar.
- **Palet warna terkunci:**
  - Core gelap dingin: charcoal slate biru-abu gelap dan hijau lumut gelap (olive-charcoal) untuk malam, dedaunan, dan pakaian utama.
  - Midtone pudar: batu kelabu retak, tanah cokelat kusam, aksen pakaian dusty muted mauve/terracotta pudar (nol warna neon).
  - Aksen cahaya panggung tunggal: cahaya ufuk kuning-krem pucat berkabut (*pale misty amber / warm parchment backlight*) yang menerangi celah kabut dan tepi awan kertas dari belakang.
- **Integrasi atmosfer & ketebalan fisik kertas:**
  - Karakter **dilarang terlihat seperti stiker ditempel** di atas latar. Setiap layer wajib menyatu lewat *ambient color matching* (black-level & tint malam sesuai jarak Z), *rim light* tepi kertas, *ground contact shadow* di telapak kaki, dan bayangan tumpukan lembut antar segmen sendi (dagu ke leher, lengan depan ke kemeja).
  - Setiap potongan cardstock wajib memiliki tepi ketebalan fisik terbaca (sekitar 3-4 mm) yang menangkap cahaya samping halus.
- **Culture Lock:** Pedesaan dan rumah Jawa Tengah/Indonesia (joglo, limasan, gebyok kayu tua, gapura batu berlumut, makam kijing batu/kayu, pohon kamboja, lampu teplok, kebaya/batik/lurik/sarung/flanel harian). Dilarang elemen gotik Eropa, nisan salib Victoria, arsitektur Barat, atau teks terbaca di dalam gambar.
- **Anchor File:** `assets/style_refs/ref_graveyard_couple.jpg` (hash SHA-256 dikunci di `assets/style_refs/style_lock.json`). Koreksi wajib terhadap gambar referensi: **buang bingkai tipis kotak terluar** pada seluruh output produksi (wajib *full-bleed edge-to-edge*).

### 1.2 Larangan Keras Visual (Negative Lock)
Setiap prompt aset dan review visual wajib menolak hal berikut:
- BUKAN kartun imut, bukan chibi, bukan anime, bukan 3D plastik/clay licin.
- BUKAN mata titik (dot eyes) atau wajah polos tanpa struktur anatomi.
- BUKAN siluet wayang kulit, bukan hidung lancip/profil wayang.
- TANPA kayu/tuding/tongkat penyangga/puppet rods/benang marionette.
- TANPA bingkai kayu, bingkai kotak gelap terluar, shadowbox frame, tangan pengrajin, atau meja kerja.
- TANPA kekerasan grafis/gore berlebihan, tanpa konten seksual, tanpa teks/watermark acak dari generator.

### 1.3 `style_block` & `negative_block` Baku (`story.yaml`)
- **`style_block` (latar diorama):**
  `Dark semi-realistic digital painting fused with tactile 3D layered papercraft cardstock diorama, dense richly layered matte painted heavy cardstock scenery with scalloped layered paper clouds and crisp cut-paper edges, muted desaturated nocturnal charcoal-slate and olive-moss palette backlit by pale misty amber horizon glow, soft physical paper cast shadows, cinematic fog. Rural Central Java, Indonesia; authentic Javanese architecture, kijing stone graves, and kamboja foliage. Full-bleed edge-to-edge scene viewed from inside the world, no outer frame, no border, no wooden frame, no puppet rods, no sticks, no readable text.`
- **`style_block_parts` (sheet bagian artikulasi karakter & properti bergerak):**
  `Dark semi-realistic digital painting with matte painted cardstock paper texture matching the locked reference palette, realistic serious Indonesian adult human proportions and facial anatomy (not cute cartoon, not dot eyes, not wayang silhouette), crisp cut-paper silhouette edges, smoothly rounded overlapping joint ends (rounded neck, full natural shoulders, elbow, wrist, hip, knee, and ankle caps so joints never leave gaps or look pasted when bent), flat even studio lighting with zero cast shadow onto the backdrop. Isolated cleanly on a pure solid flat white background (#FFFFFF) with wide generous empty spacing between separate parts, zero overlap, no rods, no sticks, no labels, no text.`
- **`negative_block`:**
  `cute cartoon, chibi, anime, dot eyes, button eyes, wayang kulit silhouette, sharp pointy wayang nose, wooden puppet rods, tuding, sticks, strings, wooden diorama box frame, outer border, shadowbox frame, glossy 3D plastic, European gothic graveyard, Western architecture, readable text, watermark, gore.`

---

## 2. Engine Visual 3 Tahap: Blender Python (`bpy`) 2.5D-in-3D (Nol Ken Burns, Nol Wan 2.2 / ComfyUI)

Ken Burns 2D (zoom/pan pada gambar statis) dan video generator AI (Wan 2.2 / ComfyUI / Flow Video) **dilarang digunakan** di `PCHKM`. Seluruh visual diproduksi lewat **Blender 4.x Python (`bpy`)** dalam 3 tahap wajib:

### 2.1 Tahap 1: 3D Blocking (`blocking.yaml`)
- Sebelum generate gambar AI, susun maket panggung 3D di Blender untuk setiap shot: kedalaman Z (`Z0` sampai `Z5`), plane kabut antar-layer, sumber cahaya (backlight ufuk, cahaya bulan, senter/teplok), dan jalur kamera 3D (`dolly`, `truck`, `pan`, `tilt`, `lens`, `dof`).
- Kamera `9:16` dan `16:9` dirender langsung dari panggung 3D yang sama tanpa crop 2D paksa.
- **Aturan Overscan 16:9 (Hasil Review Demo V2 Bil):** Sebelum kamera dolly/zoom masuk (`start_pos`), seluruh layer latar horizontal (`Z0`, `Z1`, `Z2`) wajib memiliki lebar fisik minimal **1.25x lebar frustum kamera `16:9`** (dan bingkai samping `Z3`/`Z5` menutup pinggir) agar tepi potongan panggung teater tidak pernah terlihat di awal shot. Diverifikasi otomatis oleh `camera_rig.validate_camera_overscan()`.
- **Ritme Perubahan Visual (Panduan Referensi, `A04`):** Audit perubahan bermakna dalam shot (aksi, ekspresi, informasi, atau framing; patokan ~3-4 detik hanya panduan referensi, bukan batas keras). Penahanan tensi (*intentional hold* / `suspense-hold`) diperbolehkan selama disengaja dan dicatat di shot list.

### 2.2 Tahap 2: Modular Assets & Master-Anchored Character Articulation Sheets (`#FFFFFF`)
Per scene dan per karakter, aset digenerate terpisah agar animasi natural dan tidak kaku:
1. **Latar Diorama Kosong (Minimal 5-6 Layer Tumpang Tindih):** Langit/awan kertas, bukit/pohon jauh penutup horizon, midground belakang, midground utama, lantai tanah/semak, dan foreground.
2. **Aset Latar Bergerak (`#FFFFFF`):** Daun/ranting kamboja, tirai, asap kemenyan, rambut/kain lepas di pivot pangkal untuk gerak angin.
3. **Alur Wajib 2 Langkah untuk Karakter (Anti-Anatomi Dipaksakan):**
   - **Langkah A (Master Turnaround Utuh):** Generate karakter utuh dalam postur natural (tampak `depan / 3-4 depan`, `samping kiri`, `samping kanan`, `belakang / 3-4 belakang`) sebagai blueprint proporsi kepala, bahu, pinggul, panjang lengan, panjang kaki, dan keseragaman warna baju.
   - **Langkah B (Parts Sheet 2 Lembar Lega, Pose Netral Lurus):** Lampirkan Master Turnaround sebagai anchor untuk generate bagian artikulasi terpisah di `#FFFFFF` dengan **rounded joint caps**:
     - *Sheet A (Upper & Head):* Kepala (netral, tegang, kaget + kelopak kedip bila perlu), torso dengan **struktur bahu penuh & hem bawah baju yang menutup pinggul secara alami**, lengan atas kiri & kanan, lengan bawah + tangan kiri & kanan (pose netral lurus, bukan L-shape menyatu).
     - *Sheet B (Lower Body):* Pelvis/pinggul utuh, paha kiri & kanan terpisah, betis kiri & kanan terpisah, telapak kaki kiri & kanan terpisah (dilarang memakai 1 lembar kaki kaku untuk adegan melangkah/bergerak).
   - **Shot-Driven Library (On-Demand):** Sisi kiri/kanan simetris boleh di-mirror jika tidak ada luka/prop asimetris; namun jika ada prop/detail khusus (`tangan memegang senter`, `kaki diperban`), postur khusus (`duduk`, `jongkok`, `lari`), atau **Close-Up Head Rig terpisah** (resolusi penuh: kepala + mata/kelopak + rambut depan + bahu), wajib generate khusus sesuai storyboard lalu simpan ke library karakter (`stories/<slug>/characters/<nama>/`) agar bisa dipakai ulang lintas episode.
4. **Aturan Keras Postur & Kedua Tangan (Hasil Audit Demo V1):**
   - **Sambungan badan-pinggul-kaki** wajib mulus dan proporsional (hem baju menutup pangkal pinggul, garis tulang belakang alami, lutut & pergelangan kaki dapat menekuk dan menapak mantap di tanah).
   - **Sambungan bahu-lengan-tangan** wajib mengikuti lebar bahu manusia alami (tidak kurus/kepotong, tidak meninggalkan celah saat siku ditekuk).
   - **Kedua lengan wajib terlihat wajar:** lengan yang tidak memegang senter/properti (*off-hand*) **dilarang disembunyikan rata di belakang punggung** sampai karakter terkesan hanya punya satu tangan. Lengan kedua harus tetap terbaca siluet dan geraknya secara natural di sisi tubuh (menyeimbangkan langkah, sedikit menekuk waspada, atau memegang tepi saku/baju).
5. **Auto-Slicer Anti-Halo (`asset_slicer.py`):** Flood-fill `#FFFFFF` dari tepi + erosi alpha 1-2px + darkening tepi netral untuk menghilangkan 100% halo putih pada adegan malam, lalu ekspor `rig_anchors.json` + overlay verifikasi sendi.

### 2.3 Tahap 3: 24 FPS Hybrid Stop-Motion Rig & Render (`engine/render_shot.py`)
- **Standar Framerate Final (LOCKED oleh Bil, berlaku sejak awal untuk semua output final):** **24 FPS Hybrid (CFR 24.000 fps)**:
  - Seluruh gerak rig karakter, ekspresi wajah/kedipan, ayunan daun/ranting, sorot senter, dan kabut berjalan pada **12 FPS ("on twos", ditahan tepat 2 frame)**.
  - Gerak kamera 3D (slow dolly, truck, pan) berjalan halus pada **24 FPS ("on ones", `--stride 1`)** untuk menghilangkan stutter kamera di layar ponsel sambil mempertahankan rasa stop-motion kertas yang taktil. `--stride 2` hanya diperbolehkan untuk mode `preview` internal, bukan output final.
  - File MP4 akhir wajib **Constant Frame Rate (`-r 24 -vsync cfr`, GOP 48, H.264 High `yuv420p`, AAC 48 kHz)** agar 100% aman untuk YouTube, Shorts, TikTok, IG Reels, dan FB Reels tanpa risiko transcode glitch atau desync audio.
- **Kualitas Gerak Stop-Motion:** Dilarang gerak linear mekanik. Gunakan kurva *ease-in/ease-out* yang tegas, *micro-hold* tegang sebelum aksi mendadak, kedipan mata natural, napas halus di torso, dan sorot senter volumetrik lembut (dengan tekstur debu/kabut) yang di-parent langsung ke tangan.
- **Aturan Wajib Cycles:** `transparent_max_bounces >= 24` agar tumpukan layer kertas + kabut tidak pernah menghasilkan kotak hitam; aktifkan `use_persistent_data = True`; gunakan denoiser (OpenImageDenoise / GPU) untuk render final 1080×1920 dan 1920×1080.
- **Shot-Level SHA-256 Cache:** Setiap shot di-cache berdasar hash spec + aset + versi renderer sehingga revisi 1 shot tidak merender ulang seluruh episode.

---

## 3. Standar Cerita, Struktur Konflik & De-Slop Naratif

### 3.1 Struktur & Durasi
- **Story-Driven Duration (`A01`):** Durasi dan jumlah kata mengikuti kebutuhan cerita (target ~280-320 kata / ~2:30-2:50 untuk One-Shot, atau ~1.100-1.300 kata / 3-4 part untuk Serial hanyalah **panduan referensi**, bukan syarat wajib). Jika cerita melampaui durasi format pendek, pilih format yang sesuai (misalnya serial multi-part atau long-form 16:9) daripada memaksa tempo atau memotong adegan penting.
- **Batas Teknis Format Shorts (Keras):** Setiap video/part `9:16` Shorts wajib **<= 2:55 (`175s`)** (batas teknis internal YouTube Shorts di `pipeline/review.py`).
- **Sudut pandang:** Orang pertama ("aku") yang intim, lokal, tenang tapi tegang, seperti orang bercerita pelan di malam hari.
- **Variasi Struktur Naratif (`A03`, Referensi):** Pilih struktur cerita yang paling sesuai dengan naskah (*slow-burn*, misteri, psikologis, folklor desa, tragedi, perjumpaan supranatural, non-linear, atau *open-ended*). Salah satu pola referensi yang terbukti efektif untuk horor singkat adalah alur 4 langkah:
  1. **Anomali konkret** di tengah rutinitas wajar (atau pelanggaran *pantangan* yang dijelaskan dengan bahasa desa sehari-hari).
  2. **Penyangkalan rasional** / salah tafsir wajar dari tokoh.
  3. **Eskalasi & biaya nyata** (ancaman fisik/psikologis makin dekat, bukan cuma suasana sedih).
  4. **Reveal + kejutan kedua** yang membalik makna detail kecil di awal.
- **Fair-Play Clues & Exact Lexical Callback:** Tanam minimal 1 properti fisik atau detail ucapan kecil di setup, lalu pakai ulang frasa/benda persis itu saat twist. Dilarang ending "ternyata cuma mimpi/halusinasi", dilarang ending "ini baru permulaan", dan **dilarang keras over-explain / ceramah lore panjang** di paruh akhir.

### 3.2 Filter Antislop & De-Slop 3 Lapis (Wajib Sebelum TTS)
Perbaikan naskah selalu dijalankan berurutan dari **Cerita -> Craft/Pacing -> Prosa**:
1. **Lapisan Cerita (Kausalitas):** Audit motivasi tokoh, batas pengetahuan POV, dan logika ruang/properti (pintu tidak buka-tutup sendiri tanpa sebab, benda tidak berpindah tempat tanpa penjelasan fisik/aturan gaib yang konsisten). Setiap beat wajib mengubah state cerita; nol beat pengisi.
2. **Lapisan Craft & Pacing:** Dilarang monolog jalan kaki atau baca catatan >25 detik tanpa kejadian/aksi/dialog baru. Setiap 30-40 detik wajib ada perubahan status nyata. Pangkas eksposisi/backstory di 30 detik pertama.
3. **Lapisan Prosa & Antislop Copywriting:**
   - **Larangan keras em dash (U+2014)** dan double hyphen (`--`) di seluruh naskah, judul, deskripsi, dan subtitle. Gunakan titik, koma, titik dua, atau jeda baris.
   - **Dilarang klise horor generik:** "bulu kudukku merinding", "hening mencekam", "jantungku serasa berhenti", "aura mistis yang kental", "entah mengapa", teriakan "ada hantu!". Ganti dengan detail fisik dan tindakan nyata (tangan dingin, bunyi engsel, gelas air yang mendadak kosong, bau tanah basah).
   - **Dilarang pola AI-slop:** paralelisme negatif berulang ("bukan cuma X, tapi Y"; "tak ada A, tak ada B, hanya C"), rangkaian kalimat staccato 3+ baris yang dibuat-buat, rangkuman filosofis/mic-drop di akhir paragraf, judul bergaya *Colon-Reveal* ("Pembunuh Senyap: ..."), buzzword kosong, dan meta-label bocor (`HOOK:`, `ACT 2:`, `**bold**`).
   - Variasikan panjang kalimat secara alami agar enak diucapkan lisan.

### 3.3 Adversarial Review 4 Lensa (Sebelum Kunci Naskah)
Sebelum `script.yaml` dikunci untuk TTS dan Blocking, naskah wajib diaudit dari 4 sudut pandang dengan misi **mencari cacat**, bukan memuji:
1. **Arsitek Cerita:** Cek hook 0-3 detik, loop ketegangan, midpoint re-hook, dan payoff clue.
2. **Karakter & Dialog:** Cek perbedaan suara tiap tokoh, hilangkan dialog yang hanya jadi corong eksposisi.
3. **De-Slop & Pacing:** Jalankan `story_check.py` + audit manual 3 lapis.
4. **Konsistensi Fakta & Ruang:** Audit garis waktu, letak pintu/benda, dan konsistensi aturan gaib (pantangan yang sudah ditetapkan tidak boleh dilanggar sendiri oleh cerita).
- **Golden 3 Questions:** Setiap part/episode wajib menjawab: *(1) Kenapa penonton harus lanjut nonton? (2) State apa yang benar-benar berubah? (3) Bukti teks spesifiknya di baris mana?*
- **Gate:** `REJECT` (cacat logika/pantangan/klise parah) -> wajib rombak; `CONCERNS` (pacing kendor/hook lemah) -> perbaiki bagian terkait; `APPROVE` -> kunci naskah.

---

## 4. Standar Audio, Gemini 3.8 Expressive TTS & Sound Craft

- **Engine TTS:** Wajib **Gemini 3.8 Flash TTS** (`gemini-3.8-flash-tts`, bahasa `id-ID`). Setiap voice wajib terverifikasi di katalog live (`GET /v1beta/voices`) sebelum generate.
- **Brand Voice Lock (Kemenyan Malam):**
  - Narator pria: **`Varo`** (LOCKED oleh Bil).
  - Narator wanita: **`Aoede`** (LOCKED).
  - Outro channel (khusus video panjang 16:9): **`Vindemiatrix`** (tidak boleh dipakai tokoh cerita).
- **Maksimalkan Style & Ekspresi (Gemini 3.8 Native):**
  - Kirim arahan akting emosional per beat lewat **`speech_metadata.style`** (terpisah dari teks verbatim agar tidak pernah terbaca sebagai dialog). Arahkan akting secara hidup dan spesifik adegan: tegang tertahan, napas memburu, berbisik dingin dekat telinga, suara bergetar panik, atau datar tapi janggal.
  - Manfaatkan **inline vocal tags resmi Gemini 3.8** (`<gasp>`, `<sigh>`, `<breath>`, `<short pause>`) pada momen horor krusial di teks TTS. Modul `timeline.py` **wajib otomatis membersihkan seluruh tag `<...>`** saat membuat `.srt` agar tag tidak pernah bocor ke subtitle penonton.
  - Gunakan **two-speaker dialogue** bawaan Gemini 3.8 untuk sahut-sahutan 2 tokoh dalam satu adegan agar irama dialog natural.
  - **Pemisahan aturan Ekspresi vs Tempo:** Perubahan emosi/style boleh diterapkan pada banyak beat agar video hidup; yang tetap dibatasi maksimal **3 baris per part** di `styles.yaml` hanya arahan yang memperlambat tempo ("sangat lambat/pelan/jeda panjang").
- **Suara Tokoh & Entitas Terpisah:** Dialog tokoh lain dan bisikan/suara makhluk **wajib memakai voice Gemini berbeda** dari narator (maks 4 peran bersuara per one-shot). Terapkan efek perspektif (`phone`, `echo`, `whisper`, `behind_door`) **setelah** raw take kering lulus cek akting dan kejelasan kata.
- **Tempo & Repace:** Target akhir **110-130 wpm** (patokan ideal **~115 wpm**). Jika rata-rata <105 wpm jalankan `repace --tempo 1.2 --max-gap 0.8`; jika >135 wpm jalankan `repace --tempo 0.9 --max-gap 0.8`. Jangan pernah melewati tempo `1.25`. Setelah repace, kunci `tts.locked: true`.
- **First-Frame Audio Gate:** 0-3 detik pertama wajib langsung terdengar audio bermakna (narasi segera masuk atau SFX pemicu yang jelas, tanpa jeda kosong di frame 0). Diverifikasi otomatis oleh `opening_audio_check.py`.
- **Momen Hening Total (Scare Contrast):** Wajib sisipkan **1 sampai 2 momen hening total 1-2 detik** (BGM + ambience dipotong penuh via `mute_on_beats` / `audio_cuts` lengkap dengan alasan & trigger balik) tepat sebelum beat scare atau reveal puncak.
- **Lapisan Suara & Lisensi:** `sound.yaml` wajib ada (build menolak jika kosong): BGM + ambience scene-matched + **minimal 8 SFX** per episode (idealnya 12-15 SFX kausal). Sumber wajib berlisensi aman (utamakan Pixabay tanpa atribusi; **dilarang CC BY-SA**).
- **Standar Mix:** Loudness akhir **-14.0 LUFS** (±1.0 LU), true peak **<= -1.5 dBTP** (target safety -2.5 sebelum AAC), jarak bed saat jeda vs vokal **12-26 dB**, bed selalu >= 6 dB di bawah suara saat bicara.

---

## 5. Standar YouTube, Retensi, Packaging & Engagement

### 5.1 Hook 0-3 Detik & Retensi
- **Hook 0-3 detik (wajib mandiri):** Kalimat pertama DAN visual pertama tiap part/one-shot langsung menyajikan konflik, ancaman, atau anomali konkret yang dipahami penonton baru di Shorts feed tanpa harus menonton part sebelumnya. Dilarang pembukaan pasif, backstory di 30 detik awal, atau layar hitam/`text_card` di awal maupun tengah Short.
- **Midpoint Re-hook (menit 1:00-1:20):** Wajib ada lonjakan tensi di tengah Short lewat suara entitas baru, kejadian fisik mendadak, atau momen hening total 1-2 detik diikuti SFX scare.
- **Ending Potong Ketat:** Akhiri Short maksimal **0,5-0,8 detik** setelah kata terakhir + SFX hit (tanpa ekor hening panjang, tanpa kartu "Bersambung" di Shorts).
- **Hook Jembatan Serial (`shorts_only: true`):** Part 2-4 dibuka 1 kalimat hook jembatan (±10-15 kata) yang merangkum taruhan dengan sudut visual baru dan tidak diikutkan di versi Long-form.
- **Diferensiasi Long-Form (16:9):** Dilarang 100% kompilasi ulang Shorts. Wajib memuat (1) **Cold Open eksklusif 15-25 detik** (`long_only: true`), (2) buang hook jembatan (`shorts_only: true`), dan (3) **minimal 1 adegan/epilog eksklusif 1-2 menit** (`long_only: true`).

### 5.2 Packaging: Judul, Thumbnail & SEO
- **Judul + Thumbnail = 1 Unit:** Jangan ulangi kata penting yang sama di judul dan teks thumbnail (0 overlap kata kunci non-stopword).
- **Aturan Judul:** Panjang optimal **<= 60 karakter** (maks 70 terlihat penuh, batas keras 100), subjek utama di **3 kata pertama**, maksimal 1-2 kata kapital (jangan ALL CAPS), format premis/misteri POV "aku" yang memicu pertanyaan *kenapa/siapa/apa*. **Dilarang membocorkan twist/jawaban di judul** dan dilarang deskripsi adegan datar.
- **Aturan Thumbnail (16:9) & Cover (9:16):**
  - Thumbnail 16:9: berbasis konflik visual kuat + **2 sampai 4 kata hook** singkat (bukan sekadar "EPISODE X"), sisakan ruang kosong di sisi teks agar kontras bersih.
  - Cover part 9:16: gaya minimal seragam (shot medium + grade konsisten + label kecil).
- **SEO & Findability:**
  - **2 baris pertama deskripsi** (sebelum tombol "...lainnya") wajib memuat premis hook + kata kunci utama yang dicari penonton.
  - Video panjang wajib punya **Chapter** dimulai dari `00:00`.
  - **Tag YouTube (wajib di kolom Tag Studio):** **10-15 tag**, total **<= 500 karakter** (gabungan tag channel/cerita + 2-4 tag spesifik hook episode/part). Hashtag 3 untuk YouTube Shorts, 5 untuk Long-form, 7 untuk TikTok/IG Reels.

### 5.3 Distribusi & Trigger Interaksi Organik
- **Cadence Anti-Kanibalisme:** Batas keras **maksimal 1 Shorts per hari** dengan jeda **minimal 24 jam** (default 19:00 WIB). Dilarang upload 2 Shorts di hari yang sama.
- **Related Video:** Arahkan Shorts one-shot ke Part 1 serial aktif; arahkan Shorts serial ke Part 1 / video panjang episode tersebut setelah tayang Minggu.
- **Pinned Comment (Wajib di `publish.md`):** Tulis 1 komentar pin per video (**<= 160 karakter**) berisi **pilihan teori spesifik** dari detail ganjil yang sengaja disisakan di akhir cerita. Dilarang gaya mengemis ("seram nggak guys? jangan lupa like & subscribe").

---

## 6. Quality Gate & Aturan Kerja Repo

- **Hanya edit & push ke `sabilillahabi/PCHKM`.** Semua repo referensi bersifat read-only.
- **Media episode tidak masuk `main`.** Audio, aset modular generate, MP4, dan cache diabaikan di `.gitignore`. Hanya gambar referensi style lock (`assets/style_refs/ref_graveyard_couple.jpg` + `style_lock.json`) yang ikut tercatat di repo.
- **Wajib Skeleton & Visual Mute Review:**
  1. Sebelum animasi, cek **pose & skeleton overlay** karakter: kedua tangan terlihat natural, sambungan bahu/siku/pinggul/lutut rapat, dan warna karakter menyatu dengan atmosfer diorama.
  2. Sebelum rilis, jalankan `pchkm.py review` (Three-Layer QC sesuai [docs/06-shared-schema.md](docs/06-shared-schema.md): `technical` mencakup LUFS, TP, bed gap, wpm, opening audio 0-3s, durasi <= 2:55, CFR 24 fps; `creative` mencakup inspeksi contact sheet + playback dalam kondisi mute tanpa subtitle oleh reviewer independen; `market` boleh `NOT_EVALUATED` saat rilis). `technical` dan `creative` wajib `PASS` dan terikat hash output final sebelum publish.
- **Jangan pernah memalsukan angka:** Semua angka durasi, wpm, LUFS, true peak, FPS, dan skor QA harus berasal langsung dari output skrip/ffprobe.
