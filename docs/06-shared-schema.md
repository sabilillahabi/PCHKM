# 06: Shared Schema (LOCKED, V3)

Status: **LOCKED** (disetujui Sabil dalam Master Improvement Plan V3, 7 Des 2026, APPROVED WITH MINOR CORRECTIONS, direview Jepeng).
Sumber keputusan: V3 Part 1/2 poin 4 (selaraskan schema QC, `character`, `wardrobe`, `props`/`state`/`owner`/`location`, `posture`, `location_time`, `action`/`transition`, `shot_type`, `eyeline`, `intent`, `reveal`), Part 2/2, dan koreksi audit Jepeng (`#general` `1579443619662794853` & `1579443659307491381`).
Dokumen ini adalah kontrak bersama `PCHKM` dan `horror-pipeline` (`references/15-shared-schema.md`). Perubahan field, nama, atau nilai status hanya lewat decision log di `IMPROVEMENT_PLAN.md` dengan approval Sabil. Jangan ubah skema ini saat implementasi tanpa keputusan itu.

Ruang lingkup: dokumen ini mendefinisikan field dan nilai yang dipakai **kedua repo**. Detail yang hanya milik satu repo (misalnya di `PCHKM`: `action_events`, `attached_props`, `camera_side`, `keyframes`, `stride`; di `horror-pipeline`: parameter Flow / Ken Burns) tidak didefinisikan di sini, melainkan di dokumen masing-masing repo.

## Casing & Naming Lock (Lintas Repo)

- **QC section keys (JSON/YAML):** `technical`, `creative`, `market` (`lowercase`; judul tampilan `Technical`, `Creative`, `Market`).
- **QC statuses:** `PASS`, `PENDING_REVIEW`, `NEEDS_FIX`, `NOT_EVALUATED` (`UPPER_SNAKE_CASE`).
- **Finding fields:** `timestamp`, `severity`, `evidence`, `decision`, `reviewer` (`snake_case` `lowercase`).
- **Severity values:** `critical`, `major`, `minor` (`lowercase`).
- **Continuity field names:** `character`, `characters_in_scene`, `wardrobe`, `props`, `posture`, `location_time`, `action`, `transition`, `shot_type`, `eyeline`, `intent`, `reveal` (`snake_case` `lowercase`).
- **Continuity enum values:** `kebab-case` `lowercase` (`in-hand`, `on-ground`, `on-table`, `close-up`, `extreme-close-up`, `over-the-shoulder`, `off-camera-left`, `off-camera-right`, `at-subject`, `suspense-hold`, `turn-and-smile`, `object-reveal`, `identity-reveal`, `name-reveal`, `match-cut`, dll.).

## 1. QC report schema

Satu laporan review per build/publish dengan tiga section independen (`technical`, `creative`, `market`). Format penyimpanan di `PCHKM`: output `pipeline/review.py` (ekuivalen `review.py` di `horror-pipeline`); Market dicatat di `publish.md` atau `qc_market.md` episode.

### 1.1 Sections

| Section (Key) | Isi | Kapan dinilai |
|---|---|---|
| `Technical` (`technical`) | Integritas media, durasi dan coverage AV, speaker/timing, unintended freeze/silence (bukan hanya threshold >= 5s; mencakup shot coverage), FPS/CFR/encoding (`24/1`, `yuv420p`), resolusi/orientasi, audio loudness/peak (`A08`, berlaku untuk one-shot, vertical, dan long-form), subtitle overlap/duplikasi/readability/timing (`A06`, pada setiap output final), mapping beat/asset, identical clip reuse sepanjang video, skala prop metrik, render integrity. | Setiap build; wajib sebelum publish. |
| `Creative` (`creative`) | Story, hook/payoff, pacing, variasi shot, staging, acting, character/style lock, wardrobe, prop state, plot continuity, narrative-visual alignment, camera reveal timing, atmosfer. | Setiap build; wajib sebelum publish. Review frame dan playback pada beat relevan; contact sheet saja tidak cukup. |
| `Market` (`market`) | Hipotesis audience dan packaging (pre-publish); CTR, retention, average view duration, completion, engagement, returning viewers, komentar (post-publish, dengan format, sumber data, periode, ukuran sampel). | Hipotesis sebelum publish; metrik setelah publish. |

### 1.2 Status values & Gate Rules (locked)

