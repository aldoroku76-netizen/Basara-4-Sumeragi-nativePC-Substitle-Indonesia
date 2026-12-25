# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""Build and packaging script for Sengoku Basara 4 Launcher.

Compiles launcher/basara4_launcher.py with the bundled Python 3.12 runtime and
injects the bytecode into the PyInstaller executables ('Sengoku Basara 4.exe' and 'Basara4Launcher.exe').
"""
import ctypes
import os
import shutil
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER_PY = ROOT / "launcher" / "basara4_launcher.py"
PYC_RAW = ROOT / "launcher" / "basara4_launcher.pyc_raw"
ORIG_EXE = ROOT / "Sengoku Basara 4.exe.orig"
if not ORIG_EXE.is_file() and (ROOT / "assets" / "Sengoku Basara 4.exe.orig").is_file():
    ORIG_EXE = ROOT / "assets" / "Sengoku Basara 4.exe.orig"
TARGET_EXE1 = ROOT / "Sengoku Basara 4.exe"
TARGET_EXE2 = ROOT / "Basara4Launcher.exe"


def compile_with_python312():
    print(f"[*] Compiling {LAUNCHER_PY} using _internal/python312.dll...")
    os.environ["PYTHONPATH"] = str(ROOT / "_internal" / "base_library.zip") + ";" + str(ROOT / "_internal")
    os.environ["PYTHONHOME"] = str(ROOT / "_internal")

    dll_path = str(ROOT / "_internal" / "python312.dll")
    py312 = ctypes.CDLL(dll_path)
    py312.Py_InitializeEx.argtypes = [ctypes.c_int]
    py312.Py_InitializeEx.restype = None
    py312.Py_InitializeEx(0)

    code = f"""
import marshal
src = open(r"{LAUNCHER_PY}", "r", encoding="utf-8").read()
co = compile(src, "basara4_launcher.py", "exec")
with open(r"{PYC_RAW}", "wb") as f:
    marshal.dump(co, f)
