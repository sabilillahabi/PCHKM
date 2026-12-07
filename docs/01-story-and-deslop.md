# 01: Cerita, Struktur Konflik, De-Slop & Review 4 Lensa

Panduan operasional penulisan naskah `script.yaml` di `PCHKM`. Menggabungkan struktur episode `horror-pipeline`, metode de-slop 3 lapis & adversarial review `oh-story`, serta aturan `antislop-copywriting`.

---

## 1. Format & Panduan Durasi (`A01`)

Durasi, jumlah kata, dan jumlah part mengikuti kebutuhan cerita. Angka kata/durasi di bawah adalah **panduan referensi (~115 wpm)**, bukan syarat wajib; yang mengikat secara teknis hanyalah batas keras Shorts `<= 2:55` (`175s`).

| Profil | Struktur | Panduan Kata (Referensi) | Panduan Durasi (Referensi) | Batas Teknis Keras |
|---|---|---|---|---|
| **One-Shot Short (`oneshot_9x16`)** | 1 cerita tuntas dalam 1 file | ~280-320 kata | ~2:30-2:50 | **<= 2:55 (`175s`)** |
| **Serial Part (`serial_part_9x16`)** | Beberapa part per episode | ~1.100-1.300 kata / ep | ~2:30-2:50 / part | **<= 2:55 (`175s`) / part** |
| **Long-Form (`longform_16x9`)** | Cold Open + Part 1-4 (tanpa hook jembatan) + Epilog eksklusif | ~1.300-1.600 kata | Mengikuti cerita | Tidak boleh 100% kompilasi ulang Shorts |

Aturan sudut pandang:
- Pakai orang pertama (**"aku"**) yang tenang, intim, membumi, seperti orang bercerita pelan di teras desa pada malam hari.
- Pedesaan Jawa Tengah / Indonesia yang konkret (bukan horor gotik terjemahan). Pantangan dijelaskan dengan bahasa warga biasa, bukan istilah akademis.

---

## 2. Variasi Struktur Cerita (`A03`) & Fair-Play Clues

Pilih struktur cerita yang sesuai dengan kebutuhan naskah (*slow-burn*, misteri, psikologis, folklor, tragedi, perjumpaan supranatural, non-linear, atau *open-ended*). Tidak ada satu formula wajib. Sebagai salah satu struktur referensi, alur 4 langkah berikut dapat digunakan:

1. **Anomali konkret di tengah rutinitas wajar:** Masalah langsung terasa lewat benda, suara, atau aturan kampung yang melenceng (contoh: piring sesajen hangat di kamar kosong, suara kentongan jam 01:17 padahal ronda sudah bubar).
2. **Penyangkalan rasional:** Tokoh menafsirkan secara masuk akal dulu (dikira kucing, tetangga lupa mematikan lampu, atau salah dengar). Ini membangun kepercayaan penonton sebelum ketakutan naik.
3. **Eskalasi & biaya nyata:** Ancaman makin dekat secara fisik atau psikologis. Setiap beat wajib mengubah kondisi (*state*) cerita, bukan hanya menambah suasana muram.
4. **Reveal + kejutan kedua (*second beat*):** Fakta sebenarnya membalik makna satu detail kecil di awal cerita.

### Fair-Play Clues & Exact Lexical Callback
- Tanam minimal **1 properti fisik atau frasa spesifik** pada 30% awal cerita (misalnya "kopi pahit tanpa gula", "tusuk konde perak yang hilang", "sendal jepit kanan saja").
- Saat reveal akhir, pakai ulang **benda atau frasa yang persis sama** (*exact lexical callback*) agar penonton langsung tersentak menghubungkan petunjuknya.
- **Larangan ending:**
  - Dilarang ending "ternyata cuma mimpi / halusinasi / orang gila".
  - Dilarang ending klise "dan aku tahu, ini baru permulaan".
  - **Dilarang over-explain:** jangan menutup cerita dengan paragraf ceramah panjang menjelaskan sejarah arwah atau asal-usul kutukan. Biarkan twist bekerja dari bukti fisik.

---

## 3. Aturan Pacing, Hook & Diferensiasi Serial vs Long-Form

- **Hook 0-3 detik mandiri:** Kalimat pertama tiap part dan one-shot wajib berdiri sendiri. Penonton acak di Shorts feed yang belum menonton part sebelumnya harus langsung menangkap ancaman atau anomali utama.
- **Nol backstory di 30 detik pertama:** Mulai langsung di kejadian. Latar belakang masuk sedikit demi sedikit di sela aksi.
- **State change setiap 30-40 detik:** Tidak boleh ada monolog jalan kaki, berpikir sendirian, atau membaca catatan lebih dari **25 detik** tanpa dialog, interaksi benda, atau gangguan baru.
- **Midpoint Re-hook (menit 1:00-1:20):** Wajib ada pemicu tensi baru di paruh tengah Short (suara entitas, benda bergerak, atau 1-2 detik hening total diikuti SFX kausal).
- **Batas part eksplisit (`parts:`):** Ditulis langsung di `script.yaml` agar setiap part buka dengan hook dan tutup di cliffhanger tajam (ekor akhir 0,5-0,8 detik).
- **Flag diferensiasi di `script.yaml`:**
  - `shorts_only: true`: Hook jembatan 1 kalimat (±10-15 kata) di awal Part 2-4 dengan sudut pandang visual baru; dibuang saat build Long-form.
  - `long_only: true`: Cold Open eksklusif 15-25 detik + minimal 1 adegan/epilog eksklusif 1-2 menit yang tidak muncul di Shorts.
