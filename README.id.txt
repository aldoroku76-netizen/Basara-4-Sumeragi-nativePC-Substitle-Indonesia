Basara 4 PC - oleh Timotius (v1.3.0)
====================================
Copyright (c) 2026 Timotius
Sengoku Basara 4 Sumeragi (PS4, CUSA01159) berjalan secara native di Windows x64.
Perangkat lunak bebas, GNU GPL v2 atau versi lebih baru. Kredit: NOTICE.md. Tidak termasuk file game.
GitHub: https://github.com/aldoroku76-netizen/Basara-4-Sumeragi-nativePC-Substitle-Indonesia

Pembaruan di v1.3.0
  - Subtitle Cutscene / Movie Bahasa Indonesia (VFS --mount ke-5):
    * Memindai seluruh 153 video nativePS4\movie\*.mp4 menjadi payload ringkas
      mods\lang_id\movie_subs_id.json (108.7 KB, 143 video bersubtitle, 1.029 cue / 1.011 unik,
      0 sisa kalimat Inggris — mencakup hardsub Inggris & kartu judul Jepang).
    * Proses apply FFmpeg berakselerasi GPU (h264_nvenc / h264_amf / h264_qsv / fallback libx264)
      menutup bersih teks lama dan merender subtitle Georgia serif Bahasa Indonesia;
      10 video tanpa teks/OP/latar dibuatkan hardlink NTFS (0 byte diubah di folder game\).
    * Terverifikasi live lewat SPARTAN_AVPLAYER_TRACE=1 sebagai VFS --mount ke-5
      (/app0/nativePS4/movie) pada mode Indonesia (ID); tombol 1-klik di Kredit & Lisensi.
  - 40/40 Skill Romaji, 25 Atlas Perwira Musuh (527 Sel) & Deskripsi Maks 3 Baris:
    * Seluruh 40 karakter playable (waza_000..041) memakai nama jurus Romaji Jepang asli
      (Date Masamune mempertahankan judul Inggris) + motto pertempuran Bahasa Indonesia.
    * Seluruh 25 atlas nama jenderal/perwira (cp_name_army_000..024, 527 sel termasuk Ikeda
      Tsuneoki) dilokalisasi di rom\ui\, rom\pl\, dan rom\st\, serta cp_name_pl dirapatkan
      (x=[66..254]) agar nama panjang seperti Shibata Katsuie tidak terpotong.
    * Seluruh 320 deskripsi msg_skill_list_jpn ditulis ulang menjadi <= 3 baris / <= 52 karakter
      (skill_over3=0), memperbaiki potongan atas di Daftar Skill.
  - Polish UI Bebas Kotak Hitam & Bebas Clipping UV (399 Tekstur Unik / 1.232 Injeksi ARC):
    * Hard UV Build Gate lulus 0 overlap, 0 pelanggaran margin, 0 black spot (tex_payload.zip
      = 10.19 MB pada 175 ARC). Perbaikan settei_001/003/006 (pitch 48 px, Aktif/Lepas), setup_002
      (blend biru tanpa kotak hitam), setup_006 (Urutkan/Filter), setup_007 (Penguat),
      setup_012 (Palu/Asah/Baja/Koban/Stok: anti-tabrakan), stroke setup_008, dan mode_018.
    * audit-blank-vreq bersih pada 3 kamus: st_id.json (25.163), pl_id.json (2.731),
      dictionary_id.json (6.285 / 30 GMD, skill_over3=0) — 0 error, 0 CJK, 0 non-ASCII.
  - Paket Rilis Ultra-Ringkas (< 105 MB, 0 file .arc / 0 file .mp4 game):
    * Shim native ringan Sengoku Basara 4.exe (229 KB, ikon HD 7-layer, VersionInfo 1.3.0.0)
      menjalankan Basara4Launcher.exe (5.91 MB); assets\ dioptimasi 20.02 MB -> 2.63 MB (resolusi
      penuh tetap tajam); modul dev/test dibersihkan dari _internal\.

