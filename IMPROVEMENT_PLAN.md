# Master Improvement Plan V3: Kemenyan Malam (PCHKM)

Tanggal: 7 Desember 2026
Status: **APPROVED WITH CONDITIONS**, keputusan Sabil, direview Jepeng.
Sumber: production test Kopi Pahit Pos Ronda (`PCHKM`), Juru Kunci Ep. 1 Remake Part 1-4 (`horror-pipeline`), feedback Sabil, Aboy, Agoy, dan Jepeng.
Keputusan V3: Discord `#general`, 7 Des 2026 ~16:10 WIB, pesan `1579424890891669595` (Part 1/2) dan `1579425140435853313` (Part 2/2).
Audit dasar: `pchkm-assessment-draft.md` (Agoy, 7 Des 2026, audit repo di HEAD `3c8e07e`).
Versi sebelumnya: V2 (7 Des 2026, commit `3c8e07e`). V3 menggantikan V2 sebagai dokumen backlog dan rencana implementasi yang berlaku.

## Decision log (perubahan dari V2 ke V3)

| # | Keputusan V3 | Dampak terhadap V2 |
|---|---|---|
| 1 | Status naik dari backlog yang didokumentasikan menjadi **APPROVED WITH CONDITIONS**. | Implementasi boleh dimulai bertahap per item, dengan commit terpisah, regression test, acceptance criteria, dan benchmark. Bukti implementasi, hasil tes, dan unresolved issues dilaporkan untuk audit Jepeng dan approval Sabil. |
| 2 | **A01, A03, A04 menjadi panduan referensi, bukan kewajiban kaku.** `<= 2:55` (`175s`) tetap batas internal Shorts di `review.py:24`. | Berbeda dengan `horror-pipeline`, `PCHKM` masih mengunci target kaku di `RULES.md:56,88-96`, `docs/01:11-12,21-29,65`, `docs/05:18`, `docs/lessons.md:47`, dan `story_check.py:59-68`. Semua diturunkan jadi guidance di `P0-1`. Intentional hold diperbolehkan dan dicatat. |
| 3 | **A05 ditegaskan:** shot coverage berdasar durasi TTS aktual; cegah freeze, loop identik, dan truncation yang tidak disengaja. | V2 sudah memuat `A05`; V3 mengikatnya ke validasi `blocking.yaml` vs `build_timeline(ep)` dan penolakan silent truncate di `pipeline/mux.py:59-66` (`P0-3`). |
| 4 | **Shared P0 baru: A06, A07, A08, A09.** A06 Whisper word timing; A07 TTS integrity; A08 Final loudness validation; A09 Continuity Manifest. | Baru di V3. Melipat gap baru assessment `P-M1` (`A06`) dan `P-M2` (`A07`), serta menaikkan `A08` (sebelumnya `P-M4` / P1) dan `A09` (sebelumnya P1) menjadi P0 wajib. |
| 5 | **Aturan validasi A06-A09:** validasi WAV terhadap approved script sebelum `tts.locked: true`; validasi mix final terhadap script; cache transkrip; flag fallback/error tanpa otomatis mengubah naskah; ukur LUFS `-14.0 +/- 1.0` dan `TP <= -1.5 dBTP` pada file final pasca seluruh pemrosesan. | Baru di V3. Menggantikan pengecekan loudness pra-attenuation (`pipeline/encode.py:56-77` tidak lagi lolos tanpa re-check LUFS setelah downward gain). |
| 6 | **Three-Layer QC dipermanenkan** (`Technical`, `Creative`, `Market`) dengan status terkunci (`PASS`, `PENDING_REVIEW`, `NEEDS_FIX`, `NOT_EVALUATED`), severity terkunci `critical | major | minor`, dan `reviewer != maker`. | V2 memuat `A02` sebagai target operasional; V3 menjadikannya permanen serta menggantikan enum `BLOCKER/MAJOR/MINOR` di draft assessment agar identik 100% dengan `docs/06-shared-schema.md`. |
| 7 | **P0-1 sampai P0-5 + B01-B04 disetujui sesuai spesifikasi V3.** | `B01` mempertahankan `scenes:` existing (`engine/render_shot.py:157`) + prompt per stage (`pipeline/prompts.py`) + multi-scene test; `B02` OTS/reverse tanpa orbit paksa flat card, multi-keyframe/easing, overscan; `B03/B04` pose, orientasi, variants, `expression_track`, prop socket, skala, sky blend, style prop, `action_events` + SFX sync `<= 0.15s`. |
| 8 | **B05 dikunci untuk output final:** final wajib **24 FPS CFR, kamera on-ones (`--stride 1`), karakter on-twos**; `--stride 2` hanya untuk preview. | Benchmark CPU/GPU, scene-batched Blender runner (`use_persistent_data`), cache hit/miss, dan IO RGB PNG dijalankan di `P1-1`; penurunan kualitas apa pun wajib ACC Sabil. |
| 9 | **Shared schema dikunci sebelum coding (`docs/06-shared-schema.md`).** | Baru di V3. Selaras 100% secara kontrak dengan `horror-pipeline/references/15-shared-schema.md`, dibersihkan dari em dash agar `pchkm.py check-repo` lulus. |
| 10 | **Alignment V3 poin 7** (dokumentasi, decision log, production profiles, reusable asset library, tracking waktu/biaya + jumlah revisi; pakai modul existing, hindari overengineering) dicatat di §D. | Baru di V3. |

