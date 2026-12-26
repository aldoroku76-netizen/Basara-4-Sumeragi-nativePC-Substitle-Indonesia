Basara 4 PC - by Timotius (v1.3.0)
==================================
Sengoku Basara 4 Sumeragi (PS4, CUSA01159) running natively on Windows x64.
Free software, GNU GPL v2 or later. Credits: NOTICE.md. No game files are included.
GitHub: https://github.com/aldoroku76-netizen/Basara-4-Sumeragi-nativePC-Substitle-Indonesia

What's new in v1.3.0
  - Indonesian Cutscene / Movie Subtitle Builder (5th VFS --mount):
    * Scanned all 153 nativePS4\movie\*.mp4 files into compact mods\lang_id\movie_subs_id.json
      (108.7 KB, 143 subtitled movies, 1,029 cues / 1,011 unique, 0 remaining English phrases).
    * GPU-accelerated FFmpeg apply (h264_nvenc / h264_amf / h264_qsv / libx264 fallback) masks
      source hardsubs/cards cleanly and renders crisp Georgia serif Indonesian subtitles;
      10 non-captioned/OP/background MP4s are NTFS-hardlinked (0 bytes changed in game\).
    * Verified live via SPARTAN_AVPLAYER_TRACE=1 as the 5th VFS --mount (/app0/nativePS4/movie)
      in Indonesia (ID) mode; 1-click "Build Cutscene Subtitles (Movie)" in Credits & License.
  - 40/40 Romaji Skills, 25 Enemy Officer Atlases (527 Cells) & Max 3-Line Descriptions:
    * Standardized all 40 playable characters (waza_000..041) to authentic Japanese Romaji skill
      names (Date Masamune preserves crisp English titles) + Indonesian battle mottos.
    * Localized all 25 faction officer atlases (cp_name_army_000..024, 527 cells incl. Ikeda
      Tsuneoki) across rom\ui\, rom\pl\, and rom\st\, and tightened cp_name_pl (x=[66..254]) so
      long names like Shibata Katsuie never clip.
    * Rewrote all 320 msg_skill_list_jpn entries to <= 3 lines / <= 52 visible chars
      (skill_over3=0), fixing top clipping in the Skill List.
  - Zero Black-Spot & Zero UV-Clipping UI Polish (399 Unique TEX / 1,232 ARC Injections):
    * Hard UV Build Gate passes 0 overlaps, 0 margin violations, 0 black spots (tex_payload.zip
      = 10.19 MB across 175 ARCs). Fixed settei_001/003/006 (48 px pitch, Aktif/Lepas), setup_002
      (blue parchment blend, no black boxes), setup_006 (Urutkan/Filter), setup_007 (Penguat),
      setup_012 (Palu/Asah/Baja/Koban/Stok: anti-collision), setup_008 stroke, and mode_018.
    * audit-blank-vreq clean on all 3 dictionaries: st_id.json (25,163), pl_id.json (2,731),
      dictionary_id.json (6,285 / 30 GMDs, skill_over3=0) — 0 errors, 0 CJK, 0 non-ASCII.
  - Ultra-Compact Release Package (< 105 MB, 0 .arc / 0 .mp4 game files):
    * Lightweight native WinExe shim Sengoku Basara 4.exe (229 KB, 7 HD icon frames, VersionInfo
      1.3.0.0) launches Basara4Launcher.exe (5.91 MB); runtime assets/ optimized 20.02 MB ->
      2.63 MB (full native resolution preserved); dev/test modules pruned from _internal\.