Pembaruan di v1.2.0
  - Kamus Dialog Battle 100% (rom/st/) & Bubble Word-Wrapper:
    * Menerjemahkan seluruh 25.163 kalimat unik CJK/Kana di mods\lang_id\st_id.json (0 sisa
      CJK, 0 error tag, 0 watermark) dengan word-wrap aman (<=38 karakter/baris, 0 bubble
      overflow) dan membangun ulang 3.095 arsip stage (2.109.060 baris terpatch; 4.705.070/
      4.705.070 baris non-CJK bersih).
    * Audit rom\demo\ (444 arsip, 0 GMD); video nativePS4\movie\*.mp4 (153 file H.264+AAC)
      memiliki hardsub Inggris yang menyatu di piksel video.
  - Lokalisasi Layar Hasil, Menu Peta & Ikon 2P (315 Tekstur Unik / 659 Injeksi ARC):
    * Melokalisasi Layar Hasil pasca-battle (result_000, result_002, result_010), 5 menu kiri
      Peta (kassen_000, kassen_001), dan memulihkan piksel asli ikon 1P/2P.
  - Lisensi Resmi GPL-2.0-or-later & Metadata PE Windows:
    * Menanamkan PE VersionInfo 1.2.0.0 ke Basara4Launcher.exe & Sengoku Basara 4.exe, header
      SPDX pada launcher\*.py & scripts\*.py, serta tombol Lihat Lisensi di dialog Kredit.
  - Ikon HD 1:1 Date Masamune & Paket Rilis Siap-GitHub (<1 GB):
    * basara4.ico 7-layer (256..16 px) & basara4.png 512x512 tertanam di kedua EXE serta
      title bar/taskbar launcher; arsip payload murni super ringan (0 file .arc game, ~130 MB)
      yang otomatis mem-patch dari dump lokal Anda saat pertama kali mode Indonesia (ID) (~4 detik).

Pembaruan di v1.1.2
  - Polish UI Tekstur PS4 (.tex v157) & Nameplate 1P Layar Hasil (310 Tekstur / 92 Arsip):
    * Safe inner padding (>=4 px), auto shrink-to-fit, pembersihan alpha penuh, dan outline gelap
      >=2 px untuk kontras tajam di atas tombol terang.
    * Perbaikan terpotong/sisa Kanji pada Stage Select (Babak 1-8, Rute Anime/Drama, Shogun-Ronin,
      L1/R1), Daftar Skill (Skill Khas+, *Saat tombol default), Toko Basara (Equip/Beli/Perkuat/
      Sintesis/Bongkar), counter material (Asah/Baja/Palu), serta 40 nameplate 1P Layar Hasil.

Pembaruan di v1.1.1
  - Patch Tekstur UI PS4 (.tex v157) & 41 Nama Panglima Latin (270 Tekstur / 12 Arsip UI):
    * Pipeline codec PS4 GCN 1D Morton swizzle + YCbCr-BC3 (scripts\basara_tex_tool.py &
      scripts\basara_tex_patches.py) mengganti 270 tekstur UI unik (559 injeksi pada 12 arsip UI)
      tanpa menyentuh folder game\.
    * Seluruh 41 nama panglima (Sanada Yukimura, Date Masamune, Oda Nobunaga, dst.) kini tampil
      dalam huruf Latin tajam pada kaligrafi Pilih Karakter (charasele_01), nameplate HUD/Pause/
      Persiapan (cp_name_pl), Galeri (gallery_name_pl), Tukar Hadiah (coin_name), ID (id_name),
      dan Kronik (nenpyo_name_pl).
    * 28 atlas UI inti kini berbahasa Indonesia: prompt Title Screen, 6 tombol Menu Utama +
      deskripsi vertikal, Pilih Panglima, pop-up Lanjutkan/Mulai Baru/Pilih Rute, Rute Tersedia,
      Menu Jeda (Pause), Persiapan Pertempuran, Pengaturan, Peringkat (Shogun-Ronin), dan Stat.
  - Perbaikan Nama Stage Free Battle (msg_mission_name_jpn):
    * Memperbaiki pergeseran indeks +1 sehingga stage yang sebelumnya tampil sebagai titik "."
      kini tampil benar (Oda - Kastil Azuchi, Echizen - Kastil Kitanoshou, Dojo Takeda).