| Status | Arti | Memblokir publish? |
|---|---|---|
| `PASS` | Section lolos semua check / checklist dan terikat pada hash output final saat ini. | Tidak. |
| `PENDING_REVIEW` | Ada temuan, data belum lengkap, atau hash output berubah sehingga menunggu keputusan reviewer independen / Sabil. | **Ya** (bila di `technical` atau `creative`). |
| `NEEDS_FIX` | Ada temuan yang harus diperbaiki sebelum publish. | **Ya** (bila di `technical` atau `creative`). |
| `NOT_EVALUATED` | Belum ada data/penilaian (hanya valid untuk `market`; pada `technical` atau `creative` diperlakukan sebagai status tidak valid/belum jalan dan **memblokir publish**). | **Tidak** (`market` saja). |

Aturan gate mengikat (V3 §B + koreksi audit Jepeng):
- **`technical` dan `creative` wajib `PASS` sebelum publish.**
- **Missing QC, `PENDING_REVIEW`, `NEEDS_FIX`, serta status tidak valid / tidak dikenal semuanya memblokir publish.** Kegagalan `technical` tidak boleh di-override dalam kondisi apa pun. `creative` `NEEDS_FIX` menunggu keputusan Sabil yang tercatat. `market` `NOT_EVALUATED` tidak memblokir publish (namun status `market` yang tidak valid tetap memblokir).
- **Hash-bound QC `PASS`:** setiap status `PASS` wajib terikat pada `artifact_hashes` / `bundle_sha256` yang mencakup file video final, audio mix, subtitle, dan manifest/spec episode (`story.yaml`, `script.yaml`, `styles.yaml`, `sound.yaml`, `blocking.yaml`, `rig_anim.yaml`, `publish.md`). Setiap perubahan media, audio, subtitle, atau visual otomatis membatalkan QC terkait (berubah menjadi `PENDING_REVIEW` dan memblokir publish).
- **Tracking total production lead time:** setiap laporan QC mencatat metadata `production_lead_time` (`script_approved_at`, `ready_to_publish_at`, `total_lead_time_sec`) dari naskah disetujui hingga siap publish, bukan hanya waktu render.
- Catatan migrasi: status lama `CONCERNS` di `story_check.py` (dan `PERINGATAN` di `review.py` `horror-pipeline`) dipetakan ke `PENDING_REVIEW` bila temuannya belum diputuskan; bila temuannya sudah diputuskan dan diterima, catat keputusannya dan tutup sebagai `PASS` dengan catatan.

### 1.3 Finding (temuan): field wajib

Setiap temuan di setiap section wajib punya:

| Field | Arti |
|---|---|
| `timestamp` | Waktu di video (misalnya `01:19` atau `mm:ss`, plus nomor beat bila ada). |
| `severity` | `critical` \| `major` \| `minor` (huruf kecil terkunci). |
| `evidence` | Bukti: frame, pengukuran, transkrip, atau angka (misalnya offset detik, nilai LUFS). Bukan opini tanpa bukti. |
| `decision` | Keputusan Sabil (tercatat; kosong = belum diputuskan, status section `PENDING_REVIEW`). |
| `reviewer` | Nama reviewer. Reviewer bukan pembuat video (`reviewer != maker`, independent review). |

Jangan klaim sudah menonton/mendengar jika belum.

## 2. Continuity fields (per beat / shot)

Field-field ini hidup di `script.yaml` (per beat) atau `blocking.yaml` (`shots[]` untuk metadata kamera/shot) kecuali dinyatakan lain. **Aturan keras kontinuitas: missing relevant continuity data tidak boleh dianggap `PASS`.** Bila sebuah field bersifat default dari `story.yaml` (untuk `character`/`wardrobe`) atau berlanjut dari beat sebelumnya (untuk `props`), kontinuitas hanya sah bila nilai sumbernya terdefinisi jelas; bila beat/shot membutuhkan data tersebut (misalnya `intent` per shot, perubahan state prop, perpindahan waktu/lokasi, atau `reveal`) namun datanya kosong, validator dan Creative QC wajib menolak status `PASS`.

### 2.1 `character`

- **Arti:** karakter yang ada di scene beat ini.
- **Lives in:** `script.yaml` beat field `characters_in_scene` (opsional di `PCHKM`, disilangkan dengan karakter di `blocking.yaml` shot bila ada) + `speaker` (sudah ada); definisi kanonik di `story.yaml` `characters:`.
- **Allowed values:** nama karakter yang terdefinisi di `story.yaml` (misalnya `bayu`, `pak_darmo`, `tokoh_utama`, `entitas`, atau `narrator` yang merujuk ke `gemini_voices.narrator`). Karakter fisik yang tidak ada di `story.yaml` adalah error di `check`.
- **Aturan:** setiap karakter fisik di beat harus punya reference image / turnaround (`turnaround` atau `parts_sheets`) di `story.yaml` (error di `check` untuk episode baru); `speaker: narrator` adalah suara pencerita di `gemini_voices.narrator` sehingga tidak mewajibkan gambar karakter tersendiri.

