# PCHKM V3: Visual Production Workflow, Lessons Learned & QC Rules

Dokumen ini mengunci arah produksi, alur kerja 12 langkah, semantik status QC, serta rangkuman pembelajaran dari eksperimen produksi **Ketukan Jam Tiga (EP01)** agar tidak terjadi regresi visual di episode berikutnya.

## 1. Locked Production Direction
- **Primary Production Method:** **Native Blender 2.5D Papercraft + Cinematic Editing** (`pos_track`, multi-plane parallax, implied action, cutaway, match-on-action, reaction shots, sound-driven suspense).
- **Generative Video:** Bersifat **opsional** (bukan mandatory dependency). Hanya dipakai jika akses gratis, kualitas, dan konsistensi style papercraft terbukti.
- **Prinsip Inti:** Pertahankan tactile papercraft cardstock, miniature diorama aesthetic, character identity, spatial continuity, audio pipeline V3, Three-Layer QC, dan Independent Creative Review.

## 2. Alur Produksi Episode Berikutnya (12 Langkah)
Gunakan **maker self-review** untuk pemeriksaan rutin; **Founder approval (Sabil)** hanya pada keputusan kreatif material agar tidak menjadi bottleneck operasional:
1. **Story development:** Premis, beat, konflik, dan payoff horor.
2. **Visual Feasibility Review (Pre-Audio-Lock):** Sebelum audio/TTS dikunci, audit setiap beat untuk aksi karakter, interaksi fisik, kebutuhan environment/prop, ketersediaan aset, kemampuan engine (`pos_track`/rig/kamera), dan teknik *cinematic editing* (*implied action*, cutaway, reaction) untuk aksi yang tidak cocok di rig planar 2D.
3. **Founder Script Approval (Approval #1):** Persetujuan naskah & arah visual.
4. **Audio Production:** Gemini TTS + A07 Whisper integrity + repace + sound mix (`-14 LUFS`, silent cuts, SFX kausal) + Whisper-timed SRT.
5. **Art Direction & Spatial Continuity Lock:** Denah ruang sederhana, master character/door/window references, dan pemisahan aset interaktif dari backdrop (hindari duplikasi furnitur).
6. **Storyboard & Blocking:** `blocking.yaml` (schema aktif `ground` + `layers`) dan `rig_anim.yaml`.
7. **Still Previews & Critical Motion Validation:** Wajib `--stills-only` di semua shot + actual motion preview (`pos_track`/rig) untuk aksi kritis & reveal sebelum lanjut.
8. **Animatic:** Gabungkan approved audio dengan preview visual untuk evaluasi pacing, storytelling, suspense, dan narrative-visual alignment.
9. **Final Render:** Hanya setelah still/motion/animatic lulus.
10. **Maker QC & Independent Technical/Creative QC:** Maker wajib membuka playback aktual & mute contact sheet; reviewer independen (bukan maker) mengeluarkan `qc_creative.yaml` hash-bound.
11. **Founder Publishing Approval (Approval #2):** ACC final Sabil sebelum upload manual.
12. **Post-Publication Market QC:** Evaluasi performa audiens aktual pasca-publikasi.

## 3. Semantik Status QC
- `PASS`: Pemeriksaan benar-benar dijalankan dan memenuhi acceptance criteria.
- `NOT_APPLICABLE`: Pemeriksaan memang tidak relevan dengan kebutuhan shot/episode.
- `NOT_CHECKED`: Pemeriksaan belum dijalankan.
- `NEEDS_FIX`: Pemeriksaan gagal, atau data/objek/event wajib tidak tersedia (mis. `stage_layers` usang, `layers` kosong tanpa `intentional_empty_stage: true`, atau `requires_action_event: true` dengan `action_events` kosong).

## 4. Confirmed Limitations & Lessons Learned (Ketukan Jam Tiga EP01)
- **Schema & Asset Guard:** Template lama memakai `stage_layers:` yang diabaikan `engine/render_shot.py`. Kini engine dan `continuity.py` fail-closed pada `stage_layers`, stage kosong tanpa justifikasi, dan PNG hilang.
- **Planar 2D Rig Limitation:** Rig 2D planar tidak cocok meniru *3D body weight transfer* kontinu atau putar badan 180 derajat; gunakan *cinematic editing* (*implied action*, cutaway, OTS) dan `pos_track` untuk translasi prop/tangan.
- **Wajib Inspeksi Visual Aktual:** Membuat contact sheet tanpa membukanya tidak dianggap review. Seluruh keputusan kreatif wajib diverifikasi pada frame aktual.

## 5. Kebijakan Pengujian (Unit vs Live Validation)
- **Routine Regression Suite:** `pytest tests/ --ignore=tests/test_release_validation_live.py` (35 tests mencakup rules, 3-layer QC, A07 Whisper/loudness, continuity/QC semantics, stage schema & `pos_track`, render bench, phase 1-2).
- **Live Validation (`tests/test_release_validation_live.py`):** Sengaja dikecualikan pada pengujian rutin karena menjalankan render Blender live, Whisper live, dan benchmark CPU (~6-7 menit). Wajib dijalankan kembali hanya ketika ada perubahan pada engine render Blender, versi `faster-whisper`, atau sebelum rilis mayor baru.
