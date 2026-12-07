# Master Improvement Plan V3: Kemenyan Malam (PCHKM)

Tanggal: 7 Desember 2026
Status: **APPROVED WITH MINOR CORRECTIONS**, keputusan Sabil berdasarkan audit Jepeng (7 Des 2026); lanjut implementasi bertahap tanpa approval per commit selama dalam scope. Final release tetap menunggu audit Jepeng dan ACC Sabil.
Sumber: production test Kopi Pahit Pos Ronda (`PCHKM`), Juru Kunci Ep. 1 Remake Part 1-4 (`horror-pipeline`), feedback Sabil, Aboy, Agoy, dan audit Jepeng.
Keputusan V3 & Audit: Discord `#general`, 7 Des 2026, pesan `1579424890891669595` (V3 Part 1/2), `1579425140435853313` (V3 Part 2/2), `1579443619662794853` (7 koreksi audit Jepeng), dan `1579443659307491381` (8 acceptance criteria tambahan).
Audit dasar: `pchkm-assessment-draft.md` (Agoy, 7 Des 2026, audit repo di HEAD `3c8e07e`).
Versi sebelumnya: V2 (7 Des 2026, commit `3c8e07e`). V3 menggantikan V2 sebagai dokumen backlog dan rencana implementasi yang berlaku.

## Decision log (perubahan dari V2 ke V3 & Koreksi Audit Jepeng)

| # | Keputusan V3 | Dampak terhadap V2 / Rencana Awal |
|---|---|---|
| 1 | Status naik dari backlog yang didokumentasikan menjadi **APPROVED WITH CONDITIONS**. | Implementasi dimulai bertahap per item, dengan commit terpisah, regression test, acceptance criteria, dan benchmark. Bukti implementasi, hasil tes, dan unresolved issues dilaporkan untuk audit Jepeng dan approval Sabil. |
| 2 | **A01, A03, A04 menjadi panduan referensi, bukan kewajiban kaku.** `<= 2:55` (`175s`) tetap batas internal Shorts di `review.py:24`. | `PCHKM` masih mengunci target kaku di `RULES.md:56,88-96`, `docs/01:11-12,21-29,65`, `docs/05:18`, `docs/lessons.md:47`, dan `story_check.py:59-68`. Semua diturunkan jadi guidance di `P0-1`. Intentional hold diperbolehkan dan dicatat. |
| 3 | **A05 ditegaskan:** shot coverage berdasar durasi TTS aktual; cegah freeze, loop identik, dan truncation yang tidak disengaja. | Diikat ke validasi `blocking.yaml` vs `build_timeline(ep)` dan penolakan silent truncate di `pipeline/mux.py:59-66` (`P0-3`). |
| 4 | **Shared P0 baru: A06, A07, A08, A09.** A06 Whisper word timing; A07 TTS integrity; A08 Final loudness validation; A09 Continuity Manifest. | Melipat gap baru assessment `P-M1` (`A06`) dan `P-M2` (`A07`), serta menaikkan `A08` (`P-M4`) dan `A09` menjadi P0 wajib. |
| 5 | **Aturan validasi A06-A09:** validasi WAV terhadap approved script sebelum `tts.locked: true`; validasi mix final terhadap script; cache transkrip; flag fallback/error tanpa otomatis mengubah naskah; ukur LUFS `-14.0 +/- 1.0` dan `TP <= -1.5 dBTP` pada file final pasca seluruh pemrosesan. | Menggantikan pengecekan loudness pra-attenuation (`pipeline/encode.py:56-77` tidak lagi lolos tanpa re-check LUFS setelah downward gain). |
| 6 | **Three-Layer QC dipermanenkan** (`technical`, `creative`, `market`) dengan status terkunci (`PASS`, `PENDING_REVIEW`, `NEEDS_FIX`, `NOT_EVALUATED`), severity terkunci `critical | major | minor`, dan `reviewer != maker`. | Menggantikan enum `BLOCKER/MAJOR/MINOR` di draft assessment agar identik 100% dengan `docs/06-shared-schema.md`. |
| 7 | **P0-1 sampai P0-5 + B01-B04 disetujui sesuai spesifikasi V3.** | `B01` mempertahankan `scenes:` existing (`engine/render_shot.py:157`) + prompt per stage (`pipeline/prompts.py`) + multi-scene test; `B02` OTS/reverse tanpa orbit paksa flat card, multi-keyframe/easing, overscan; `B03/B04` pose, orientasi, variants, `expression_track`, prop socket, skala, sky blend, style prop, `action_events` + SFX sync `<= 0.15s`. |
| 8 | **B05 dikunci untuk output final:** final wajib **24 FPS CFR, kamera on-ones (`--stride 1`), karakter on-twos**; `--stride 2` hanya untuk preview. | Benchmark CPU/GPU, scene-batched Blender runner (`use_persistent_data`), cache hit/miss, dan IO RGB PNG dijalankan di `P1-1`; penurunan kualitas apa pun wajib ACC Sabil. |
| 9 | **Shared schema dikunci sebelum coding (`docs/06-shared-schema.md`).** | Selaras 100% secara kontrak dengan `horror-pipeline/references/15-shared-schema.md`, nol em dash agar `pchkm.py check-repo` lulus. |
| 10 | **Alignment V3 poin 7** (dokumentasi, decision log, production profiles, reusable asset library, tracking waktu/biaya + jumlah revisi; pakai modul existing, hindari overengineering) dicatat di §D. | Dicatat langsung sebagai infrastruktur existing tanpa overengineering. |
| 11 | **Koreksi Audit Jepeng (7 Des 2026, APPROVED WITH MINOR CORRECTIONS):** (a) `A07` rasio word-count `0.6-1.6` bukan satu-satunya indikator, wajib validasi isi, missing/extra words, false start, repetition, dan review transkrip Whisper ambigu; (b) `docs/06-shared-schema.md` mengunci `intent` **wajib per shot**, memisahkan `reveal` menjadi struktur `{type, timing}`, serta mengunci casing field/enum/severity lintas repo; (c) Release gate memblokir publish untuk missing QC, `PENDING_REVIEW`, `NEEDS_FIX`, atau status tidak valid tanpa override teknis; (d) Regression mewajibkan fixture lama cacat terdeteksi gagal dan fixture baru valid lulus tanpa mengubah video test; (e) Verifikasi subtitle timing pada setiap output final (termasuk vertical dengan hook/edit berbeda); (f) Standar final FPS PCHKM berlaku sejak awal, bukan menunggu optimasi B05. | Diterapkan langsung ke `docs/06-shared-schema.md`, `IMPROVEMENT_PLAN.md`, dan cakupan `P0-1`..`P0-5`. |
| 12 | **8 Acceptance Criteria Tambahan & 5-Level Audit Jepeng:** (1) QC `PASS` terikat hash output final (perubahan media/audio/subtitle/visual membatalkan QC terkait); (2) Missing continuity data relevan tidak boleh `PASS`; (3) Subtitle proportional fallback wajib diverifikasi sebelum publish (bukan sekadar flagged); (4) Deteksi unintended freeze tidak hanya mengandalkan threshold `>= 5s` (shot coverage + Creative QC wajib); (5) Identical clip reuse dicek sepanjang seluruh video (callback tercatat); (6) Final loudness validation berlaku di seluruh output final (one-shot, vertical, long-form); (7) Wajib integration test + regression fixture + bukti visual/audio output, bukan unit test saja; (8) Track total production lead time dari approved script sampai ready-to-publish. Audit akhir memakai tangga: `Documented` / `Implemented` / `Unit Tested` / `Integration Tested` / `Output Verified`. | Menjadi syarat keras di `P0-2`, `P0-3`, `P0-4`, `P0-5`, dan `P1-1`. |

