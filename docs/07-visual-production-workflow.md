# PCHKM V3: Visual Production Workflow & Creative QC Gates

Dokumen ini mengunci alur produksi visual standar PCHKM V3 (4 Maker Self-Gates + 2 Founder Approval Points) dan semantik status QC agar tidak pernah terjadi false PASS atau render penuh tanpa inspeksi visual.

## 1. Alur Produksi (4 Maker Self-Gates + 2 Founder Approval Points)

1. **Founder Approval #1:** Approved Script + Visual Treatment + Shot List.
2. **Maker Self-Gate 1 (Art Direction & Asset Inspection):** Periksa langsung seluruh PNG karakter, environment layer, dan prop terpisah secara visual (konsistensi gaya papercraft, skala, anti-halo, dan kedalaman).
3. **Maker Self-Gate 2 (Still Render Inspection):** Jalankan `--stills-only` pada seluruh shot (termasuk mid/end keyframe untuk aksi & reveal penting). Dilarang lanjut ke animatic atau final render jika ada objek/environment cerita yang hilang atau akting karakter kaku.
4. **Maker Self-Gate 3 (Low-Cost Animatic):** Gabungkan approved audio dengan preview visual/rough animation untuk mengevaluasi pacing, akting, kamera, suspense, dan narrative-visual alignment.
5. **Maker Self-Gate 4 (Final Render + Maker QC):** Render penuh hanya setelah animatic disetujui. Maker wajib memeriksa playback aktual, membuka mute contact sheet secara visual, dan memastikan Technical QC PASS sebelum mengajukan Independent Creative QC.
6. **Independent Creative QC:** Reviewer independen (bukan maker) menilai hasil akhir dengan laporan hash-bound (`qc_creative.yaml`).
7. **Founder Approval #2:** Final publishing approval oleh Sabil sebelum upload manual.
8. **Market QC:** Evaluasi performa audiens pasca-publikasi.

## 2. Semantik Status QC

- `PASS`: Pemeriksaan benar-benar dijalankan dan memenuhi acceptance criteria.
- `NOT_APPLICABLE`: Pemeriksaan memang tidak relevan dengan kebutuhan shot/episode.
- `NOT_CHECKED`: Pemeriksaan belum dijalankan.
- `NEEDS_FIX`: Pemeriksaan gagal, atau data/objek/event wajib (mis. `action_events` saat narasi membutuhkan interaksi properti, atau `layers` kosong tanpa `intentional_empty_stage: true`) tidak tersedia.

## 3. Aturan Tegas Maker

- Membuat contact sheet tanpa membukanya secara visual tidak dianggap review.
- Jangan mengklaim sudah memeriksa playback, audio, atau frame jika belum dilakukan; laporkan keterbatasan secara transparan.
- Timeout dan keterbatasan resource tidak boleh dijadikan alasan melewati quality gate.