## Keputusan founder (scope lock, tetap berlaku di V3)

- Kedua video test (`Kopi Pahit Pos Ronda` dan `Juru Kunci Ep. 1 Remake`) adalah production test dan regression case, bukan deliverable yang harus diperbaiki. **Dilarang keras merevisi, regenerate, remake, atau render ulang kedua video test tersebut.**
- Fokus pada root cause dan perbaikan permanen pipeline untuk produksi berikutnya. Pertahankan brand, karakter, art/style lock, voice lock (`Varo` / `Aoede` / `Vindemiatrix`), dan keputusan yang sudah disetujui.
- Audit kode dan aturan aktual dahulu. Gunakan modul yang sudah ada; hindari duplikasi, merger repo, refactoring besar, dan overengineering tanpa kebutuhan.
- Dokumen ini memandu implementasi V3 setelah disetujui Sabil. Setiap perubahan pada skema terkunci di `docs/06-shared-schema.md` dicatat di decision log dengan approval Sabil.
- Eksekusi V3: implementasi bertahap, commit terpisah, regression test, acceptance criteria, dan benchmark. Jangan turunkan standar kualitas render tanpa approval Sabil. Laporkan bukti implementasi, hasil tes, dan unresolved issues untuk audit Jepeng serta approval Sabil.

## A. Shared improvements (kedua repo)

| ID | Prioritas | Improvement | Acceptance criteria (V3) & lokasi PCHKM |
|---|---|---|---|
| A01 | P0 | Story-driven duration | Durasi one-shot dan jumlah kata/scene mengikuti cerita. Target `2:30-2:50` dan `280-320` kata adalah **guidance, bukan kewajiban**. Batas teknis tetap dihormati: **`<= 2:55` (`175s`) di `pipeline/review.py:24` adalah batas keras YouTube Shorts**, bukan target naratif. Jika cerita melampaui format, pilih format yang sesuai. Di PCHKM (`P0-1`), turunkan aturan kaku di `RULES.md:88-89`, `docs/01:11-12`, dan `pipeline/story_check.py:59-68`. |
| A02 | P0 | Permanent Three-Layer QC | Lihat §B dan `docs/06-shared-schema.md`. `Technical`, `Creative`, dan `Market` punya status dan bukti terpisah; `Technical PASS` tidak menyiratkan `Creative PASS`. Refactor `pipeline/review.py` + `pchkm.py` (`P0-2`) dengan blocking exit code, `reviewer != maker`, serta catatan `Market` (`NOT_EVALUATED` tidak memblokir). |
| A03 | P1 | Narrative formula variation (guidance) | Formula `anomali -> penyangkalan -> eskalasi -> double-twist` hanya referensi, bukan pola wajib. Berbeda dengan `horror-pipeline`, `PCHKM` masih menulisnya sebagai pola wajib di `RULES.md:91-96` dan `docs/01:21-29`. Turunkan menjadi referensi di `P0-1` tanpa mematikan pemeriksaan hook, payoff, kausalitas, dan de-slop. |
| A04 | P1 | Visual pacing standard (guidance) | Audit perubahan bermakna dalam shot (aksi, ekspresi, informasi, framing). Hapus aturan kaku "maksimal 3-4 detik" di `RULES.md:56`, `docs/01:65`, `docs/05:18`, dan `docs/lessons.md:47` (turunkan menjadi panduan di `P0-1`). Intentional suspense hold diperbolehkan dan dicatat (`suspense-hold`). Pilot `149.9s / 14 shot` (~10.71s/shot) diaudit dari variasi internalnya. |
| A05 | P0 | Audio-visual synchronization | Rencanakan shot coverage dari **durasi TTS aktual** (`build_timeline(ep)` di `pipeline/timeline.py:29-71`). Seluruh beat tercakup tanpa audio terpotong, freeze akhir tak disengaja, loop identik, atau truncation diam-diam. Di `P0-3`, tambahkan validator paritas `blocking.yaml` vs `build_timeline(ep)` dan cegah silent clip/freeze `-t` di `pipeline/mux.py:59-66`. |
| A06 | P0 | **Whisper word timing (BARU V3)** | Subtitle memakai **measured Whisper word timings** pada audio/mix final, bukan penyebaran proporsional jumlah kata di `pipeline/timeline.py:118-123` (`P-M1`). Proportional spread hanya fallback per beat bertanda flag di `review.py`. Cache transkrip; flag fallback/error; jangan otomatis mengubah naskah; konfirmasi RMS untuk kata setelah jeda. |
| A07 | P0 | **TTS integrity (BARU V3)** | **Validasi setiap WAV narasi terhadap approved script sebelum `tts.locked: true`** dan validasi mix final terhadap script (`P-M2` di `pipeline/gemini_tts.py` / `pipeline/repace.py:38-58`). Flag false start, pengulangan frasa dalam satu take, dan rasio word-count di luar `0.6-1.6`. WAV yang gagal ditolak sebelum lock/build, bukan warning. Cache transkrip; jangan otomatis mengubah naskah. |
| A08 | P0 | **Final loudness validation (BARU V3)** | **Ukur `-14.0 +/- 1.0 LUFS` dan `TP <= -1.5 dBTP` pada file final setelah seluruh pemrosesan** (pasca-`ensure_aac_peak_ceiling` di `pipeline/encode.py:56-77` dan pasca-mux). Di `P0-3`, re-check dan koreksi linear jika downward gain menurunkan LUFS di luar pita target, dan gagalkan di `review.py` bila di luar batas. (Dipromosikan V3 dari P1 `P-M4` ke P0.) |
| A09 | P0 | **Continuity Manifest (BARU V3)** | Manifest kontinuitas per beat/shot mengikuti skema terkunci `docs/06-shared-schema.md`: `character`, `wardrobe`, `props` (`state`/`owner`/`location`), `posture`, `location_time`, `action`/`transition`, `shot_type`, `eyeline`, `intent`, `reveal`. Validator `check` memverifikasi karakter fisik di `story.yaml` + aset referensinya (kecuali `narrator` suara) dan perubahan state prop dengan transisi yang sah. (Dipromosikan V3 dari P1 ke P0.) |