## Keputusan founder (scope lock, tetap berlaku di V3)

- Kedua video test (`Kopi Pahit Pos Ronda` dan `Juru Kunci Ep. 1 Remake`) adalah production test dan regression case, bukan deliverable yang harus diperbaiki. **Dilarang keras merevisi, regenerate, remake, atau render ulang kedua video test tersebut.**
- Fokus pada root cause dan perbaikan permanen pipeline untuk produksi berikutnya. Pertahankan brand, karakter, art/style lock, voice lock (`Varo` / `Aoede` / `Vindemiatrix`), dan keputusan yang sudah disetujui.
- Audit kode dan aturan aktual dahulu. Gunakan modul yang sudah ada; hindari duplikasi, merger repo, refactoring besar, dan overengineering tanpa kebutuhan.
- Eksekusi bertahap sesuai backlog dengan commit terpisah, regression test, integration test, bukti output visual/audio, dan laporan progres standar (`Completed / In Progress / Remaining`, `Commit SHA`, `Test results`, `Blockers`, `Production readiness`). Eskalasi hanya untuk blocker, perubahan arsitektur, perubahan keputusan founder, atau penurunan kualitas. Final release tetap menunggu audit Jepeng dan ACC Sabil.

## A. Shared improvements (kedua repo)

| ID | Prioritas | Improvement | Acceptance criteria (V3 + Audit Jepeng) & lokasi PCHKM |
|---|---|---|---|
| A01 | P0 | Story-driven duration | Durasi one-shot dan jumlah kata/scene mengikuti cerita. Target `2:30-2:50` dan `280-320` kata adalah **guidance, bukan kewajiban**. Batas teknis tetap dihormati: **`<= 2:55` (`175s`) di `pipeline/review.py:24` adalah batas keras YouTube Shorts**, bukan target naratif. Jika cerita melampaui format, pilih format yang sesuai. Di `PCHKM` (`P0-1`), turunkan aturan kaku di `RULES.md:88-89`, `docs/01:11-12`, dan `pipeline/story_check.py:59-68`. |
| A02 | P0 | Permanent Three-Layer QC | Lihat §B dan `docs/06-shared-schema.md`. `technical`, `creative`, dan `market` punya status terpisah; missing QC, `PENDING_REVIEW`, `NEEDS_FIX`, atau status invalid memblokir publish; `PASS` terikat hash output final (`bundle_sha256`); tidak ada override kegagalan teknis; catat total production lead time. Di `P0-2` (`pipeline/review.py` + `pchkm.py`). |
| A03 | P1 | Narrative formula variation (guidance) | Formula `anomali -> penyangkalan -> eskalasi -> double-twist` hanya referensi, bukan pola wajib. Turunkan aturan wajib di `RULES.md:91-96` dan `docs/01:21-29` menjadi referensi di `P0-1` tanpa mematikan pemeriksaan hook, payoff, kausalitas, dan de-slop. |
| A04 | P1 | Visual pacing standard (guidance) | Audit perubahan bermakna dalam shot (aksi, ekspresi, informasi, framing). Hapus aturan kaku "maksimal 3-4 detik" di `RULES.md:56`, `docs/01:65`, `docs/05:18`, dan `docs/lessons.md:47` di `P0-1`. Intentional suspense hold diperbolehkan dan dicatat (`suspense-hold`). |
| A05 | P0 | Audio-visual synchronization | Rencanakan shot coverage dari **durasi TTS aktual** (`build_timeline(ep)` di `pipeline/timeline.py:29-71`). Deteksi unintended freeze tidak hanya memakai threshold `>= 5s`, tetapi memvalidasi coverage shot/beat secara ketat dan Creative QC. Identical clip/shot reuse diperiksa sepanjang seluruh video (bukan hanya consecutive reuse; callback sah harus tercatat). Di `P0-3`, validasi paritas `blocking.yaml` vs `build_timeline(ep)` dan tolak silent truncate `-t` di `pipeline/mux.py:59-66`. |
| A06 | P0 | **Whisper word timing (BARU V3)** | Subtitle memakai **measured Whisper word timings** pada setiap output final (termasuk vertical `9:16` yang punya hook atau edit berbeda), bukan penyebaran proporsional di `pipeline/timeline.py:118-123` (`P-M1`). Proportional spread hanya fallback per beat bertanda flag, dan **wajib diverifikasi manusia sebelum publish** (bukan hanya flagged). Cache transkrip; flag fallback/error; jangan otomatis mengubah naskah; konfirmasi RMS untuk kata setelah jeda. |
| A07 | P0 | **TTS integrity (BARU V3)** | **Validasi setiap WAV narasi terhadap approved script sebelum `tts.locked: true`** dan validasi mix final terhadap script (`P-M2`). Rasio word-count `0.6-1.6` bukan satu-satunya indikator: wajib validasi kesesuaian isi kata, missing/extra words, false start, pengulangan frasa dalam satu take, dan tandai transkripsi Whisper yang ambigu untuk review. WAV yang gagal ditolak sebelum lock/build. Cache transkrip; jangan otomatis mengubah naskah. |
| A08 | P0 | **Final loudness validation (BARU V3)** | **Ukur `-14.0 +/- 1.0 LUFS` dan `TP <= -1.5 dBTP` pada seluruh output final** (one-shot, vertical, dan long-form) setelah seluruh pemrosesan (pasca-`ensure_aac_peak_ceiling` di `pipeline/encode.py:56-77` dan pasca-mux). Di `P0-3`, re-check/koreksi linear pasca-attenuation dan gagalkan di `review.py` bila di luar pita. |
| A09 | P0 | **Continuity Manifest (BARU V3)** | Manifest kontinuitas mengikuti skema terkunci `docs/06-shared-schema.md`: `character`, `wardrobe`, `props` (`state`/`owner`/`location`), `posture`, `location_time`, `action`/`transition`, `shot_type`, `eyeline`, **`intent` wajib per shot**, dan **`reveal` terstruktur `{type, timing}`**. **Missing relevant continuity data tidak boleh dianggap `PASS`.** Validator `check` memverifikasi karakter fisik di `story.yaml` + aset referensinya (kecuali `narrator` suara), perubahan state prop dengan transisi sah, serta identical reuse lintas video. |