- **Batas episode serial:** Jangan memakan plot atau resolusi yang sudah dijadwalkan untuk episode berikutnya di `outline.yaml`.

---

## 4. Prosedur De-Slop 3 Lapis (Urutan Ketat Sebelum TTS)

Selalu revisi dari lapisan terdalam ke permukaan. Jangan memoles diksi pada adegan yang logikanya rusak.

### Lapis 1: Cerita & Kausalitas
- Cek batas pengetahuan POV "aku": apakah tokoh tahu sesuatu yang sebenarnya belum mungkin dia lihat atau dengar?
- Cek konsistensi ruang & benda: posisi pintu, lampu, senter, arah hadap tokoh, dan letak barang harus konsisten dari beat ke beat (penting karena di `PCHKM` panggungnya 3D nyata di Blender).
- Cek konsistensi pantangan: aturan gaib yang diumumkan di awal tidak boleh dilanggar sendiri oleh naskah tanpa konsekuensi jelas.

### Lapis 2: Craft & Pacing
- Tandai setiap rentang >25 detik yang isinya hanya narasi pasif tanpa aksi visual atau dialog. Potong atau ganti dengan aksi fisik yang bisa dianimasikan di rig papercraft.
- Pastikan tiap shot memiliki perubahan bermakna (kamera, ekspresi, gestur, atau informasi baru); patokan ~3-4 detik hanya panduan referensi, sedangkan *intentional hold* (`suspense-hold`) diperbolehkan selama disengaja dan tercatat.

### Lapis 3: Prosa & Antislop Copywriting (Bahasa Indonesia)
- **Larangan keras em dash (`U+2014`) dan double hyphen (`--`)** di seluruh `script.yaml`, `styles.yaml`, `publish.md`, dan subtitle. Pakai titik, koma, titik dua, atau jeda baris.
- **Daftar frasa klise yang ditolak:**
  - "bulu kudukku merinding", "sekujur tubuhku membeku", "darahku berdesir", "jantungku serasa berhenti berdetak"
  - "hening yang mencekam", "suasana mistis yang kental", "aura gelap yang menyelimuti", "kabut tebal menyelimuti"
  - "entah mengapa", "tanpa sadar", "entah dari mana asalnya"
  - Teriakan datar "ada hantu!" atau "siapa di sana?!" berulang.
  - Ganti dengan respons jasmani dan detail indrawi: jari dingin, engsel berderit dua kali, gelas air hangat yang tiba-tiba berbau tanah, bayangan yang jatuh ke arah berlawanan dari senter.
- **Pola AI-slop yang wajib dibersihkan:**
  - Paralelisme negatif berulang ("bukan cuma X, tapi juga Y"; "tak ada A, tak ada B, hanya C").
  - Rangkaian 3+ kalimat staccato pendek berturut-turut demi efek dramatis palsu.
  - Kalimat kesimpulan filosofis / *mic-drop* di ujung adegan.
  - Label struktur yang bocor ke teks ucapan (`HOOK:`, `TWIST:`, `**bold**`, tanda kurung panggung di luar tag vokal resmi Gemini 3.8).

---

## 5. Adversarial Review 4 Lensa (Gate Kunci Naskah)

Sebelum menjalankan `pchkm.py tts`, audit `script.yaml` dengan empat peran penguji yang bertugas mencari kelemahan:

1. **Arsitek Cerita (`story-architect`):** Apakah hook 0-3 detik mandiri? Apakah midpoint 1:00-1:20 benar-benar menaikkan tensi? Apakah clue awal punya payoff presisi di akhir?
2. **Karakter & Dialog (`character-designer`):** Apakah cara bicara tokoh desa, orang tua, dan narator terdengar beda? Adakah dialog yang terasa seperti tokoh sedang membaca ensiklopedia?
3. **De-Slop & Pacing (`narrative-writer`):** Jalankan `story_check.py` (panjang kata, klise, em dash, meta-label, pengulangan kalimat) + audit manual 3 lapis.
4. **Konsistensi Fakta & Ruang (`consistency-checker`):** Apakah waktu, pakaian, properti di tangan kanan/kiri, dan aturan pantangan sinkron dari beat pertama sampai terakhir?

### Golden 3 Questions (Wajib Dijawab per Part / One-Shot)
1. Kenapa penonton di Shorts feed harus bertahan lewat detik ke-3 dan detik ke-70?
2. State konkret apa yang berubah antara awal part dan akhir part?
3. Di beat ID mana bukti teks dan visualnya berada?

### Keputusan Gate
- **`REJECT`:** Ada lubang kausalitas, pelanggaran pantangan, over-explain parah, atau hook pasif -> rombak adegan.
- **`CONCERNS`:** Struktur kuat tapi ada bagian >25 dtk pasif atau klise prosa -> perbaiki beat terkait.
- **`APPROVE`:** Naskah siap masuk `blocking.yaml` dan TTS.
