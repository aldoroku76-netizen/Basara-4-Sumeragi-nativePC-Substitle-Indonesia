# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""Build ultra-lightweight GitHub-ready release archive (< 150 MB, 0 .arc game assets)."""
import os
import zipfile
from collections import defaultdict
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

PAYLOAD_FILES = [
    "mods/lang_id/dictionary_id.json",
    "mods/lang_id/pl_id.json",
    "mods/lang_id/st_id.json",
    "mods/lang_id/tex_payload.zip",
    "mods/lang_id/mod_info.ini",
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

    for rel in TOP_FILES + PAYLOAD_FILES:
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

    arc_cnt = sum(1 for r in files if r.lower().endswith(".arc"))
    if arc_cnt:
        raise RuntimeError(f"Refusing to package {arc_cnt} raw .arc game file(s)")

    with zipfile.ZipFile(TMP_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel in sorted(files):
            zf.write(files[rel], rel)

    TMP_ZIP.replace(OUT_ZIP)
    sz_mb = OUT_ZIP.stat().st_size / (1024 * 1024)
    by_dir = defaultdict(lambda: [0, 0])
    with zipfile.ZipFile(OUT_ZIP, "r") as zf:
        for info in zf.infolist():
            top = info.filename.split("/")[0] if "/" in info.filename else "(root)"
            by_dir[top][0] += 1
            by_dir[top][1] += info.compress_size
    print(f"[PASS] Packaged {OUT_ZIP.name}: {len(files)} files, {sz_mb:.2f} MB (arc_files=0)")
    for k, (c, cs) in sorted(by_dir.items(), key=lambda x: -x[1][1]):
        print(f"  {k:12s}: {c:4d} files | {cs/(1024*1024):6.2f} MB")


if __name__ == "__main__":
    main()