## B. Three-Layer QC: PERMANEN (V3)

Aturan mengikat yang berlaku untuk semua produksi berikutnya, diselaraskan penuh dengan `docs/06-shared-schema.md` dan `horror-pipeline/references/15-shared-schema.md`:

1. **Technical QC**: integritas media, durasi dan coverage AV, speaker/timing, unintended freeze/silence, FPS/CFR (`24/1`, `yuv420p`), resolusi/orientasi, audio loudness/peak (`A08`: `-14.0 +/- 1.0 LUFS`, `TP <= -1.5 dBTP`), opening audio `0-3s`, subtitle overlap/duplikasi/readability/timing (`A06`), mapping beat/asset, skala prop metrik, serta render integrity. **Wajib `PASS` sebelum publish.**
2. **Creative QC**: story, hook/payoff, pacing, variasi shot/kamera, staging, acting, character/style lock, wardrobe, prop state & attachment, plot continuity, narrative-visual alignment, camera reveal timing, dan atmosfer. Review frame dan playback pada beat relevan (contact sheet saja tidak cukup untuk menilai gerak/audio). **Wajib `PASS` sebelum publish.**
3. **Market QC**: hipotesis audience dan packaging sebelum publish; setelah publish evaluasi `CTR` bila tersedia, `retention`, `average view duration` (`AVD`), `completion`, `engagement`, `returning viewers`, dan komentar (catat format, sumber data, periode, dan ukuran sampel). Status `NOT_EVALUATED` bila belum ada data. **Market `NOT_EVALUATED` tidak memblokir publish.**

Aturan status, temuan, dan gate:

- Status terkunci per section: `PASS`, `PENDING_REVIEW`, `NEEDS_FIX`, `NOT_EVALUATED` (`NOT_EVALUATED` hanya sah untuk Market; di Technical/Creative diperlakukan sebagai `PENDING_REVIEW`).
- **`PENDING_REVIEW` atau `NEEDS_FIX` di Technical atau Creative memblokir publish.** Technical `NEEDS_FIX` tidak punya override kecuali perbaikan kode/build. Creative `NEEDS_FIX` menunggu keputusan Sabil yang tercatat.
- **Finding wajib** punya 5 field: `timestamp`, `severity` (`critical | major | minor`), `evidence`, `decision`, `reviewer`.
- **Independent reviewer bukan pembuat video** (`reviewer != maker`, Aboy atau Jepeng untuk `PCHKM`). Jangan klaim sudah menonton/mendengar jika belum.

## C. PCHKM-specific improvements (`B01-B05`)

PIC: Agoy; independent review oleh Aboy atau Jepeng, final approval Sabil.
**`P0-1` s.d. `P0-5` (mencakup `A06-A09`, `B01-B04`) wajib tuntas sebelum produksi berikutnya; `B05` (`P1-1`) menjaga standar final 24 FPS CFR kamera on-ones.**

