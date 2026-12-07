# Lessons Learned: Pelajaran Nyata yang Wajib Dijaga di PCHKM

Semua poin di bawah berasal dari kegagalan atau temuan nyata selama produksi Kemenyan Malam (`horror-pipeline`, audit YouTube Studio 14 video / 19.452 views) dan prototipe Demo V1 `PCHKM`. Jangan pernah mengulangi masalah yang sudah terpecahkan di sini.

---

## A. Pelajaran Teknis Engine Blender 2.5D-in-3D & Rigging (Demo V1 `PCHKM`)

1. **`transparent_max_bounces` terlalu rendah menghasilkan kotak hitam.**
   Menurunkan `transparent_max_bounces` dari 8 ke 6 saat 10+ layer kertas + dedaunan + plane kabut saling tumpang tindih memunculkan persegi panjang hitam pekat di tengah gambar. **Aturan keras:** setel `scene.cycles.transparent_max_bounces >= 24` di semua render.
2. **Build Blender apt Ubuntu tidak memiliki OpenImageDenoiser.**
   Memanggil `scene.cycles.use_denoising = True` pada Blender `4.0.2` hasil `apt-get` memicu `RuntimeError: Error: Build without OpenImageDenoiser`. **Aturan keras:** cek dukungan OIDN secara dinamis sebelum menyalakannya; untuk preview CPU gunakan clamp (`sample_clamp_direct = 3.0`, `sample_clamp_indirect = 1.5`), dan gunakan build Blender resmi / GPU dengan OIDN untuk final 1080p.
3. **Cycles CPU headless 6,6x lebih cepat daripada `xvfb-run` Eevee software OpenGL.**
   Di VM Linux tanpa GPU, Eevee lewat software OpenGL butuh `12,23s` per frame uji sementara Cycles CPU dengan `MixShader(Transparent, Diffuse)` dan `use_persistent_data = True` hanya `1,84s`. Selalu gunakan Cycles untuk lingkungan headless CPU maupun GPU.
4. **Objek helper overview kamera bisa menghalangi `MainCamera`.**
   Di Demo V1, fungsi render overview 3D membuat objek wireframe frustum kamera tepat di lokasi `MainCamera` lalu lupa menghapusnya, sehingga render `9:16` dan frame animasi tertutup piramida oranye. **Aturan keras:** hapus seluruh objek bantu overview tepat setelah render overview selesai, dan selalu jalankan overview di tahap terpisah atau terakhir.
5. **Membunuh shell yang memakai pipe (`blender ... | grep ...`) meninggalkan proses Blender yatim.**
   Dua proses Blender yatim berebut 2 core CPU membuat render melambat ekstrem. **Aturan keras:** jalankan Blender/FFmpeg langsung tanpa pipe shell, dan cek proses aktif sebelum memulai render baru.
6. **Halo putih 1-2 piksel pada potongan `#FFFFFF` di adegan malam.**
   Threshold alpha sederhana menyisakan pinggiran anti-aliasing putih yang menyala di malam gelap. **Solusi terkunci:** border flood-fill + erosi alpha 1-2 px (`MinFilter(3)` untuk karakter, `MinFilter(5)` untuk daun/pagar) + penggelapan tepi terluar.
7. **Point light terlalu dekat mesh menyebabkan bola putih *blown-out* & bintik wajah.**
   Menaruh `FlashlightGlow` 2 cm dari tangan memicu lingkaran putih pecah dan *fireflies* di muka karakter. **Solusi terkunci:** gunakan `Spot` light digeser ke depan dengan `visible_camera = False`, dipadukan dengan plane kerucut cahaya volumetrik lembut (`B_SPLINE`, camera-ray only).
8. **Diorama 3 lapis terasa kosong dan memperlihatkan garis horizon datar.**
   Temuan utama Bil di Demo V1: latar belakang kurang padat dan kaku. **Solusi terkunci di `RULES.md`:** wajib **5-6 lapis kedalaman Z** tumpang tindih dengan `Z1` bukit/pohon jauh menutup penuh ujung lantai + semak rendah di `Z4` dan ranting/semak sudut di `Z5`.
9. **Menjejalkan 6+ bagian tubuh + lengan L-shape ke 1 sheet merusak anatomi & menghilangkan off-hand.**
   Temuan utama Bil di Demo V1: sambungan badan-kaki dan bahu-lengan Bayu terlihat dipaksakan, dan lengan yang tidak memegang senter hilang sampai terkesan bertangan satu. **Solusi terkunci di `RULES.md`:** alur wajib 2 langkah (**Master Turnaround** -> **2 lembar Parts Sheet pose netral lega**, Sheet A Upper/Head dengan bahu penuh & hem penutup pinggul + Sheet B Lower dengan pelvis/paha/betis/kaki kiri-kanan terpisah) + aturan keras *off-hand* wajib terbaca natural + *ambient color matching* & *ground contact shadow*.
10. **Iframe preview HTML artifact terisolasi (`srcdoc`).**
    File `.html` preview di Antigravity dirender di iframe `about:blank` terisolasi, sehingga referensi relatif `./video.mp4` gagal diputar. Preview HTML interaktif wajib *self-contained* tunggal (inline canvas/media) dan diuji dengan Playwright `page.set_content(...)`.