## B. Three-Layer QC: PERMANEN (V3)

Aturan mengikat yang berlaku untuk semua produksi berikutnya, diselaraskan penuh dengan `docs/06-shared-schema.md` dan `horror-pipeline/references/15-shared-schema.md`:

1. **Technical QC (`technical`)**: integritas media, durasi dan coverage AV, deteksi freeze/silence (bukan hanya `>= 5s`), FPS/CFR (`24/1`, `yuv420p`), resolusi/orientasi, audio loudness/peak (`A08` pada semua format final one-shot/vertical/long-form), opening audio `0-3s`, subtitle overlap/duplikasi/readability/timing (`A06` pada setiap output final, verifikasi wajib bila ada fallback proporsional), mapping beat/asset, identical clip reuse sepanjang video, skala prop metrik, serta render integrity. **Wajib `PASS` sebelum publish; tidak ada override teknis.**
2. **Creative QC (`creative`)**: story, hook/payoff, pacing, variasi shot/kamera, staging, acting, character/style lock, wardrobe, prop state & attachment, plot continuity (tanpa missing data relevan), narrative-visual alignment, camera reveal timing, dan atmosfer. Review frame dan playback pada beat relevan (contact sheet saja tidak cukup untuk menilai gerak/audio). **Wajib `PASS` sebelum publish.**
3. **Market QC (`market`)**: hipotesis audience dan packaging sebelum publish; setelah publish evaluasi `CTR` bila tersedia, `retention`, `average view duration` (`AVD`), `completion`, `engagement`, `returning viewers`, dan komentar (catat format, sumber data, periode, dan ukuran sampel). Status `NOT_EVALUATED` bila belum ada data. **Market `NOT_EVALUATED` tidak memblokir publish.**