Pembaruan di v1.1.0 (Termasuk)
  - Bahasa Game Indonesia (ID) vs Original (JP) dengan 4x --mount VFS:
    * Switch Bahasa Game di Kartu Lokasi Game memungkinkan pergantian bahasa di dalam game tanpa
      mengubah file asli di game\ melalui hingga 4 VFS --mount simultan:
      (1) game_common.arc, (2) rom\ui, (3) rom\pl (40 GMD dialog karakter, 100% terjemahan),
      (4) rom\st (3.095 arsip stage: 100% misi/HUD/peringatan + dialog pertempuran).
    * Launcher otomatis menyinkronkan NTFS hardlink & junction untuk file yang tidak diubah.
    * Toolkit build & audit lokal: scripts\basara_lang_tool.py dan scripts\basara_tex_tool.py.

Pembaruan Inti v1.0.9 (Termasuk)
  - Perbaikan Grafis:
    * Memperbaiki layar menjadi gelap saat serangan Basara/Ultimate pada iGPU AMD di resolusi 540p & 1080p.
    * Memperbaiki tampilan gambar ganda (doubled picture) saat cutscene pada berbagai GPU/iGPU,
      termasuk stage boss yang masuk ke cutscene pada resolusi native 1080p.
    * Memperbaiki posisi glow kursor dan highlight menu utama/jeda pada resolusi 720p, 1080p, dan 1440p.
    * Memperbaiki artefak/smear di tepi kanan pada resolusi 480p dengan menyelaraskan lebar render
      ke grid tile 20x20 game (860x480).
  - Laporan Crash & Pemeriksaan Vulkan 1.3:
    * Crash dump yang mudah dibaca kini disimpan otomatis ke folder user\crash\.
    * Launcher memeriksa dukungan driver Vulkan 1.3 sebelum game dimulai dan menampilkan jendela
      peringatan bertema dark-navy & merah samurai dengan daftar GPU, versi Vulkan, serta tautan
      driver resmi NVIDIA/AMD/Intel (tetap memberi opsi untuk melanjutkan).
    * Jendela diagnostik crash kini pas di layar kecil (1366x768) dengan panel rincian yang dapat di-scroll.
  - Hentikan Paksa (Force Stop Dua Tahap):
    * Klik pertama pada "Hentikan Game" meminta jendela game menutup secara normal agar save data aman.
    * Klik kedua ("Paksa Berhenti") langsung menghentikan proses game jika macet/not responding.
  - Tracer & Laporan (F11):
    * Opsi "Tracer" menggantikan "Log Debug Audio" dan merekam log grafis sekaligus audio.
    * Tekan F11 di dalam game saat Tracer aktif untuk menangkap frame yang bermasalah, lalu klik
      "Laporan (F11)" di launcher untuk membuat paket .zip (< 9 MB) di user\reports\ dengan nama
      pengguna Windows yang sudah disamarkan secara otomatis.
    * Menyimpan maksimal 20 sesi laporan terakhir dan membersihkan file trace lama saat launcher dibuka.
  - GUI Pemetaan Kontroler Terpadu (Tanpa Jendela CMD):
    * Tombol "Atur Gamepad" kini membuka jendela grafis langsung di launcher dengan visualisasi analog
      real-time, wizard tombol langkah-demi-langkah, kalibrasi stik, dan preset manual.
    * Otomatis mencadangkan dan memulihkan mapping sebelumnya jika jendela ditutup sebelum disimpan.
  - Dukungan Bahasa Game (`Original (JP)` | `Indonesia (ID)`):
    * Jika paket opsional rom\st belum tersedia di instalasi portabel, gunakan
      "python scripts/basara_lang_tool.py build-dir --subdir st --dict mods/lang_id/dictionaries/st_id.json --out mods/lang_id"
      lalu "sync-vfs-tree" untuk membangun arsip stage secara lokal dari dump game Anda.
  - Dukungan High-DPI (Scaling Windows 125% / 150%):
    * Kolom pengaturan kiri dapat di-scroll dengan roda mouse pada layar laptop sehingga tombol
      MAINKAN GAME selalu terjangkau.
  - Catatan Upgrade dari v1.0.9-beta atau versi lama:
    * Cukup ekstrak ke folder launcher Anda. Save data di user\savedata\ tetap aman.

