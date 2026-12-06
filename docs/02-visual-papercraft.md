# 02: Spesifikasi Visual Papercraft, Diorama Padat & Modular Character Sheets

Dokumen ini menjabarkan standar aset visual `PCHKM` berdasarkan gambar referensi terkunci `assets/style_refs/ref_graveyard_couple.jpg` dan hasil evaluasi Demo V1.

---

## 1. Anatomi Gaya Referensi (`ref_graveyard_couple.jpg`)

Hash SHA-256 dan parameter resminya terkunci di `assets/style_refs/style_lock.json`. Ciri visual yang wajib dipertahankan di semua episode:
- **Medium:** Lukisan digital semi-realis gelap di atas permukaan kertas karton matte berserat halus (*matte painted heavy cardstock*), dipotong berlapis-lapis dengan ketebalan tepi fisik terbaca (3-4 mm) dan bayangan tumpukan lembut.
- **Wajah & proporsi:** Anatomi manusia Indonesia dewasa yang serius dan proporsional (struktur rahang, hidung, kelopak mata, rambut berlapis, lipatan kain). Nol kartun imut, nol mata titik, nol siluet wayang hidung lancip, nol tongkat/tuding/benang.
- **Palet warna terkunci:**
  - Bayangan inti & malam: charcoal slate `#161C20` sampai `#1E2528`.
  - Dedaunan & lumut: olive-charcoal `#2B352D` sampai `#3A4438`.
  - Batu kijing, gapura, tanah: kelabu retak & tanah kusam `#4D5350`, `#5A5247`, `#6B675E`.
  - Pakaian: biru navy pudar `#2B3440`, dusty mauve/terracotta kusam `#685358`, cokelat lusuh `#5E4A42`.
  - Aksen cahaya panggung: cahaya ufuk krem-amber pucat berkabut `#C8BA98` / `#DFD3B0`.
- **Koreksi wajib dari referensi:** Gambar referensi memiliki bingkai kotak gelap tipis di pinggir. Seluruh aset dan render produksi **dilarang memiliki bingkai luar**; adegan selalu *full-bleed edge-to-edge* seolah kamera berada di dalam dunia diorama.

---

## 2. Standar Diorama Padat 5-6 Layer (Anti-Kosong & Anti-Garis Horizon)

Temuan Demo V1: panggung dengan hanya 3 lapis utama (langit + 1 gapura + lantai) terlihat kosong, kaku, dan memperlihatkan garis batas lurus antara lantai dan langit.

Setiap scene diorama wajib dibangun dengan **5 sampai 6 lapis kedalaman Z yang saling menumpuk secara organik**:

| Lapisan | Isi Aset | Peran Komposisi & Depth |
|---|---|---|
| `Z0` | Langit malam + 2-3 lapis awan kertas bergelombang (*scalloped paper clouds*) | Menangkap cahaya ufuk amber pucat; tiap lapis awan digeser Z berbeda agar parallax terasa hidup. |
| `Z1` | Bukit berkabut & barisan pepohonan jauh gelap (silhouette berlapis) | **Wajib menutup 100% garis ujung belakang lantai tanah** agar tidak pernah ada celah horizon datar. |
| `Z2` | Midground belakang (pagar batu/bambu tua, deretan nisan kijing jauh, pohon kamboja/beringin lapis kedua) | Menciptakan kepadatan latar dan titik tangkap kabut antar-layer. |
| `Z3` | Midground utama (gapura makam berlumut, teras joglo, pintu kayu gebyok, makam utama) | Titik jangkar cerita dan penerima bayangan sorot senter / cahaya bulan. |
| `Z4` | Zona karakter artikulasi + lantai tanah bertekstur + semak/rumput rendah di kiri-kanan jalur kaki | Menyembunyikan transisi telapak kaki ke lantai, menerima *ground contact shadow*, dan memisahkan karakter dari latar. |
| `Z5` | Foreground sudut atas (ranting/daun kamboja goyang angin) & sudut bawah (semak, batu, kijing pinggir) | Memberi bingkai alami sinematik dan parallax cepat saat kamera dolly 24 FPS. |