print("SUCCESSFULLY COMPILED bytecode with Python 3.12 DLL!")
"""
    py312.PyRun_SimpleString.argtypes = [ctypes.c_char_p]
    py312.PyRun_SimpleString.restype = ctypes.c_int
    res = py312.PyRun_SimpleString(code.encode("utf-8"))
    py312.Py_FinalizeEx.restype = ctypes.c_int
    py312.Py_FinalizeEx()

    if res != 0 or not PYC_RAW.is_file():
        raise RuntimeError(f"Compilation failed with exit code {res}")
    print(f"[+] Bytecode written to {PYC_RAW} ({PYC_RAW.stat().st_size} bytes)")


def rebuild_pyinstaller_exe(orig_exe_path, pyc_path, out_exe_path):
    print(f"[*] Injecting bytecode into {out_exe_path.name}...")
    with open(orig_exe_path, "rb") as f:
        exe_data = f.read()

    with open(pyc_path, "rb") as f:
        pyc_data = f.read()

    magic = b"MEI\x0c\x0b\n\x0b\x0e"
    c_idx = exe_data.rfind(magic)
    if c_idx == -1:
        raise ValueError("Could not find PyInstaller cookie in base executable")

    _, orig_archive_len, orig_toc_offset, orig_toc_len, pyvers, pylib = struct.unpack(
        "!8sIIii64s", exe_data[c_idx:c_idx + 88]
    )
    archive_start = (c_idx + 88) - orig_archive_len

    # Parse TOC
    curr = archive_start + orig_toc_offset
    entries = []
    while curr < archive_start + orig_toc_offset + orig_toc_len:
        entry_len, = struct.unpack("!I", exe_data[curr:curr + 4])
        pos, dlen, ulen, cflag, typcd = struct.unpack("!IIIbb", exe_data[curr + 4:curr + 18])
        name = exe_data[curr + 18:curr + entry_len].rstrip(b"\x00")
        entries.append({
            "name": name,
            "pos": pos,
            "len": dlen,
            "ulen": ulen,
            "cflag": cflag,
            "typcd": typcd,
            "raw_entry": bytearray(exe_data[curr:curr + entry_len]),
        })
        curr += entry_len

    # Compress new bytecode
    new_compressed = zlib.compress(pyc_data, 9)
    new_dlen = len(new_compressed)
    new_ulen = len(pyc_data)

    launcher_entry = next(e for e in entries if e["name"] == b"basara4_launcher")
    orig_pos = launcher_entry["pos"]
    orig_dlen = launcher_entry["len"]
    delta = new_dlen - orig_dlen

    bootloader_and_prefix = exe_data[:archive_start + orig_pos]
    orig_launcher_end = archive_start + orig_pos + orig_dlen
    archive_middle = exe_data[orig_launcher_end:archive_start + orig_toc_offset]

    for e in entries:
        if e["name"] == b"basara4_launcher":
            e["len"] = new_dlen
            e["ulen"] = new_ulen
            e["cflag"] = 1
        elif e["pos"] > orig_pos:
            e["pos"] += delta
        struct.pack_into("!IIIbb", e["raw_entry"], 4, e["pos"], e["len"], e["ulen"], e["cflag"], e["typcd"])

    new_toc_data = b"".join(e["raw_entry"] for e in entries)
    new_toc_offset = orig_toc_offset + delta
    new_archive_len = orig_archive_len + delta

    new_cookie = struct.pack(
        "!8sIIii64s", magic, new_archive_len, new_toc_offset, len(new_toc_data), pyvers, pylib
    )

    final_data = bootloader_and_prefix + new_compressed + archive_middle + new_toc_data + new_cookie

    with open(out_exe_path, "wb") as f:
        f.write(final_data)

    print(f"[+] Successfully rebuilt {out_exe_path} (size: {len(final_data)} bytes)")


def update_pe_icon(exe_path, ico_path):
    """Inject multi-resolution icon directly into PE header without disturbing any overlay."""
    kernel32 = ctypes.windll.kernel32
    exe_path = Path(exe_path).resolve()
    ico_path = Path(ico_path).resolve()

    full_data = exe_path.read_bytes()
    magic = b"MEI\x0c\x0b\n\x0b\x0e"
    c_idx = full_data.rfind(magic)
    if c_idx != -1:
        _, orig_archive_len, orig_toc_offset, orig_toc_len, pyvers, pylib = struct.unpack("!8sIIii64s", full_data[c_idx:c_idx + 88])
        archive_start = (c_idx + 88) - orig_archive_len
        pe_data = full_data[:archive_start]
        overlay_data = full_data[archive_start:]
    else:
        import pefile as _pef
        _p = _pef.PE(data=full_data, fast_load=True)
        _ov = _p.get_overlay_data_start_offset()
        _p.close()
        pe_data = full_data[:_ov] if _ov else full_data
        overlay_data = full_data[_ov:] if _ov else b""

    temp_pe = ROOT / "scratch" / "temp_pe.exe"
    temp_pe.parent.mkdir(parents=True, exist_ok=True)
    temp_pe.write_bytes(pe_data)

    ico_data = ico_path.read_bytes()
    reserved, typ, count = struct.unpack("<HHH", ico_data[:6])
    ico_entries = []
    for i in range(count):
        off = 6 + i * 16
        w, h, colors, res, planes, bpp, size, offset = struct.unpack("<BBBBHHII", ico_data[off:off+16])
        ico_entries.append({
            "w": w, "h": h, "colors": colors, "res": res, "planes": planes, "bpp": bpp,
            "size": size, "offset": offset, "data": ico_data[offset:offset+size]
        })

    grp_header = struct.pack("<HHH", 0, 1, count)
    grp_entries = bytearray()
    for idx, e in enumerate(ico_entries, start=1):
        grp_entries += struct.pack("<BBBBHHIH", e["w"], e["h"], e["colors"], e["res"], e["planes"], e["bpp"], e["size"], idx)
    grp_data = grp_header + bytes(grp_entries)

    import pefile

    # Detect existing resource languages for RT_ICON / RT_GROUP_ICON so we replace the old icon cleanly.
    old_icons: list[tuple[int, int]] = []
    old_groups: list[tuple[int, int]] = []
    try:
        pe_tmp = pefile.PE(str(temp_pe), fast_load=True)
        pe_tmp.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        for rt in getattr(pe_tmp, "DIRECTORY_ENTRY_RESOURCE", None).entries:
            if rt.id == 3:  # RT_ICON
                for nm in rt.directory.entries:
                    for lg in nm.directory.entries:
                        old_icons.append((nm.id, lg.id))
            elif rt.id == 14:  # RT_GROUP_ICON
                for nm in rt.directory.entries:
                    for lg in nm.directory.entries:
                        old_groups.append((nm.id, lg.id))
        pe_tmp.close()
    except Exception:
        pass

    from ctypes import wintypes
    RT_ICON = ctypes.cast(3, wintypes.LPCWSTR)
    RT_GROUP_ICON = ctypes.cast(14, wintypes.LPCWSTR)

    kernel32.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    kernel32.BeginUpdateResourceW.restype = wintypes.HANDLE
    kernel32.UpdateResourceW.argtypes = [
        wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.WORD, ctypes.c_void_p, wintypes.DWORD,
    ]
    kernel32.UpdateResourceW.restype = wintypes.BOOL
    kernel32.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    kernel32.EndUpdateResourceW.restype = wintypes.BOOL

    h_update = kernel32.BeginUpdateResourceW(str(temp_pe), False)
    if not h_update:
        raise RuntimeError(f"BeginUpdateResourceW failed for {exe_path.name}")

    for old_id, old_lang in old_icons:
        kernel32.UpdateResourceW(h_update, RT_ICON, ctypes.cast(old_id, wintypes.LPCWSTR), old_lang, None, 0)
    for old_gid, old_glang in old_groups:
        kernel32.UpdateResourceW(h_update, RT_GROUP_ICON, ctypes.cast(old_gid, wintypes.LPCWSTR), old_glang, None, 0)

    ICON_LANG = 1033  # Match standard Windows en-US / PyInstaller / VS_VERSION_INFO resource lang
    for idx, e in enumerate(ico_entries, start=1):
        icon_id = ctypes.cast(idx, wintypes.LPCWSTR)
        raw_buf = (ctypes.c_char * len(e["data"])).from_buffer_copy(e["data"])
        if not kernel32.UpdateResourceW(h_update, RT_ICON, icon_id, ICON_LANG, raw_buf, len(e["data"])):
            raise RuntimeError(f"UpdateResourceW(RT_ICON, {idx}) failed for {exe_path.name}")

    grp_buf = (ctypes.c_char * len(grp_data)).from_buffer_copy(grp_data)
    if not kernel32.UpdateResourceW(h_update, RT_GROUP_ICON, ctypes.cast(1, wintypes.LPCWSTR), ICON_LANG, grp_buf, len(grp_data)):
        raise RuntimeError(f"UpdateResourceW(RT_GROUP_ICON) failed for {exe_path.name}")
    if not kernel32.EndUpdateResourceW(h_update, False):
        raise RuntimeError(f"EndUpdateResourceW failed for {exe_path.name}")

    new_pe_data = temp_pe.read_bytes()
    final_data = new_pe_data + overlay_data
    exe_path.write_bytes(final_data)
    print(f"[+] Injected Date Masamune HD icon ({count} frames, lang={ICON_LANG}) into {exe_path.name}")


def _vs_pad(b: bytes) -> bytes:
    rem = len(b) % 4
    return b + (b"\x00" * (4 - rem) if rem else b"")


def _vs_node(key: str, value: bytes, wtype: int, children: bytes = b"") -> bytes:
    key_b = key.encode("utf-16-le") + b"\x00\x00"
    hdr_len = 6 + len(key_b)
    pad1 = b"\x00" * ((4 - hdr_len % 4) % 4)
    val_len = len(value) // 2 if wtype == 1 else len(value)
    body = _vs_pad(value) if value else b""
    total = hdr_len + len(pad1) + len(body) + len(children)
    return struct.pack("<HHH", total, val_len, wtype) + key_b + pad1 + body + children


def build_vs_version_info(original_filename: str) -> bytes:
    strings = [
        ("CompanyName", "Timotius"),
        ("FileDescription", "Sengoku Basara 4 Sumeragi Native PC Launcher (ver. Masamune)"),
        ("FileVersion", "1.3.0.0"),
        ("InternalName", "Basara4Launcher"),
        ("LegalCopyright", "Copyright (c) 2026 Timotius. Licensed under GPL-2.0-or-later."),
        ("OriginalFilename", original_filename),
        ("ProductName", "Sengoku Basara 4 Sumeragi Native PC Port (ver. Masamune)"),
        ("ProductVersion", "1.3.0.0"),
    ]
    st_children = b"".join(
        _vs_pad(_vs_node(k, v.encode("utf-16-le") + b"\x00\x00", 1)) for k, v in strings
    )
    st_node = _vs_node("040904B0", b"", 1, st_children)
    sfi_node = _vs_node("StringFileInfo", b"", 1, st_node)
    vfi_child = _vs_node("Translation", struct.pack("<HH", 1033, 1200), 0)
    vfi_node = _vs_node("VarFileInfo", b"", 1, vfi_child)
    ffi = struct.pack(
        "<13I",
        0xFEEF04BD, 0x00010000,
        (1 << 16) | 3, (0 << 16) | 0,
        (1 << 16) | 3, (0 << 16) | 0,
        0x3F, 0x0, 0x40004, 0x1, 0x0, 0x0, 0x0,
    )
    return _vs_node("VS_VERSION_INFO", ffi, 0, sfi_node + vfi_node)


def update_pe_version_info(exe_path, original_filename):
    import ctypes
    from ctypes import wintypes
    import pefile

    exe_path = Path(exe_path).resolve()
    full_data = exe_path.read_bytes()
    pe = pefile.PE(data=full_data, fast_load=True)
    overlay_offset = pe.get_overlay_data_start_offset()
    pe.close()
    pe_data = full_data[:overlay_offset] if overlay_offset else full_data
    overlay_data = full_data[overlay_offset:] if overlay_offset else b""

    temp_pe = ROOT / "scratch" / "temp_pe_ver.exe"
    temp_pe.parent.mkdir(parents=True, exist_ok=True)
    temp_pe.write_bytes(pe_data)

    kernel32 = ctypes.windll.kernel32
    kernel32.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    kernel32.BeginUpdateResourceW.restype = wintypes.HANDLE
    kernel32.UpdateResourceW.argtypes = [
        wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.WORD, ctypes.c_void_p, wintypes.DWORD,
    ]
    kernel32.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]

    ver_blob = build_vs_version_info(original_filename)
    h_update = kernel32.BeginUpdateResourceW(str(temp_pe), False)
    if not h_update:
        raise RuntimeError(f"BeginUpdateResourceW failed for {exe_path.name}")
    buf = (ctypes.c_char * len(ver_blob)).from_buffer_copy(ver_blob)
    kernel32.UpdateResourceW(h_update, ctypes.cast(16, wintypes.LPCWSTR), ctypes.cast(1, wintypes.LPCWSTR), 1033, buf, len(ver_blob))
    kernel32.EndUpdateResourceW(h_update, False)

    exe_path.write_bytes(temp_pe.read_bytes() + overlay_data)
    temp_pe.unlink(missing_ok=True)
    print(f"[+] Embedded PE VersionInfo 1.3.0.0 into {exe_path.name}")


def build_native_shim(out_exe_path: Path) -> bool:
    """Compile ultra-lightweight Win32 launcher shim for Sengoku Basara 4.exe (~230 KB vs 6.2 MB)."""
    import subprocess
    shim_cs = ROOT / "launcher" / "shim_launcher.cs"
    csc = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    if csc.is_file() and shim_cs.is_file():
        ico = ROOT / "basara4.ico"
        cmd = [str(csc), "/nologo", "/target:winexe", "/optimize+", f"/out:{out_exe_path}"]
        if ico.is_file():
            cmd.append(f"/win32icon:{ico}")
        cmd.append(str(shim_cs))
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and out_exe_path.is_file():
            print(f"[+] Built native Win32 shim {out_exe_path.name} ({out_exe_path.stat().st_size:,} bytes)")
            return True
        print(f"[WARN] csc shim build failed: {r.stdout} {r.stderr}")
    return False


def main():
    shutil.copy2(LAUNCHER_PY, ROOT / "_internal" / "basara4_launcher.py")
    compile_with_python312()
    # Full PyInstaller executable for Basara4Launcher.exe
    rebuild_pyinstaller_exe(ORIG_EXE, PYC_RAW, TARGET_EXE2)
    # Ultra-lightweight native Win32 shim for Sengoku Basara 4.exe (already embeds 7-frame icon & VersionInfo 1.3.0.0)
    shim_ok = build_native_shim(TARGET_EXE1)
    if not shim_ok:
        rebuild_pyinstaller_exe(ORIG_EXE, PYC_RAW, TARGET_EXE1)

    yukimura_ico = ROOT / "basara4.ico"
    if yukimura_ico.is_file():
        if not shim_ok:
            update_pe_icon(TARGET_EXE1, yukimura_ico)
        update_pe_icon(TARGET_EXE2, yukimura_ico)

    if not shim_ok:
        update_pe_version_info(TARGET_EXE1, TARGET_EXE1.name)
    update_pe_version_info(TARGET_EXE2, TARGET_EXE2.name)

    # Clean temporary build artifacts
    for tmp in (PYC_RAW, ROOT / "scratch" / "temp_pe.exe"):
        try:
            if tmp.is_file():
                tmp.unlink()
        except OSError:
            pass
    try:
        scratch_dir = ROOT / "scratch"
        if scratch_dir.is_dir() and not any(scratch_dir.iterdir()):
            scratch_dir.rmdir()
    except OSError:
        pass
    print("\n[SUCCESS] Build completed successfully!")


if __name__ == "__main__":
    main()