| ID | Prioritas V3 | Improvement | Acceptance criteria (V3) |
|---|---|---|---|
| B01 | **P0** (`P0-5`) | Multi-stage environment | Pertahankan dukungan `scenes:` multi-stage yang sudah ada di `engine/render_shot.py:157`. Perluas `pipeline/prompts.py` agar menghasilkan prompt diorama per stage dari `blocking.yaml` (bukan hanya 1 `--location`), tambah validasi aset/lighting lintas scene, dan verifikasi lewat fixture multi-scene (`P0-5`). |
| B02 | **P0** (`P0-5`) | Cinematic multi-camera | Upgrade `engine/camera_rig.py` untuk multi-keyframe spline/easing (`smoothstep`, `linear`, `hold`, `ease_in`, `ease_out`, `snap_push`), metadata `shot_type` (7 nilai terkunci `docs/06-shared-schema.md`), `eyeline`, `intent`, `reveal`, serta `camera_side` untuk B02 `OTS`/`reverse`. Sediakan setup stage reverse/OTS terpisah agar tidak melakukan orbit paksa pada flat 2.5D card (`> 35 deg`), plus generalisasi `validate_camera_overscan()` di `engine/camera_rig.py` untuk kamera bersudut/reverse. |
| B03 | **P0** (`P0-4`) | Semantic action synchronization | Upgrade `engine/puppet_rig.py` & `engine/render_shot.py`: switcher pose & orientasi (`standing`, `sitting`, `back`, `profile`, `rot_z_deg`, `flip_x`), wire `variants` dari `story.yaml`, `expression_track` multi-keyframe (menggantikan `tense_after_sec` skalar), dan shared `action_events` yang menautkan keyframe rig, impuls prop, kontak fisik nyata, serta `sound.yaml` SFX dengan sinkronisasi `<= 0.15s` untuk benturan perkusif. |
| B04 | **P0** (`P0-4`) | Prop & environment integrity | Tambah `attached_props` socket generik di `engine/puppet_rig.py` (parent ke `arm_lower_L/R`, `torso`, `head_neutral`) sambil mempertahankan `flashlight_variant` untuk kompatibilitas Demo V2; tambah guard skala prop metrik (menangkap gelas `0.38m` dan HP `0.31m` pada regresi read-only Kopi Pahit); tambah builder prop prompt style-locked di `pipeline/prompts.py`; tambah atmospheric sky edge blending pada `Z0/Z1` dengan tetap mempertahankan tepi papercraft taktil di `Z2-Z5`; terapkan validator Continuity Manifest `A09`. |
| B05 | **P1** (`P1-1`) | Render performance | **Kunci standar final: 24 FPS CFR, kamera on-ones (`--stride 1`), karakter on-twos.** `--stride 2` hanya diizinkan untuk mode preview. Bangun benchmark harness CPU/GPU (`wall_sec`, `blender_boot_sec`, `render_sec`, `encode_sec`, `sec_per_frame`, `sec_per_output_min`, `peak_rss_mb`), scene-batched Blender runner (`use_persistent_data = True` lintas shot dalam scene yang sama), pengukuran cache hit/miss, opsi GPU auto-detect, serta IO `RGB` PNG untuk frame animasi opaque. Setiap pengurangan kualitas render wajib ACC Sabil dengan bukti SSIM/PSNR + mute check. |

### PCHKM production-test evidence (regression cases, bukan daftar revisi video)

Kopi Pahit Pos Ronda (`stories/kopi-pahit-pos-ronda/`, 02:30, 14 shot, 295 kata, `149.902s`). Feedback gabungan:
- `00:15-00:25`: narasi duduk menghadap sawah, memeluk sarung, memukul kentongan; visual berdiri menghadap kamera, kentongan diam; tangan bergerak (`[1.1, 4.9, 8.9]s`) terpisah dari sway (`[1.4, 5.2, 9.2]s`) dan SFX `sound.yaml:30` `at: start` (`0.0s`) tanpa kontak nyata (`B03`).
- `00:57-01:21`: HP (`prop_hp_keranda`) melayang unparented di depan telapak hingga `0.19m x 0.31m` (`s07`) dan tampilan keranda terlalu flat/vektor terhadap gaya lukisan gelap (`B04`).
- `01:45, 02:14-02:29`: gelas kopi (`prop_gelas_kantil`) mencapai `0.25m x 0.38m` di `s11_gelas_reveal`; perlu guard skala prop metrik (`B04`).
- `00:05, 00:20, 01:26, 02:14`: tepi awan `Z0` keras karena pure `ShaderNodeEmission` `1.02` + feather seragam `0.55` di belakang `Z1/Z2` (`B04`).
- Mayoritas video satu stage (`pos_ronda_malam`), semua kamera sepanjang `-Y` dengan kurva `_smoothstep` 2 titik; final scare `02:26` butuh aksen kamera sesuai intent (`B01`/`B02`/`A04`).
- Render terasa lama menurut Sabil (`render_shot.py:315` spawn proses Blender per shot + `CPU` hardcode, `B05`).
- Pertahankan keberhasilan: muka Bayu/Pak Darmo stabil; art direction papercraft, twist kelopak kantil `02:14` -> gelas reveal `02:26`, subtitle ASS presisi, voice acting `Varo`/`Iapetus`, dan hening `01:22-01:31`.

### Baseline repo yang perlu dipertahankan (verified @ `3c8e07e`)