Aturan kepadatan:
- Aset foreground dan midground samping disebar asimetris di kiri dan kanan agar kedua rasio (`16:9` dan `9:16`) sama-sama terasa penuh tanpa menutupi wajah karakter.
- Setiap aset bergerak (ranting kamboja, dedaunan, tirai, asap kemenyan) digenerate terpisah di `#FFFFFF` dengan pangkal batang jelas sebagai titik pivot angin.

---

## 3. Alur Wajib 2 Langkah untuk Karakter (Anti-Anatomi Dipaksakan)

Temuan Demo V1: menaruh 6+ potongan tubuh (termasuk lengan yang sudah ditekuk L-shape dan kaki tunggal menyatu) ke dalam satu sheet membuat AI mendistorsi bahu, memaksa sambungan pinggul-kaki, dan menyembunyikan tangan satunya sampai karakter terkesan hanya punya satu lengan.

### Langkah A: Master Turnaround Utuh
Sebelum membuat Parts Sheet, generate **1 lembar Master Turnaround utuh** karakter dengan pakaian final:
- Sudut standar: `front / 3-4 front`, `left side`, `right side`, `back / 3-4 back` (atau 3 sudut utama jika simetris).
- Fungsi: mengunci rasio tinggi kepala-bahu-pinggul-kaki, detail wajah, warna kemeja/celana, dan panjang lengan agar semua Parts Sheet identik.
- Simpan di `stories/<slug>/characters/<nama>/turnaround.png`.

### Langkah B: 2 Lembar Parts Sheet Pose Netral Lega (`#FFFFFF`)
Gunakan `turnaround.png` dan `ref_graveyard_couple.jpg` sebagai image anchor. Pisahkan bagian tubuh menjadi **2 lembar yang longgar dan rapi** di latar putih murni `#FFFFFF` (nol bayangan ke lantai putih, nol tumpang tindih antar part):

1. **Sheet A (`parts_upper.png`): Kepala, Ekspresi, Torso & Lengan**
   - **Kepala:** kepala utama (netral/waspada) + minimal 2 varian ekspresi (`tegang`, `kaget`) + opsional potongan kelopak mata kedip. Leher berbentuk lengkung bundar (*rounded neck base*) agar masuk halus ke kerah.
   - **Torso:** dada sampai pinggul utuh dengan **lebar bahu manusia penuh dan alami** serta **ujung bawah baju (shirt hem) menutupi garis pinggul** sehingga sambungan torso ke pelvis/kaki tidak terlihat terpotong paksa.
   - **Lengan (Kiri & Kanan terpisah, pose netral lurus/hampir lurus):**
     - `arm_upper_L` dan `arm_upper_R`: pangkal bahu bundar (*rounded shoulder cap*) yang menyambung mulus ke sisi bahu torso, ujung siku bundar.
     - `arm_lower_L` dan `arm_lower_R` (lengan bawah + tangan): pangkal siku bundar agar saat ditekuk 0-120 derajat tidak menyisakan celah atau sudut lancip.
     - **Dilarang menggabungkan lengan atas + lengan bawah dalam bentuk L kaku pada sheet dasar.**

2. **Sheet B (`parts_lower.png`): Pelvis & Kaki Kiri-Kanan Terpisah**
   - **Pelvis / Pinggul:** bagian pinggul celana dengan lengkung atas & pangkal paha bundar.
   - **Paha kiri & kanan (`thigh_L`, `thigh_R`) terpisah** dengan ujung pinggul dan lutut bundar.
   - **Betis kiri & kanan (`calf_L`, `calf_R`) terpisah** dengan ujung lutut dan pergelangan kaki bundar.
   - **Telapak kaki / sepatu kiri & kanan (`foot_L`, `foot_R`) terpisah** dengan engkel bundar agar menapak rata pada lantai tanah diorama saat melangkah.

