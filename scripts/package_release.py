# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""Build GitHub-ready portable release archive (< 1 GB) without raw rom/st/ ARCs."""
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_ZIP = ROOT / "out" / "basara4-masamune-windows-v1.2.0.zip"
TMP_ZIP = ROOT / "out" / "basara4-masamune-windows-v1.2.0.zip.tmp"

TOP_FILES = [
    "Basara4Launcher.exe",
    "Sengoku Basara 4.exe",
    "basara4.ico",
    "basara4.png",
    "LICENSE",
    "NOTICE.md",
    "README.md",
    "README.txt",
    "README.id.txt",
]

TOP_DIRS = [
    "_internal",
    "bin",
    "assets",
    "launcher",
    "scripts",
]

EXCLUDE_DIR_NAMES = {"__pycache__", ".git", "scratch", "game", "DLC", "tools", "user", "out"}


def is_junction(path: Path) -> bool:
    try:
        return bool(os.lstat(path).st_file_attributes & 0x400)
    except OSError:
        return False


def main() -> None:
    OUT_ZIP.parent.mkdir(parents=True, exist_ok=True)
    files: dict[str, Path] = {}

    for rel in TOP_FILES:
        p = ROOT / rel
        if p.is_file():
            files[rel] = p

    for dname in TOP_DIRS:
        base = ROOT / dname
        if not base.is_dir():
            continue
        for dp, dn, fn in os.walk(base):
            dn[:] = [d for d in dn if d not in EXCLUDE_DIR_NAMES and not is_junction(Path(dp) / d)]
            for f in fn:
                if f.endswith((".pyc", ".pyo", ".pyc_raw")):
                    continue
                fp = Path(dp) / f
                rel = fp.relative_to(ROOT).as_posix()
                files[rel] = fp

    # Include mods/lang_id JSON dictionaries + standalone modified ARCs (excl. rom/st/ raw stage ARCs)
    mod_root = ROOT / "mods" / "lang_id"
    if mod_root.is_dir():
        for jname in ("dictionary_id.json", "pl_id.json", "st_id.json"):
            jp = mod_root / jname
            if jp.is_file():
                files[jp.relative_to(ROOT).as_posix()] = jp

        mod_rom = mod_root / "nativePS4" / "rom"
        gc = mod_rom / "game_common.arc"
        if gc.is_file() and gc.stat().st_nlink == 1:
            files[gc.relative_to(ROOT).as_posix()] = gc

        for sub in ("ui", "pl"):
            sub_dir = mod_rom / sub
            if not sub_dir.is_dir():
                continue
            for dp, dn, fn in os.walk(sub_dir):
                dn[:] = [d for d in dn if d not in EXCLUDE_DIR_NAMES and not is_junction(Path(dp) / d)]
                for f in fn:
                    fp = Path(dp) / f
                    if fp.stat().st_nlink == 1:
                        files[fp.relative_to(ROOT).as_posix()] = fp

    with zipfile.ZipFile(TMP_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rel in sorted(files):
            zf.write(files[rel], rel)

    TMP_ZIP.replace(OUT_ZIP)
    sz_mb = OUT_ZIP.stat().st_size / (1024 * 1024)
    ui_pl_cnt = sum(1 for r in files if r.startswith("mods/lang_id/nativePS4/rom/ui/pl/"))
    pl_cnt = sum(1 for r in files if r.startswith("mods/lang_id/nativePS4/rom/pl/"))
    st_cnt = sum(1 for r in files if r.startswith("mods/lang_id/nativePS4/rom/st/"))
    print(
        f"[PASS] Packaged {OUT_ZIP.name}: {len(files)} files, {sz_mb:.2f} MB "
        f"(ui/pl={ui_pl_cnt}, pl={pl_cnt}, st={st_cnt})"
    )


if __name__ == "__main__":
    main()