Modul aktif di `main` sudah mencakup `engine/` (`scene_builder.py`, `puppet_rig.py`, `camera_rig.py`, `render_shot.py` + `compute_shot_hash`, `blender_runner.py`, `opening_audio_check.py`) dan `pipeline/` (`asset_slicer.py`, `gemini_tts.py`, `repace.py`, `sound.py`, `timeline.py`, `mux.py`, `encode.py`, `story_check.py`, `youtube_check.py`, `prompts.py`, `covers.py`, `review.py`), plus 8 tes lulus di `tests/test_phase1.py` & `tests/test_phase2.py`. Semua implementasi V3 dibangun di atas modul existing ini tanpa menulis ulang dari nol.

## D. Repository management, alignment & required rule changes

- Selaraskan `README.md` dengan CLI aktual di `pchkm.py` dan aturan aktif (`RULES.md`, `docs/01-06`). Bedakan batas teknis (`<= 2:55` Shorts, CFR `24/1`, `-14 LUFS`, `TP <= -1.5 dBTP`) dari preferensi kreatif (`2:30-2:50`, `280-320` kata, struktur cerita, ritme visual).
- Pertahankan brand lock (`channels/kemenyan-malam.yaml`), style lock (`assets/style_refs/style_lock.json`), voice lock, dan `stories/*/characters/` library. Aset boleh reuse; hindari klip/shot identik tanpa tujuan naratif tercatat.
- Dokumentasikan keputusan, regression cases, status QC 3 lapis, acceptance criteria, dan bukti verifikasi. Jangan commit rahasia, `.env`, atau media episode besar (`.gitignore`).
- Ukur waktu/biaya produksi, jumlah revisi, dan bottleneck (`B05` telemetry). Jalankan `Produce -> Publish -> Measure -> Improve` untuk produksi baru, bukan video test. Market validation belum terbukti; jangan jadikan QC teknis internal sebagai bukti minat pasar.

### Required rule changes (diterapkan di `P0-1` dan `P0-2`, setelah Commit 1)

| # | Target File & Baris | Perubahan V3 | Status |
|---|---|---|---|
| R-EMDASH | `IMPROVEMENT_PLAN.md:1,4` | Hapus 2 karakter em dash (`U+2014`) agar `pchkm.py check-repo` lulus (`0` hits). | **Selesai di Commit 1** |
| R-README-CLI | `README.md:66-75` | Sinkronkan tabel CLI dengan subcommand aktual `pchkm.py` (`slice-diorama`, `slice-kit`, `decompose-char`, `sound`, `mux`, `covers`, `check-repo`, `render`, `review`, dll.) dan tambahkan profil produksi (`oneshot_9x16`, `serial_part_9x16`, `longform_16x9`, mode `preview` vs `final`). | Dijadwalkan di `P0-1` |
| R-A01 | `RULES.md:88-89`, `docs/01:11-12`, `pipeline/story_check.py:59-68` | Turunkan target `280-320` / `240-360` kata dan `2:30-2:50` menjadi panduan referensi; pertahankan `<= 2:55` (`175s`) sebagai batas keras Shorts di `review.py:24`. | Dijadwalkan di `P0-1` |
| R-A03 | `RULES.md:91-96`, `docs/01:21-29` | Turunkan alur 4 langkah horor menjadi salah satu struktur referensi, bukan formula wajib seluruh cerita. | Dijadwalkan di `P0-1` |
| R-A04 | `RULES.md:56`, `docs/01:65`, `docs/05:18`, `docs/lessons.md:47` | Hapus aturan kaku shot maksimal `3-4 detik`; ganti dengan audit perubahan bermakna + `suspense-hold` tercatat. | Dijadwalkan di `P0-1` |
| R-A02 | `RULES.md`, `pipeline/review.py`, `pchkm.py` | Permanenkan Three-Layer QC (`Technical`, `Creative`, `Market`) dengan status terkunci & blocking exit code sesuai `docs/06-shared-schema.md`. | Dijadwalkan di `P0-2` |
| R-A09 | `RULES.md`, `docs/02`, `docs/03`, `stories/_template/` | Dokumentasikan field kontinuitas `A09`, `variants` di `story.yaml`, `attached_props`, `action_events`, dan aturan kamera B02. | Dijadwalkan di `P0-1` / `P0-4` / `P0-5` |

### Alignment notes V3 poin 7 (adopted vs deferred)

Adopted (pakai infrastruktur existing, tanpa tooling baru):
- **Decision log:** tabel decision log di `IMPROVEMENT_PLAN.md` ini menjadi log kanonik; keputusan V3+ berikutnya ditambahkan di sini, bukan membuat file log terpisah.
- **Production profiles:** profil `oneshot_9x16`, `serial_part_9x16`, `longform_16x9`, serta mode render `preview` vs `final` dibedakan jelas di `README.md`, `RULES.md`, dan parameter CLI `pchkm.py`.
- **Reusable asset library:** pakai struktur existing `story.yaml` `characters:` / `variants:`, `stories/<slug>/characters/`, dan `assets/style_refs/` + Drive. Tidak membangun registry server baru.
- **Tracking waktu/biaya + jumlah revisi:** dicatat lewat `B05` telemetry JSON per render, commit message, dan report `review.py` + `publish.md` / `qc_market.md`. Tidak membangun tracker web terpisah.