Aturan status, hash-binding, temuan, lead time, dan gate:

- Status terkunci per section: `PASS`, `PENDING_REVIEW`, `NEEDS_FIX`, `NOT_EVALUATED` (`NOT_EVALUATED` hanya sah untuk `market`; pada `technical` atau `creative`, missing QC, `PENDING_REVIEW`, `NEEDS_FIX`, dan status tidak valid/tidak dikenal semuanya memblokir publish).
- **QC `PASS` wajib terikat hash output final (`bundle_sha256`):** setiap perubahan pada video, audio, subtitle, atau manifest/visual membatalkan QC terkait (`PENDING_REVIEW`, memblokir publish).
- **Finding wajib** punya 5 field (`snake_case`): `timestamp`, `severity` (`critical | major | minor`), `evidence`, `decision`, `reviewer`.
- **Independent reviewer bukan pembuat video** (`reviewer != maker`, Aboy atau Jepeng untuk `PCHKM`). Jangan klaim sudah menonton/mendengar jika belum.
- **Total production lead time** dicatat dari timestamp approved script hingga ready-to-publish.

## C. PCHKM-specific improvements (`B01-B05`)

PIC: Agoy; independent review oleh Aboy atau Jepeng, final approval Sabil.
**`P0-1` s.d. `P0-5` (mencakup `A06-A09`, `B01-B04`) wajib tuntas sebelum produksi berikutnya; standar final 24 FPS CFR kamera on-ones (`--stride 1`) dan karakter on-twos berlaku sejak awal.**

| ID | Prioritas V3 | Improvement | Acceptance criteria (V3 + Audit Jepeng) |
|---|---|---|---|
| B01 | **P0** (`P0-5`) | Multi-stage environment | Pertahankan dukungan `scenes:` multi-stage yang sudah ada di `engine/render_shot.py:157`. Perluas `pipeline/prompts.py` agar menghasilkan prompt diorama per stage dari `blocking.yaml` (bukan hanya 1 `--location`), tambah validasi aset/lighting lintas scene, dan verifikasi lewat fixture multi-scene (`P0-5`). |
| B02 | **P0** (`P0-5`) | Cinematic multi-camera | Upgrade `engine/camera_rig.py` untuk multi-keyframe spline/easing (`smoothstep`, `linear`, `hold`, `ease_in`, `ease_out`, `snap_push`), metadata `shot_type` (7 nilai terkunci `docs/06-shared-schema.md`), `eyeline`, **`intent` wajib per shot**, **`reveal: {type, timing}` terstruktur**, serta `camera_side` untuk B02 `OTS`/`reverse`. Sediakan setup stage reverse/OTS terpisah agar tidak melakukan orbit paksa pada flat 2.5D card (`> 35 deg`), plus generalisasi `validate_camera_overscan()` di `engine/camera_rig.py` untuk kamera bersudut/reverse. |
| B03 | **P0** (`P0-4`) | Semantic action synchronization | Upgrade `engine/puppet_rig.py` & `engine/render_shot.py`: switcher pose & orientasi (`standing`, `sitting`, `back`, `profile`, `rot_z_deg`, `flip_x`), wire `variants` dari `story.yaml`, `expression_track` multi-keyframe (menggantikan `tense_after_sec` skalar), dan shared `action_events` yang menautkan keyframe rig, impuls prop, kontak fisik nyata, serta `sound.yaml` SFX dengan sinkronisasi `<= 0.15s` untuk benturan perkusif. |
| B04 | **P0** (`P0-4`) | Prop & environment integrity | Tambah `attached_props` socket generik di `engine/puppet_rig.py` (parent ke `arm_lower_L/R`, `torso`, `head_neutral`) sambil mempertahankan `flashlight_variant` untuk kompatibilitas Demo V2; tambah guard skala prop metrik (menangkap gelas `0.38m` dan HP `0.31m` pada regresi read-only Kopi Pahit); tambah builder prop prompt style-locked di `pipeline/prompts.py`; tambah atmospheric sky edge blending pada `Z0/Z1` dengan tetap mempertahankan tepi papercraft taktil di `Z2-Z5`; terapkan validator Continuity Manifest `A09`. |
| B05 | **P1** (`P1-1`) | Render performance | **Standar final 24 FPS CFR, kamera on-ones (`--stride 1`), karakter on-twos berlaku sejak awal (bukan menunggu B05).** `--stride 2` hanya diizinkan untuk mode preview. Bangun benchmark harness CPU/GPU (`wall_sec`, `blender_boot_sec`, `render_sec`, `encode_sec`, `sec_per_frame`, `sec_per_output_min`, `peak_rss_mb`), scene-batched Blender runner (`use_persistent_data = True` lintas shot dalam scene yang sama), pengukuran cache hit/miss, opsi GPU auto-detect, IO `RGB` PNG untuk frame animasi opaque, dan pencatatan lead time produksi. Penurunan kualitas apa pun wajib ACC Sabil. |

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

