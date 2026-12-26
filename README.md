# 戦国BASARA4 皇 — Sengoku Basara 4 Sumeragi (Native PC Port, Launcher & Indonesian Subtitle)

![Release](https://img.shields.io/badge/Release-v1.3.0-d62828?style=for-the-badge)
![Subtitle](https://img.shields.io/badge/Subtitle-Indonesia%20%7C%20Original%20JP-2ea043?style=for-the-badge)
![Platform](https://img.shields.io/badge/Platform-Windows%20x64-0078D6?style=for-the-badge&logo=windows)
![Graphics](https://img.shields.io/badge/Graphics-Vulkan%201.3%20%7C%20FSR%201.0-1269D8?style=for-the-badge&logo=vulkan)
![Runtime](https://img.shields.io/badge/Runtime-Python%203.12%20%2B%20Ponytail%20x86__64-D6A63A?style=for-the-badge&logo=python)
![Author](https://img.shields.io/badge/Developer-Timotius-ef4444?style=for-the-badge)

> **Native Windows x64 PC Port, Date Masamune Custom Desktop Launcher, and Clean Indonesian Subtitle Pack for Sengoku Basara 4 Sumeragi (`CUSA01159`).**  
> Powered by direct x86-64 CPU execution, real-time Orbis OS to Win32 syscall translation, Vulkan 1.3 SPIR-V graphics with AMD FSR 1.0 & RCAS, hardware-synchronized ATRAC9 audio, unified No-Console SDL2 Controller GUI, F11 Tracer & Session Report bundler, non-destructive **`Original (JP) | Indonesia (ID)`** VFS language switching, and a custom 60 FPS hardware-sliced UI engine by **Timotius**.
>
> Dokumentasi Bahasa Indonesia tersedia di [`README.id.txt`](README.id.txt).

![Launcher Preview](assets/launcher_preview.jpg)

---

## 🆕 What's New in `v1.3.0`

### Cutscene Movie Subtitles, 40/40 Romaji Skills, Zero Black-Spot UI & Ultra-Compact Package
- **Indonesian Cutscene / Movie Subtitle Builder (`scripts/basara_movie_sub_tool.py` & `mods/lang_id/movie_subs_id.json`):**
  - Scanned all **153** `nativePS4/movie/*.mp4` videos and compiled **145** subtitled cutscenes (**1,031** cues / **1,013** unique, **`0`** remaining English phrases — covering English-hardsubbed scenes, Japanese title-card intros, and character splashes) into a compact **`108.9 KB`** payload (`0` `.mp4` files inside the release zip).
  - Encodes with **PS4 `sceAvPlayer`-verified H.264 parameters** (`mp42`, `High@L4.0`, `has_b_frames=0`, exact input stream order, `~9.5 Mbps`, `color_range=tv`, `1/30000` timescale, `-use_editlist 0`, `+faststart`) via GPU `h264_nvenc` / `h264_amf` / `h264_qsv` (`libx264` fallback), hardlinking only the **8** non-captioned OP/background loops (`op_01..02`, `cs/fr/gl-bg_00`, `route_00..02`).
  - Verified live via `SPARTAN_AVPLAYER_TRACE=1` on a **newly encoded** cutscene (`evp004_20.mp4`: `AddSource = 0`, `EnableStream(0/1) = 0`, `GetAudioData -> 1`, `avplayer.video_start 1920x1080 codec=h264`) through the **5th VFS `--mount` override** (`/app0/nativePS4/movie`).
- **40/40 Romaji Skills (`waza_000..041`), 25 Officer Atlases (`cp_name_army_000..024`), 3 Unit Rank Atlases (`cp_name_han_000..002`), & Max 3-Line Descriptions:**
  - Standardized all **40/40** playable characters (`scripts/waza_names_40.json`) to authentic Japanese Romaji skill titles (Date Masamune preserves crisp English titles) with concise Indonesian battle mottos.
  - Localized all **25** faction officer/general atlases on the **true 3×8 (`320×64`) UV grid** (`cp_name_army_000..024`, `328` cells in `scripts/cp_name_army_25.json`) plus all **3** generic unit/squad/formation atlases (`cp_name_han_000..002`, `37` cells in `scripts/cp_name_han_3.json`, e.g. `Kapten Pasukan` / `Komandan Basis`) across `rom/ui/`, `rom/pl/`, and `rom/st/`.
  - Rewrote all **320** `msg_skill_list_jpn` entries in `dictionary_id.json` to strictly **`<= 3` lines / `<= 52` visible chars** (`skill_over3=0`).
- **Zero Black-Spot, Zero UV-Clipping UI & 0% CPU Idle Launcher (`402` Unique TEX / `1,237` ARC Injections across `175` ARCs):**
  - Hard UV Build Gate passes **`0` overlaps, `0` margin violations, `0` black spots** (`tex_payload.zip` = `10.11 MB`); `.patch_stamp.json` now hashes `tex_payload.zip` + all 3 dicts + `movie_subs_id.json` for automatic updates.
  - **Performance Fix:** Removed hardcoded `SPARTAN_FILE_TRACE=1` on normal launches (active only with **Tracer**) and paused launcher canvas breathing/polling (`1000 ms` idle poll) while `basara4-core.exe` runs (`~0%` CPU/GPU launcher overhead for smooth 60 FPS gameplay).
  - Fixed `setup_006` (`Urutkan [` / `Filter /`), `setup_007` (`Langka` / `Penguat`), `setup_012` (`Palu`/`Asah`/`Baja`/`Koban`/`Stok:` anti-collision), `setup_008` stroke, `settei_001/003/006`, `mode_006`/`mode_018` pure alpha=0 transparency, and `cp_name_pl` (`x=[66..254]` so `Shibata Katsuie` never clips).
  - Verified all 3 dictionaries clean via `audit-blank-vreq`: `st_id.json` (`25,163` items, `max_vis=38`, `0` errors), `pl_id.json` (`2,731` items, `max_vis=46`, `0` errors), `dictionary_id.json` (`6,285` items / `30` GMDs, `max_vis=52`, `skill_over3=0`, `0` errors).
- **Ultra-Compact Release Package (`< 105 MB`, `0` `.arc` / `0` `.mp4` Game Assets):**
  - Replaced duplicate PyInstaller wrapper binary with a lightweight native WinExe shim (`Sengoku Basara 4.exe`, **`229 KB`**, 7-layer HD Date Masamune icon + PE `VersionInfo 1.3.0.0`, saving ~6 MB).
  - Optimized runtime `assets/` (`20.02 MB` → **`2.63 MB`** at full native resolution) and pruned dev/test modules from `_internal/` while retaining `Basara4Launcher.exe` (`5.91 MB`, `7` HD icon frames, `GPL-2.0-or-later`, `VersionInfo 1.3.0.0`).

<details>
<summary><b>📜 Previous Changelog (v1.2.0, v1.1.2, v1.1.1, v1.1.0 & v1.0.9 Core Engine Fixes)</b></summary>

#### `v1.2.0` — 100% Battle Dialogue Dictionary (`rom/st/`), Cutscene Audit, & Official GPL-2.0-or-later Metadata
- **Battle Dialogue Localization (`mods/lang_id/st_id.json` & `rom/st/`):**
  - Translated all **25,163** unique CJK/Kana strings (**0** remaining CJK items, **0** tag errors, **0** watermarks) with a Tag-Aware Smart Word-Wrapper (`<= 38` visible chars/line, **0** bubble overflows across `9,427` wrapped / `9,073` condensed entries).
  - Rebuilt **3,095 / 3,095** stage `.arc` / `.gmd` archives (`2,109,060` patched rows; unpacked `audit-cjk` = `4,705,070 / 4,705,070` **100.00%** non-CJK clean rows), plus **100.00%** clean `rom/ui/` (`20,636/20,636`) and `rom/pl/` (`3,349/3,349`).
- **UI & Result Screen `.tex` Localization:** Patched **315** unique `.tex` atlases (**659** ARC replacements across **92** ARCs), including Post-Battle Result Screen headers/tabs (`result_000`, `result_002`, `result_010`), 5 left Map Menu items (`kassen_000`, `kassen_001`), and restored `1P 2P` badge pixels (`mode_009`).
- **Official License & PE Metadata:** Embedded Windows PE `VSVersionInfo` (`CompanyName: Timotius`, `LegalCopyright: Copyright (c) 2026 Timotius. Licensed under GPL-2.0-or-later.`), SPDX headers across `launcher/*.py` and `scripts/*.py`, and **View LICENSE** / **Lihat Lisensi** inside **Credits & License**.
- **HD 1:1 Date Masamune Icon & Payload-Only Packaging:** 2× supersampled 1:1 obsidian badge (`basara4.png` `512×512` + 7-layer `basara4.ico` `256/128/64/48/32/24/16 px`) and zero-`.arc` payload auto-patcher.

#### `v1.1.2` — Indonesian Subtitle Pack, 41 Latin Nameplates & UI Polish
- **Global `.tex` Rendering Guardrails (`scripts/basara_tex_tool.py`):** Enforced ≥ 4 px safe inner padding, auto shrink-to-fit, full alpha-clear before redraw, and ≥ 2 px dark stroke on light glyphs.
- **UI Atlas Fixes (`scripts/basara_tex_patches.py`):** Fixed clipping on Stage Select, Setup/Partner/Skill List, Basara Shop `L1`–`R1` tabs, material counters (`Asah`/`Baja`/`Palu`), and 40 Battle Result `1P` nameplates (`sr_name_pl`).

#### `v1.1.1` — PS4 `.tex` v157 UI & Character Nameplate Localization + Stage Index Fix
- **Native PS4 `.tex` v157 (`0x2A` YCbCr-BC3 + GCN 1D Morton Swizzle) Pipeline:** Replaced **270 unique UI textures** (**559 total ARC replacements across 12 UI archives**) while keeping `game/CUSA01159` untouched.
- **41 Character Nameplates in Crisp Latin (`242` textures across 6 families):** Vertical Character Select calligraphy (`charasele_01`), HUD/Pause/Battle Prepare/Select nameplates (`cp_name_pl` including alternate costume rows), Gallery (`gallery_name_pl`), Prize Exchange (`coin_name`), accented ID cards (`id_name`), and Chronicle plaques (`nenpyo_name_pl`).
- **28 Core Indonesian UI Atlases:** Title Screen prompt (`Tekan Tombol Touchpad`), Main Menu 6 buttons & vertical mode descriptions (`Sengoku Creation`, `Pertempuran Bebas`, `Galeri`, `Pengaturan`, `Panduan`, `Toko Basara`), Character Select headers/routes/pop-ups (`Pilih Panglima`, `Lanjutkan`, `Mulai Baru`, `Pilih Rute`, `Rute Tersedia`, `Rute Drama`, `Rute Anime`), Battle Prepare, Weapon Setup, Pause Menu, Settings, Ranks (`Shogun`–`Ronin`), and Stat labels (`HP`, `Serangan`, `Pertahanan`).
- **Free Battle Stage Name Fix (`msg_mission_name_jpn`):** Resolved a `-1` index shift so formerly dot-placeholder stages now display accurately (`Oda - Kastil Azuchi`, `Echizen - Kastil Kitanoshou`, `Dojo Takeda`).

#### `v1.1.0` — Full Indonesian GMD Localization & 4× `--mount` VFS Pipeline
- **In-Game Language Switch (`Original (JP)` | `Indonesia (ID)`):** Dedicated Card 1 selector with automatic NTFS hardlink & directory junction sync (`_ensure_mod_vfs_tree`) across up to 4 mount targets (`/app0/nativePS4/rom/game_common.arc`, `/rom/ui`, `/rom/pl`, `/rom/st`).
- **Localization Tooling (`scripts/basara_lang_tool.py` & `scripts/basara_tex_tool.py`):** Non-destructive MT Framework `ARC v7` / `GMD v2` extraction, validation, parallel VFS sync, direct unpack CJK regex auditing, and PS4 `.tex` v157 round-trip diagnostics.

#### `v1.0.9` — Core Engine, Diagnostics & Controller Fixes
- **Graphics Fixes:** Fixed AMD iGPU ultimate-attack darkening (`540p`/`1080p`), pre-rendered cutscene doubled-picture regression, menu cursor glow/highlight misalignment (`e2d_node_pos_patch` at `720p`/`1080p`/`1440p`), `480p` right-edge smearing (`860×480` tile-aligned to `RENDER_TILE = 20`), and automatic `4800 MB` direct memory allocation (`SPARTAN_DMEM_MB=4800`) at `1440p`/`1800p`/`4K`.
- **Crash Reports & Vulkan 1.3 Pre-Launch Check:** Human-readable crash dumps (`user/crash/`), pre-launch `vulkan-1.dll` GPU/driver probe with driver links, and `1366×768`-ready crash diagnostic modal.
- **Two-Stage Force Stop:** Graceful `WM_CLOSE` (`Stop Game`) followed by immediate termination (`Force Stop`) if the game freezes.
- **Tracer & `Report (F11)` Bundler:** Unified Render + Audio + `F11` frame capture toggle, `< 9 MB` privacy-masked session zip (`<ROOT>`, `<GAME>`, `<DLC>`, `<USER>`), and automatic 20-session pruner.
- **Unified No-Console Controller Mapping GUI (`basara4_controller.py`):** Live stick visualizer, interactive button wizard, presets, and atomic backup/restore over background JSON IPC (`basara4-pad-mapper.exe --ui`).
- **High-DPI Scaling & Bundled `iced-x86`:** Smooth mouse-wheel scrolling on `125%`/`150%` DPI displays, recursive DLC scanner, and bundled `iced-x86` inside `_internal/`.

</details>

---

## 🛠️ Launcher Features & Settings Breakdown

### 1. Real-Time Game Scanner & Dual Language Control (`EN | ID` + `JP | ID`)
- **Automatic `/game` Verification:** Dynamically validates `game/CUSA01159` (`eboot.bin` and `sce_sys/param.sfo`) and displays a green **`Ready to play` (`Siap dimainkan`)** badge or a red **`Game not ready` (`Game belum siap`)** warning banner.
- **In-Game Language Switch (`Original (JP)` | `Indonesia (ID)`):** Dynamically mounts clean Bahasa Indonesia assets across `game_common.arc`, `rom/ui/`, `rom/pl/`, `rom/st/`, and `nativePS4/movie/` (when cutscene subtitles are built locally) via up to **5** VFS `--mount` overrides, with automatic safe fallback to Original (JP) if `mods/lang_id` is absent.
- **Instant Launcher Localization (`EN` | `ID`):** Top-right toggle switches the entire launcher interface, tooltips, and dialogs between English and Bahasa Indonesia in real time.

### 2. Display & Graphics (`Tampilan & Grafis`)
- **Display Modes:** `Windowed`, `Borderless Fullscreen`, `Exclusive Fullscreen`.
- **Graphics Card (GPU):** Auto-prioritizes discrete Vulkan 1.3 GPUs or binds a specific adapter.
- **Frame Limit (`Batas FPS`):** `60 (native)`, `90`, `120`, `144`, `165`, `240`, or `Unlimited`.
- **Render Resolution (`Ukuran Resolusi`):** Sub-native (`360p`, tile-aligned `860×480`, `540p`, `720p`, `900p`) up to Native & High-Res (`1080p`, `1440p`, `1800p`, `4K`).
- **Upscaling & Controls:** **AMD FSR 1.0 (`FSR 1 - sharper`)**, `VSync`, `Sharpening (RCAS)`, `Tracer` (Render + Audio + `F11` capture), `Audio WAV Capture`, and **`Report (F11)`** (`Laporan (F11)`).
- **In-Game Shortcuts:** `Insert` or `R3 + L2` (Overlay Menu) · `F11` (Tracer Frame Capture) · `F12` (Screenshot).

### 3. Controller & Input (`Kontroler & Input`)
- **Input Modes:** `Primary Gamepad (P1 & P2)` (XInput, DirectInput, DualShock 4, DualSense) or `Keyboard & Mouse Co-Op`.
- **Control Configuration:** `KBM Controls`, **Unified No-Console `Control Gamepad` GUI**, `Analog Mode` (deadzone & sensitivity calibration), and `Reset Mapping`.

### 4. Game Utilities (`Utilitas & Mods`)
- **`⚡ Cheats & Mods`:** Built-in runtime cheats (Max Basara Gauge, Max Health, Infinite Drive, Max Zenny, All Weapons/Inscriptions).
- **`📦 Manage DLC`:** Recursive extracted DLC scanner & entitlement verifier supporting all 56 add-ons.
- **`📄 Open Log` · `🎵 Audio Log` · `💾 Open Saves`:** Direct shortcuts to `user/last_run.log`, `user/audio_debug.log`, and `user/savedata/`.

---

## ⚙️ Architecture Overview

1. **Single-Canvas Pillow UI Engine (`_internal/python312.dll` + `launcher/basara4_launcher.py`):** Native Python 3.12 + Tkinter/Pillow compositor with 2x-supersampled `_BTN_CACHE` pill buttons, 60 FPS gold hover animations, `EN | ID` launcher switching, non-destructive `JP | ID` VFS mounting (`mods/lang_id/`), and High-DPI mouse-wheel scrolling.
2. **Ponytail Binary Translation Core (`bin/basara4-core.exe` + `scripts/prepare.py`):** Native Windows x64 execution of PS4 `eboot.bin` with real-time Orbis OS → Win32 syscall translation and bundled `iced-x86` ISA rewriting.
3. **Graphics, Audio & Input Pipeline:** Vulkan 1.3 + AMD FSR 1.0/RCAS (`RENDER_TILE = 20`, `e2d_node_pos_patch`), hardware-synchronized 48kHz ATRAC9 PCM audio, No-Console SDL2 JSON IPC mapper (`basara4_controller.py`), and `< 9 MB` masked `Report (F11)` bundler (`basara4_report.py`).

---

## 🚀 How to Install & Use

1. **Download Release `v1.3.0`:**
   - Download `basara4-masamune-windows-v1.3.0.zip` from [**Releases**](https://github.com/aldoroku76-netizen/Basara-4-Sumeragi-nativePC-Substitle-Indonesia/releases) and extract it to an NTFS drive.
2. **Place Your Game Files in `/game`:**
   - Copy your extracted *Sengoku Basara 4 Sumeragi* (`CUSA01159`) directory (containing `eboot.bin` and `sce_sys/param.sfo`) into `game/CUSA01159/`:
     ```text
     <Launcher_Root>/
     ├── game/
     │   └── CUSA01159/
     │       ├── eboot.bin
     │       └── sce_sys/
     ├── DLC/                  # (Optional) Extracted DLC folders
     ├── mods/
     │   └── lang_id/          # Included Indonesian Subtitle & UI Pack
     ├── assets/
     ├── bin/
     ├── launcher/
     └── Sengoku Basara 4.exe
     ```
3. **Select Language & Launch:**
   - Run **`Sengoku Basara 4.exe`** (or **`Basara4Launcher.exe`**).
   - Verify the header badge shows **`● Ready to play`** (`✓ Game image ready.`).
   - Choose **Game Language: `Indonesia (ID)`** (or **`Original (JP)`**) in Card 1, then click **`PLAY GAME`** (`MAINKAN GAME`). First launch prepares `out/` from `eboot.bin` (~1 minute).

> **Optional — Local Battle Stage & Cutscene Subtitles (`rom/st/` & `nativePS4/movie/`):** The release zip ships with zero raw game `.arc`/`.mp4` assets (`< 105 MB`). On first launch in **Indonesia (ID)** mode, `Basara4Launcher.exe` automatically patches UI/Equipment/41 Nameplates/40 Character Dramas from your local dump in ~4 seconds. Open **Credits & License** to run the 1-click **Build Battle Stage Subtitles (`rom/st/`)** or **Build Cutscene Subtitles (`movie`)** builders (requires FFmpeg on `PATH` or in `tools/`; supports GPU `h264_nvenc` / `h264_amf` / `h264_qsv` and `libx264`).

---

## 👤 Credits & License
- **Copyright (c) 2026 Timotius**
- **Lead Developer & Maintainer:** **Timotius**
- **License:** GNU General Public License v2.0 or later (`GPL-2.0-or-later`). Full third-party notices and runtime credits are documented in [NOTICE.md](NOTICE.md) and [LICENSE](LICENSE).
- *Sengoku Basara 4 Sumeragi* is a trademark of CAPCOM CO., LTD. No copyrighted game assets, ROMs, or PKG files are included in this repository.
