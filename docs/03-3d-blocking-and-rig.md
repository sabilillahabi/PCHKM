# 03: Arsitektur 3D Blocking, Rigging Karakter & Render 24 FPS Hybrid (Blender `bpy`)

Dokumen ini menjadi cetak biru teknis untuk modul `engine/` berbasis **Blender 4.x Python (`bpy`)** dengan Cycles renderer.

---

## 1. Sistem Koordinat Panggung 3D (`engine/scene_builder.py`)

Semua shot memakai skala meter fisik dunia diorama agar DOF kamera, ketebalan cardstock, dan bayangan bekerja konsisten:
- Sumbu `+X`: kanan layar; `-X`: kiri layar.
- Sumbu `+Z`: atas layar; `Z = 0.0`: permukaan lantai tanah diorama tempat telapak kaki karakter menapak.
- Sumbu `+Y`: menjauh ke dalam panggung (kedalaman layer); kamera berada di sisi `-Y` menghadap ke `+Y`.

Tata letak kedalaman baku (6 lapis tumpang tindih):

| Layer | Posisi `Y` (meter) | Isi & Material | Shadow & Ray Visibility |
|---|---|---|---|
| `Z0_sky` | `Y = +14.0` sampai `+12.0` | Langit malam + 2-3 lapis awan kertas *scalloped* | Menerima/memancarkan cahaya ufuk amber lembut; tidak menghalangi backlight global. |
| `Z1_horizon` | `Y = +10.0` sampai `+8.8` | Bukit & pepohonan jauh berkabut (menutup 100% batas belakang lantai) | `Diffuse` matte kertas, tint kabut jauh lebih dingin. |
| `Z2_mid_back` | `Y = +7.2` sampai `+6.0` | Pagar tua, kijing jauh, pohon latar tengah | Menerima cahaya ufuk + melempar bayangan lembut ke kabut. |
| `Z3_mid_main` | `Y = +4.6` sampai `+3.6` | Gapura makam, joglo, pintu/dinding utama | Cast & receive shadow aktif; ketebalan tepi cardstock 3-4 mm (Solidify/edge bevel tipis). |
| `Z4_stage` | `Y = +2.2` sampai `+1.2` | Lantai tanah miring halus + semak rendah + **Rig Karakter** + properti aktif | Karakter penuh cast shadow ke lantai & antar-segmen; ground contact shadow wajib terbaca. |
| `Z5_fg` | `Y = +0.2` sampai `-0.6` | Ranting kamboja atas + semak/batu sudut bawah | Parallax cepat; DOF blur halus untuk kedalaman sinematik. |
| `Fog_Planes` | Diselipkan di antara `Z1-Z2`, `Z2-Z3`, `Z3-Z4` | Plane kabut tipis prosedural/tekstur | **Camera-ray only** (`visible_shadow = False`, `visible_diffuse = False`, `visible_glossy = False`, `visible_transmission = False`). |

---

## 2. Shader Cutout Kertas & Optimasi Cycles

Aturan shader yang terbukti krusial di Blender 4.x Cycles:
1. **Cutout Shader Cepat & Presisi:** Pakai `Image Texture (Alpha)` -> `Mix Shader(Transparent BSDF, Diffuse BSDF / roughness matte)` daripada `Principled BSDF -> Alpha`. Ini mempercepat ray tracing cutout dan membuat bayangan mengikuti siluet kertas secara tajam.
2. **Integrasi Atmosfer Karakter:** Tambahkan node penyesuaian warna lembut (`Hue/Saturation` + `RGB Curves` / `Mix Color` tint malam berdasarkan jarak `Y`) dan *rim light* belakang/samping pada karakter agar *black-level* pakaian menyatu dengan diorama, tidak tampak seperti stiker terang.
3. **Ketebalan Cardstock:** Untuk layer utama (`Z3`, karakter torso/kepala, properti foreground), beri efek ketebalan tepi kertas 3-4 mm (ekstrusi tipis atau offset backing gelap bertekstur serat kertas) agar tepi potongan menangkap highlight tipis dari cahaya ufuk atau senter.
4. **Pengaturan Cycles Wajib:**
   - `scene.cycles.transparent_max_bounces = 24` (atau `32` jika kabut dan daun bertumpuk padat). Nilai terlalu rendah (<10) menyebabkan kotak hitam pada tumpukan alpha!
   - `scene.render.use_persistent_data = True` agar tekstur PNG tidak di-reload di setiap frame.
   - `scene.cycles.sample_clamp_direct = 3.0`, `sample_clamp_indirect = 1.5` untuk menekan *fireflies* dari sorot senter.
   - **Denoiser guard:** Cek dukungan OpenImageDenoiser sebelum menyalakan `scene.cycles.use_denoising = True` (build Blender apt Ubuntu tidak menyertakan OIDN sehingga memaksa `True` melempar `RuntimeError`). Untuk final 1080p gunakan build Blender resmi / GPU dengan OIDN aktif.
