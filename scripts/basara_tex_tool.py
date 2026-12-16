# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""MT Framework PS4 .tex v157 (0x9D) codec, PS4 GCN Morton swizzle, and YCbCr-BC3 atlas pipeline."""
import argparse
import io
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TEXCONV = ROOT / "tools" / "texconv.exe"
FONT_SERIF = Path("C:/Windows/Fonts/palab.ttf")
FONT_SANS = Path("C:/Windows/Fonts/segoeuib.ttf")
sys.path.insert(0, str(ROOT / "scripts"))
from basara_lang_tool import ArcV7, TEX_TYPE_HASH  # noqa: E402

SAFE_PAD_MIN = 4
MIN_STROKE_PX = 2
CHROMA_CENTER = 15.0 * 255.0 / 31.0  # 123.38709677 (5-bit chroma midpoint 15/31)

# Playable character IDs 000..041 (ID 026 unused in game assets)
CHARACTER_NAMES: dict[int, tuple[str, ...]] = {
    0: ("Date Masamune",),
    1: ("Sanada Yukimura",),
    2: ("Ishida Mitsunari",),
    3: ("Tokugawa Ieyasu",),
    4: ("Saika Magoichi",),
    5: ("Kuroda Kanbei", "Josie Kuroda"),
    6: ("Maeda Keiji",),
    7: ("Tsuruhime",),
    8: ("Fuma Kotaro",),
    9: ("Chosokabe Motochika",),
    10: ("Otani Yoshitsugu",),
    11: ("Shimazu Yoshihiro", "Chesto Shimazu"),
    12: ("Oichi",),
    13: ("Mori Motonari", "Sunday Mori"),
    14: ("Honda Tadakatsu",),
    15: ("Oda Nobunaga",),
    16: ("Tachibana Muneshige", "Gallop Tachibana"),
    17: ("Kobayakawa Hideaki",),
    18: ("Mogami Yoshiaki",),
    19: ("Tenkai",),
    20: ("Uesugi Kenshin",),
    21: ("Kasuga",),
    22: ("Sarutobi Sasuke",),
    23: ("Katakura Kojuro",),
    24: ("Matsu",),
    25: ("Maeda Toshiie",),
    27: ("Takeda Shingen",),
    28: ("Matsunaga Hisahide",),
    29: ("Otomo Sorin",),
    30: ("Azai Nagamasa",),
    31: ("Toyotomi Hideyoshi",),
    32: ("Takenaka Hanbei",),
    33: ("Shibata Katsuie",),
    34: ("Shima Sakon",),
    35: ("Goto Matabei",),
    36: ("Yamanaka Shikanosuke", "Bambi Shikanosuke", "Oyassan"),
    37: ("Ii Naotora",),
    38: ("Ashikaga Yoshiteru",),
    39: ("Kyogoku Maria",),
    40: ("Akechi Mitsuhide",),
    41: ("Sen no Rikyu",),
}


def decode_tex_header(blob: bytes) -> dict:
    if len(blob) < 24 or blob[:4] != b"TEX\x00":
        raise ValueError("Not an MT Framework TEX blob")
    w0, w1, w2, w3, w4 = struct.unpack_from("<5I", blob, 4)
    return {
        "w0": w0,
        "w1": w1,
        "w2": w2,
        "w3": w3,
        "w4": w4,
        "version": w0 & 0xFFFF,
        "mip_count": w1 & 0x3F,
        "width": (w1 >> 6) & 0x1FFF,
        "height": (w1 >> 19) & 0x1FFF,
        "format_byte": (w2 >> 8) & 0xFF,
        "pixel_offset": w3,
        "pixel_bytes": len(blob) - w3,
    }


def _morton_8x8(t: int) -> tuple[int, int]:
    x = (t & 1) | ((t >> 1) & 2) | ((t >> 2) & 4)
    y = ((t >> 1) & 1) | ((t >> 2) & 2) | ((t >> 3) & 4)
    return x, y