### Library Varian On-Demand (Sesuai Storyboard)
Jangan generate seluruh kemungkinan postur di muka jika tidak dipakai di cerita. Buat sesuai kebutuhan `script.yaml` lalu simpan ke library karakter agar bisa dipakai ulang di episode lain:
- **Prop variants:** `hand_flashlight_R.png`, `hand_phone_L.png`, `hand_teplok_R.png`, `calf_bandaged_L.png`.
- **Posture variants:** `torso_sitting.png`, `legs_crouching.png`, `legs_running_stride.png`.
- **Close-Up Head Rig (`closeup_head/`):** untuk shot close-up emosi kuat, generate kit khusus beresolusi penuh (bahu atas + leher + kepala detail + mata/kelopak terpisah + rambut depan goyang angin) daripada men-zoom jauh dari rig full-body.

---

## 4. Aturan Wajib Kedua Lengan & Integrasi Atmosfer

1. **Kedua lengan wajib terbaca alami:** Pada pose memegang senter/HP/lampu teplok dengan satu tangan, **lengan bebas (*off-hand*) tidak boleh disembunyikan rata di belakang punggung** hingga karakter terlihat bertangan satu. Atur sudut bahu dan siku off-hand agar tetap tampak di samping badan (mengayun kecil saat berjalan, menekuk siaga dekat pinggang, atau memegang ujung jaket/baju).
2. **Penyatuan warna & cahaya dengan panggung:** Sheet digenerate dalam pencahayaan studio rata agar mudah dipotong, lalu `engine/scene_builder.py` menyesuaikan *black-level*, tint biru-charcoal malam berdasarkan jarak Z, rim light tepi kertas, dan *ground contact shadow* di bawah telapak kaki. Karakter tidak boleh tampak seperti stiker terang ditempel di atas malam gelap.

---

## 5. Spesifikasi Pemotongan Anti-Halo (`pipeline/asset_slicer.py`)

Potongan gambar AI di latar `#FFFFFF` hampir selalu memiliki pinggiran anti-aliasing putih 1-2 piksel yang berubah menjadi garis halo menyala saat ditaruh di diorama malam. `asset_slicer.py` wajib menerapkan:
1. **Border Flood-Fill Mask:** Flood-fill latar putih dimulai dari keempat tepi gambar (toleransi luminansi/saturasi dekat putih) agar warna terang di dalam baju/mata/kertas tidak ikut bolong.
2. **Alpha Erosion & Edge De-fringe:**
   - Karakter & properti detail: erosi alpha 1-2 px (`MinFilter(3)`) + *edge premultiply darkening* pada 1 px batas terluar ke warna tetangga gelapnya.
   - Dedaunan, ranting, dan pagar tipis: erosi alpha 2 px (`MinFilter(5)`) untuk menghapus sisa piksel putih di celah daun.
3. **Deteksi Komponen & Ekspor `rig_anchors.json`:**
   - Memisahkan tiap komponen berdasarkan area minimum & bounding box, memberi label kanonik (`head_neutral`, `torso`, `arm_upper_L`, dst.), menyimpan pivot engsel terkalibrasi (bahu, siku, pinggul, lutut, engkel, leher).
   - Otomatis merender **Debug Skeleton Overlay PNG** (titik pivot + garis tulang + batas part) untuk inspeksi cepat sebelum masuk animasi Blender.

---

## 6. Template Prompt Ringkas

Gunakan `style_block`, `style_block_parts`, dan `negative_block` dari `RULES.md` (Bagian 1.3) sebagai fondasi:
- **Latar Diorama (per layer):** `[Subjek spesifik layer Z0..Z5, misal: mossy Javanese stone graveyard gapura with weathered kijing graves and dense kamboja foliage] + [style_block] + [--no negative_block]`. Tambahkan instruksi sudut pandangan sejajar mata (*eye-level straight-on theatrical diorama layer*) agar mudah disusun di bidang Z Blender.
- **Master Turnaround:** `Character turnaround sheet showing front three-quarter view, left profile, right profile, and back three-quarter view of [character_block], consistent proportions and height across all views, neutral relaxed standing posture with both arms clearly visible at sides + [style_block_parts]`.
- **Parts Sheet A / B:** `Modular 2D papercraft puppet parts sheet matching the attached character turnaround exactly, neutral straight unbent limbs with rounded overlapping joint ends, generous pure white #FFFFFF spacing between every piece: [daftar part Sheet A atau Sheet B] + [style_block_parts]`.