What's new in v1.2.0
  - 100% Battle Dialogue Dictionary (rom/st/) & Bubble Word-Wrapper:
    * Translated all 25,163 unique CJK/Kana strings in mods\lang_id\st_id.json (0 remaining
      CJK, 0 tag errors, 0 watermarks) with smart word-wrapping (<=38 visible chars/line,
      0 bubble overflows) and rebuilt 3,095 stage ARCs (2,109,060 patched rows; 4,705,070/
      4,705,070 non-CJK clean rows).
    * Audited rom\demo\ (444 ARCs, 0 GMDs); nativePS4\movie\*.mp4 (153 H.264+AAC videos)
      use burned-in English hardsubs.
  - Result Screen, Map Menu & 2P Badge TEX Fixes (315 Unique TEX / 659 ARC Injections):
    * Localized Post-Battle Result Screen (result_000, result_002, result_010), 5 left Map
      Menu items (kassen_000, kassen_001), and restored 100% original 1P/2P badge pixels.
  - Official GPL-2.0-or-later License & Windows PE Metadata:
    * Embedded PE VersionInfo 1.2.0.0 into Basara4Launcher.exe and Sengoku Basara 4.exe, added
      SPDX headers to launcher\*.py and scripts\*.py, and added View LICENSE to Credits.
  - HD 1:1 Date Masamune Icon & GitHub-Ready Package (<1 GB):
    * 7-layer basara4.ico (256..16 px) & 512x512 basara4.png embedded in both EXEs and
      launcher title bar/taskbar; ultra-light payload-only zip (0 .arc game files, ~130 MB)
      auto-patches from your local game dump on first Indonesia (ID) launch (~4 seconds).

What's new in v1.1.2
  - PS4 .tex v157 UI Polish & Battle Result 1P Nameplate (310 Unique TEX / 92 ARCs):
    * Global safe inner padding (>=4 px), auto shrink-to-fit, full alpha clear, and >=2 px dark
      stroke on light text for crisp contrast over bright buttons.
    * Fixed clipping/residue on Stage Select (Babak 1-8, Rute Anime/Drama, Shogun-Ronin, L1/R1),
      Skill List (Skill Khas+, *Saat tombol default), Basara Shop tabs (Equip/Beli/Perkuat/
      Sintesis/Bongkar), material counters (Asah/Baja/Palu), and 40 Battle Result 1P nameplates.

What's new in v1.1.1
  - PS4 .tex v157 UI & 41-Character Latin Nameplate Localization (270 Unique TEX / 12 UI ARCs):
    * Native PS4 GCN 1D Morton swizzle + YCbCr-BC3 pipeline (scripts\basara_tex_tool.py &
      scripts\basara_tex_patches.py) replaces 270 unique UI textures (559 ARC injections across
      12 UI archives) non-destructively without modifying game\.
    * All 41 playable character nameplates now display in sharp Latin typography across Character
      Select calligraphy (charasele_01), HUD/Pause/Prepare nameplates (cp_name_pl), Gallery
      (gallery_name_pl), Prize Exchange (coin_name), ID cards (id_name), and Chronicle (nenpyo_name_pl).
    * 28 core UI atlases translated to Indonesian: Title prompt, 6 Main Menu buttons + vertical
      descriptions, Character Select header/routes/pop-ups, Pause Menu, Battle Prepare, Weapon
      Setup, Settings, Ranks (Shogun-Ronin), and Stat labels.
  - Free Battle Stage Name Fix (msg_mission_name_jpn):
    * Fixed a -1 index shift so formerly "." stage entries display accurately (Oda - Kastil Azuchi,
      Echizen - Kastil Kitanoshou, Dojo Takeda).

Included from v1.1.0
  - In-Game Language Switch (Original JP | Indonesia ID) with 4x --mount VFS:
    * Card 1 selector mounts clean Bahasa Indonesia localization non-destructively across up to
      4 targets: game_common.arc, rom\ui, rom\pl (40 character GMDs, 100%), and rom\st
      (3,095 stage ARCs: 100% battle HUD/objectives + high-frequency battle dialogue).
    * Automatic recursive NTFS hardlink/junction VFS sync in the launcher.
    * Tooling: scripts\basara_lang_tool.py and scripts\basara_tex_tool.py.