def unswizzle_ps4_1d(data: bytes, w_px: int, h_px: int, bpp_block: int = 16) -> bytes:
    """Unswizzle PS4 8x8 block micro-tiles into linear DDS block layout."""
    bw = max(1, (w_px + 3) // 4)
    bh = max(1, (h_px + 3) // 4)
    bw_p = ((bw + 7) // 8) * 8
    bh_p = ((bh + 7) // 8) * 8
    out = bytearray(bw * bh * bpp_block)
    tiles_x = bw_p // 8
    src = memoryview(data)
    for ty in range(bh_p // 8):
        for tx in range(tiles_x):
            base = (ty * tiles_x + tx) * 64 * bpp_block
            for t in range(64):
                lx, ly = _morton_8x8(t)
                gx, gy = tx * 8 + lx, ty * 8 + ly
                if gx < bw and gy < bh:
                    s_off = base + t * bpp_block
                    d_off = (gy * bw + gx) * bpp_block
                    if s_off + bpp_block <= len(src):
                        out[d_off:d_off + bpp_block] = src[s_off:s_off + bpp_block]
    return bytes(out)


def swizzle_ps4_1d(linear: bytes, w_px: int, h_px: int, bpp_block: int = 16) -> bytes:
    """Swizzle linear DDS BC blocks back into PS4 8x8 block micro-tile layout."""
    bw = max(1, (w_px + 3) // 4)
    bh = max(1, (h_px + 3) // 4)
    bw_p = ((bw + 7) // 8) * 8
    bh_p = ((bh + 7) // 8) * 8
    out = bytearray(bw_p * bh_p * bpp_block)
    tiles_x = bw_p // 8
    src = memoryview(linear)
    for ty in range(bh_p // 8):
        for tx in range(tiles_x):
            base = (ty * tiles_x + tx) * 64 * bpp_block
            for t in range(64):
                lx, ly = _morton_8x8(t)
                gx, gy = tx * 8 + lx, ty * 8 + ly
                if gx < bw and gy < bh:
                    s_off = (gy * bw + gx) * bpp_block
                    d_off = base + t * bpp_block
                    if s_off + bpp_block <= len(src):
                        out[d_off:d_off + bpp_block] = src[s_off:s_off + bpp_block]
    return bytes(out)


def _make_dds(linear_blocks: bytes, w: int, h: int, fourcc: bytes) -> bytes:
    fields = [0] * 31
    fields[0] = 124
    fields[1] = 0x00081007
    fields[2] = h
    fields[3] = w
    fields[4] = len(linear_blocks)
    fields[6] = 1
    fields[18] = 32
    fields[19] = 0x00000004
    fields[20] = struct.unpack("<I", fourcc)[0]
    fields[26] = 0x1000
    return struct.pack("<4s31I", b"DDS ", *fields) + linear_blocks


def ycbcr_bc3_to_rgba(im: Image.Image) -> Image.Image:
    """Convert MT Framework 0x2A YCbCr-BC3 (R=Cr, G=Y, B=Cb, A=A) image to standard RGBA."""
    arr = np.array(im.convert("RGBA"), dtype=np.float32)
    Y = arr[:, :, 1]
    Cr = arr[:, :, 0] - CHROMA_CENTER
    Cb = arr[:, :, 2] - CHROMA_CENTER
    R = Y + 1.402 * Cr
    G = Y - 0.344136 * Cb - 0.714136 * Cr
    B = Y + 1.772 * Cb
    rgba = np.stack([np.clip(R, 0, 255), np.clip(G, 0, 255), np.clip(B, 0, 255), arr[:, :, 3]], axis=-1).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def rgba_to_ycbcr_bc3(im: Image.Image) -> Image.Image:
    """Convert standard RGBA image to MT Framework 0x2A YCbCr-BC3 (R=Cr, G=Y, B=Cb, A=A)."""
    arr = np.array(im.convert("RGBA"), dtype=np.float32)
    R, G, B, A = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
    Y = 0.299 * R + 0.587 * G + 0.114 * B
    Cb = CHROMA_CENTER + (-0.168736 * R - 0.331264 * G + 0.5 * B)
    Cr = CHROMA_CENTER + (0.5 * R - 0.418688 * G - 0.081312 * B)
    out = np.stack([np.clip(Cr, 0, 255), np.clip(Y, 0, 255), np.clip(Cb, 0, 255), np.clip(A, 0, 255)], axis=-1).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def tex_blob_to_rgba(blob: bytes) -> tuple[Image.Image, dict]:
    info = decode_tex_header(blob)
    if info["format_byte"] != 0x2A:
        raise ValueError(f"Unsupported TEX format 0x{info['format_byte']:02X} for RGBA decode")
    lin = unswizzle_ps4_1d(blob[info["pixel_offset"]:], info["width"], info["height"], 16)
    im_raw = Image.open(io.BytesIO(_make_dds(lin, info["width"], info["height"], b"DXT5"))).convert("RGBA")
    return ycbcr_bc3_to_rgba(im_raw), info


def rgba_to_tex_blob(im: Image.Image, orig_blob: bytes) -> bytes:
    """Encode an RGBA Image back into an MT Framework PS4 .tex v157 (0x2A) blob using texconv.exe."""
    if not TEXCONV.is_file():
        raise FileNotFoundError(f"texconv.exe missing at {TEXCONV}")
    info = decode_tex_header(orig_blob)
    if info["format_byte"] != 0x2A:
        raise ValueError(f"Unsupported target TEX format 0x{info['format_byte']:02X}")
    if im.size != (info["width"], info["height"]):
        im = im.resize((info["width"], info["height"]), Image.Resampling.LANCZOS)

    ycbcr = rgba_to_ycbcr_bc3(im)
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        png_p = td / "in.png"
        dds_p = td / "in.dds"
        ycbcr.save(png_p)
        cmd = [str(TEXCONV), "-f", "BC3_UNORM", "-m", "1", "-nologo", "-y", "-o", str(td), str(png_p)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 or not dds_p.is_file():
            raise RuntimeError(f"texconv failed: {r.stdout} {r.stderr}")
        dds_data = dds_p.read_bytes()
        # Standard non-DX10 DDS header is 128 bytes
        if dds_data[:4] != b"DDS ":
            raise ValueError("Invalid DDS produced by texconv")
        fourcc = dds_data[84:88]
        hdr_len = 148 if fourcc == b"DX10" else 128
        linear_blocks = dds_data[hdr_len:]

    # Pad or match exact swizzled buffer
    swizzled = swizzle_ps4_1d(linear_blocks, info["width"], info["height"], 16)
    expected_px = info["pixel_bytes"]
    if len(swizzled) != expected_px:
        # Handle mipmap textures gracefully by preserving original trailing mips or clamping mip_count=1
        raise ValueError(f"Swizzled payload mismatch: got {len(swizzled)} expected {expected_px}")
    return orig_blob[:info["pixel_offset"]] + swizzled


def cmd_gate_roundtrip(args) -> int:
    arc = ArcV7.load(Path(args.arc))
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Test 0x2A texture round-trip with texconv + swizzle
    e_2a = next(x for x in arc.entries if "cp_name_pl_001_ID_HQ_ps4" in x.name)
    orig_blob = arc.get_decompressed(e_2a)
    rgba, info = tex_blob_to_rgba(orig_blob)
    rgba.save(out_dir / "gate_0x2A_orig.png")
    rebuilt_blob = rgba_to_tex_blob(rgba, orig_blob)
    redecoded, _ = tex_blob_to_rgba(rebuilt_blob)
    redecoded.save(out_dir / "gate_0x2A_rebuilt.png")

    # Compute pixel MAE between orig_decoded and rebuilt_decoded
    a1 = np.array(rgba, dtype=np.int16)
    a2 = np.array(redecoded, dtype=np.int16)
    mae = float(np.mean(np.abs(a1 - a2)))

    # 2. Check 0x19 sample (title_004_MM_NOMIP_ps4)
    e_19 = next(x for x in arc.entries if "title_004_MM_NOMIP_ps4" in x.name)
    b19 = arc.get_decompressed(e_19)
    info19 = decode_tex_header(b19)
    lin19 = unswizzle_ps4_1d(b19[info19["pixel_offset"]:], info19["width"], info19["height"], 8)
    swiz19 = swizzle_ps4_1d(lin19, info19["width"], info19["height"], 8)

    res = {
        "tex_0x2A_sample": e_2a.name,
        "dims": [info["width"], info["height"]],
        "roundtrip_len_match": len(rebuilt_blob) == len(orig_blob),
        "roundtrip_pixel_mae": round(mae, 3),
        "tex_0x19_sample": e_19.name,
        "tex_0x19_dims": [info19["width"], info19["height"]],
        "tex_0x19_swizzle_bit_exact": (swiz19 == b19[info19["pixel_offset"]:]),
    }
    print(json.dumps(res, indent=2))
    return 0


def render_fitted_label(
    text: str,
    box_w: int,
    box_h: int,
    *,
    font_path: Path = FONT_SANS,
    fill: tuple[int, int, int, int] = (255, 255, 255, 255),
    stroke_fill: tuple[int, int, int, int] = (8, 10, 16, 255),
    stroke_ratio: float = 0.09,
    glow_color: tuple[int, int, int, int] | None = None,
    glow_radius: float = 4.0,
    blur_radius: float = 0.0,
    vertical: bool = False,
    align: str = "center",
    max_font_px: int = 96,
    pad: int = 3,
    accent_first: tuple[int, int, int, int] | None = None,
) -> Image.Image:
    """Render high-contrast text fitted strictly inside (box_w, box_h) on transparent RGBA.

    v1.1.2 global rules: safe inner padding >= SAFE_PAD_MIN px on every side (auto shrink-to-fit),
    and light glyphs always get a dark stroke >= MIN_STROKE_PX so they read on bright buttons.
    """
    out_w, out_h = max(4, box_w), max(4, box_h)
    pad = max(pad, min(SAFE_PAD_MIN, max(1, min(out_w, out_h) // 8)))
    is_light = (fill[0] + fill[1] + fill[2]) / 3 >= 150
    min_sw = MIN_STROKE_PX if is_light else 1
    target_w = max(8, (out_h if vertical else out_w) - pad * 2)
    target_h = max(8, (out_w if vertical else out_h) - pad * 2)

    lines = text.split("\n")
    lo, hi, best = 6, min(max_font_px, max(12, target_h)), 6
    tmp = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(tmp)
    best_font = ImageFont.truetype(str(font_path), best)
    best_sw = max(min_sw, int(round(best * stroke_ratio)))

    while lo <= hi:
        mid = (lo + hi) // 2
        font = ImageFont.truetype(str(font_path), mid)
        sw = max(min_sw, int(round(mid * stroke_ratio)))
        extra = int(glow_radius) + 3 if glow_color else 0
        line_widths = []
        total_h = 0
        for idx_l, ln in enumerate(lines):
            bbox = tdraw.textbbox((0, 0), ln, font=font, stroke_width=sw)
            line_widths.append(bbox[2] - bbox[0])
            total_h += bbox[3] - bbox[1]
            if idx_l > 0:
                total_h += max(2, mid // 6)
        max_lw = max(line_widths) if line_widths else 0
        if max_lw + extra * 2 <= target_w and total_h + extra * 2 <= target_h:
            best = mid
            best_font = font
            best_sw = sw
            lo = mid + 1
        else:
            hi = mid - 1

    work_w = target_w + pad * 2
    work_h = target_h + pad * 2
    canvas = Image.new("RGBA", (work_w, work_h), (0, 0, 0, 0))
    extra_glow = Image.new("RGBA", (work_w, work_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    gdraw = ImageDraw.Draw(extra_glow)

    line_metrics = []
    gap = max(2, best // 6)
    total_h = 0
    for idx_l, ln in enumerate(lines):
        bb = draw.textbbox((0, 0), ln, font=best_font, stroke_width=best_sw)
        lw, lh = bb[2] - bb[0], bb[3] - bb[1]
        line_metrics.append((ln, bb, lw, lh))
        total_h += lh + (gap if idx_l > 0 else 0)

    cy = (work_h - total_h) // 2
    for ln, bb, lw, lh in line_metrics:
        if align == "left":
            cx = pad - bb[0]
        elif align == "right":
            cx = work_w - pad - lw - bb[0]
        else:
            cx = (work_w - lw) // 2 - bb[0]
        ty = cy - bb[1]
        if glow_color is not None:
            gdraw.text(
                (cx, ty),
                ln,
                font=best_font,
                fill=glow_color,
                stroke_width=best_sw + 3,
                stroke_fill=glow_color,
            )
        if accent_first is not None and len(ln) > 1:
            ch0, rest = ln[0], ln[1:]
            adv0 = draw.textlength(ch0, font=best_font)
            draw.text((cx, ty), ch0, font=best_font, fill=accent_first, stroke_width=best_sw, stroke_fill=stroke_fill)
            draw.text((cx + adv0, ty), rest, font=best_font, fill=fill, stroke_width=best_sw, stroke_fill=stroke_fill)
        else:
            draw.text((cx, ty), ln, font=best_font, fill=fill, stroke_width=best_sw, stroke_fill=stroke_fill)
        cy += lh + gap

    if glow_color is not None and glow_radius > 0:
        blurred_glow = extra_glow.filter(ImageFilter.GaussianBlur(glow_radius))
        blurred_glow.alpha_composite(canvas)
        canvas = blurred_glow

    if blur_radius > 0:
        canvas = canvas.filter(ImageFilter.GaussianBlur(blur_radius))

    if vertical:
        canvas = canvas.transpose(Image.Transpose.ROTATE_270)
    if canvas.size != (out_w, out_h):
        canvas = canvas.resize((out_w, out_h), Image.Resampling.LANCZOS)
    # Hard guard: nothing may bleed into the outer 1px ring (prevents BC3 sampling into neighbour sprites)
    arr = np.array(canvas)
    arr[:1, :, 3] = 0
    arr[-1:, :, 3] = 0
    arr[:, :1, 3] = 0
    arr[:, -1:, 3] = 0
    return Image.fromarray(arr, "RGBA")


def patch_box(canvas: Image.Image, box: tuple[int, int, int, int], text: str, **kwargs) -> None:
    """Clear target UV region [x0, y0, x1, y1] to transparent and draw fitted label."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    clear_arr = np.array(canvas)
    clear_arr[y0:y1, x0:x1] = 0
    canvas.paste(Image.fromarray(clear_arr, "RGBA"))
    if "vertical" not in kwargs:
        kwargs["vertical"] = bh > bw * 1.35
    lbl = render_fitted_label(text, bw, bh, **kwargs)
    canvas.alpha_composite(lbl, (x0, y0))


def safe_load_arc(rel_rom_path: str, prefer_mod: bool = True) -> ArcV7:
    """Load ARC from mods/lang_id if it is a standalone modified file, else from game/."""
    mod_p = ROOT / "mods" / "lang_id" / "nativePS4" / "rom" / rel_rom_path
    game_p = ROOT / "game" / "CUSA01159" / "nativePS4" / "rom" / rel_rom_path
    if prefer_mod and mod_p.is_file() and mod_p.stat().st_nlink == 1:
        return ArcV7.load(mod_p)
    return ArcV7.load(game_p)


def safe_write_arc(rel_rom_path: str, arc: ArcV7) -> Path:
    """Unlink any NTFS hardlink first so game/ is never touched, then write mod ARC."""
    dst = ROOT / "mods" / "lang_id" / "nativePS4" / "rom" / rel_rom_path
    dst.parent.mkdir(parents=True, exist_ok=True)
    # A parent directory may be a sync-vfs junction pointing into game/: never write through it.
    game_root = (ROOT / "game").resolve()
    if dst.parent.resolve().is_relative_to(game_root):
        raise RuntimeError(
            f"Refusing to write {rel_rom_path}: mod path resolves into game/ via a junction. "
            "Materialise that directory in mods/ first (see sync-vfs-tree)."
        )
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    dst.write_bytes(arc.to_bytes())
    return dst


def build_title_002(orig_rgba: Image.Image) -> Image.Image:
    """Edit title_002_ID_HQ_ps4 (Main Menu + Gallery labels) within exact UV columns."""
    out = orig_rgba.copy()
    gold_glow = (255, 200, 75, 210)
    aura_glow = (230, 210, 175, 190)

    glow_boxes = [
        ((0, 6, 124, 694), "Toko Basara"),
        ((136, 6, 248, 530), "Galeri"),
        ((254, 4, 382, 675), "Sengoku Creation"),
        ((386, 3, 510, 500), "Pertempuran Bebas"),
        ((514, 3, 638, 500), "Pengaturan"),
        ((642, 3, 766, 380), "Panduan"),
        ((770, 3, 894, 500), "Profil Panglima"),
        ((908, 10, 1016, 436), "Video"),
        ((1026, 3, 1150, 258), "Musik"),
        ((1154, 3, 1280, 254), "Riwayat"),
        ((1284, 10, 1402, 548), "Koleksi"),
    ]
    for box, txt in glow_boxes:
        patch_box(out, box, txt, font_path=FONT_SERIF, fill=(255, 255, 255, 255),
                  stroke_fill=(12, 10, 8, 255), stroke_ratio=0.08, glow_color=gold_glow,
                  glow_radius=4.5, vertical=True, pad=6)

    normal_boxes = [
        ((456, 528, 528, 948), "Sengoku Creation"),
        ((554, 528, 628, 834), "Pertempuran Bebas"),
        ((650, 530, 724, 836), "Pengaturan"),
        ((748, 528, 820, 758), "Panduan"),
        ((848, 534, 910, 870), "Galeri"),
        ((948, 598, 1010, 878), "Video"),
        ((1038, 592, 1106, 752), "Musik"),
        ((1130, 592, 1202, 748), "Riwayat"),
        ((1238, 596, 1294, 960), "Koleksi"),
        ((1316, 578, 1396, 892), "Profil Panglima"),
        ((1900, 530, 1970, 1004), "Toko Basara"),
    ]
    for box, txt in normal_boxes:
        patch_box(out, box, txt, font_path=FONT_SERIF, fill=(255, 255, 255, 255),
                  stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09, vertical=True, pad=4)

    aura_boxes = [
        ((1412, 12, 1500, 502), "Toko Basara"),
        ((1514, 14, 1592, 392), "Galeri"),
        ((1604, 10, 1690, 482), "Sengoku Creation"),
        ((1700, 10, 1788, 362), "Pertempuran Bebas"),
        ((1796, 12, 1884, 352), "Pengaturan"),
        ((1894, 10, 1980, 272), "Panduan"),
        ((1414, 522, 1500, 832), "Profil Panglima"),
        ((1518, 528, 1592, 818), "Video"),
        ((1608, 522, 1688, 694), "Musik"),
        ((1700, 522, 1784, 690), "Riwayat"),
        ((1810, 526, 1876, 900), "Koleksi"),
    ]
    for box, txt in aura_boxes:
        patch_box(out, box, txt, font_path=FONT_SERIF, fill=(245, 245, 245, 210),
                  stroke_fill=(12, 12, 16, 180), stroke_ratio=0.06, glow_color=aura_glow,
                  glow_radius=3.0, blur_radius=2.2, vertical=True, pad=5)
    return out


def cmd_build_all(args) -> int:
    import re
    import basara_tex_patches as pat

    game_rom = ROOT / "game" / "CUSA01159" / "nativePS4" / "rom"
    arc_rels = ["game_common.arc"] + sorted(f"ui/{p.name}" for p in (game_rom / "ui").glob("*.arc"))
    # Per-character result nameplate archives (1P sr_name_pl on Win/Total Result & cp_name_pl/id_name in ui/pl/plNNN.arc)
    arc_rels += sorted(p.relative_to(game_rom).as_posix() for p in (game_rom / "ui" / "pl").glob("pl*/pl*_rt.arc"))
    arc_rels += sorted(p.relative_to(game_rom).as_posix() for p in (game_rom / "ui" / "pl").glob("pl*/pl[0-9][0-9][0-9].arc"))
    arc_rels += sorted(p.relative_to(game_rom).as_posix() for p in (game_rom / "pl").glob("pl[0-9][0-9][0-9]/pl[0-9][0-9][0-9].arc"))

    static_builders = {
        "title_000_ID_HQ_ps4": pat.build_title_000,
        "title_002_ID_HQ_ps4": build_title_002,
        "title_003_ID_HQ_ps4": pat.build_title_003,
        "charasele_00_01_ID_HQ_ps4": pat.build_charasele_00_01,
        "charasele_00_04_ID_HQ_ps4": pat.build_charasele_00_04,
        "pause_000_ID_HQ_ps4": pat.build_pause_000,
        "common_002_ID_HQ_ps4": pat.build_common_002,
        "common_004_ID_HQ_ps4": pat.build_common_004,
        "common_021_ID_HQ_ps4": pat.build_common_021,
        "common_026_ID_HQ_ps4": pat.build_common_026,
        "mode_006_ID_HQ_ps4": pat.build_mode_006,
        "mode_009_ID_HQ_ps4": pat.build_mode_009,
        "mode_010_ID_HQ_ps4": pat.build_mode_010,
        "mode_014_ID_HQ_ps4": pat.build_mode_014,
        "mode_018_ID_HQ_ps4": pat.build_mode_018,
        "mode_027_ID_HQ_ps4": pat.build_mode_027,
        "setup_001_ID_HQ_ps4": pat.build_setup_001,
        "setup_002_ID_HQ_ps4": pat.build_setup_002,
        "setup_007_ID_HQ_ps4": pat.build_setup_007,
        "setup_008_ID_HQ_ps4": pat.build_setup_008,
        "setup_010_ID_HQ_ps4": pat.build_setup_010,
        "setup_012_ID_HQ_ps4": pat.build_setup_012,
        "setup_015_ID_HQ_ps4": pat.build_setup_015,
        "settei_001_ID_HQ_ps4": pat.build_settei_001,
        "settei_003_ID_HQ_ps4": pat.build_settei_003,
        "settei_004_ID_HQ_ps4": pat.build_settei_004,
        "stageselect_001_ID_HQ_ps4": pat.build_stageselect_001,
        "coins_001_ID_HQ_ps4": pat.build_coins_001,
        "kassen_000_ID_HQ_ps4": pat.build_kassen_000,
        "kassen_001_ID_HQ_ps4": pat.build_kassen_001,
        "result_000_ID_HQ_ps4": pat.build_result_000,
        "result_002_ID_HQ_ps4": pat.build_result_002,
        "result_010_ID_HQ_ps4": pat.build_result_010,
    }

    nameplate_patterns = [
        ("cp_name_pl", re.compile(r"^ui\\tex\\jpn\\cp_name_pl\\cp_name_pl_(\d{3})_ID_HQ_ps4$", re.I), pat.build_cp_name_pl),
        ("charasele_01", re.compile(r"^ui\\tex\\jpn\\charasele_01\\charasele_01_(\d{2})_ID_HQ_ps4$", re.I), pat.build_charasele_01),
        ("gallery_name_pl", re.compile(r"^ui\\tex\\jpn\\gallery_name_pl\\gallery_name_pl_(\d{3})_ID_HQ_ps4$", re.I), pat.build_gallery_name_pl),
        ("coin_name", re.compile(r"^ui\\tex\\jpn\\coin_name\\coins_name_(\d{3})_ID_HQ_ps4$", re.I), pat.build_coins_name),
        ("id_name", re.compile(r"^ui\\tex\\jpn\\id_name\\id_name_(\d{3})_ID_HQ_ps4$", re.I), pat.build_id_name),
        ("sr_name_pl", re.compile(r"^ui\\tex\\jpn\\sr_name_pl\\sr_name_pl_(\d{3})_ID_HQ_ps4$", re.I), pat.build_sr_name_pl),
        ("nenpyo_name_pl", re.compile(r"^ui\\tex\\jpn\\nenpyo_name_pl\\nenpyo_name_pl_(\d{3})_ID_HQ_ps4$", re.I), pat.build_nenpyo_name_pl),
    ]

    unique_jobs: dict[str, tuple[str, bytes, object]] = {}
    arc_targets: dict[str, list[str]] = {}
    for rel in arc_rels:
        arc = ArcV7.load(game_rom / rel)
        for e in arc.entries:
            if e.type_hash != TEX_TYPE_HASH:
                continue
            fname = Path(e.name.replace("\\", "/")).name
            matched_fn = None
            group_key = "atlas"
            if fname in static_builders:
                matched_fn = lambda im, fn=static_builders[fname]: fn(im)
            else:
                for gkey, rx, nfn in nameplate_patterns:
                    m = rx.match(e.name)
                    if m:
                        cid = int(m.group(1))
                        if cid in CHARACTER_NAMES:
                            group_key = gkey
                            matched_fn = lambda im, c=cid, f=nfn: f(im, c)
                        break
            if matched_fn is not None:
                arc_targets.setdefault(rel, []).append(e.name)
                if e.name not in unique_jobs:
                    unique_jobs[e.name] = (group_key, arc.get_decompressed(e), matched_fn)

    print(f"Matched {len(unique_jobs)} unique TEX assets across {len(arc_targets)} ARCs.")

    edited_cache: dict[str, tuple[Image.Image, bytes, str]] = {}
    for ename, (gkey, orig_blob, fn) in unique_jobs.items():
        orig_im, info = tex_blob_to_rgba(orig_blob)
        if info["format_byte"] != 0x2A or info["mip_count"] != 1:
            print(f"SKIP non-0x2A/mip!=1: {ename} fmt={hex(info['format_byte'])} mip={info['mip_count']}")
            continue
        edited_im = fn(orig_im)
        edited_cache[ename] = (edited_im, orig_blob, gkey)

    if args.preview_dir:
        out_prev = Path(args.preview_dir)
        sheets_dir = out_prev / "out_sheets"
        atlases_dir = out_prev / "out_atlases"
        sheets_dir.mkdir(parents=True, exist_ok=True)
        atlases_dir.mkdir(parents=True, exist_ok=True)

        grouped: dict[str, list[tuple[str, Image.Image]]] = {}
        for ename, (ed_im, _, gkey) in sorted(edited_cache.items()):
            if gkey == "atlas":
                short = Path(ename.replace("\\", "/")).name.replace("_ID_HQ_ps4", "")
                bg = Image.new("RGBA", ed_im.size, (10, 14, 26, 255))
                bg.alpha_composite(ed_im)
                bg.save(atlases_dir / f"{short}.png")
            else:
                grouped.setdefault(gkey, []).append((ename, ed_im))

        for gkey, items in grouped.items():
            cols = 8 if gkey in ("charasele_01", "nenpyo_name_pl", "sr_name_pl") else 4
            cell_w = 180 if cols == 8 else 280
            cell_h = 260 if cols == 8 else 86
            rows = (len(items) + cols - 1) // cols
            sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), (12, 16, 28, 255))
            sdraw = ImageDraw.Draw(sheet)
            for idx, (ename, im) in enumerate(items):
                r, c = divmod(idx, cols)
                x0, y0 = c * cell_w, r * cell_h
                thumb = im.copy()
                thumb.thumbnail((cell_w - 8, cell_h - 22), Image.Resampling.LANCZOS)
                sheet.alpha_composite(thumb, (x0 + 4, y0 + 18))
                short = Path(ename.replace("\\", "/")).name.replace("_ID_HQ_ps4", "")
                sdraw.text((x0 + 4, y0 + 2), short, fill=(255, 220, 120, 255))
            sheet.save(sheets_dir / f"edited_{gkey}.png")
            print(f"Saved preview sheet: {sheets_dir / f'edited_{gkey}.png'} ({len(items)} items)")
        print(f"Saved {len(grouped)} sheet(s) + {sum(1 for v in edited_cache.values() if v[2]=='atlas')} atlas preview(s).")

    if not args.inject:
        return 0

    def _encode_one(item):
        ename, (ed_im, orig_blob, _) = item
        return ename, rgba_to_tex_blob(ed_im, orig_blob)

    encoded_blobs: dict[str, bytes] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for ename, blob in pool.map(_encode_one, edited_cache.items()):
            encoded_blobs[ename] = blob
    print(f"Encoded {len(encoded_blobs)} TEX v157 blobs cleanly.")

    replaced_total = 0
    for rel, enames in sorted(arc_targets.items()):
        arc = safe_load_arc(rel, prefer_mod=True)
        cnt = 0
        for ename in enames:
            if ename in encoded_blobs and arc.replace_entry_bytes(ename, encoded_blobs[ename]):
                cnt += 1
        dst = safe_write_arc(rel, arc)
        replaced_total += cnt
        print(f"  [ARC] {rel:28s} -> replaced {cnt:3d} TEX entries -> {dst.name}")

    print(f"[PASS] Batch build complete: {len(encoded_blobs)} unique TEX, {replaced_total} total ARC replacements across {len(arc_targets)} ARCs.")
    return 0


def main():
    p = argparse.ArgumentParser(description="Basara 4 PS4 TEX v157 Pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    p_g = sub.add_parser("gate")
    p_g.add_argument("--arc", required=True)
    p_g.add_argument("--out", required=True)
    p_g.set_defaults(func=cmd_gate_roundtrip)

    p_ba = sub.add_parser("build-all")
    p_ba.add_argument("--preview-dir", default="")
    p_ba.add_argument("--inject", action="store_true")
    p_ba.set_defaults(func=cmd_build_all)
    args = p.parse_args()
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