Deferred (jangan dibangun sekarang):
- Otomasi pull analitik YouTube Studio untuk Market QC (`P2-1`); Market QC dicatat manual.
- Automated face-consistency scoring / automated lip-sync (`P2-2`).
- Aturan `A03`/`A04` sebagai logika penolakan otomatis di kode (`P2-3`).

## E. Assessment sebelum implementasi

Tahap audit kode aktual sudah selesai di `pchkm-assessment-draft.md` (HEAD `3c8e07e`) dan disetujui dengan kondisi oleh Sabil pada V3. Urutan eksekusi:
`Commit 1 (V3 Plan + Locked Shared Schema) -> P0-1 -> P0-2 -> P0-3 -> P0-4 -> P0-5 -> P1-1 (B05) -> Audit Jepeng & Approval Sabil`.
**Jangan mengubah video test.** Prinsip tetap: *Story drives duration. Emotion drives acting. Narrative drives visuals. Intention drives camera. Quality drives production.*

## F. Prioritized Development Backlog (V3)

### Commit 1: Fondasi V3 & Kontrak Bersama (sekarang)
- Update `IMPROVEMENT_PLAN.md` ke V3 (`0` em dash) + kunci `docs/06-shared-schema.md` (100% sinkron dengan `horror-pipeline/references/15-shared-schema.md`).

### P0: Wajib tuntas sebelum produksi berikutnya
| # | Item | IDs | Depends on | Size |
|---|---|---|---|---|
| **P0-1** | **Repo health, rule demotions & production profiles.** Sinkronkan CLI `README.md:66-75` dengan `pchkm.py`; turunkan target kaku `A01`/`A03`/`A04` di `RULES.md`, `docs/01`, `docs/05`, `docs/lessons.md`, dan `story_check.py:59-68`; dokumentasikan production profiles & perbaiki status `check-repo`. | A01, A03, A04, D, P-M5 | Commit 1 | S |
| **P0-2** | **Permanent Three-Layer QC.** Refactor `pipeline/review.py` + `pchkm.py` menjadi 3 section independen (`technical`, `creative`, `market`), status terkunci (`PASS`/`PENDING_REVIEW`/`NEEDS_FIX`/`NOT_EVALUATED`), severity `critical | major | minor`, `reviewer != maker`, finding wajib 5 field, blocking exit code, dan pencatatan `CONCERNS` sebagai `PENDING_REVIEW`. | A02 | P0-1 | M |
| **P0-3** | **AV Sync, Whisper A06/A07 & Loudness A08.** Validator paritas `blocking.yaml` vs `build_timeline(ep)` (`<= 0.15s`), cegah silent truncate/freeze di `pipeline/mux.py:59-66`, port Whisper TTS integrity (`A07`) sebelum `tts.locked: true` + validasi mix final terhadap script, port Whisper word-timed subtitle (`A06`) dengan fallback proporsional bertanda flag di `pipeline/timeline.py:118-123` + konfirmasi RMS jeda, dan re-check/koreksi LUFS (`-14.0 +/- 1.0`, `TP <= -1.5 dBTP`) pasca-attenuation di `pipeline/encode.py:56-77` (`A08`). | A05, A06, A07, A08, P-M1, P-M2, P-M3, P-M4 | P0-2 | M |
| **P0-4** | **Semantic Action, Prop Sockets, Scale Guard & Continuity A09 (`B03`, `B04`).** Continuity manifest validator (`A09`) sesuai `docs/06-shared-schema.md`, generic `attached_props` hand/body socket di `engine/puppet_rig.py` (pertahankan `flashlight_variant`), pose/orientasi rig (`sitting`, `rot_z_deg`, `flip_x`), wire `variants` dari `story.yaml`, `expression_track`, shared `action_events` dengan kontak fisik & SFX sync `<= 0.15s`, guard skala prop metrik (menangkap gelas `0.38m` & HP `0.31m`), prop prompt style-locked di `pipeline/prompts.py`, dan sky edge blending `Z0/Z1` dengan mempertahankan tepi papercraft `Z2-Z5`. | B03, B04, A09 | P0-3 | L |
| **P0-5** | **Multi-stage & Cinematic Multi-Camera (`B01`, `B02`).** Pertahankan `scenes:` multi-stage existing di `engine/render_shot.py:157`, tambah prompt per stage di `pipeline/prompts.py` + multi-scene test (`B01`). Upgrade `engine/camera_rig.py` untuk multi-keyframe/easing (`hold`, `snap_push`), metadata `shot_type`/`eyeline`/`intent`/`reveal`/`camera_side`, setup OTS/reverse terpisah tanpa orbit paksa pada flat card, dan generalisasi `validate_camera_overscan()`. | B01, B02, A04 | P0-1 | M |