- Selaraskan `README.md` dengan CLI aktual di `pchkm.py` dan aturan aktif (`RULES.md`, `docs/01-06`). Bedakan batas teknis (`<= 2:55` Shorts, CFR `24/1` kamera on-ones `--stride 1`, `-14 LUFS`, `TP <= -1.5 dBTP`) dari preferensi kreatif (`2:30-2:50`, `280-320` kata, struktur cerita, ritme visual).
- Pertahankan brand lock (`channels/kemenyan-malam.yaml`), style lock (`assets/style_refs/style_lock.json`), voice lock, dan `stories/*/characters/` library. Aset boleh reuse; identical clip/shot reuse diperiksa sepanjang seluruh video dan hanya sah bila tercatat sebagai callback.
- Dokumentasikan keputusan, regression cases, status QC 3 lapis, acceptance criteria, dan bukti verifikasi. Jangan commit rahasia, `.env`, atau media episode besar (`.gitignore`).
- Track total production lead time dari approved script hingga ready-to-publish (`production_lead_time` di `review.py`), selain waktu render (`B05`). Jalankan `Produce -> Publish -> Measure -> Improve` untuk produksi baru, bukan video test. Market validation belum terbukti; jangan jadikan QC teknis internal sebagai bukti minat pasar.

### Required rule changes (diterapkan di `P0-1` dan `P0-2`, setelah Commit 1)

| # | Target File & Baris | Perubahan V3 | Status |
|---|---|---|---|
| R-EMDASH | `IMPROVEMENT_PLAN.md:1,4` | Hapus 2 karakter em dash (`U+2014`) agar `pchkm.py check-repo` lulus (`0` hits). | **Selesai di Commit 1** |
| R-README-CLI | `README.md:66-75` | Sinkronkan tabel CLI dengan subcommand aktual `pchkm.py` (termasuk `release-check`) dan tambahkan profil produksi (`oneshot_9x16`, `serial_part_9x16`, `longform_16x9`, mode `preview` vs `final` dengan standar CFR 24 on-ones berlaku sejak awal). | Dijadwalkan di `P0-1` / `P0-2` |
| R-A01 | `RULES.md:88-89`, `docs/01:11-12`, `pipeline/story_check.py:59-68` | Turunkan target `280-320` / `240-360` kata dan `2:30-2:50` menjadi panduan referensi; pertahankan `<= 2:55` (`175s`) sebagai batas keras Shorts di `review.py:24`. | Dijadwalkan di `P0-1` |
| R-A03 | `RULES.md:91-96`, `docs/01:21-29` | Turunkan alur 4 langkah horor menjadi salah satu struktur referensi, bukan formula wajib seluruh cerita. | Dijadwalkan di `P0-1` |
| R-A04 | `RULES.md:56`, `docs/01:65`, `docs/05:18`, `docs/lessons.md:47` | Hapus aturan kaku shot maksimal `3-4 detik`; ganti dengan audit perubahan bermakna + `suspense-hold` tercatat. | Dijadwalkan di `P0-1` |
| R-A02 | `RULES.md`, `pipeline/review.py`, `pchkm.py` | Permanenkan Three-Layer QC (`technical`, `creative`, `market`) dengan status terkunci, hash-binding, lead-time metadata, & blocking exit code sesuai `docs/06-shared-schema.md`. | Dijadwalkan di `P0-2` |
| R-A09 | `RULES.md`, `docs/02`, `docs/03`, `stories/_template/` | Dokumentasikan field kontinuitas `A09` (`intent` wajib per shot, `reveal: {type, timing}`), `variants` di `story.yaml`, `attached_props`, `action_events`, dan aturan kamera B02. | Dijadwalkan di `P0-1` / `P0-4` / `P0-5` |

### Alignment notes V3 poin 7 (adopted vs deferred)

Adopted (pakai infrastruktur existing, tanpa tooling baru):
- **Decision log:** tabel decision log di `IMPROVEMENT_PLAN.md` ini menjadi log kanonik.
- **Production profiles:** profil `oneshot_9x16`, `serial_part_9x16`, `longform_16x9`, serta mode render `preview` vs `final` dibedakan jelas di `README.md`, `RULES.md`, dan CLI `pchkm.py`.
- **Reusable asset library:** pakai struktur existing `story.yaml` `characters:` / `variants:`, `stories/<slug>/characters/`, dan `assets/style_refs/` + Drive.
- **Tracking waktu/biaya + total production lead time + jumlah revisi:** dicatat lewat `production_lead_time` di `review.py`, `B05` telemetry JSON per render, commit message, dan `publish.md` / `qc_market.md`.

Deferred (jangan dibangun sekarang):
- Otomasi pull analitik YouTube Studio untuk Market QC (`P2-1`); Market QC dicatat manual.
- Automated face-consistency scoring / automated lip-sync (`P2-2`).
- Aturan `A03`/`A04` sebagai logika penolakan otomatis di kode (`P2-3`).

## E. Assessment sebelum implementasi