### 2.2 `wardrobe`

- **Arti:** kostum yang dipakai karakter di beat ini.
- **Lives in:** `script.yaml` beat field `wardrobe` (opsional, per karakter); default dari `story.yaml` character block (`character_block`).
- **Allowed values:** deskripsi bebas singkat yang merujuk ke `story.yaml` (misalnya `flannel navy pudar + kaos abu-abu` untuk Bayu) atau nilai `default` (= pakai `story.yaml`). Perubahan wardrobe antar beat tanpa alasan naratif adalah temuan Creative QC.
- **Contoh:** `wardrobe: {pak_darmo: "batik coklat tua + sarung kotak-kotak"}`.

### 2.3 `props` (state / owner / location)

- **Arti:** properti yang relevan di beat ini, dengan keadaan, pemilik, dan lokasinya.
- **Lives in:** `script.yaml` beat field `props` (opsional; daftar item; dapat ditautkan ke prop/socket di `blocking.yaml`).
- **Allowed values:**
  - `name`: nama prop bebas (misalnya `gelas_belimbing`, `hp_keranda`, `kentongan`, `senter`, `tusuk_konde_perak`).
  - `state`: `in-hand` | `on-ground` | `on-table` | `worn` | `missing` | `hidden` | `offered` | `open` | `closed` | `lit` | `unlit` | `damaged` | `intact`. (Daftar dapat diperluas lewat decision log; jangan inventarisasi di luar kebutuhan cerita.)
  - `owner`: nama karakter (lihat §2.1) atau `none` / `unknown`.
  - `location`: lokasi dalam scene (misalnya `tangan_bayu`, `meja_pos_ronda`, `tiang_pos`, `saku_jaket`).
- **Aturan:** state prop bertahan antar beat sampai dinyatakan berubah. Perubahan state tanpa transition beat (atau catatan `transition: implied`) adalah temuan Creative QC. Missing data prop yang berubah state di beat tidak boleh dianggap `PASS`.

### 2.4 `posture`

- **Arti:** postur/posisi tubuh karakter di beat ini.
- **Lives in:** `script.yaml` beat field `posture` (opsional, per karakter).
- **Allowed values:** `standing` | `sitting` | `walking` | `lying` | `crouching` | `kneeling` | `leaning` | `running` | `bowing` | `reaching` | `hugging`. (Daftar dapat diperluas lewat decision log.)
- **Catatan:** postur adalah data kontinuitas (apakah karakter masih duduk saat beat berikutnya bilang dia berdiri), terpisah dari detail keyframe animasi rig di `rig_anim.yaml` (meski validator `PCHKM` memeriksa kesesuaian pose rig terhadap `posture` beat).

### 2.5 `location_time`

- **Arti:** lokasi dan waktu cerita di beat ini.
- **Lives in:** `script.yaml` beat field `location_time` (opsional); lokasi dasar dapat merujuk pada `scene` di `blocking.yaml` (`scenes:`).
- **Allowed values:**
  - `location`: nama lokasi dari cerita (misalnya `pos_ronda`, `gerbang_makam`, `rumah_mbah_karto`, `joglo`). Harus konsisten dengan scene pada `blocking.yaml` / `script.yaml`.
  - `time`: `day` | `dusk` | `night` | `dawn`.
- **Aturan:** aset/klip reuse yang membawa `location_time` berbeda dari beat-nya adalah temuan Creative QC. Reuse tidak boleh dipakai lintas `location_time` tanpa alasan tercatat.

### 2.6 `action` / `transition`

- **Arti:** aksi yang terjadi di beat ini, dan bagaimana beat ini tersambung ke beat berikutnya.
- **Lives in:** `script.yaml` beat field `action` (opsional, frasa kerja) dan `transition` (opsional).
- **Allowed values:**
  - `action`: frasa kerja bebas singkat (misalnya `memukul kentongan tiga kali`, `mengangkat gelas kopi`, `menoleh ke belakang`).
  - `transition`: `cut` | `fade` | `dissolve` | `match-cut` | `implied` | `none`. `implied` berarti perubahan terjadi di luar layar dan dicatat sebagai pilihan sadar (bukan kelalaian).
- **Aturan:** perubahan state prop atau posisi karakter yang tidak punya `action` yang menjelaskannya dan tidak ditandai `transition: implied` adalah temuan Creative QC.

### 2.7 `shot_type`