### P1: Standar & Optimasi Performa Render (`B05`)
| # | Item | IDs | Depends on | Size |
|---|---|---|---|---|
| **P1-1** | **Render performance & benchmark (`B05`).** Kunci standar final **24 FPS CFR, kamera on-ones (`--stride 1`), karakter on-twos** (`--stride 2` khusus preview). Tambah telemetry JSON, scene-batched Blender runner (`use_persistent_data` lintas shot dalam scene), cache hit/miss measurement, CPU/GPU auto-detect, IO RGB PNG untuk frame animasi opaque, dan jalankan benchmark matrix. Penurunan kualitas wajib ACC Sabil. | B05 | P0-4, P0-5 | M |

### P2: Ditunda (jangan dibangun sekarang)
| # | Item | IDs | Alasan ditunda |
|---|---|---|---|
| **P2-1** | Otomasi pull analitik YouTube Studio untuk Market QC. | A02 | Tidak ada connector API YouTube Studio; pencatatan manual di `publish.md` / `qc_market.md`. |
| **P2-2** | Automated face-consistency scoring / automated lip-sync. | B03 | Tidak diperlukan; aset papercraft + inspeksi visual manusia lebih tepat. |
| **P2-3** | Aturan `A03`/`A04` sebagai constraint hard-code. | A03, A04 | Bertentangan dengan keputusan V3 (harus berupa guidance, bukan formula kaku). |

**Explicitly out of scope (founder scope lock):** merevisi, re-cut, re-render, regenerate, atau re-upload `Kopi Pahit Pos Ronda` dan `Juru Kunci Ep. 1 Remake`.

## G. Acceptance Criteria (V3)

- **Commit 1:** `IMPROVEMENT_PLAN.md` V3 dan `docs/06-shared-schema.md` terkunci, `0` em dash, `pchkm.py check-repo` exit `0`, `pytest tests/` lulus.
- **P0-1:** `README.md` sinkron dengan `pchkm.py --help`; `story_check.py` tidak menolak/memberi penalti blokir semata karena jumlah kata one-shot/serial; `RULES.md` & `docs/01,05,lessons` selaras dengan `A01`/`A03`/`A04` sebagai panduan dan `<= 2:55` sebagai batas teknis Shorts.
- **P0-2:** `pchkm.py review` mengeluarkan section `technical`, `creative`, `market` terpisah dengan status terkunci dan field finding wajib (`timestamp`, `severity` `critical|major|minor`, `evidence`, `decision`, `reviewer != maker`); `NEEDS_FIX` atau `PENDING_REVIEW` di `technical`/`creative` mengembalikan exit non-zero untuk kesiapan publish; `market` default `NOT_EVALUATED` tidak memblokir.
- **P0-3:** WAV berulang/false-start ditolak oleh cek TTS integrity (`A07`) sebelum `tts.locked: true`; subtitle SRT memakai measured Whisper word timings (`A06`) dengan fallback proporsional bertanda flag di `review.py`; drift durasi `blocking.yaml` vs `build_timeline(ep)` `> 0.15s` gagal validasi; `mux_final_video` error jika durasi video vs audio melenceng; `encode.py` / `review.py` menjamin file final memenuhi `-14.0 +/- 1.0 LUFS` dan `TP <= -1.5 dBTP` (`A08`).
- **P0-4:** Rig mendukung `attached_props` pada `arm_lower_L/R`/`torso`/`head_neutral` + `flashlight_variant` lama tetap jalan; pose/orientasi (`sitting`, `rot_z_deg`, `flip_x`), `variants` dari `story.yaml`, dan `expression_track` berfungsi; `action_events` memverifikasi sinkronisasi dampak SFX `<= 0.15s`; guard skala prop metrik menolak gelas `0.38m` & HP `0.31m`; Continuity Manifest validator (`A09`) memverifikasi 10 field terkunci; `prompts.py` menghasilkan prompt prop style-locked; `Z0/Z1` atmospheric blend mengurangi garis potong keras tanpa merusak tepi papercraft `Z2-Z5`.
- **P0-5:** `prompts.py` menghasilkan prompt per stage dari `blocking.yaml`; `camera_rig.py` mendukung multi-keyframe `hold` + `snap_push` pada 24 FPS on-ones; fixture 2-stage reverse/OTS lulus `validate_camera_overscan()` yang digeneralisasi dan pengecekan `camera_side` / 180-deg tanpa orbit paksa flat card; `ffprobe` memastikan strict `24/1` CFR `yuv420p`.
- **P1-1 (`B05`):** Benchmark harness mencatat metrik JSON (`wall_sec`, `blender_boot_sec`, `render_sec`, `encode_sec`, `sec_per_frame`, `sec_per_output_min`, `cache_hit`, `peak_rss_mb`); scene-batched runner lebih cepat dibanding cold-boot per shot tanpa regresi visual; standar final tetap terkunci `--stride 1` (kamera 24 FPS on-ones, rig 12 FPS on-twos), `--stride 2` hanya diizinkan saat mode preview.