Tahap audit kode aktual sudah selesai di `pchkm-assessment-draft.md` (HEAD `3c8e07e`) dan disetujui dengan koreksi audit oleh Sabil/Jepeng. Urutan eksekusi:
`Commit 1 -> Koreksi Audit V3 -> P0-1 -> P0-2 -> P0-3 -> P0-4 -> P0-5 -> P1-1 (B05) -> Audit Jepeng (Documented/Implemented/Unit Tested/Integration Tested/Output Verified) & Approval Sabil`.
**Jangan mengubah video test.** Prinsip tetap: *Story drives duration. Emotion drives acting. Narrative drives visuals. Intention drives camera. Quality drives production.*

## F. Prioritized Development Backlog (V3)

### Fondasi V3 & Koreksi Audit (Wave 1 Awal)
- `IMPROVEMENT_PLAN.md` V3 + `docs/06-shared-schema.md` terkunci (`0` em dash) termasuk 7 koreksi audit dan 8 acceptance criteria tambahan dari Jepeng.

### P0: Wajib tuntas sebelum produksi berikutnya
| # | Item | IDs | Depends on | Size |
|---|---|---|---|---|
| **P0-1** | **Repo health, rule demotions & production profiles.** Sinkronkan CLI `README.md:66-75` dengan `pchkm.py`; turunkan target kaku `A01`/`A03`/`A04` di `RULES.md`, `docs/01`, `docs/05`, `docs/lessons.md`, dan `story_check.py:59-68`; dokumentasikan production profiles & standar final FPS sejak awal. | A01, A03, A04, D, P-M5 | Fondasi V3 | S |
| **P0-2** | **Permanent Three-Layer QC & Hash-Bound Gate.** Refactor `pipeline/review.py` + `pchkm.py` menjadi 3 section independen (`technical`, `creative`, `market`), status terkunci (`PASS`/`PENDING_REVIEW`/`NEEDS_FIX`/`NOT_EVALUATED`), severity `critical | major | minor`, `reviewer != maker`, finding wajib 5 field, hash-binding `PASS` (`bundle_sha256`), blocking release gate (missing/pending/needs_fix/invalid status), `CONCERNS` -> `PENDING_REVIEW`, serta tracking `production_lead_time`. | A02 | P0-1 | M |
| **P0-3** | **AV Sync, Whisper A06/A07 & Loudness A08.** Validator paritas `blocking.yaml` vs `build_timeline(ep)` (`<= 0.15s`) + deteksi unintended freeze (shot coverage, tidak hanya threshold `>= 5s`), cegah silent truncate/freeze di `pipeline/mux.py:59-66`, port Whisper TTS integrity (`A07`: isi kata, missing/extra words, false start, repetition, flag transkrip ambigu, bukan hanya rasio `0.6-1.6`) sebelum `tts.locked: true` + validasi mix final, port Whisper word-timed subtitle (`A06`) pada setiap output final termasuk vertical berbeda dengan verifikasi wajib bila fallback proporsional aktif, dan re-check/koreksi LUFS (`-14.0 +/- 1.0`, `TP <= -1.5 dBTP`) pasca-attenuation di seluruh output final (`one-shot`, `vertical`, `long-form`). | A05, A06, A07, A08, P-M1, P-M2, P-M3, P-M4 | P0-2 | M |
| **P0-4** | **Semantic Action, Prop Sockets, Scale Guard & Continuity A09 (`B03`, `B04`).** Continuity manifest validator (`A09`) sesuai `docs/06-shared-schema.md` (menolak missing continuity data relevan, memeriksa identical reuse sepanjang video), generic `attached_props` hand/body socket di `engine/puppet_rig.py` (pertahankan `flashlight_variant`), pose/orientasi rig (`sitting`, `rot_z_deg`, `flip_x`), wire `variants` dari `story.yaml`, `expression_track`, shared `action_events` dengan kontak fisik & SFX sync `<= 0.15s`, guard skala prop metrik (menangkap gelas `0.38m` & HP `0.31m`), prop prompt style-locked di `pipeline/prompts.py`, dan sky edge blending `Z0/Z1` dengan mempertahankan tepi papercraft `Z2-Z5`. | B03, B04, A09 | P0-3 | L |
| **P0-5** | **Multi-stage & Cinematic Multi-Camera (`B01`, `B02`).** Pertahankan `scenes:` multi-stage existing di `engine/render_shot.py:157`, tambah prompt per stage di `pipeline/prompts.py` + multi-scene test (`B01`). Upgrade `engine/camera_rig.py` untuk multi-keyframe/easing (`hold`, `snap_push`), metadata `shot_type`, `eyeline`, `intent` wajib per shot, `reveal: {type, timing}` terstruktur, `camera_side`, setup OTS/reverse terpisah tanpa orbit paksa pada flat card, dan generalisasi `validate_camera_overscan()`. | B01, B02, A04 | P0-1 | M |

### P1: Standar & Optimasi Performa Render (`B05`)
| # | Item | IDs | Depends on | Size |
|---|---|---|---|---|
| **P1-1** | **Render performance & benchmark (`B05`).** Standar final **24 FPS CFR, kamera on-ones (`--stride 1`), karakter on-twos** berlaku sejak awal (`--stride 2` khusus preview). Tambah telemetry JSON, scene-batched Blender runner (`use_persistent_data` lintas shot dalam scene), cache hit/miss measurement, CPU/GPU auto-detect, IO RGB PNG untuk frame animasi opaque, dan jalankan benchmark matrix. Penurunan kualitas wajib ACC Sabil. | B05 | P0-4, P0-5 | M |