- **Arti:** skala/framing shot untuk beat atau shot ini.
- **Lives in:** `blocking.yaml` shot (`shots[]`) dan opsional di `script.yaml` beat field `shot_type`.
- **Allowed values:** `establishing` | `wide` | `medium` | `close-up` | `extreme-close-up` | `insert` | `over-the-shoulder`.
- **Catatan:** untuk skenario B02 (`OTS` / `reverse`), `shot_type` tetap memakai 7 nilai terkunci di atas (`over-the-shoulder`, `medium`, `close-up`, dll.), sedangkan arah sudut reverse dan `camera_side` disimpan di konfigurasi kamera khusus `PCHKM` pada `blocking.yaml`. Satu beat boleh dipecah menjadi beberapa shot; pecahan itu tetap satu beat, bukan reuse.

### 2.8 `eyeline`

- **Arti:** arah pandangan subjek utama relatif terhadap kamera.
- **Lives in:** `blocking.yaml` shot (`shots[]`) dan opsional di `script.yaml` beat field `eyeline`.
- **Allowed values:** `camera` | `off-camera-left` | `off-camera-right` | `down` | `up` | `at-subject` | `away`.
- **Catatan:** eyeline adalah data kontinuitas percakapan (siapa menatap siapa) dan data reveal (menatap kamera berarti memecah dinding keempat, hanya bila disengaja).

### 2.9 `intent` (WAJIB per shot)

- **Arti:** maksud naratif shot ini: kenapa kamera ada di sini, sekarang.
- **Lives in:** `blocking.yaml` shot (`shots[]`) dan opsional di `script.yaml` beat field `intent`.
- **Allowed values:** `establish` | `reveal` | `reaction` | `transition` | `suspense-hold` | `exposition` | `scare` | `callback`. (Daftar dapat diperluas lewat decision log.)
- **Aturan (diperketat audit Jepeng):** **`intent` wajib diisi pada setiap shot.** Shot tanpa `intent` atau berisi nilai di luar enum terkunci memblokir `PASS` (kamera tanpa maksud adalah filler). `suspense-hold` adalah intent yang sah untuk intentional hold (A04).

### 2.10 `reveal` (terstruktur `{type, timing}`)

- **Arti:** informasi yang dibuka shot ini, dipisah terstruktur antara jenis reveal (`type`) dan kapan tepatnya dibuka (`timing`).
- **Lives in:** `blocking.yaml` shot (`shots[]`) dan opsional di `script.yaml` beat field `reveal`.
- **Struktur terkunci:** objek `{type, timing}`:
  - `type`: `none` | `turn-and-smile` | `entrance` | `object-reveal` | `identity-reveal` | `name-reveal`.
  - `timing`: string timestamp atau beat ID (misalnya `"01:02"` atau `"b011"`). **Wajib diisi (non-empty) bila `type != "none"`**; diisi `null` bila `type == "none"`.
- **Contoh:** `reveal: {type: "object-reveal", timing: "02:14"}` atau `reveal: {type: "none", timing: null}`.
- **Aturan:** kamera tidak boleh membocorkan informasi reveal sebelum waktunya (misalnya objek atau karakter reveal terlihat sebelum `timing`-nya tiba). Pelanggaran adalah temuan Creative QC.

## 3. Ringkasan lokasi field

| Field | Lives in (PCHKM) | Wajib? |
|---|---|---|
| QC report (`technical`/`creative`/`market` + status + `artifact_hashes` + `production_lead_time`) | Output `pipeline/review.py` / `publish.md` / `qc_market.md` | Ya (per build) |
| Finding (`timestamp`, `severity`, `evidence`, `decision`, `reviewer`) | QC report | Ya (per temuan) |
| `character` | `script.yaml` `characters_in_scene`/`speaker` (+ `blocking.yaml`); kanonik di `story.yaml` | Ya |
| `wardrobe` | `script.yaml` beat (default `story.yaml`) | Opsional (wajib bila berubah) |
| `props` (`state`/`owner`/`location`) | `script.yaml` beat | Opsional (wajib bila prop berubah state) |
| `posture` | `script.yaml` beat | Opsional (wajib bila postur berubah/krusial) |
| `location_time` | `script.yaml` beat | Opsional (wajib bila beat pindah waktu/lokasi) |
| `action` / `transition` | `script.yaml` beat | Opsional (wajib bila ada perubahan state/posisi) |
| `shot_type` | `blocking.yaml` shot / `script.yaml` beat | Opsional |
| `eyeline` | `blocking.yaml` shot / `script.yaml` beat | Opsional |
| `intent` | `blocking.yaml` shot / `script.yaml` beat | **Ya (wajib per shot)** |
| `reveal` (`{type, timing}`) | `blocking.yaml` shot / `script.yaml` beat | Opsional (`timing` wajib bila `type != "none"`) |

Perubahan pada dokumen ini dicatat di decision log `IMPROVEMENT_PLAN.md` dengan approval Sabil.