5. **Sorot Senter & Teplok:**
   - Jangan meletakkan Point Light berdaya besar menempel 1-2 cm di dekat mesh tangan/wajah (memicu bola putih *blown-out* dan bintik *fireflies*).
   - Gunakan `Spot` light yang digeser sedikit ke depan lensa senter (`visible_camera = False`), dipadukan dengan plane kerucut cahaya volumetrik lembut (`B_SPLINE` gradient, camera-ray only) yang di-parent langsung ke tangan pemegang senter.

---

## 3. Struktur Rig Karakter (`engine/puppet_rig.py`)

Hirarki parent-child / Armature dengan z-offset mini antar segmen (masing-masing terpisah `0.008m` sampai `0.015m` pada sumbu `Y` agar tidak pernah *z-fighting* namun tetap menghasilkan bayangan tumpukan kertas lembut):

```text
Root_Character (lokasi panggung X, Y, Z=0)
├── Pelvis (center of mass, gerak bob langkah & postur)
│   ├── Thigh_Back -> Calf_Back -> Foot_Back
│   ├── Thigh_Front -> Calf_Front -> Foot_Front
│   └── Torso (bernafas halus, lean depan/belakang; hem baju menutup sambungan pelvis)
│       ├── Arm_Upper_Back -> Arm_Lower_Back (+ off-hand prop / gestur bebas, WAJIB terlihat)
│       ├── Head_Pivot (angguk, geleng, noleh, swap ekspresi & kelopak mata kedip)
│       └── Arm_Upper_Front -> Arm_Lower_Front (+ Prop_Flashlight -> Spot + VolumetricCone)
```

### Checklist Skeleton QA Overlay (Wajib Sebelum Render Animasi)
Sebelum merender seluruh frame shot, `puppet_rig.py` menghasilkan 1 gambar verifikasi pose (`qa_skeleton_overlay.png`) yang memeriksa:
- Sambungan torso -> pelvis -> paha -> betis -> telapak kaki rapat dan sejajar dengan permukaan tanah (`Z = 0`).
- Lebar bahu alami; pangkal lengan atas kanan dan kiri menempel penuh pada sisi bahu tanpa celah saat diangkat atau ditekuk.
- **Aturan Kedua Tangan:** Baik lengan pemegang senter maupun *off-hand* terbaca jelas siluetnya.
- Warna kulit dan baju karakter cocok dengan kontras & tint atmosfer di kedalaman `Z4`.

---

## 4. Standar Animasi 24 FPS Hybrid CFR (`engine/camera_rig.py` & `engine/render_shot.py`)

Standar gerak terkunci oleh Bil untuk menyatukan estetika stop-motion papercraft dengan kenyamanan tonton modern di layar ponsel:

| Elemen | Framerate Efektif | Teknik Keyframe di Timeline 24 FPS |
|---|---|---|
| **Rig karakter** (kepala, bahu, siku, tangan, langkah kaki, napas torso) | **12 FPS ("on twos")** | Evaluasi di frame genap (`0, 2, 4, 6, ...`), interpolasi `CONSTANT` (ditahan tepat 2 frame). |
| **Ekspresi wajah & kedip mata** | **12 FPS ("on twos")** | Swap tekstur/visibility di frame genap dengan `CONSTANT`. |
| **Daun/ranting kamboja, kabut, sorot senter** | **12 FPS ("on twos")** | Gerak organik terkuantisasi tiap 2 frame agar menyatu dengan taktil kertas. |
| **Kamera 3D (`MainCamera_16x9` & `MainCamera_9x16`)** | **24 FPS ("on ones")** | Evaluasi halus setiap frame (`0, 1, 2, 3, ...`) dengan kurva `BEZIER` smooth agar dolly/truck tidak pernah *judder* di HP. |

