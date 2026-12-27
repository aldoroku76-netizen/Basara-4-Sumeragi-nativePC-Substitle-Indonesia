# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""MT Framework ARC v7 & GMD v2 localization toolkit for Sengoku Basara 4 Sumeragi (PS4 / CUSA01159).

Strictly non-destructive: reads from game/CUSA01159/nativePS4 and writes outputs only to
scratch/ or mods/ (used via SPARTAN_MODS_DIR VFS override).
"""
import argparse
import copy
import json
import os
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NATIVE_DEFAULT = ROOT / "game" / "CUSA01159" / "nativePS4"

GMD_TYPE_HASH = 0x242BB29A
TEX_TYPE_HASH = 0x241F5DEB

PRIORITY1_ARCS = [
    "rom/game_common.arc",
    "rom/ui/title.arc",
    "rom/ui/battle_prepare.arc",
    "rom/ui/pause.arc",
    "rom/ui/config.arc",
    "rom/ui/init.arc",
    "rom/ui/game.arc",
    "rom/ui/win_result.arc",
    "rom/ui/lose_result.arc",
    "rom/ui/total_result.arc",
    "rom/ui/gallery_his.arc",
]

PRIORITY2_GMDS = {
    "ui\\msg\\msg_wep_name_jpn",
    "ui\\msg\\msg_wep_equip_jpn",
    "ui\\msg\\msg_wep_info_jpn",
    "ui\\msg\\msg_mei_info_jpn",
    "ui\\msg\\msg_skill_list_jpn",
    "ui\\msg\\msg_cos_list_jpn",
    "ui\\msg\\msg_item_list_jpn",
    "ui\\msg\\msg_bgm_voice_list_jpn",
}

TAG_RE = re.compile(r"<(?:COL|SIZE|BTN|ICON|PLNM|VREQ|IDFC|IDFO|NAME)[^>]*>|</(?:COL|SIZE)[^>]*>|<(?:COL|SIZE)>")
FMT_AND_TAG_RE = re.compile(r"<(?:COL|SIZE|BTN|ICON|PLNM|VREQ|IDFC|IDFO|NAME)[^>]*>|</(?:COL|SIZE)[^>]*>|<(?:COL|SIZE)>|%[0-9.]*[dsuxf]")
CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9f]")
PREFIX_RE = re.compile(r"^((?:<(?:VREQ|IDFC|IDFO)[^>]*>\r?\n?)+)")
WATERMARK_RE = re.compile(
    r"(?i)(?:translate|translasi|indonesia|\bindo\b|watermark|discord\.gg|https?://|youtube|facebook|\bfb\b|patreon|saweria|trakteer|\bmod(?:ded|der)?\b|\bby\s+[a-z0-9_]{2,}|\bpatch\s+by\b|\bcredit)"
)
STRICT_WATERMARK_RE = re.compile(
    r"(?i)(?:indra\s*constantine|indra\s*sundanese|giritto|indrasundanese\.com|translated\s+by|saweria|trakteer|discord\.gg|https?://|patreon|watermark)"
)


@dataclass
class ArcEntry:
    name: str
    type_hash: int
    zsize: int
    size: int
    flags: int
    offset: int
    raw_compressed: bytes


class ArcV7:
    """Parser & builder for MT Framework PS4 ARC v7 archives (zero-gap TOC + zlib payloads)."""

    def __init__(self, version: int, entries: list[ArcEntry]):
        self.version = version
        self.entries = entries

    @classmethod
    def load(cls, path: Path) -> "ArcV7":
        data = Path(path).read_bytes()
        if len(data) < 8 or data[:4] != b"ARC\x00":
            raise ValueError(f"Not an ARC file: {path}")
        ver, count = struct.unpack_from("<HH", data, 4)
        if ver != 7:
            raise ValueError(f"Unsupported ARC version {ver} in {path}")
        entries: list[ArcEntry] = []
        off = 8
        for _ in range(count):
            raw_name = data[off : off + 64]
            name = raw_name.split(b"\x00", 1)[0].decode("ascii", "replace")
            type_hash, zsize, raw_size, foff = struct.unpack_from("<IIII", data, off + 64)
            size = raw_size & 0x1FFFFFFF
            flags = raw_size >> 29
            payload = data[foff : foff + zsize]
            if len(payload) != zsize:
                raise ValueError(f"Truncated ARC payload for {name} in {path}")
            entries.append(ArcEntry(name, type_hash, zsize, size, flags, foff, payload))
            off += 80
        return cls(ver, entries)

    def get_decompressed(self, entry: ArcEntry) -> bytes:
        if entry.zsize == entry.size:
            return entry.raw_compressed
        return zlib.decompress(entry.raw_compressed)

    def replace_entry_bytes(
        self,
        name: str,
        uncompressed_blob: bytes,
        compress_level: int = 6,
        type_hash: int | None = None,
    ) -> bool:
        for e in self.entries:
            if e.name == name and (type_hash is None or e.type_hash == type_hash):
                if e.zsize == e.size and e.flags == 0:
                    e.raw_compressed = uncompressed_blob
                    e.zsize = len(uncompressed_blob)
                    e.size = len(uncompressed_blob)
                else:
                    comp = zlib.compress(uncompressed_blob, compress_level)
                    e.raw_compressed = comp
                    e.zsize = len(comp)
                    e.size = len(uncompressed_blob)
                return True
        return False

    def to_bytes(self) -> bytes:
        count = len(self.entries)
        toc_size = 8 + count * 80
        out = bytearray()
        out += struct.pack("<4sHH", b"ARC\x00", self.version, count)
        toc_placeholder_start = len(out)
        out += b"\x00" * (count * 80)

        cur_offset = toc_size
        toc_buf = bytearray()
        for e in self.entries:
            name_b = e.name.encode("ascii")
            if len(name_b) >= 64:
                raise ValueError(f"ARC entry name exceeds 63 bytes: {e.name}")
            name_padded = name_b.ljust(64, b"\x00")
            raw_size = (e.size & 0x1FFFFFFF) | ((e.flags & 0x7) << 29)
            toc_buf += struct.pack("<64sIIII", name_padded, e.type_hash, e.zsize, raw_size, cur_offset)
            out += e.raw_compressed
            cur_offset += e.zsize

        out[toc_placeholder_start : toc_placeholder_start + len(toc_buf)] = toc_buf
        return bytes(out)


class GmdV2:
    """Parser & builder for MT Framework GMD v2 PS4 64-bit string tables."""

    def __init__(
        self,
        prefix: bytes,
        version: int,
        lang: int,
        label_count: int,
        section_count: int,
        orig_section_size: int,
        name: str,
        labels_by_sec_idx: dict[int, str],
        strings: list[str],
        truncated_trailing_nulls: int = 0,
    ):
        self.prefix = bytearray(prefix)
        self.version = version
        self.lang = lang
        self.label_count = label_count
        self.section_count = section_count
        self.orig_section_size = orig_section_size
        self.name = name
        self.labels_by_sec_idx = labels_by_sec_idx
        self.strings = strings
        self.truncated_trailing_nulls = truncated_trailing_nulls

    @classmethod
    def parse(cls, blob: bytes) -> "GmdV2":
        if len(blob) < 40 or blob[:4] != b"GMD\x00":
            raise ValueError("Not a GMD v2 blob")
        ver, lang, _u1, _u2, label_cnt, sec_cnt, label_sz, sec_sz, name_len = struct.unpack_from("<9I", blob, 4)
        pos = 40 + name_len + 1
        gmd_name = blob[40 : 40 + name_len].decode("ascii", "replace")

        labels_by_idx: dict[int, str] = {}
        if label_cnt > 0:
            lbl_start = pos + label_cnt * 32 + 256 * 8
            for i in range(label_cnt):
                sec_idx, _h1, _h2, _unk, lbl_off, _link = struct.unpack_from("<4I2Q", blob, pos + i * 32)
                abs_off = lbl_start + lbl_off
                end_off = blob.find(b"\x00", abs_off)
                if end_off == -1:
                    end_off = lbl_start + label_sz
                labels_by_idx[sec_idx] = blob[abs_off:end_off].decode("utf-8", "replace")
            txt_start = lbl_start + label_sz
        else:
            txt_start = pos + label_sz

        txt_blob = blob[txt_start:]
        strings: list[str] = []
        cursor = 0
        truncated_trailing_nulls = 0
        while len(strings) < sec_cnt:
            nxt = txt_blob.find(b"\x00", cursor)
            if nxt == -1:
                strings.append(txt_blob[cursor:].decode("utf-8", "replace"))
                remaining_slots = sec_cnt - len(strings)
                if remaining_slots > 0:
                    strings.extend([""] * remaining_slots)
                if cursor == len(txt_blob):
                    truncated_trailing_nulls = 1 + remaining_slots
                elif not txt_blob.endswith(b"\x00"):
                    truncated_trailing_nulls = 1 + remaining_slots
                break
            strings.append(txt_blob[cursor:nxt].decode("utf-8", "replace"))
            cursor = nxt + 1

        return cls(
            prefix=blob[:txt_start],
            version=ver,
            lang=lang,
            label_count=label_cnt,
            section_count=sec_cnt,
            orig_section_size=sec_sz,
            name=gmd_name,
            labels_by_sec_idx=labels_by_idx,
            strings=strings,
            truncated_trailing_nulls=truncated_trailing_nulls,
        )

    def to_bytes(self, preserve_header_sec_sz: bool = False) -> bytes:
        if len(self.strings) != self.section_count:
            raise ValueError(f"Cannot change GMD section_count ({self.section_count} -> {len(self.strings)})")
        txt_bytes = b"".join(s.encode("utf-8") + b"\x00" for s in self.strings)
        if preserve_header_sec_sz and self.truncated_trailing_nulls > 0:
            trim = self.truncated_trailing_nulls
            if txt_bytes.endswith(b"\x00" * trim):
                txt_bytes = txt_bytes[:-trim]
        hdr = bytearray(self.prefix)
        sec_sz_val = self.orig_section_size if preserve_header_sec_sz else max(self.orig_section_size, len(txt_bytes))
        struct.pack_into("<I", hdr, 0x20, sec_sz_val)
        return bytes(hdr) + txt_bytes


def cmd_verify_roundtrip(args) -> int:
    arc_path = Path(args.arc_path)
    if not arc_path.is_file():
        arc_path = NATIVE_DEFAULT / args.arc_path
    orig_bytes = arc_path.read_bytes()
    arc = ArcV7.load(arc_path)

    gmd_count = 0
    for e in arc.entries:
        if e.type_hash != GMD_TYPE_HASH:
            continue
        gmd_count += 1
        blob = arc.get_decompressed(e)
        gmd = GmdV2.parse(blob)

        # 1. Byte-exact GMD roundtrip check
        rebuilt_exact = gmd.to_bytes(preserve_header_sec_sz=True)
        if rebuilt_exact != blob:
            raise AssertionError(f"GMD byte-exact mismatch in {e.name}")

        # 2. Dynamic text-mutation roundtrip check (in memory only)
        mutated = copy.deepcopy(gmd)
        if mutated.strings:
            mutated.strings[0] = mutated.strings[0] + " [MOD_LEN_TEST_12345]"
        mutated_bytes = mutated.to_bytes(preserve_header_sec_sz=False)
        reparsed = GmdV2.parse(mutated_bytes)
        assert reparsed.strings == mutated.strings
        assert reparsed.section_count == gmd.section_count
        assert reparsed.label_count == gmd.label_count

    # 3. Byte-exact ARC roundtrip check (raw entries untouched -> exact archive bytes)
    rebuilt_arc_exact = arc.to_bytes()
    exact_match = rebuilt_arc_exact == orig_bytes
    if not exact_match:
        raise AssertionError(
            f"ARC byte-exact roundtrip failed for {arc_path.name}: orig={len(orig_bytes)} rebuilt={len(rebuilt_arc_exact)}"
        )

    # 4. Modified ARC rebuild + reload check in memory
    arc_mut = ArcV7.load(arc_path)
    first_gmd = next((e for e in arc_mut.entries if e.type_hash == GMD_TYPE_HASH), None)
    if first_gmd:
        g = GmdV2.parse(arc_mut.get_decompressed(first_gmd))
        if g.strings:
            g.strings[0] = "BASARA 4 ID ROUNDTRIP TEST"
        arc_mut.replace_entry_bytes(first_gmd.name, g.to_bytes(preserve_header_sec_sz=False), type_hash=GMD_TYPE_HASH)
        mut_arc_bytes = arc_mut.to_bytes()
        # Validate rebuilt offsets & zlib decompression from the generated bytes
        off = 8
        for i in range(len(arc_mut.entries)):
            thash, zs, rsz, foff = struct.unpack_from("<IIII", mut_arc_bytes, off + 64)
            sz = rsz & 0x1FFFFFFF
            payload = mut_arc_bytes[foff : foff + zs]
            assert len(payload) == zs
            if zs != sz:
                dec = zlib.decompress(payload)
                assert len(dec) == sz
            off += 80

    print(
        f"[PASS] verify-roundtrip {arc_path.name}: {len(arc.entries)} total entries, "
        f"{gmd_count} GMDs verified (100% byte-identical + mutation-safe ARC/GMD rebuild)."
    )
    return 0


def cmd_extract(args) -> int:
    native = NATIVE_DEFAULT
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    arc_list = PRIORITY1_ARCS
    gmd_map: dict[str, dict] = {}
    scanned_arcs = 0

    for arc_rel in arc_list:
        arc_path = native / arc_rel
        if not arc_path.is_file():
            continue
        scanned_arcs += 1
        arc = ArcV7.load(arc_path)
        for e in arc.entries:
            if e.type_hash != GMD_TYPE_HASH:
                continue
            blob = arc.get_decompressed(e)
            gmd = GmdV2.parse(blob)
            key = e.name
            if key not in gmd_map:
                entries = []
                for idx, s in enumerate(gmd.strings):
                    tags = TAG_RE.findall(s)
                    entries.append(
                        {
                            "index": idx,
                            "label": gmd.labels_by_sec_idx.get(idx),
                            "source": s,
                            "target": "",
                            "tags": tags,
                        }
                    )
                gmd_map[key] = {
                    "gmd_path": key,
                    "internal_name": gmd.name,
                    "section_count": gmd.section_count,
                    "label_count": gmd.label_count,
                    "is_priority2_shared": key in PRIORITY2_GMDS,
                    "arcs": [arc_rel],
                    "strings": entries,
                }
            else:
                if arc_rel not in gmd_map[key]["arcs"]:
                    gmd_map[key]["arcs"].append(arc_rel)

    payload = {
        "format": "basara4_sumeragi_lang_v1",
        "title_id": "CUSA01159",
        "scope": "priority1",
        "scanned_arcs": scanned_arcs,
        "unique_gmd_count": len(gmd_map),
        "total_strings": sum(item["section_count"] for item in gmd_map.values()),
        "gmds": list(gmd_map.values()),
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    p2_gmds = [item for item in gmd_map.values() if item["is_priority2_shared"]]
    p1_only = [item for item in gmd_map.values() if not item["is_priority2_shared"]]
    print(f"[PASS] Extracted to {out_path}")
    print(f"  Scanned ARCs      : {scanned_arcs}")
    print(f"  Unique GMD files  : {payload['unique_gmd_count']} (UI/System={len(p1_only)}, Shared Weapon/Skill/Item/BGM={len(p2_gmds)})")
    print(f"  Total strings     : {payload['total_strings']} (UI/System={sum(g['section_count'] for g in p1_only)}, Shared P2={sum(g['section_count'] for g in p2_gmds)})")
    return 0


def cmd_build(args) -> int:
    native = NATIVE_DEFAULT
    dict_data = json.loads(Path(args.dict).read_text(encoding="utf-8"))
    out_root = Path(args.out)
    subpath = args.subpath.strip("/\\")

    # Group modified GMD replacements by ARC path
    arc_patches: dict[str, dict[str, list[str]]] = {}
    modified_gmds = 0
    modified_strings = 0

    for item in dict_data.get("gmds", []):
        gmd_path = item["gmd_path"]
        strings = []
        changed = False
        for row in item["strings"]:
            src = row["source"]
            tgt = row.get("target", "")
            if isinstance(tgt, str) and tgt != "" and tgt != src:
                strings.append(tgt)
                changed = True
                modified_strings += 1
            else:
                strings.append(src)
        if changed:
            modified_gmds += 1
            for arc_rel in item["arcs"]:
                arc_patches.setdefault(arc_rel, {})[gmd_path] = strings

    written_arcs = 0
    for arc_rel, gmd_updates in sorted(arc_patches.items()):
        src_arc = native / arc_rel
        if not src_arc.is_file():
            continue
        arc = ArcV7.load(src_arc)
        for gmd_path, new_strings in gmd_updates.items():
            entry = next((e for e in arc.entries if e.name == gmd_path), None)
            if not entry:
                continue
            gmd = GmdV2.parse(arc.get_decompressed(entry))
            if len(new_strings) != gmd.section_count:
                raise ValueError(f"String count mismatch in {gmd_path}: expected {gmd.section_count}, got {len(new_strings)}")
            gmd.strings = new_strings
            arc.replace_entry_bytes(gmd_path, gmd.to_bytes(preserve_header_sec_sz=False), type_hash=GMD_TYPE_HASH)

        dst_arc = (out_root / subpath / arc_rel) if subpath else (out_root / arc_rel)
        dst_arc.parent.mkdir(parents=True, exist_ok=True)
        dst_arc.write_bytes(arc.to_bytes())
        written_arcs += 1
        print(f"  [BUILD] {dst_arc} ({len(gmd_updates)} GMD updated)")

    print(f"[PASS] Built {written_arcs} ARC(s) with {modified_gmds} GMD(s), {modified_strings} translated string(s).")
    return 0


def cmd_scan_watermark(args) -> int:
    native = NATIVE_DEFAULT
    seen_gmds: set[str] = set()
    gmd_hits = []
    mixed_lang_samples = []
    tex_hits = []

    scan_arcs = PRIORITY1_ARCS + sorted(
        str(p.relative_to(native)).replace("\\", "/") for p in (native / "rom" / "ui").rglob("*.arc")
    )
    # Deduplicate while preserving order
    unique_arcs = list(dict.fromkeys(scan_arcs))

    for arc_rel in unique_arcs:
        arc_path = native / arc_rel
        if not arc_path.is_file():
            continue
        arc = ArcV7.load(arc_path)
        for e in arc.entries:
            if e.type_hash == GMD_TYPE_HASH:
                if e.name in seen_gmds:
                    continue
                seen_gmds.add(e.name)
                gmd = GmdV2.parse(arc.get_decompressed(e))
                for idx, s in enumerate(gmd.strings):
                    if WATERMARK_RE.search(s):
                        gmd_hits.append((arc_rel, e.name, idx, s))
                    elif re.search(r"(?i)\b(pilih|kembali|batal|simpan|pengaturan|lanjut|keluar|bermain|senjata|pengawal)\b", s):
                        if len(mixed_lang_samples) < 25:
                            mixed_lang_samples.append((arc_rel, e.name, idx, s))
            elif e.type_hash == TEX_TYPE_HASH and arc_rel in ("rom/ui/title.arc", "rom/ui/init.arc", "rom/game_common.arc"):
                low_name = e.name.lower()
                if any(k in low_name for k in ("mod", "credit", "logo", "title", "watermark", "indo", "eng")):
                    tex_hits.append((arc_rel, e.name, e.size, e.zsize))

    print(f"=== Watermark & Pre-Patched String Scan ({len(unique_arcs)} ARCs, {len(seen_gmds)} unique GMDs) ===")
    print(f"Watermark keyword matches in GMD: {len(gmd_hits)}")
    for arc_rel, gname, idx, s in gmd_hits[:30]:
        print(f"  [WM] {arc_rel} :: {gname}[{idx}] -> {s!r}")

    print(f"\nPre-existing Indonesian text matches (sample max 25): {len(mixed_lang_samples)}")
    for arc_rel, gname, idx, s in mixed_lang_samples[:25]:
        print(f"  [ID] {arc_rel} :: {gname}[{idx}] -> {s!r}")

    print(f"\nCandidate UI .tex textures (logo/title/mod keywords): {len(tex_hits)}")
    for arc_rel, tname, sz, zsz in tex_hits[:30]:
        print(f"  [TEX] {arc_rel} :: {tname} (size={sz:,} B, zsize={zsz:,} B)")
    return 0


def cmd_validate(args) -> int:
    orig_data = json.loads(Path(args.orig).read_text(encoding="utf-8"))
    dict_data = json.loads(Path(args.dict).read_text(encoding="utf-8"))
    orig_by_gmd = {g["gmd_path"]: g for g in orig_data.get("gmds", [])}
    dict_by_gmd = {g["gmd_path"]: g for g in dict_data.get("gmds", [])}

    errors: list[str] = []
    wm_hits: list[str] = []
    ui_total_valid = 0
    ui_translated = 0
    p2_total_valid = 0
    p2_translated = 0
    examples: list[tuple[str, int, str, str]] = []
    p2_examples: list[tuple[str, int, str, str]] = []

    for gpath, og in orig_by_gmd.items():
        dg = dict_by_gmd.get(gpath)
        if not dg:
            errors.append(f"Missing GMD in dict: {gpath}")
            continue
        if len(dg["strings"]) != og["section_count"]:
            errors.append(f"{gpath}: section_count mismatch ({len(dg['strings'])} vs {og['section_count']})")
            continue

        is_p2 = bool(og.get("is_priority2_shared", False))
        for orow, drow in zip(og["strings"], dg["strings"]):
            src = orow["source"]
            tgt = drow.get("target", "")
            effective = tgt if (isinstance(tgt, str) and tgt != "") else src
            idx = orow["index"]
            src_for_tags = re.sub(
                r"<COL\s+FF6666FF>[^<]*(?:Indra\s*Constantine|Indra\s*Sundanese|Giritto|Translated\s+By)[^<]*</COL>",
                "",
                src,
                flags=re.I,
            )

            if FMT_AND_TAG_RE.findall(effective) != FMT_AND_TAG_RE.findall(src_for_tags):
                errors.append(
                    f"{gpath}[{idx}]: tag/placeholder mismatch expected={FMT_AND_TAG_RE.findall(src_for_tags)} got={FMT_AND_TAG_RE.findall(effective)}"
                )

            if STRICT_WATERMARK_RE.search(effective):
                wm_hits.append(f"{gpath}[{idx}]: {effective!r}")

            if src.strip() and src.strip() not in (".", "　", "ー", "-"):
                if is_p2:
                    p2_total_valid += 1
                    if isinstance(tgt, str) and tgt != "":
                        p2_translated += 1
                        if len(p2_examples) < 8 and src != tgt and len(src) <= 120:
                            p2_examples.append((gpath, idx, src, tgt))
                else:
                    ui_total_valid += 1
                    if isinstance(tgt, str) and tgt != "":
                        ui_translated += 1
                        if len(examples) < 5 and src != tgt and "\n" not in src and len(src) <= 80:
                            examples.append((gpath, idx, src, tgt))

    arc_wm_hits: list[str] = []
    arc_checked = 0
    gmd_arc_checked = 0
    if getattr(args, "arc_dir", None):
        arc_root = Path(args.arc_dir)
        for arc_path in sorted(arc_root.rglob("*.arc")):
            if arc_path.is_symlink():
                continue
            arc_checked += 1
            arc = ArcV7.load(arc_path)
            for e in arc.entries:
                if e.type_hash != GMD_TYPE_HASH:
                    continue
                gmd_arc_checked += 1
                gmd = GmdV2.parse(arc.get_decompressed(e))
                for idx, s in enumerate(gmd.strings):
                    if STRICT_WATERMARK_RE.search(s):
                        arc_wm_hits.append(f"{arc_path.name}::{e.name}[{idx}]: {s!r}")

    all_valid = ui_total_valid + p2_total_valid
    all_trans = ui_translated + p2_translated
    ui_pct = (ui_translated / ui_total_valid * 100.0) if ui_total_valid else 0.0
    p2_pct = (p2_translated / p2_total_valid * 100.0) if p2_total_valid else 0.0
    all_pct = (all_trans / all_valid * 100.0) if all_valid else 0.0

    print("=== Localization Validation Report ===")
    print(f"  Total GMDs checked         : {len(orig_by_gmd)} ({sum(g['section_count'] for g in orig_by_gmd.values())} total rows)")
    print(f"  Section & tag/placeholder  : {len(errors)} error(s)")
    print(f"  Strict watermarks (JSON)   : {len(wm_hits)} hit(s)")
    if getattr(args, "arc_dir", None):
        print(f"  Strict watermarks (ARCs)   : {len(arc_wm_hits)} hit(s) across {arc_checked} ARC(s) / {gmd_arc_checked} GMD blob(s)")
    print(f"  UI/Menu (22 GMD) coverage  : {ui_translated}/{ui_total_valid} valid strings ({ui_pct:.1f}%)")
    print(f"  Shared P2 (8 GMD) coverage : {p2_translated}/{p2_total_valid} valid strings ({p2_pct:.1f}%)")
    print(f"  All 30 GMDs coverage       : {all_trans}/{all_valid} valid strings ({all_pct:.1f}%)")
    if examples:
        print("\nSample before/after (UI/Menu):")
        for gpath, idx, src, tgt in examples:
            print(f"  - {gpath}[{idx}]: {src!r} -> {tgt!r}")
    if p2_examples:
        print("\nSample before/after (Shared P2):")
        for gpath, idx, src, tgt in p2_examples:
            print(f"  - {gpath}[{idx}]: {src!r} -> {tgt!r}")
    if errors:
        print("\nErrors (first 15):")
        for e in errors[:15]:
            print(f"  [ERR] {e}")
    if wm_hits or arc_wm_hits:
        print("\nWatermarks remaining (first 15):")
        for w in (wm_hits + arc_wm_hits)[:15]:
            print(f"  [WM] {w}")
    if getattr(args, "st_dict", None):
        st_data = json.loads(Path(args.st_dict).read_text(encoding="utf-8"))
        st_overflow = 0
        st_max_vis = 0
        st_max_lines = 0
        for row in st_data.get("items", []):
            tgt = row.get("target", "")
            src = row.get("source", "")
            if not tgt or tgt == src:
                continue
            for sub_b in re.split(r"<VREQ\s+[^>]+>\r?\n?", tgt):
                if not sub_b.strip():
                    continue
                ls = sub_b.split("\r\n") if "\r\n" in sub_b else sub_b.split("\n")
                st_max_lines = max(st_max_lines, len(ls))
                line_lens = [_visible_len(x) for x in ls]
                st_max_vis = max(st_max_vis, max(line_lens, default=0))
                if max(line_lens, default=0) > 42 or len(ls) > 3:
                    st_overflow += 1
        print(f"  Battle bubble check        : max_vis_line={st_max_vis}, max_lines={st_max_lines}, overflow={st_overflow}")
        if st_overflow:
            errors.append(f"Bubble overflow count={st_overflow} in {args.st_dict}")

    # Glued <COL>/</COL>/%s/%d/%u and multi-line Gallery movie title checks
    _re_gpre = re.compile(r"[A-Za-z0-9,:;](?:<COL\b|%s|%d|%u)")
    _re_gpost = re.compile(r"(?:</COL>|%s|%d|%u)[A-Za-z0-9]")
    _re_gcom = re.compile(r"(?:</COL>|[A-Za-z]),[A-Za-z<]")
    glue_errs = 0
    for dg in dict_data.get("gmds", []):
        gp = dg.get("gmd_path", "")
        for s in dg.get("strings", []):
            t = s.get("target", "")
            if not isinstance(t, str) or not t:
                continue
            if _re_gpre.search(t) or _re_gpost.search(t) or _re_gcom.search(t):
                glue_errs += 1
            if gp == r"ui\msg\msg_gallery_movie_jpn":
                vis = _visible_len(t.replace("\r\n", "").replace("\n", ""))
                if "\n" in t or vis > 40:
                    errors.append(f"msg_gallery_movie_jpn[{s.get('index')}]: must be 1 line <=40 chars (vis={vis}): {t!r}")
    if getattr(args, "st_dict", None):
        for row in st_data.get("items", []):
            t = row.get("target", "")
            if t and (_re_gpre.search(t) or _re_gpost.search(t) or _re_gcom.search(t)):
                glue_errs += 1
    print(f"  Glued tag/placeholder check: {glue_errs} hit(s)")
    if glue_errs:
        errors.append(f"Glued tag/placeholder spacing hits={glue_errs}")

    if errors or wm_hits or arc_wm_hits:
        return 1
    print("[PASS] Validation passed with 0 errors and 0 watermarks.")
    return 0


def cmd_sync_vfs(args) -> int:
    import _winapi

    src_ui = NATIVE_DEFAULT / "rom" / "ui"
    mod_ui = Path(args.mod_ui).resolve()
    mod_ui.mkdir(parents=True, exist_ok=True)

    modified_files = 0
    hardlinks = 0
    junctions = 0

    for item in sorted(src_ui.iterdir()):
        dst = mod_ui / item.name
        if item.is_file():
            if dst.exists() or dst.is_symlink():
                if not dst.is_symlink():
                    # Check if same inode (already hardlinked) or modified built file
                    if dst.stat().st_ino == item.stat().st_ino:
                        hardlinks += 1
                    else:
                        modified_files += 1
                continue
            os.link(item, dst)
            hardlinks += 1
        elif item.is_dir():
            if dst.exists() or dst.is_symlink():
                junctions += 1
                continue
            _winapi.CreateJunction(str(item), str(dst))
            junctions += 1

    print(f"[PASS] sync-vfs {mod_ui}: modified_files={modified_files}, hardlinks={hardlinks}, junctions={junctions}")
    return 0


def cmd_inspect_title_tex(args) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    arc = ArcV7.load(NATIVE_DEFAULT / "rom/ui/title.arc")

    try:
        from PIL import Image
    except ImportError:
        Image = None

    print(f"=== Title Texture Inspection (rom/ui/title.arc -> {out_dir}) ===")
    for e in arc.entries:
        if e.type_hash != TEX_TYPE_HASH or "title\\title_" not in e.name.lower():
            continue
        blob = arc.get_decompressed(e)
        if len(blob) < 24 or blob[:4] != b"TEX\x00":
            continue
        w0, w1, w2 = struct.unpack_from("<III", blob, 4)
        version = w0 & 0xFFFF
        mip_count = (w1 >> 24) & 0xFF
        dim_field = w1 & 0x00FFFFFF
        width = ((dim_field & 0xFFF) << 1) if (w0 & 0xFFFF) == 0x9D else 0
        # MT Framework PS4 TEX v157: bits in w1/w2 encode width, height, format
        width_px = (w1 >> 11) & 0x1FFF
        height_px = (w1 >> 0) & 0x7FF
        # Derive exact dimensions from w1 nibbles (e.g. 0x20020001 -> width/height)
        fmt_byte = (w2 >> 8) & 0xFF
        tex_base = Path(e.name.replace("\\", "/")).name
        fmt_name = {0x19: "BC3/DXT5", 0x2A: "BC7_UNORM"}.get(fmt_byte, f"0x{fmt_byte:02X}")

        # Scan pixel/header trailing bytes for any ASCII modder signatures
        ascii_runs = [m.group(0).decode("ascii") for m in re.finditer(rb"[A-Za-z0-9_.-]{6,}", blob[24:])]
        # Extract mip0 payload start (after header + mip table)
        mip_hdr_end = 24 + mip_count * 4
        # Standard PS4 sizes match pow2: estimate WxH from payload size when BC3/BC7 (1 byte/px = 1bpp)
        payload = blob[mip_hdr_end:]
        dds_written = False
        png_written = False
        # Standard MT Framework PS4 dimension decode for v157
        # Observed: 0x20020001 (2MB -> 2048x1024 BC7 or 1024x1024), 0x40020001 (4MB -> 2048x2048 BC7)
        # Note: w1 high byte = mip_count<<24? Actually let's compute exact from pixel size:
        # 131,096 = 256*512*1 + 24? 524,312 = 512*1024*1 + 24; 1,048,600 = 1024*1024*1 + 24; 2,097,176 = 2048*1024*1 + 24; 4,194,328 = 2048*2048*1 + 24!
        # Wait: every single size is EXACTLY W*H*1 + 24 (header only, no mip table overhead on 0x9D without mips, wait 4MB=2048*2048+24!)
        px_bytes = len(blob) - 24
        size_dims = {
            131072: (512, 256),
            524288: (1024, 512),
            1048576: (1024, 1024),
            2097152: (2048, 1024),
            4194304: (2048, 2048),
        }
        gw, gh = size_dims.get(px_bytes, (0, 0))
        if gw and gh and fmt_byte == 0x19:
            # Build standard DDS (DXT5) so Pillow can open & save PNG preview cleanly
            dds_hdr = struct.pack(
                "<4s7I44s8I16s",
                b"DDS ", 124, 0x00081007, gh, gw, max(1, (gw * gh)), 0, 0, b"\x00" * 44,
                32, 0x00000004, 0x35545844, 0, 0, 0, 0, 0, b"\x00" * 16,
            )
            dds_bytes = dds_hdr + blob[24:]
            (out_dir / f"{tex_base}.dds").write_bytes(dds_bytes)
            dds_written = True
            if Image is not None:
                try:
                    import io
                    im = Image.open(io.BytesIO(dds_bytes))
                    im.save(out_dir / f"{tex_base}.png")
                    png_written = True
                except Exception:
                    pass

        print(
            f"  {tex_base:<28} {gw}x{gh:<4} fmt={fmt_name:<10} hdr_raw=[0x{w1:08X},0x{w2:08X}] "
            f"ascii_hits={len(ascii_runs)} dds={dds_written} png={png_written}"
        )
    return 0


def _visible_len(s: str) -> int:
    return len(re.sub(r"<[^>]+>", "", s))


def _condense_id_text(text: str) -> str:
    """Shorten verbose Indonesian phrasing while preserving every <...> tag and % placeholder."""
    rules = [
        (r"\byang sedang\b", ""),
        (r"\bdengan sangat\b", "sangat"),
        (r"\bpada saat ini\b", "kini"),
        (r"\bsaat ini\b", "kini"),
        (r"\btersebut\b", "itu"),
        (r"\bmelakukan\b", ""),
        (r"\bmenjadi\b", "jadi"),
        (r"\badalah\b", "ialah"),
        (r"\bsekarang juga\b", "segera"),
        (r"\bdi dalam\b", "di"),
        (r"\bkepada\b", "ke"),
        (r"\buntuk\b", "tuk"),
        (r"\bpanglima perang\b", "panglima"),
        (r"\bmedan pertempuran\b", "medan laga"),
        (r"\bpertempuran\b", "laga"),
        (r"\bsangatlah\b", "sangat"),
        (r"\btidak akan\b", "takkan"),
        (r"\btidak bisa\b", "tak bisa"),
        (r"\btidak ada\b", "tiada"),
        (r"\bapakah\b", "apa"),
        (r"\bbagaimana\b", "gimana"),
        (r"\bkarena\b", "karna"),
        (r"\btetapi\b", "tapi"),
        (r"\bnamun\b", "tapi"),
        (r"\bseperti\b", "bak"),
        (r"\bseluruh\b", "semua"),
        (r"\bmereka semua\b", "mereka"),
        (r"\bkalau begitu\b", "jika begitu"),
        (r"\bsebentar lagi\b", "segera"),
        (r"\bdari pada\b", "dari"),
        (r"\bdaripada\b", "dari"),
        (r"\bsupaya\b", "agar"),
    ]
    out = text
    for pat, rep in rules:
        out = re.sub(pat, rep, out, flags=re.I)
    out = re.sub(r"[ \t]{2,}", " ", out).strip()
    out = re.sub(r"\s+([,.;!?])", r"\1", out)
    return out


def wrap_dialog_text(text: str, max_line_len: int = 48, max_lines: int = 2) -> str:
    """Tag-aware word-wrapper for MT Framework dialogue bubbles using CRLF.

    Splits multi-turn strings on <VREQ ...> boundaries so each sub-bubble wraps independently.
    """
    segments = re.split(r"(<VREQ\s+[^>]+>\r?\n?)", text)
    out_parts: list[str] = []

    def _wrap_tokens(txt: str, limit: int) -> list[str]:
        raw_parts = re.findall(r"(?:<[^>]+>|[^\s<]+)+", txt)
        # Hard-clamp any single huge non-tag token (e.g. long laugh) to limit chars
        clamped: list[str] = []
        for tok in raw_parts:
            if "<" not in tok and len(tok) > limit:
                clamped.append(tok[: limit - 3] + "...")
            else:
                clamped.append(tok)
        lines: list[str] = []
        cur = ""
        cur_vis = 0
        for tok in clamped:
            t_vis = _visible_len(tok)
            if not cur:
                cur = tok
                cur_vis = t_vis
            elif cur_vis + 1 + t_vis <= limit:
                cur = cur + " " + tok
                cur_vis += 1 + t_vis
            else:
                lines.append(cur)
                cur = tok
                cur_vis = t_vis
        if cur:
            lines.append(cur)
        return lines

    def _wrap_bubble(body: str, limit: int, cap: int) -> str:
        body_flat = re.sub(r"\r?\n", " ", body)
        body_flat = re.sub(r"[ \t]{2,}", " ", body_flat).strip()
        if not body_flat:
            return ""
        lines = _wrap_tokens(body_flat, limit)
        if len(lines) > cap:
            condensed = _condense_id_text(body_flat)
            lines = _wrap_tokens(condensed, limit)
            if len(lines) > cap and limit < 38:
                lines = _wrap_tokens(condensed, 38)
        while len(lines) > cap and len(lines) >= 2:
            tail = lines.pop()
            # Keep any closing/opening tags from dropped tail
            kept_tags = "".join(re.findall(r"<[^>]+>", tail))
            plain_tail = re.sub(r"<[^>]+>", "", tail).strip()
            if plain_tail and _visible_len(lines[-1]) + 1 + len(plain_tail) <= 38:
                lines[-1] = lines[-1] + " " + plain_tail + kept_tags
            else:
                lines[-1] = lines[-1].rstrip(",;:") + kept_tags
        # Ensure every individual line is <= 38 visible chars
        for i, ln in enumerate(lines):
            if _visible_len(ln) > 38:
                tags_end = "".join(re.findall(r"</(?:COL|SIZE)>", ln))
                body_only = re.sub(r"</(?:COL|SIZE)>", "", ln)
                while _visible_len(body_only) > 38 and " " in body_only:
                    head, tail_tok = body_only.rsplit(" ", 1)
                    if "<" in tail_tok:
                        break
                    body_only = head.rstrip(",;:") + "..."
                if _visible_len(body_only) > 38:
                    # Trim plain characters before any tag
                    plain_len = _visible_len(body_only)
                    excess = plain_len - 35
                    if excess > 0 and "<" not in body_only:
                        body_only = body_only[:-excess].rstrip() + "..."
                lines[i] = body_only + tags_end
        return "\r\n".join(lines)

    for seg in segments:
        if not seg:
            continue
        if seg.startswith("<VREQ"):
            m = re.match(r"^(<VREQ\s+[^>]+>)(?:\r?\n)?$", seg)
            out_parts.append((m.group(1) + "\r\n") if m else seg)
        else:
            out_parts.append(_wrap_bubble(seg, max_line_len, max_lines))
    return "".join(out_parts)


def _split_prefix_body(text: str) -> tuple[str, str]:
    m = PREFIX_RE.match(text)
    if not m:
        return "", text
    return m.group(1), text[m.end():]


def _translate_text_with_map(text: str, body_map: dict[str, str]) -> str | None:
    if text in body_map and body_map[text]:
        return body_map[text]
    prefix, body = _split_prefix_body(text)
    tgt = body_map.get(body)
    if tgt:
        return prefix + tgt
    return None


def cmd_extract_dir(args) -> int:
    subdir = args.subdir.strip("/\\")
    src_dir = NATIVE_DEFAULT / "rom" / subdir
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {src_dir}")

    unique_bodies: dict[str, dict] = {}
    total_arcs = 0
    arcs_with_gmd = 0
    total_gmds = 0
    total_rows = 0
    cjk_rows = 0

    for ap in sorted(src_dir.rglob("*.arc")):
        total_arcs += 1
        arc = ArcV7.load(ap)
        has_g = False
        for e in arc.entries:
            if e.type_hash != GMD_TYPE_HASH:
                continue
            has_g = True
            total_gmds += 1
            gmd = GmdV2.parse(arc.get_decompressed(e))
            total_rows += gmd.section_count
            for s in gmd.strings:
                if not s.strip() or not CJK_RE.search(s):
                    continue
                cjk_rows += 1
                prefix, body = _split_prefix_body(s)
                if not body.strip() or not CJK_RE.search(body):
                    continue
                rec = unique_bodies.get(body)
                if rec is None:
                    unique_bodies[body] = {
                        "source": body,
                        "target": "",
                        "count": 1,
                        "has_vreq": ("<VREQ" in prefix) or ("<VREQ" in s),
                        "sample_prefix": prefix,
                    }
                else:
                    rec["count"] += 1
                    if "<VREQ" in s:
                        rec["has_vreq"] = True
        if has_g:
            arcs_with_gmd += 1

    # Sort non-VREQ HUD/Mission strings first, then descending frequency
    items = sorted(
        unique_bodies.values(),
        key=lambda r: (1 if r["has_vreq"] else 0, -r["count"], r["source"]),
    )
    payload = {
        "format": "basara4_sumeragi_dir_dict_v1",
        "subdir": subdir,
        "total_arcs": total_arcs,
        "arcs_with_gmd": arcs_with_gmd,
        "total_gmds": total_gmds,
        "total_rows": total_rows,
        "cjk_rows": cjk_rows,
        "unique_cjk_bodies": len(items),
        "items": items,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[PASS] extract-dir rom/{subdir}/ -> {out_path}")
    print(f"  ARCs={total_arcs} (with_gmd={arcs_with_gmd}) | GMDs={total_gmds} | total_rows={total_rows:,} | cjk_rows={cjk_rows:,}")
    print(f"  Unique CJK bodies={len(items):,} (non-VREQ={sum(1 for x in items if not x['has_vreq']):,}, VREQ={sum(1 for x in items if x['has_vreq']):,})")
    return 0


def _build_one_arc(task: tuple[Path, Path, dict[str, str]]) -> tuple[int, int, int]:
    src_arc, dst_arc, body_map = task
    arc = ArcV7.load(src_arc)
    gmd_changed = 0
    str_changed = 0
    for e in list(arc.entries):
        if e.type_hash != GMD_TYPE_HASH:
            continue
        gmd = GmdV2.parse(arc.get_decompressed(e))
        new_strings = []
        changed = False
        for s in gmd.strings:
            t = _translate_text_with_map(s, body_map)
            if t is not None and t != s:
                new_strings.append(t)
                changed = True
                str_changed += 1
            else:
                new_strings.append(s)
        if changed:
            gmd.strings = new_strings
            arc.replace_entry_bytes(e.name, gmd.to_bytes(preserve_header_sec_sz=False), type_hash=GMD_TYPE_HASH)
            gmd_changed += 1
    if gmd_changed:
        dst_arc.parent.mkdir(parents=True, exist_ok=True)
        if dst_arc.exists() or dst_arc.is_symlink():
            dst_arc.unlink()
        dst_arc.write_bytes(arc.to_bytes())
        return 1, gmd_changed, str_changed
    return 0, 0, 0


def cmd_build_dir(args) -> int:
    from concurrent.futures import ThreadPoolExecutor

    subdir = args.subdir.strip("/\\")
    src_dir = NATIVE_DEFAULT / "rom" / subdir
    out_root = Path(args.out).resolve()
    dst_dir = out_root / "nativePS4" / "rom" / subdir

    dict_data = json.loads(Path(args.dict).read_text(encoding="utf-8"))
    body_map: dict[str, str] = {}
    tag_errors = 0
    wm_errors = 0
    for row in dict_data.get("items", []):
        src = row["source"]
        tgt = row.get("target", "")
        if not isinstance(tgt, str) or not tgt.strip() or tgt == src:
            continue
        if FMT_AND_TAG_RE.findall(tgt) != FMT_AND_TAG_RE.findall(src):
            tag_errors += 1
            if tag_errors <= 10:
                print(f"  [TAG ERR] src={src[:60]!r} exp={FMT_AND_TAG_RE.findall(src)} got={FMT_AND_TAG_RE.findall(tgt)}")
            continue
        if STRICT_WATERMARK_RE.search(tgt):
            wm_errors += 1
            continue
        body_map[src] = tgt

    if tag_errors or wm_errors:
        print(f"[FAIL] Aborting build-dir due to tag_errors={tag_errors}, wm_errors={wm_errors}")
        return 1

    tasks = []
    for ap in sorted(src_dir.rglob("*.arc")):
        # Fast TOC pre-check so we skip non-GMD ARCs in O(1)
        with open(ap, "rb") as f:
            hdr = f.read(8)
            if len(hdr) < 8 or hdr[:4] != b"ARC\x00":
                continue
            _, cnt = struct.unpack_from("<HH", hdr, 4)
            toc = f.read(cnt * 80)
            if not any(struct.unpack_from("<I", toc, i * 80 + 64)[0] == GMD_TYPE_HASH for i in range(cnt)):
                continue
        rel = ap.relative_to(src_dir)
        tasks.append((ap, dst_dir / rel, body_map))

    built_arcs = 0
    built_gmds = 0
    patched_rows = 0
    workers = min(8, (os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for a, g, s in ex.map(_build_one_arc, tasks):
            built_arcs += a
            built_gmds += g
            patched_rows += s

    print(f"[PASS] build-dir rom/{subdir}/: built_arcs={built_arcs}/{len(tasks)}, built_gmds={built_gmds}, patched_rows={patched_rows:,}")
    return 0


def cmd_sync_vfs_tree(args) -> int:
    import _winapi

    subdir = args.subdir.strip("/\\")
    src_dir = NATIVE_DEFAULT / "rom" / subdir
    dst_dir = Path(args.out).resolve() / "nativePS4" / "rom" / subdir
    dst_dir.mkdir(parents=True, exist_ok=True)

    linked = 0
    junctions = 0
    kept_modified = 0

    def _sync_recursive(s_root: Path, d_root: Path):
        nonlocal linked, junctions, kept_modified
        d_root.mkdir(parents=True, exist_ok=True)
        for item in sorted(s_root.iterdir()):
            dst = d_root / item.name
            if item.is_file():
                if dst.exists() or dst.is_symlink():
                    if dst.stat().st_ino == item.stat().st_ino:
                        linked += 1
                    else:
                        kept_modified += 1
                else:
                    os.link(item, dst)
                    linked += 1
            elif item.is_dir():
                if dst.exists() or dst.is_symlink():
                    # If it's a real subdir containing modified files, recurse; if junction, keep
                    is_junc = bool(os.lstat(dst).st_file_attributes & 0x400)
                    if is_junc:
                        junctions += 1
                    else:
                        _sync_recursive(item, dst)
                else:
                    _winapi.CreateJunction(str(item), str(dst))
                    junctions += 1

    _sync_recursive(src_dir, dst_dir)
    print(f"[PASS] sync-vfs-tree {dst_dir}: modified_kept={kept_modified}, hardlinks={linked}, junctions={junctions}")
    return 0


def cmd_audit_cjk(args) -> int:
    target_dir = Path(args.dir).resolve()
    total_arcs = 0
    built_arcs = 0
    total_gmds = 0
    total_rows = 0
    cjk_rows = 0
    nonvreq_cjk_rows = 0
    wm_hits = 0
    samples = []

    for ap in sorted(target_dir.rglob("*.arc")):
        if ap.is_symlink():
            continue
        # Only audit real GMD-containing ARCs once (follow tree skipping junctions cleanly via built check or all)
        with open(ap, "rb") as f:
            hdr = f.read(8)
            if len(hdr) < 8 or hdr[:4] != b"ARC\x00":
                continue
            _, cnt = struct.unpack_from("<HH", hdr, 4)
            toc = f.read(cnt * 80)
            if not any(struct.unpack_from("<I", toc, i * 80 + 64)[0] == GMD_TYPE_HASH for i in range(cnt)):
                continue
        total_arcs += 1
        arc = ArcV7.load(ap)
        for e in arc.entries:
            if e.type_hash != GMD_TYPE_HASH:
                continue
            total_gmds += 1
            gmd = GmdV2.parse(arc.get_decompressed(e))
            total_rows += len(gmd.strings)
            for idx, s in enumerate(gmd.strings):
                if STRICT_WATERMARK_RE.search(s):
                    wm_hits += 1
                if CJK_RE.search(s):
                    cjk_rows += 1
                    if "<VREQ" not in s:
                        nonvreq_cjk_rows += 1
                    if len(samples) < 10:
                        samples.append(f"{ap.name}::{e.name}[{idx}]={s[:70]!r}")

    pct_clean = ((total_rows - cjk_rows) / total_rows * 100.0) if total_rows else 100.0
    print(f"=== CJK Unpack Audit ({target_dir}) ===")
    print(f"  GMD-ARCs scanned   : {total_arcs:,} | GMD blobs: {total_gmds:,}")
    print(f"  Total string rows  : {total_rows:,}")
    print(f"  Non-CJK clean rows : {total_rows - cjk_rows:,} ({pct_clean:.2f}%)")
    print(f"  Remaining CJK rows : {cjk_rows:,} (non-VREQ HUD/Mission CJK: {nonvreq_cjk_rows:,})")
    print(f"  Watermarks         : {wm_hits}")
    for smp in samples[:8]:
        print(f"    [CJK SAMPLE] {smp}")
    return 1 if wm_hits > 0 else 0


def _is_meaningful_jp(txt: str) -> bool:
    clean = TAG_RE.sub("", txt).strip()
    if not clean:
        return False
    return bool(re.search(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fffA-Za-z0-9]", clean))


def cmd_audit_blank_vreq(args) -> int:
    """Audit st_id.json (and optionally pl_id.json / dictionary_id.json / rom/st/) for blank/stacked/collapsed <VREQ>."""
    vreq_split_re = re.compile(r"(<VREQ\s+[^>]+>)")
    stacked_vreq_re = re.compile(r"<VREQ\s+[^>]+>\s*<VREQ\s+[^>]+>")

    def _audit_flat(path: Path, max_lim: int, label: str) -> int:
        d = json.loads(path.read_text(encoding="utf-8"))
        items = d.get("items", [])
        blank_vreq = collapsed_seg = non_ascii = tag_mismatch = cjk = over_lim = max_vis = stacked = 0
        samples: list[str] = []
        for it in items:
            s = it["source"]
            t = it.get("target", "")
            if FMT_AND_TAG_RE.findall(t) != FMT_AND_TAG_RE.findall(s):
                tag_mismatch += 1
                if len(samples) < 8:
                    samples.append(f"TAG: {s[:45]!r} -> {t[:45]!r}")
            if stacked_vreq_re.search(t):
                stacked += 1
                if len(samples) < 8:
                    samples.append(f"STACKED: {t[:65]!r}")
            s_segs = vreq_split_re.split(s)
            t_segs = vreq_split_re.split(t)
            if len(s_segs) == len(t_segs):
                for idx in range(0, len(s_segs), 2):
                    sj = s_segs[idx]
                    ti = t_segs[idx]
                    if _is_meaningful_jp(sj):
                        ti_clean = TAG_RE.sub("", ti).strip()
                        sj_clean = TAG_RE.sub("", sj).strip()
                        if not ti_clean:
                            blank_vreq += 1
                            if len(samples) < 8:
                                samples.append(f"BLANK_SEG[{idx // 2}]: {s[:45]!r} -> {t[:45]!r}")
                            break
                        if len(sj_clean) >= 12 and (len(ti_clean) <= 4 or ti_clean in ("...", "..", ".")):
                            collapsed_seg += 1
                            if len(samples) < 8:
                                samples.append(f"COLLAPSED[{idx // 2}]: {sj_clean[:40]!r} -> {ti_clean!r}")
                            break
            if any(ord(ch) > 127 for ch in t):
                non_ascii += 1
            if CJK_RE.search(t):
                cjk += 1
            mv = max((_visible_len(ln) for ln in t.replace("\r\n", "\n").split("\n")), default=0)
            max_vis = max(max_vis, mv)
            if mv > max_lim:
                over_lim += 1
        print(f"=== Audit {label} ({path.name}) ===")
        print(f"  Items={len(items):,} | max_vis={max_vis} (limit {max_lim}) | over_limit={over_lim}")
        print(f"  blank_vreq={blank_vreq} | stacked={stacked} | collapsed_seg={collapsed_seg} | tag_mismatch={tag_mismatch} | non_ascii={non_ascii} | cjk={cjk}")
        for sm in samples:
            print(" ", sm)
        return 1 if (blank_vreq or stacked or collapsed_seg or tag_mismatch or non_ascii or cjk or over_lim) else 0

    def _audit_ui(path: Path, max_lim: int) -> int:
        d = json.loads(path.read_text(encoding="utf-8"))
        gmds = d.get("gmds", [])
        total = blank_vreq = non_ascii = cjk = over_lim = max_vis = skill_over3 = 0
        for g in gmds:
            is_skill = (g.get("gmd_path") == r"ui\msg\msg_skill_list_jpn")
            for r in g.get("strings", []):
                t = r.get("target", "")
                if not isinstance(t, str) or not t.strip():
                    continue
                total += 1
                segs = vreq_split_re.split(t)
                for idx in range(1, len(segs), 2):
                    if not (segs[idx + 1] if idx + 1 < len(segs) else "").strip():
                        blank_vreq += 1
                        break
                if any(ord(ch) > 127 for ch in t):
                    non_ascii += 1
                if CJK_RE.search(t):
                    cjk += 1
                lines = t.replace("\r\n", "\n").split("\n")
                if is_skill and len(lines) > 3:
                    skill_over3 += 1
                mv = max((_visible_len(ln) for ln in lines), default=0)
                max_vis = max(max_vis, mv)
                lim = 52 if is_skill else max_lim
                if mv > lim:
                    over_lim += 1
        print(f"=== Audit UI ({path.name}) ===")
        print(f"  Items={total:,} ({len(gmds)} GMDs) | max_vis={max_vis} (limit {max_lim}/52) | over_limit={over_lim} | skill_over3={skill_over3}")
        print(f"  blank_vreq={blank_vreq} | non_ascii={non_ascii} | cjk={cjk}")
        return 1 if (blank_vreq or non_ascii or cjk or over_lim or skill_over3) else 0

    def _audit_st_arcs(mod_st_dir: Path) -> int:
        orig_st_dir = NATIVE_DEFAULT / "rom" / "st"
        arcs_checked = stacked = blank_seg = tag_mis = collapsed = 0
        samples: list[str] = []
        for mp in sorted(mod_st_dir.rglob("*.arc")):
            if mp.is_symlink() or mp.stat().st_nlink > 1:
                continue
            rel = mp.relative_to(mod_st_dir)
            op = orig_st_dir / rel
            if not op.is_file():
                continue
            am = ArcV7.load(mp)
            ao = ArcV7.load(op)
            arcs_checked += 1
            for em, eo in zip(am.entries, ao.entries):
                if em.type_hash != GMD_TYPE_HASH:
                    continue
                gm = GmdV2.parse(am.get_decompressed(em))
                go = GmdV2.parse(ao.get_decompressed(eo))
                for idx, (so, sm) in enumerate(zip(go.strings, gm.strings)):
                    if "<VREQ" not in so:
                        continue
                    if stacked_vreq_re.search(sm):
                        stacked += 1
                        if len(samples) < 6:
                            samples.append(f"ARC_STACKED {rel}#{idx}: {sm[:60]!r}")
                    to = vreq_split_re.findall(so)
                    tm = vreq_split_re.findall(sm)
                    if to != tm:
                        tag_mis += 1
                        if len(samples) < 6:
                            samples.append(f"ARC_TAG {rel}#{idx}")
                        continue
                    po = vreq_split_re.split(so)
                    pm = vreq_split_re.split(sm)
                    for si in range(0, len(po), 2):
                        if _is_meaningful_jp(po[si]):
                            pm_clean = TAG_RE.sub("", pm[si]).strip()
                            po_clean = TAG_RE.sub("", po[si]).strip()
                            if not pm_clean:
                                blank_seg += 1
                                if len(samples) < 6:
                                    samples.append(f"ARC_BLANK {rel}#{idx}[{si // 2}]: {sm[:55]!r}")
                                break
                            if len(po_clean) >= 12 and (len(pm_clean) <= 4 or pm_clean in ("...", "..", ".")):
                                collapsed += 1
                                if len(samples) < 6:
                                    samples.append(f"ARC_COLLAPSED {rel}#{idx}[{si // 2}]: {po_clean[:35]!r} -> {pm_clean!r}")
                                break
        print(f"=== Audit ST ARCs ({mod_st_dir}) ===")
        print(f"  ARCs={arcs_checked:,} | stacked={stacked} | blank_seg={blank_seg} | collapsed={collapsed} | tag_mismatch={tag_mis}")
        for sm in samples:
            print(" ", sm)
        return 1 if (stacked or blank_seg or collapsed or tag_mis) else 0

    rc = 0
    if args.st_dict:
        rc |= _audit_flat(Path(args.st_dict), 48, "ST")
    if getattr(args, "pl_dict", None):
        rc |= _audit_flat(Path(args.pl_dict), 48, "PL")
    if getattr(args, "ui_dict", None):
        rc |= _audit_ui(Path(args.ui_dict), 48)
    if getattr(args, "verify_st_dir", None):
        rc |= _audit_st_arcs(Path(args.verify_st_dir))
    return rc


_DANGLING_TAIL_WORDS = {
    "yang", "dan", "dari", "di", "ke", "untuk", "tuk", "dengan", "atau", "tapi", "tetapi", "namun",
    "karena", "karna", "akan", "adalah", "ialah", "seperti", "sedikit", "hanya", "bisa", "tidak",
    "tak", "sangat", "lebih", "paling", "pada", "dalam", "oleh", "bagi", "agar", "supaya", "bahwa",
    "jika", "kalau", "bila", "saat", "ketika", "sedang", "sudah", "telah", "belum", "masih", "lagi",
    "sebuah", "para", "sang", "si", "tersebut", "harus", "ingin", "mau", "jadi", "menjadi",
    "membuat", "memiliki", "punya", "bukan", "jangan", "tanpa", "antara", "tentang", "selama",
    "sebelum", "sesudah", "setelah", "hingga", "sampai", "meski", "meskipun", "walau", "walaupun",
    "sebagai", "bagian", "d", "sebag", "sedik", "tid", "deng", "unt", "menj", "berh", "kepa",
}

_GLOSSARY_FORBIDDEN: list[tuple[str, re.Pattern[str], str | None]] = [
    ("Nagako", re.compile(r"\bNagako\b", re.I), None),
    ("Tanggal_Date", re.compile(r"\bTanggal\b"), "伊達"),
    ("Kuku_Kuku", re.compile(r"\bKuku\s+Kuku\b"), None),
    ("Raja_iblisnya", re.compile(r"Raja iblisnya", re.I), None),
    ("liter_musuh", re.compile(r"liter musuh", re.I), None),
    ("pelembap", re.compile(r"\bpelembap\b", re.I), None),
    ("Lord_Nobunaga", re.compile(r"\bLord Nobunaga\b", re.I), None),
    ("GOBLOG", re.compile(r"\bgoblog\b", re.I), None),
    ("tenggorokan_Anda", re.compile(r"tenggorokan Anda", re.I), None),
    ("kuku_ayolah", re.compile(r"Kuku Kuku\.\.\.ayolah", re.I), None),
]


def _is_truncated_bubble(jp_raw: str, id_raw: str) -> str | None:
    jp = TAG_RE.sub("", jp_raw).strip()
    id_t = TAG_RE.sub("", id_raw).strip()
    if not id_t or not jp:
        return None
    t_chk = id_t.rstrip('"\')]}')
    if not t_chk:
        return None
    last_ch = t_chk[-1]
    if last_ch.isalpha():
        m = re.search(r"([A-Za-z]+)$", t_chk)
        if m:
            w = m.group(1).lower()
            if w in _DANGLING_TAIL_WORDS or (len(w) <= 2 and w not in ("ya", "ok", "hp", "ko", "ex", "no", "ku", "mu", "ia")):
                return f"DANGLING({w})"
            if jp[-1] in "。！？!?.…っッ」』" or len(jp) >= 18:
                return f"NO_PUNCT({w})"
    if t_chk.endswith("..."):
        pre = t_chk[:-3].rstrip()
        m2 = re.search(r"([A-Za-z]+)$", pre)
        if m2 and m2.group(1).lower() in _DANGLING_TAIL_WORDS and not jp.endswith(("…", "...", "・")):
            return f"FORCED_ELLIPSIS({m2.group(1)})"
    return None


def cmd_audit_truncation(args) -> int:
    vreq_split_re = re.compile(r"(<VREQ\s+[^>]+>)")
    total_err = 0

    def _check_flat(path: Path, max_lim: int, max_lines: int, label: str) -> int:
        d = json.loads(path.read_text(encoding="utf-8"))
        items = d.get("items", [])
        trunc = over_lines = over_lim = 0
        samples: list[str] = []
        for it in items:
            s, t = it["source"], it.get("target", "")
            if not t.strip():
                continue
            sp = vreq_split_re.split(s)
            tp = vreq_split_re.split(t)
            if len(sp) != len(tp):
                continue
            for idx in range(0, len(sp), 2):
                lines = [ln for ln in tp[idx].replace("\r\n", "\n").split("\n") if ln.strip()]
                if len(lines) > max_lines:
                    over_lines += 1
                    if len(samples) < 10:
                        samples.append(f"LINES({len(lines)}) {label}: {tp[idx][:60]!r}")
                if any(_visible_len(ln) > max_lim for ln in lines):
                    over_lim += 1
                reason = _is_truncated_bubble(sp[idx], tp[idx])
                if reason:
                    trunc += 1
                    if len(samples) < 10:
                        samples.append(f"{reason} {label}: {tp[idx][-55:]!r}")
        print(f"=== Audit Truncation {label} ({path.name}) ===")
        print(f"  Items={len(items):,} | trunc={trunc} | over_{max_lines}_lines={over_lines} | over_{max_lim}_chars={over_lim}")
        for sm in samples:
            print(" ", sm)
        return trunc + over_lines + over_lim

    def _check_ui(path: Path) -> int:
        d = json.loads(path.read_text(encoding="utf-8"))
        trunc = 0
        samples: list[str] = []
        for g in d.get("gmds", []):
            for idx, r in enumerate(g.get("strings", [])):
                s, t = r.get("source", ""), r.get("target", "")
                if not isinstance(t, str) or not t.strip():
                    continue
                t_s = TAG_RE.sub("", t).strip()
                if re.search(r"\b(?:sebag|sedik|bagian d|deng|unt)$", t_s):
                    trunc += 1
                    if len(samples) < 10:
                        samples.append(f"UI_TRUNC {g['gmd_path']}[{idx}]: {t_s[-50:]!r}")
        print(f"=== Audit Truncation UI ({path.name}) ===")
        print(f"  trunc={trunc}")
        for sm in samples:
            print(" ", sm)
        return trunc

    if args.st_dict:
        total_err += _check_flat(Path(args.st_dict), 48, 2, "ST")
    if args.pl_dict:
        total_err += _check_flat(Path(args.pl_dict), 48, 2, "PL")
    if args.ui_dict:
        total_err += _check_ui(Path(args.ui_dict))
    return 1 if total_err else 0


def cmd_audit_glossary(args) -> int:
    total_err = 0
    for label, p_str in [("ST", args.st_dict), ("PL", args.pl_dict), ("UI", args.ui_dict)]:
        if not p_str:
            continue
        p = Path(p_str)
        d = json.loads(p.read_text(encoding="utf-8"))
        rows: list[tuple[str, str]] = []
        if "items" in d:
            rows = [(it["source"], it.get("target", "")) for it in d["items"]]
        elif "gmds" in d:
            for g in d["gmds"]:
                for r in g.get("strings", []):
                    rows.append((r.get("source", ""), r.get("target", "")))
        hits = 0
        wm = 0
        cjk = 0
        samples: list[str] = []
        for s, t in rows:
            if not isinstance(t, str) or not t.strip():
                continue
            if STRICT_WATERMARK_RE.search(t):
                wm += 1
            if CJK_RE.search(t):
                cjk += 1
            for name, rx, jp_req in _GLOSSARY_FORBIDDEN:
                if rx.search(t) and (jp_req is None or jp_req in s):
                    hits += 1
                    if len(samples) < 10:
                        samples.append(f"{name} [{label}]: {t[:70]!r}")
        print(f"=== Audit Glossary {label} ({p.name}) ===")
        print(f"  rows={len(rows):,} | glossary_hits={hits} | watermark={wm} | cjk={cjk}")
        for sm in samples:
            print(" ", sm)
        total_err += hits + wm + cjk
    return 1 if total_err else 0


def cmd_audit_speech_ratio(args) -> int:
    vreq_split_re = re.compile(r"(<VREQ\s+[^>]+>)")
    total_err = 0
    for label, p_str in [("ST", args.st_dict), ("PL", args.pl_dict)]:
        if not p_str:
            continue
        p = Path(p_str)
        d = json.loads(p.read_text(encoding="utf-8"))
        items = d.get("items", [])
        segs = seg_mismatch = jp_to_dots = too_short = too_long = 0
        samples: list[str] = []
        for it in items:
            s, t = it["source"], it.get("target", "")
            sp = vreq_split_re.split(s)
            tp = vreq_split_re.split(t)
            if len(sp) != len(tp) or sp[1::2] != tp[1::2]:
                seg_mismatch += 1
                if len(samples) < 10:
                    samples.append(f"SEG_MISMATCH [{label}]: {s[:50]!r}")
                continue
            for idx in range(0, len(sp), 2):
                jp = TAG_RE.sub("", sp[idx]).strip()
                id_t = TAG_RE.sub("", tp[idx]).strip()
                if not jp or not CJK_RE.search(jp):
                    continue
                segs += 1
                if not id_t or not any(ch.isalnum() for ch in id_t):
                    jp_to_dots += 1
                    if len(samples) < 10:
                        samples.append(f"JP_TO_DOTS [{label}]: {jp[:45]!r} -> {id_t!r}")
                    continue
                jlen, ilen = len(jp), len(id_t)
                if jlen >= 16 and (ilen < 18 or (ilen / jlen) < 0.75):
                    too_short += 1
                    if len(samples) < 10:
                        samples.append(f"TOO_SHORT [{label}] ({jlen}->{ilen}): {jp[:40]!r} -> {id_t[:45]!r}")
                if jlen <= 6 and ilen > 45:
                    too_long += 1
                    if len(samples) < 10:
                        samples.append(f"TOO_LONG [{label}] ({jlen}->{ilen}): {jp!r} -> {id_t[:50]!r}")
        print(f"=== Audit Speech Ratio {label} ({p.name}) ===")
        print(f"  segs={segs:,} | seg_mismatch={seg_mismatch} | jp_to_dots={jp_to_dots} | too_short={too_short} | too_long={too_long}")
        for sm in samples:
            print(" ", sm)
        total_err += seg_mismatch + jp_to_dots + too_short + too_long
    return 1 if total_err else 0


def main():
    p = argparse.ArgumentParser(description="Basara 4 Sumeragi ARC v7 / GMD v2 Language Tool")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_ver = sub.add_parser("verify-roundtrip")
    p_ver.add_argument("arc_path")
    p_ver.set_defaults(func=cmd_verify_roundtrip)

    p_ext = sub.add_parser("extract")
    p_ext.add_argument("--priority1", action="store_true", required=True)
    p_ext.add_argument("--out", required=True)
    p_ext.set_defaults(func=cmd_extract)

    p_bld = sub.add_parser("build")
    p_bld.add_argument("--dict", required=True)
    p_bld.add_argument("--out", required=True)
    p_bld.add_argument("--subpath", default="nativePS4")
    p_bld.set_defaults(func=cmd_build)

    p_wm = sub.add_parser("scan-watermark")
    p_wm.set_defaults(func=cmd_scan_watermark)

    p_val = sub.add_parser("validate")
    p_val.add_argument("--orig", required=True)
    p_val.add_argument("--dict", required=True)
    p_val.add_argument("--arc-dir", default=None)
    p_val.add_argument("--st-dict", default=None)
    p_val.set_defaults(func=cmd_validate)

    p_svfs = sub.add_parser("sync-vfs")
    p_svfs.add_argument("--mod-ui", required=True)
    p_svfs.set_defaults(func=cmd_sync_vfs)

    p_tex = sub.add_parser("inspect-title-tex")
    p_tex.add_argument("--out", required=True)
    p_tex.set_defaults(func=cmd_inspect_title_tex)

    p_exd = sub.add_parser("extract-dir")
    p_exd.add_argument("--subdir", required=True)
    p_exd.add_argument("--out", required=True)
    p_exd.set_defaults(func=cmd_extract_dir)

    p_bldd = sub.add_parser("build-dir")
    p_bldd.add_argument("--subdir", required=True)
    p_bldd.add_argument("--dict", required=True)
    p_bldd.add_argument("--out", required=True)
    p_bldd.set_defaults(func=cmd_build_dir)

    p_svt = sub.add_parser("sync-vfs-tree")
    p_svt.add_argument("--subdir", required=True)
    p_svt.add_argument("--out", required=True)
    p_svt.set_defaults(func=cmd_sync_vfs_tree)

    p_aud = sub.add_parser("audit-cjk")
    p_aud.add_argument("--dir", required=True)
    p_aud.set_defaults(func=cmd_audit_cjk)

    p_abv = sub.add_parser("audit-blank-vreq")
    p_abv.add_argument("--st-dict", required=True)
    p_abv.add_argument("--pl-dict", default=None)
    p_abv.add_argument("--ui-dict", default=None)
    p_abv.add_argument("--verify-st-dir", default=None)
    p_abv.set_defaults(func=cmd_audit_blank_vreq)

    p_atr = sub.add_parser("audit-truncation")
    p_atr.add_argument("--st-dict", default=None)
    p_atr.add_argument("--pl-dict", default=None)
    p_atr.add_argument("--ui-dict", default=None)
    p_atr.set_defaults(func=cmd_audit_truncation)

    p_agl = sub.add_parser("audit-glossary")
    p_agl.add_argument("--st-dict", default=None)
    p_agl.add_argument("--pl-dict", default=None)
    p_agl.add_argument("--ui-dict", default=None)
    p_agl.set_defaults(func=cmd_audit_glossary)

    p_asr = sub.add_parser("audit-speech-ratio")
    p_asr.add_argument("--st-dict", default=None)
    p_asr.add_argument("--pl-dict", default=None)
    p_asr.set_defaults(func=cmd_audit_speech_ratio)

    args = p.parse_args()
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
