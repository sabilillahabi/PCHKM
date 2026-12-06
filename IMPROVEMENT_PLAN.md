# Master Improvement Plan V2 — Kemenyan Malam

Tanggal: 7 Desember 2026
Status: **Development backlog — disetujui untuk didokumentasikan, bukan persetujuan implementasi seluruh perubahan.**
Sumber: production test Kopi Pahit Pos Ronda (PCHKM), Juru Kunci Ep. 1 Remake Part 1–4 (horror-pipeline), feedback Sabil, Aboy, Agoy, dan Jepeng.

## Keputusan founder (scope lock)

- Kedua video adalah production test, bukan deliverable yang harus diperbaiki. Pertahankan versi yang ada sebagai baseline dan regression case. **Tidak ada regenerate, remake, re-render, atau revisi video test.**
- Fokus pada root cause dan perbaikan permanen pipeline untuk produksi berikutnya. Pertahankan brand, karakter, art/style lock, voice lock, dan keputusan yang sudah disetujui.
- Audit kode dan aturan aktual dahulu. Gunakan modul yang sudah ada; hindari duplikasi, merger repo, refactoring besar, dan overengineering tanpa kebutuhan.
- Dokumen ini adalah backlog, bukan pengganti kontrak produksi aktif. Jika ada konflik dengan aturan aktif, ajukan perubahan yang eksplisit untuk approval Sabil.
- Prioritas P0 = fondasi/risiko kritis; P1 = kualitas dan efisiensi; P2 = optimasi lanjutan. Prioritas adalah usulan yang harus divalidasi berdasarkan kondisi aktual.

## A. Shared improvements (kedua repo)

| ID | Prioritas | Improvement | Acceptance criteria |
|---|---|---|---|
| A01 | P0 | Story-driven duration | Durasi one-shot dan jumlah kata/scene mengikuti cerita, tanpa target minimum/maksimum editorial kaku 2:30–2:50. Batas teknis format publikasi tetap dihormati; jika cerita melampaui format, pilih format yang sesuai, bukan memaksa narasi atau visual. |
| A02 | P0 | Permanent Three-Layer QC | Technical, Creative, Market QC memiliki status dan bukti terpisah; Technical PASS tidak menyiratkan Creative PASS. Technical dan Creative sebelum publish, independent review dan approval Sabil; Market setelah publish, dengan hipotesis audience/packaging sebelumnya. |
| A03 | P1 | Narrative formula variation | Formula anomali–penyangkalan–eskalasi–double twist hanya referensi, bukan pola wajib. Pilih struktur sesuai cerita (slow-burn, mystery, psychological, folklore, tragedy, supernatural encounter, non-linear, open-ended, dll.). Hook, payoff, kausalitas, dan de-slop tetap dievaluasi tanpa menyeragamkan semua naskah. |
| A04 | P1 | Visual pacing standard | Audit perubahan bermakna dalam shot (aksi, ekspresi, informasi, framing). Target 3–4 detik bukan kewajiban hard cut. Hold suspense yang disengaja diperbolehkan. Pilot 150 detik/14 shot (rata-rata ~10,7 detik) perlu dianalisis berdasarkan variasi internal, bukan dianggap otomatis melanggar. |
| A05 | P0 | Audio-visual synchronization | Rencanakan shot coverage dari durasi audio aktual; seluruh beat tercakup tanpa audio terpotong, freeze akhir yang tidak disengaja, atau loop identik otomatis. Jeda/hold yang disengaja dicatat. Jangan memaksa tempo narasi agar sesuai aset pendek. |

### Three-Layer QC (target operasional bersama)

1. **Technical QC**: integritas media, durasi dan coverage AV, speaker/timing, unintended freeze/silence, FPS/CFR/encoding, resolusi/orientasi, audio loudness/peak, subtitle overlap/duplikasi/readability/timing, mapping beat/asset dan render integrity. Gunakan tes deterministik yang sudah tersedia jika memungkinkan.
2. **Creative QC**: story, hook/payoff, pacing, variasi shot, staging, acting, character/style lock, wardrobe, prop state, plot continuity, narrative-visual alignment, camera reveal timing, atmosfer. Review frame dan playback pada beat relevan; contact sheet saja tidak cukup untuk menilai gerak/audio. Independent reviewer bukan pembuat video; catat bukti timestamp, severity, alasan dan keputusan Sabil. Jangan klaim sudah menonton/mendengar jika belum.
3. **Market QC**: hipotesis audience dan packaging sebelum publish; setelah publish evaluasi CTR bila tersedia, retention, average view duration, completion, engagement, returning viewers dan komentar. Catat format, sumber data, periode dan ukuran sampel; status NOT EVALUATED bila belum ada data. Data menjadi masukan produksi berikutnya, bukan skor AI pengganti pasar.

## D. Repository management & continuous improvement

- Selaraskan README dengan aturan aktif (RULES/SKILL/references); tandai panduan legacy. Production profiles yang jelas untuk one-shot, serial, long-form, orientasi, dan production mode; bedakan batas teknis dari preferensi kreatif.
- Pertahankan sumber acuan brand, character bible/master reference, asset library dan voice lock; gunakan file yang sudah ada. Aset boleh reuse; hindari klip identik tanpa tujuan naratif.
- Dokumentasikan keputusan, lessons learned, regression cases, status QC, acceptance criteria, dan bukti verifikasi. Tidak perlu repo baru. Jangan commit rahasia, token atau file media besar yang tidak dibutuhkan.
- Ukur waktu/biaya produksi, jumlah revisi dan bottleneck. Prioritaskan fitur yang menjawab masalah nyata. Produce → Publish → Measure → Improve untuk produksi baru, bukan video test.
- Market validation belum terbukti; jangan menjadikan skor internal atau QA teknis sebagai bukti minat pasar.