### P2: Ditunda (jangan dibangun sekarang)
| # | Item | IDs | Alasan ditunda |
|---|---|---|---|
| **P2-1** | Otomasi pull analitik YouTube Studio untuk Market QC. | A02 | Tidak ada connector API YouTube Studio; pencatatan manual di `publish.md` / `qc_market.md`. |
| **P2-2** | Automated face-consistency scoring / automated lip-sync. | B03 | Tidak diperlukan; aset papercraft + inspeksi visual manusia lebih tepat. |
| **P2-3** | Aturan `A03`/`A04` sebagai constraint hard-code. | A03, A04 | Bertentangan dengan keputusan V3 (harus berupa guidance, bukan formula kaku). |

**Explicitly out of scope (founder scope lock):** merevisi, re-cut, re-render, regenerate, atau re-upload `Kopi Pahit Pos Ronda` dan `Juru Kunci Ep. 1 Remake`.

## G. Acceptance Criteria (V3 + Audit Jepeng)

Semua item wajib dibuktikan dengan **unit test + integration test + regression fixture (cacat lama harus FAIL, fixture baru benar harus PASS) + bukti output visual/audio** sesuai 5 level audit Jepeng (`Documented`, `Implemented`, `Unit Tested`, `Integration Tested`, `Output Verified`):

- **Fondasi V3:** `IMPROVEMENT_PLAN.md` V3 dan `docs/06-shared-schema.md` terkunci (`intent` wajib per shot, `reveal: {type, timing}`, casing terkunci), `0` em dash, `pchkm.py check-repo` exit `0`, `pytest tests/` lulus.
- **P0-1:** `README.md` sinkron dengan `pchkm.py --help`; `story_check.py` tidak menolak/memberi penalti blokir semata karena jumlah kata one-shot/serial; `RULES.md` & `docs/01,05,lessons` selaras dengan `A01`/`A03`/`A04` sebagai panduan dan `<= 2:55` sebagai batas teknis Shorts, serta standar final CFR 24 on-ones berlaku sejak awal.
- **P0-2:** `pchkm.py review` & `pchkm.py release-check` mengeluarkan section `technical`, `creative`, `market` terpisah; missing QC, `PENDING_REVIEW`, `NEEDS_FIX`, atau status invalid memblokir publish; `PASS` terikat hash output final (`bundle_sha256`) dan otomatis batal bila media/audio/subtitle/manifest berubah; `CONCERNS` dipetakan ke `PENDING_REVIEW`; `production_lead_time` tercatat; `market` default `NOT_EVALUATED` tidak memblokir.
- **P0-3:** WAV cacat (false start, missing/extra words, repetition, ambigu) ditolak/di-flag oleh cek TTS integrity (`A07`) sebelum `tts.locked: true`; subtitle SRT pada seluruh output final termasuk vertical berbeda memakai measured Whisper word timings (`A06`), dan fallback proporsional wajib diverifikasi sebelum publish; drift durasi `blocking.yaml` vs `build_timeline(ep)` `> 0.15s` & unintended freeze (shot coverage) gagal validasi; `mux_final_video` error jika durasi video vs audio melenceng; `encode.py` / `review.py` menjamin seluruh output final (one-shot, vertical, long-form) memenuhi `-14.0 +/- 1.0 LUFS` dan `TP <= -1.5 dBTP` (`A08`).
- **P0-4:** Rig mendukung `attached_props` + `flashlight_variant`, pose/orientasi (`sitting`, `rot_z_deg`, `flip_x`), `variants` dari `story.yaml`, `expression_track`, `action_events` sync `<= 0.15s`; guard skala prop metrik menolak gelas `0.38m` & HP `0.31m`; Continuity Manifest validator (`A09`) menolak missing continuity data relevan dan memeriksa identical clip reuse sepanjang seluruh video; `prompts.py` menghasilkan prompt prop style-locked; `Z0/Z1` atmospheric blend mempertahankan tepi papercraft `Z2-Z5`.
- **P0-5:** `prompts.py` menghasilkan prompt per stage dari `blocking.yaml`; `camera_rig.py` mendukung multi-keyframe `hold` + `snap_push` pada 24 FPS on-ones; fixture 2-stage reverse/OTS wajib punya `intent` per shot dan `reveal: {type, timing}`, lulus `validate_camera_overscan()` yang digeneralisasi dan pengecekan `camera_side` / 180-deg tanpa orbit paksa flat card; `ffprobe` memastikan strict `24/1` CFR `yuv420p`.
- **P1-1 (`B05`):** Benchmark harness mencatat metrik JSON (`wall_sec`, `blender_boot_sec`, `render_sec`, `encode_sec`, `sec_per_frame`, `sec_per_output_min`, `cache_hit`, `peak_rss_mb`) + total lead time; scene-batched runner lebih cepat dibanding cold-boot per shot tanpa regresi visual; standar final tetap terkunci `--stride 1` (kamera 24 FPS on-ones, rig 12 FPS on-twos), `--stride 2` hanya untuk preview.