### Prinsip Gerak Stop-Motion (Anti-Kaku / Anti-Mekanik)
- Jangan memakai gerakan bolak-balik sinusoidal polos yang konstan sepanjang shot.
- Terapkan *ease-in/ease-out* yang tegas pada setiap aksi, *anticipation* kecil sebelum menoleh atau mengangkat senter, serta *micro-hold* tegang (6-12 frame diam) tepat sebelum scare atau pergantian ekspresi.
- **Dual Camera Native & Overscan 16:9:** Panggung 3D memiliki kamera `16:9` (`1920x1080`) dan `9:16` (`1080x1920`, focal length disesuaikan agar framing tetap padat dan kepala tidak kepotong) tanpa perlu crop 2D dari hasil jadi. Untuk `16:9`, setiap layer latar horizontal (`Z0`, `Z1`, `Z2`) wajib memiliki `width_m >= 1.25 * frustum_width(start_pos)` dan pinggir `Z3`/`Z5` dibingkai dedaunan/prop sehingga sebelum kamera mulai dolly masuk, tepi panggung samping tidak pernah bocor ke layar (`camera_rig.validate_camera_overscan()`).
- **Cleanup Helper Overview:** Jika mode `--overview` merender tampilan 3D perspektif panggung untuk verifikasi blocking, semua objek bantu (seperti wireframe frustum `MainCamera`) **wajib dihapus dari scene sebelum render `MainCamera_16x9` / `MainCamera_9x16`** agar tidak pernah ikut terekam menghalangi lensa.

---

## 5. Spesifikasi Encode Final & SHA-256 Shot Cache

Setiap shot dirender ke urutan PNG lalu dibungkus FFmpeg dengan parameter aman untuk semua platform (YouTube, Shorts, TikTok, IG Reels, FB Reels):
- `-framerate 24` (input) dan `-r 24 -vsync cfr` (output Constant Frame Rate tepat `24.000 fps`).
- `-c:v libx264 -profile:v high -level 4.1 -pix_fmt yuv420p -g 48 -keyint_min 48 -sc_threshold 0` (GOP 48 = 2 detik di 24 fps).
- Audio: `-c:a aac -ar 48000 -b:a 192k`.
- **Shot Cache (`.cache/shots/<shot_id>_<sha256>.mp4`):** Kunci hash menghitung isi blok shot di `blocking.yaml` + `rig_anim.yaml` + hash file PNG aset yang dipakai + versi skrip `engine/`. Mengedit 1 shot hanya merender ulang shot tersebut.

---

## 6. Ringkasan Schema `blocking.yaml` & `rig_anim.yaml`

Lihat contoh lengkap yang siap pakai di `stories/_template/episodes/ep01/blocking.yaml` dan `stories/_template/episodes/ep01/rig_anim.yaml`:
- `blocking.yaml` mendefinisikan `scenes:` (`layers` `Z0`..`Z5`, `lights`, `fog_planes`), serta `shots[]` (`duration_sec`, `shot_type`, `eyeline`, **`intent` wajib**, `reveal: {type, timing}`, `camera_side`, `keyframes:` multi-titik + `easing`, dan `action_events`).
- `rig_anim.yaml` mendefinisikan `pose` (`standing|sitting|back|profile`), `rot_z_deg`, `flip_x`, `part_variants`/`variants` dari `story.yaml`, `attached_props` (parent ke `arm_lower_L/R`, `torso`, `head_neutral`), `expression_track`, dan `tracks`.

---

## 7. Standar V3: Multi-Stage (B01), Multi-Camera (B02), Aksi & Properti (B03-B04)

1. **Multi-Stage `scenes:` (`B01`):** Satu episode boleh mendefinisikan beberapa stage berbeda (mis. `pos_ronda_front` dan `pos_ronda_reverse`) agar setiap perpindahan ruang atau arah hadap punya pencahayaan, prop, dan prompt diorama 6 lapis sendiri (`python3 pchkm.py prompts <story> <ep> --from-blocking`).
2. **Multi-Keyframe & Stage Reverse/OTS (`B02`):** Kamera mendukung kurva multi-titik (`smoothstep`, `linear`, `hold`, `ease_in`, `ease_out`, `snap_push`) pada 24 FPS on-ones. Jangan melakukan orbit paksa melewati `35 deg` pada flat 2.5D card (`validate_shot_camera_rig`); buat stage `reverse`/`OTS` terpisah (`rot_z_deg: 180` atau framing baru) yang lulus `validate_camera_overscan()`, serta jaga aturan 180-deg axis (`axis_cross_justified: true` bila sengaja melintasi sumbu).
3. **Semantik Aksi & Kontinuitas (`B03`, `B04`, `A09`):** Prop bergerak/benturan (`action_events`) mengunci keyframe rig, impuls prop, dan `sound.yaml` SFX dalam `<= 0.15s`. Prop genggam memakai `attached_props` socket dengan batas skala metrik fisik (bukan ukuran raksasa `0.31m`-`0.38m`), sedangkan backdrop `Z0/Z1` memakai `atmospheric_edge_blend` agar menyatu lembut dengan kabut tanpa menghilangkan ketajaman cardstock `Z2-Z5`.