## H. Regression Test & Benchmark Plan (V3)

**Prinsip keras:** `stories/kopi-pahit-pos-ronda/` tidak pernah diregenerasi, di-render ulang, atau diubah medianya. Tes pilot hanya bersifat read-only atas YAML/konfigurasi yang sudah ada.

1. **Test Suite Existing (wajib tetap lulus):** seluruh tes di `tests/test_phase1.py` dan `tests/test_phase2.py`.
2. **Read-Only Regression Assertions (`kopi-pahit-pos-ronda`):** muat YAML pilot secara read-only dan pastikan validator baru menangkap deterministik:
   - `prop_gelas_kantil` `0.38m` (skala prop metrik `B04`),
   - `prop_hp_keranda` `0.31m` unparented (`B04`),
   - `s03_kentongan_bulb` tidak sinkron (`sound.yaml` `0.0s` vs `wind_sway.bursts` `[1.4, 5.2, 9.2]` vs `rig_anim` `[1.1, 4.9, 8.9]`, `B03`),
   - `variants` di `story.yaml` yang sebelumnya tidak terhubung (`P-M5`).
3. **Synthetic Fixtures (unit & integration tanpa network/GPU wajib):**
   - `test_three_layer_qc_blocking` (`A02` / `P0-2`),
   - `test_av_sync_whisper_and_loudness` (`A05`/`A06`/`A07`/`A08` / `P0-3`),
   - `test_continuity_prop_socket_and_action_sync` (`A09`/`B03`/`B04` / `P0-4`),
   - `test_multi_stage_and_camera_curves` (`B01`/`B02` / `P0-5`),
   - `test_render_cache_and_telemetry` bila Blender tersedia di environment (`B05` / `P1-1`).
4. **Benchmark Matrix (`B05`):** perbandingan profil `preview` (`0.5x`, `samples=4-8`, `--stride 2`) vs `final` (`1.0x`, `samples=16-24`, `--stride 1` kamera on-ones & rig on-twos), cold-boot per shot vs scene-batched (`use_persistent_data = True`), cache hit vs miss, `RGBA` vs `RGB` PNG, dan CPU vs GPU bila GPU tersedia.

## I. Cross-Repo Coordination (`PCHKM` <-> `horror-pipeline`)

- **Shared contract 100% identik:** `docs/06-shared-schema.md` di `PCHKM` mengunci nama section (`Technical`, `Creative`, `Market`), status (`PASS`, `PENDING_REVIEW`, `NEEDS_FIX`, `NOT_EVALUATED`), field finding wajib (`timestamp`, `severity` = `critical | major | minor`, `evidence`, `decision`, `reviewer`), dan 10 field kontinuitas (`character`, `wardrobe`, `props`, `posture`, `location_time`, `action`/`transition`, `shot_type`, `eyeline`, `intent`, `reveal`) yang identik secara kontrak dengan `horror-pipeline/references/15-shared-schema.md`.
- **Tiga catatan pemetaan khusus sisi `PCHKM` (tetap patuh 100% pada kontrak bersama):**
  1. Di `PCHKM`, shot list hidup di `blocking.yaml` (`shots[]`), sehingga `shot_type`, `eyeline`, `intent`, dan `reveal` dibaca dari `blocking.yaml` (dan opsional di `script.yaml` beat). Untuk `character`, `speaker: narrator` merujuk ke `gemini_voices.narrator` sehingga tidak mewajibkan asset gambar turnaround, sedangkan karakter fisik di `story.yaml` wajib punya asset referensi.
  2. Untuk `B02` `OTS`/`reverse`, `shot_type` tetap memakai 7 nilai enum terkunci di `docs/06-shared-schema.md` (`over-the-shoulder`, `medium`, `close-up`, dll.), sedangkan parameter sudut reverse dan `camera_side` diletakkan pada konfigurasi kamera `PCHKM` di `blocking.yaml`.
  3. Versi terkunci di `PCHKM` (`docs/06-shared-schema.md`) membersihkan karakter em dash (`U+2014`) dari teks deskriptif agar `pchkm.py check-repo` tetap hijau tanpa mengubah satu pun nama field, enum, atau aturan gate.
- **Keselarasan skala severity lintas repo (tanggapan atas catatan §I `horror-pipeline`):** `PCHKM` sepakat untuk menyelaraskan tingkat severity antara `B03` (toleransi `action_events` impact `<= 0.15s`) dan `A05` (drift durasi `blocking.yaml` vs `build_timeline` `> 0.15s` & cakupan beat) saat implementasi bersama `A02` / `P0-2`, sehingga kelas cacat sinkronisasi serupa di kedua repo memicu tingkat severity yang konsisten (`critical` untuk media/audio rusak atau desync berat yang membahayakan rilis, `major` untuk deviasi beat/aksi yang butuh perbaikan, `minor` untuk temuan kosmetik).