## H. Regression Test & Benchmark Plan (V3)

**Prinsip keras:** `stories/kopi-pahit-pos-ronda/` tidak pernah diregenerasi, di-render ulang, atau diubah medianya. Fixture cacat lama wajib terdeteksi FAIL dan fixture baru yang valid wajib PASS.

1. **Test Suite Existing (wajib tetap lulus):** seluruh tes di `tests/test_phase1.py` dan `tests/test_phase2.py`.
2. **Read-Only Regression Assertions (`kopi-pahit-pos-ronda`):** muat YAML pilot secara read-only dan pastikan validator baru menangkap deterministik:
   - `prop_gelas_kantil` `0.38m` (skala prop metrik `B04`),
   - `prop_hp_keranda` `0.31m` unparented (`B04`),
   - `s03_kentongan_bulb` tidak sinkron (`sound.yaml` `0.0s` vs `wind_sway.bursts` `[1.4, 5.2, 9.2]` vs `rig_anim` `[1.1, 4.9, 8.9]`, `B03`),
   - `variants` di `story.yaml` yang sebelumnya tidak terhubung (`P-M5`),
   - `intent` shot kosong pada fixture lama (`A09`).
3. **Synthetic & Integration Fixtures (unit + integration + bukti audio/visual):**
   - `test_p0_1_rules_and_repo`: `check-repo`, `README.md` vs `pchkm.py --help`, story-driven duration `APPROVE` + em-dash/cliche `REJECT`.
   - `test_p0_2_three_layer_qc`: 3-layer QC blocking (missing/pending/needs_fix/invalid status, `reviewer != maker`, hash-bound `PASS` invalidation setelah mutasi file, `production_lead_time`, CLI subprocess integration dengan MP4 nyata).
   - `test_p0_3_av_whisper_loudness`: `A07` TTS integrity (missing/extra words, repetition, false start), `A06` Whisper word timing pada multiple output termasuk vertical berbeda + proportional fallback gate, `A05` parity + freeze coverage, `A08` post-attenuation loudness pada one-shot/vertical/long-form.
   - `test_p0_4_continuity_rig_and_props`: `A09` continuity missing-data block + full-video identical reuse detection + `attached_props` + `action_events` + metric scale + `Z0/Z1` blend.
   - `test_p0_5_multistage_and_camera`: `B01`/`B02` 2-stage reverse/OTS, multi-keyframe camera curves, mandatory `intent`, structured `reveal`, `validate_camera_overscan()`.
   - `test_p1_1_render_bench`: telemetry, cache hit/miss, scene batching, `--stride 1` final vs `--stride 2` preview.

## I. Cross-Repo Coordination (`PCHKM` <-> `horror-pipeline`)

- **Shared contract 100% identik:** `docs/06-shared-schema.md` di `PCHKM` mengunci nama section (`technical`, `creative`, `market`), status (`PASS`, `PENDING_REVIEW`, `NEEDS_FIX`, `NOT_EVALUATED`), field finding wajib (`timestamp`, `severity` = `critical | major | minor`, `evidence`, `decision`, `reviewer`), hash-bound `PASS`, dan 10 field kontinuitas (`intent` wajib per shot, `reveal: {type, timing}`, missing relevant continuity data memblokir `PASS`) yang selaras dengan `horror-pipeline/references/15-shared-schema.md`.
- **Tiga catatan pemetaan khusus sisi `PCHKM` (tetap patuh 100% pada kontrak bersama):**
  1. Di `PCHKM`, shot list hidup di `blocking.yaml` (`shots[]`), sehingga `shot_type`, `eyeline`, `intent`, dan `reveal` dibaca dari `blocking.yaml` (dan opsional di `script.yaml` beat). Untuk `character`, `speaker: narrator` merujuk ke `gemini_voices.narrator` sehingga tidak mewajibkan asset gambar turnaround, sedangkan karakter fisik di `story.yaml` wajib punya asset referensi.
  2. Untuk `B02` `OTS`/`reverse`, `shot_type` tetap memakai 7 nilai enum terkunci di `docs/06-shared-schema.md` (`over-the-shoulder`, `medium`, `close-up`, dll.), sedangkan parameter sudut reverse dan `camera_side` diletakkan pada konfigurasi kamera `PCHKM` di `blocking.yaml`.
  3. Versi terkunci di `PCHKM` (`docs/06-shared-schema.md`) membersihkan karakter em dash (`U+2014`) dari teks deskriptif agar `pchkm.py check-repo` tetap hijau tanpa mengubah satu pun nama field, enum, atau aturan gate.
- **Keselarasan skala severity lintas repo:** `PCHKM` menyelaraskan severity `B03` (`action_events` impact `<= 0.15s`) dan `A05` (drift durasi & coverage beat) bersama `A02` / `P0-2`: `critical` untuk media/audio rusak, mismatch durasi/cut, atau kegagalan kontrak keras yang memblokir build; `major` untuk deviasi kontinuitas/aksi/subtitle yang wajib keputusan/perbaikan sebelum publish; `minor` untuk catatan kosmetik non-struktural.