11. **Tepi panggung samping bisa terlihat di awal shot 16:9 sebelum kamera dolly masuk.**
    Temuan Bil pada Demo V2 (long-form 16:9): sebelum kamera zoom/dolly masuk (`start_pos`), bidang pandang horizontal lebar membuat ujung samping panggung diorama terbaca. **Solusi terkunci:** wajib *overscan* minimal `1.25x` lebar frustum kamera `16:9` di `start_pos` pada `Z0/Z1/Z2` + wing foliage/prop di kiri-kanan, dicek otomatis oleh `validate_camera_overscan()`.
12. **Filter `subtitles` FFmpeg pada file `.srt` mentah tetap memakai `PlayResY=288` meski diberi `original_size`.**
    Pada uji mux Pilot `kopi-pahit-pos-ronda`, `FontSize=42` dan `MarginV=240` di `.srt` mentah meledak 6,7x dan terdorong ke atas layar. **Solusi terkunci:** selalu konversi `.srt` ke `.ass` dengan header `PlayResX/PlayResY` eksak (`1080x1920` atau `1920x1080`) lewat `srt_to_ass()` dan pecah kalimat panjang menjadi cue 2 baris pendek.
13. **Filter `alimiter` FFmpeg aktifkan auto makeup gain (`level=1`) secara bawaan.**
    Tanpa `:level=disabled`, `alimiter` mengangkat hasil normalisasi `-14.0 LUFS` menjadi `-11.5 LUFS`. **Solusi terkunci:** selalu pasang `:level=disabled` pada `alimiter` di `pipeline/sound.py` dan `pipeline/encode.py`.
14. **Cycles 4.0 mengabaikan `light.use_shadow` (pakai `light.cycles.cast_shadow`) dan memperlakukan langit emisif sebagai mesh light.**
    Menaruh `is_sky_backdrop` tanpa `visible_diffuse = False` dan membiarkan `HorizonBacklight` terhalang `Z1/Z2` menyedot sampel direct-light dan menimbulkan bintik kuning di sample rendah. **Solusi terkunci:** setel `visible_diffuse = False` pada backdrop emisif, nonaktifkan shadow pada `CardBack`, dan sinkronkan `use_shadow` + `cycles.cast_shadow`.

---

## B. Pelajaran Cerita, Audio & YouTube Studio (Kemenyan Malam)

11. **Culture lock "Jawa" wajib tertulis eksplisit di setiap prompt.**
    Prompt tanpa konteks Jawa berulang kali menghasilkan kuburan Victoria Eropa, gerbang besi Barat, dan teks berbahasa Inggris.
12. **Hook awal pasif + judul bocor membunuh retensi.**
    Eps 2 Part 2 (*"Mbah Karto Akhirnya Menyebut Namanya: Sumirah"*) jatuh ke Stayed 35,48% karena judul memberi jawaban dan 40-50 detik awal hanya backstory. Bandingkan dengan Eps 1 Part 2 (Stayed 85,55%, APV 100,67%, 5.355 views) yang membuka langsung dengan kematian ganjil + rahasia warga.
13. **Menit 1:00-1:35 adalah titik drop utama jika visual berulang atau monolog panjang.**
    Solusi: Midpoint Re-hook di menit 1:00-1:20, perubahan state/informasi secara bermakna (target perubahan tiap ~3-4 detik hanya panduan referensi; *intentional hold* / `suspense-hold` sah bila disengaja dan tercatat).
14. **Tempo ~85 wpm terlalu lambat; patokan final = ~115 wpm (110-130 wpm).**
    Terlalu banyak arahan "pelan/jeda panjang" menyeret wpm jatuh. Pisahkan perubahan *ekspresi/emosi* (boleh sering) dari arahan *perlambatan tempo* (maks 3 baris per part). Gunakan `repace` (maks `1.25`) lalu kunci `tts.locked: true`.
15. **Jangan pernah merender tanpa `sound.yaml` dan jangan pakai aset CC BY-SA.**
    Episode tanpa SFX membuat horor terasa hampa. `build` wajib menolak tanpa `sound.yaml`, minimal 8 SFX per episode, dan utamakan Pixabay tanpa atribusi.
16. **Kanibalisme upload Shorts.**
    Mengunggah 2 Shorts dalam sehari membuat video dengan Stayed 86% tertahan di ~70 views. Kunci keras maksimal 1 Shorts per hari dengan jeda >= 24 jam.
17. **Long-form kompilasi 100% dari Shorts gagal di Browse.**
    Wajib Cold Open eksklusif 15-25 detik + buang hook jembatan (`shorts_only`) + tambah epilog eksklusif 1-2 menit (`long_only`) + thumbnail 16:9 berbasis konflik visual & 2-4 kata hook.
18. **Over-explain di akhir one-shot mematikan rasa merinding.**
    Penjelasan lore panjang di paruh akhir menurunkan tensi. Kunci twist pada bukti fisik & *exact lexical callback*.
19. **Normalisasi audio per part & margin AAC -2.5 dBTP.**
    Memotong part dari satu mix bisa membuat satu part jatuh ke -17 LUFS, dan kompresi AAC menaikkan puncak ~1 dB. Selalu cek loudness per file final (-14 LUFS, true peak <= -1.5 dBTP).
20. **Inspeksi visual tanpa subtitle (Mute Review) itu wajib.**
    Cacat anatomi, halo putih, artefak Eropa, dan arah sorot senter tidak pernah tertangkap oleh log teks; semuanya hanya terlihat jelas saat memeriksa contact sheet dan video dalam kondisi mute.