## E. Assessment sebelum implementasi

PIC repo mengaudit kondisi aktual dan mengembalikan Current State Assessment, Gap Analysis, Root Cause Analysis, Proposed File/Module Changes, Prioritized Development Backlog, Acceptance Criteria, Regression Test Plan, Performance Benchmark Plan, risiko dan dependensi. Petakan tiap ID ke file/fungsi yang relevan dan status Already Implemented / Partial / Missing / Conflict / Not Applicable. Beri bukti commit/file/hasil tes. Jangan menerima rekomendasi tanpa verifikasi.

Urutan: audit & alignment → approval Sabil → P0 → P1/P2 berdasarkan dampak → regression check pada fixture/produksi baru → QC dan evaluasi pasar. **Jangan mengubah video test.** Tidak ada perubahan kode atau aturan aktif sebelum implementation plan disetujui Sabil.

Prinsip: Story drives duration. Emotion drives acting. Narrative drives visuals. Intention drives camera. Quality drives production.

## B. PCHKM-specific improvements

PIC usulan: Agoy; independent review oleh Aboy atau Jepeng, final approval Sabil.

| ID | Prioritas | Improvement | Acceptance criteria |
|---|---|---|---|
| B01 | P1 | Multi-stage environment | Pipeline dapat mengelola beberapa stage/location dalam satu cerita jika diperlukan; scene/shot merujuk stage yang benar. Satu lokasi tetap sah jika sesuai cerita. Tidak wajib membuat stage tambahan untuk pilot. |
| B02 | P0 | Cinematic multi-camera | Stage mendukung beberapa posisi kamera nyata (establishing, OTS, reverse, close-up, insert, reaction); bukan hanya zoom/pan dari sudut sama. Jaga eyeline, screen direction, 180-degree rule atau pelanggaran disengaja. Shot list memiliki tujuan naratif. |
| B03 | P0 | Semantic action synchronization | Postur, orientasi, grip dan interaksi sesuai aksi naskah; kentongan dipukul dengan kontak tangan/pemukul dan bunyi sinkron pada impact, bukan tangan goyang tanpa kontak. |
| B04 | P1 | Prop and environment integrity | HP menempel pada grip tangan; skala gelas konsisten/wajar; contact shadow, edge blending atmosfer dan art style prop sesuai style lock. Tepi papercraft tetap taktil, bukan dihapus seluruhnya. |
| B05 | P1 | Render performance | Benchmark per frame/shot/menit output, CPU/GPU, VRAM, Cycles samples, transparansi/kabut, geometri/tekstur, cache hit/miss dan preview/final. Uji cache yang ada; optimasi berdasarkan bottleneck, ukur kualitas sebelum/sesudah, jangan turunkan standar tanpa approval. |

### PCHKM production-test evidence (regression cases, bukan daftar revisi video)

Kopi Pahit Pos Ronda, 02:30. Feedback gabungan:
- 00:15–00:25: narasi duduk menghadap sawah, memeluk sarung, memukul kentongan; visual berdiri menghadap kamera, kentongan diam; tangan bergerak dan SFX terdengar tanpa pukulan nyata (B03).
- 00:57–01:21: HP melayang di telapak, bukan digenggam; tampilan keranda terlalu flat/vektor terhadap gaya lukisan gelap (B04).
- 01:45, 02:14–02:29: gelas kopi terlalu besar; perlu skala prop konsisten (B04).
- 00:05, 00:20, 01:26, 02:14: tepi awan keras/tidak menyatu dengan atmosfer (B04).
- Mayoritas video satu stage, satu angle dominan, zoom/pan repetitif; ekspresi dan reaction shot kurang bervariasi; final scare 02:26 membutuhkan aksen kamera sesuai intent, bukan gerakan agresif wajib (B01/B02/A04).
- Render terlalu lama menurut Sabil; waktu aktual belum diukur dalam assessment ini (B05).
- Pertahankan keberhasilan: muka Bayu/Pak Darmo relatif stabil; art direction papercraft, twist kelopak kantil 02:14 → gelas bunga/reveal 02:26, subtitle, voice acting dan hening 01:22–01:31. Audio -14,18 LUFS / -1,86 dBTP dan penurunan ~25 dB dilaporkan Aboy/Agoy, bukan diukur ulang oleh Jepeng.

### Baseline repo yang perlu dipertahankan/diverifikasi

README, RULES dan ROADMAP yang dibaca pada main sudah mendokumentasikan multi-layer Z0–Z5, Master Turnaround/Parts Sheets, 24 FPS hybrid (rig 12 on-twos, kamera 24 on-ones), camera rig, shot-level SHA-256 cache, 4-lens adversarial story review, story/YouTube checks dan QA. ROADMAP menyebut pilot 14/14 shot dan technical PASS; jangan menganggap semua modul belum ada. Periksa implementasi aktual dan perkuat creative release gate. Audit target 3–4 detik vs perubahan internal shot, aturan durasi one-shot, dan formula cerita. Review dokumentasi sebelumnya bukan audit kode/test suite.