Core Engine Fixes from v1.0.9 (Included)
  - Graphics fixes:
    * Fixed AMD integrated GPU screen darkening during ultimate attacks at 540p and 1080p.
    * Fixed doubled/ghosted picture during cutscenes across GPUs and iGPUs (including stages that
      enter a boss cutscene at native 1080p).
    * Fixed menu cursor glow and selection highlight alignment at 720p, 1080p, and 1440p.
    * Fixed 480p right-edge smearing by rounding internal render width to the game's 20x20 tile
      grid (860x480).
  - Crash reports & Vulkan 1.3 check:
    * Readable crash dumps are written to user\crash\ when the game crashes.
    * The launcher checks for Vulkan 1.3 support before starting and warns if your driver is too old.
    * The crash diagnostic dialog now fits on smaller screens (1366x768) with scrollable details.
  - Force Stop:
    * First click on "Stop Game" asks the game window to close cleanly so saves can finish.
    * Second click ("Force Stop") immediately terminates the process if it is frozen.
  - Tracer & Report (F11):
    * "Tracer" replaces "Audio debug log" and records both graphics and audio logs.
    * Press F11 in-game while Tracer is ticked to capture a broken frame, then click "Report (F11)"
      in the launcher to create a privacy-masked .zip report (< 9 MB) in user\reports\.
    * Keeps up to 20 report sessions automatically and cleans stale unbundled trace files on startup.
  - Unified Controller Mapping GUI:
    * "Control Gamepad" now opens a single graphical window with live stick crosshairs, step-by-step
      button binding, stick calibration, and manual presets (no command-prompt window).
    * Automatically backs up and restores your previous mapping if closed before saving.
  - High-DPI & 125%/150% Windows scaling:
    * Mouse-wheel scrolling on the left settings column keeps PLAY GAME reachable on smaller displays.
  - Upgrading from v1.0.9-beta or earlier:
    * Simply extract over your existing launcher folder. Your saves in user\savedata\ are kept.

How to play
  1. Put your own game dump (the folder that contains eboot.bin) in "game\", or press
     "Browse" in the launcher and choose it somewhere else.
  2. Open "Sengoku Basara 4.exe" and press PLAY GAME. The first start prepares the game image from
     eboot.bin (about a minute). It is redone automatically if eboot.bin changes.
  "Play Sengoku Basara 4.cmd" starts the game straight away with the last settings.

Requirements
  Windows 10 (1903+) or 11, 64-bit. A CPU with AVX. A graphics card with Vulkan 1.3 and a current
  driver.

Folder contents
  Sengoku Basara 4.exe   launcher: display, resolution, upscaling, frame rate, controller, DLC, cheats
  bin\        the runtime (basara4-core.exe), the controller mapper and their DLLs
  game\       the game dump (e.g. game\CUSA01159\eboot.bin)
  out\        the prepared game image (made automatically)
  user\       saves, shader cache, basara4.ini, last_run.log, crash\, reports\, captures\
  scripts\    the image preparation scripts
  launcher\   the launcher source

Launcher options
  Display mode      Windowed, Borderless, Exclusive
  Resolution        360p, 480p (860x480), 540p, 720p, 900p, 1080p Native, 1440p, 1800p, 4K
  Upscaling         Off, or FSR 1 (sharper)
  Frame limit       60 (default), 90, 120, 144, 165, 240, Unlimited
  VSync, sharpening (RCAS), anisotropic filtering 2x-16x
  Diagnostics       Tracer (Render + Audio + F11 capture), Audio WAV Capture, Report (F11)
  Controller        Control Gamepad (No-Console GUI), KBM Controls, Analog Mode, Reset Mapping
  Utilities         Cheats & Mods, Manage DLC, Open Log, Audio Log, Open Saves
  Credits           shows NOTICE.md

Extracted DLC
  Use "Manage DLC" to choose the parent folder containing extracted add-on folders (such as DLC\).
  The flexible scanner recursively finds every add-on containing sce_sys\param.sfo. Raw PKG files
  are not opened or decrypted.

In-game shortcuts
  Insert, or R3 + L2 on the controller: open in-game menu.
  F11 (when Tracer is ticked): capture diagnostic frame for Report (F11).
  F12: take a screenshot.

Reporting problems
  Tick "Tracer" in the launcher, start the game, press F11 if you see a visual bug, then close the
  game and click "Report (F11)". Attach the generated user\reports\basara4-report-*.zip to GitHub
  Issues: https://github.com/aldoroku76-netizen/Basara-4-Sumeragi-nativePC-Substitle-Indonesia/issues