Cara Bermain
  1. Letakkan hasil dump game Anda (folder yang berisi eboot.bin, misalnya CUSA01159) di dalam folder
     "game\", atau klik "Pilih Folder..." di launcher.
  2. Buka "Sengoku Basara 4.exe" lalu tekan MAINKAN GAME. Saat pertama kali dijalankan, launcher akan
     menyiapkan image game dari eboot.bin (sekitar 1 menit).
  "Play Sengoku Basara 4.cmd" langsung menjalankan game dengan pengaturan terakhir.

Spesifikasi Minimum
  Windows 10 (1903+) atau Windows 11 64-bit, prosesor dengan dukungan AVX, serta kartu grafis (GPU)
  dengan dukungan Vulkan 1.3 dan driver terbaru.

Isi Folder
  Sengoku Basara 4.exe   launcher: tampilan, resolusi, upscaling, batas FPS, kontroler, DLC, cheat
  bin\        runtime utama (basara4-core.exe), mapper kontroler, dan file DLL
  game\       folder dump game (contoh: game\CUSA01159\eboot.bin)
  out\        image game yang telah disiapkan (dibuat otomatis)
  user\       save data, shader cache, basara4.ini, last_run.log, crash\, reports\, captures\
  scripts\    skrip persiapan image game
  launcher\   kode sumber launcher

Arsitektur Sistem
  - Single-Canvas UI Engine (Python 3.12 + Pillow): Menggunakan Python 3.12 terintegrasi
    (_internal\python312.dll) dengan rendering kanvas tunggal, tombol 2x supersampling, efek
    hover 60 FPS, terjemahan UI EN | ID instan, VFS bahasa game JP | ID non-destruktif, dan
    dukungan scroll High-DPI 125%/150%.
  - Ponytail Native x86-64 Runtime (bin\basara4-core.exe): Menjalankan kode x86-64 PS4
    eboot.bin secara langsung di Windows x64 dengan penerjemahan syscall Orbis OS -> Win32
    serta penulisan ulang instruksi CPU melalui disassembler iced-x86 bawaan.
  - Grafis Vulkan 1.3 + Audio ATRAC9 + Input SDL2: Pipeline grafis GNM/GNMX ke Vulkan 1.3
    dengan AMD FSR 1.0, RCAS, penyelarasan tile 20x20 (860x480), audio ATRAC9 tersinkronisasi,
    GUI pemetaan kontroler tanpa jendela konsol (--ui JSON IPC), dan sistem Tracer + Report F11.

Pintasan di Dalam Game (In-Game)
  Insert, atau R3 + L2 pada stik: membuka menu overlay di dalam game.
  F11 (saat Tracer dicentang): menangkap frame diagnostik untuk Laporan (F11).
  F12: mengambil tangkapan layar (screenshot).

Melaporkan Masalah (Bug Report)
  Centang "Tracer" di launcher, jalankan game, tekan F11 saat bug visual muncul, lalu tutup game
  dan klik "Laporan (F11)". Lampirkan file user\reports\basara4-report-*.zip ke GitHub Issues:
  https://github.com/aldoroku76-netizen/Basara-4-Sumeragi-nativePC-Substitle-Indonesia/issues
