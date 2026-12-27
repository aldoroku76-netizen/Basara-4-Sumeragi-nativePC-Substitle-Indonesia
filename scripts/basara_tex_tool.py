# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""MT Framework PS4 .tex v157 (0x9D) codec, PS4 GCN Morton swizzle, and YCbCr-BC3 atlas pipeline."""
import argparse
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:
    Image = ImageDraw = ImageFilter = ImageFont = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent
TEXCONV = ROOT / "tools" / "texconv.exe"
FONT_SERIF = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "palab.ttf"
FONT_SANS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "segoeuib.ttf"
sys.path.insert(0, str(ROOT / "scripts"))
from basara_lang_tool import ArcV7, GMD_TYPE_HASH, GmdV2, TEX_TYPE_HASH, _translate_text_with_map  # noqa: E402

PATCH_VERSION = "1.3.0"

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
        linear_blocks = bytearray(dds_data[hdr_len:])

    # Normalize fully-transparent 4x4 BC3 alpha blocks to 0x00*8 (exact Capcom PS4 native format;
    # prevents texconv's ff00499224499224 encoding artifact on zero-alpha regions).
    arr_a = np.array(im.convert("RGBA"))[:, :, 3]
    bw = max(1, (info["width"] + 3) // 4)
    bh = max(1, (info["height"] + 3) // 4)
    for by in range(bh):
        py0, py1 = by * 4, min(info["height"], by * 4 + 4)
        for bx in range(bw):
            px0, px1 = bx * 4, min(info["width"], bx * 4 + 4)
            if int(arr_a[py0:py1, px0:px1].max()) == 0:
                off = (by * bw + bx) * 16
                linear_blocks[off:off + 8] = b"\x00" * 8

    # Pad or match exact swizzled buffer
    swizzled = swizzle_ps4_1d(bytes(linear_blocks), info["width"], info["height"], 16)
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


# Hard UV Build Gate audit tracker (populated by patch_box / register_patch_rect)
_AUDIT_CURRENT_TEX: str = ""
_AUDIT_RECORDS: dict[str, list[dict]] = {}


def set_audit_tex(tex_name: str) -> None:
    global _AUDIT_CURRENT_TEX
    _AUDIT_CURRENT_TEX = tex_name
    _AUDIT_RECORDS.setdefault(tex_name, [])


def reset_audit() -> None:
    global _AUDIT_CURRENT_TEX
    _AUDIT_CURRENT_TEX = ""
    _AUDIT_RECORDS.clear()


def record_audit_rect(
    box: tuple[int, int, int, int],
    text: str,
    ink_margins: tuple[int, int, int, int] | None = None,
    *,
    is_plate: bool = False,
) -> None:
    if not _AUDIT_CURRENT_TEX:
        return
    _AUDIT_RECORDS.setdefault(_AUDIT_CURRENT_TEX, []).append({
        "box": box,
        "text": text,
        "margins": ink_margins,
        "is_plate": is_plate,
    })


def _measure_ink_margins(im: Image.Image, thresh: int = 16) -> tuple[int, int, int, int]:
    arr = np.array(im)
    ys, xs = np.where(arr[:, :, 3] > thresh)
    if len(xs) == 0:
        return (im.width // 2, im.height // 2, im.width // 2, im.height // 2)
    return (
        int(xs.min()),
        int(ys.min()),
        int(im.width - 1 - xs.max()),
        int(im.height - 1 - ys.max()),
    )


def _measure_corner_max_alpha(im: Image.Image) -> int:
    arr = np.array(im)
    corners = [arr[0, 0, 3], arr[0, -1, 3], arr[-1, 0, 3], arr[-1, -1, 3]]
    return int(max(corners))


def run_uv_build_gate() -> list[str]:
    """Fail if any patched boxes overlap, clip margin, or introduce illegal opaque black-spot corners."""
    issues: list[str] = []
    for tex, recs in sorted(_AUDIT_RECORDS.items()):
        # 1. Pairwise overlap check
        for i in range(len(recs)):
            ax0, ay0, ax1, ay1 = recs[i]["box"]
            for j in range(i + 1, len(recs)):
                bx0, by0, bx1, by1 = recs[j]["box"]
                ix = min(ax1, bx1) - max(ax0, bx0)
                iy = min(ay1, by1) - max(ay0, by0)
                if ix > 0 and iy > 0:
                    issues.append(
                        f"OVERLAP [{tex}]: {recs[i]['text']!r}{recs[i]['box']} x "
                        f"{recs[j]['text']!r}{recs[j]['box']} ({ix}x{iy}px)"
                    )
        # 2. Inner margin check & 3. Black-spot transparent-corner check
        for r in recs:
            if r["is_plate"] or r["margins"] is None:
                continue
            bx0, by0, bx1, by1 = r["box"]
            bw, bh = bx1 - bx0, by1 - by0
            req = 2 if min(bw, bh) < 38 else 3
            ml, mt, mr, mb = r["margins"]
            if min(ml, mt, mr, mb) < req:
                issues.append(
                    f"MARGIN [{tex}]: {r['text']!r}{r['box']} margins=(L{ml},T{mt},R{mr},B{mb}) < {req}px"
                )
            if r.get("corner_a", 0) > 10:
                issues.append(
                    f"BLACK_SPOT [{tex}]: {r['text']!r}{r['box']} corner_alpha={r['corner_a']} > 10"
                )
    return issues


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
    drop_shadow: bool = False,
    shadow_offset: tuple[int, int] = (2, 3),
    shadow_color: tuple[int, int, int, int] = (0, 0, 0, 225),
    shadow_blur: float = 2.0,
    vertical: bool = False,
    align: str = "center",
    max_font_px: int = 96,
    pad: int = 4,
    accent_first: tuple[int, int, int, int] | None = None,
    ssaa: int = 2,
) -> Image.Image:
    """Render high-contrast text fitted strictly inside (box_w, box_h) on transparent RGBA.

    Uses 2x supersampling (SSAA) with LANCZOS downsampling for crisp, anti-aliased strokes
    and strict 1:1 aspect ratio. Light glyphs always receive a dark stroke >= MIN_STROKE_PX.
    """
    out_w, out_h = max(4, box_w), max(4, box_h)
    pad = max(pad, 3 if min(out_w, out_h) < 38 else SAFE_PAD_MIN)
    if drop_shadow:
        sh_need = max(abs(shadow_offset[0]), abs(shadow_offset[1])) + int(shadow_blur)
        pad = max(pad, min(max(3, min(out_w, out_h) // 6), 3 + sh_need // 2))
    # Keep pad sane on tiny boxes so text remains legible
    pad = min(pad, max(2, min(out_w, out_h) // 6))
    is_light = (fill[0] + fill[1] + fill[2]) / 3 >= 150
    min_sw = MIN_STROKE_PX if is_light else 1

    scale = max(1, int(ssaa))
    sw_w = out_w * scale
    sw_h = out_h * scale
    spad = pad * scale
    sh_pad = (max(abs(shadow_offset[0]), abs(shadow_offset[1])) + int(shadow_blur) + 1) * scale if drop_shadow else 0
    target_w = max(8, (sw_h if vertical else sw_w) - spad * 2)
    target_h = max(8, (sw_w if vertical else sw_h) - spad * 2)

    lines = text.split("\n")
    lo, hi, best = 6 * scale, min(max_font_px * scale, max(12 * scale, target_h)), 6 * scale
    tmp = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(tmp)
    best_font = ImageFont.truetype(str(font_path), best)
    best_sw = max(min_sw * scale, int(round(best * stroke_ratio)))

    while lo <= hi:
        mid = (lo + hi) // 2
        font = ImageFont.truetype(str(font_path), mid)
        sw = max(min_sw * scale, int(round(mid * stroke_ratio)))
        extra = max(
            int((glow_radius + 2.0) * scale) if glow_color else 0,
            sh_pad // 2 if drop_shadow else 0,
        )
        line_widths = []
        total_h = 0
        for idx_l, ln in enumerate(lines):
            bbox = tdraw.textbbox((0, 0), ln, font=font, stroke_width=sw)
            line_widths.append(bbox[2] - bbox[0])
            total_h += bbox[3] - bbox[1]
            if idx_l > 0:
                total_h += max(2 * scale, mid // 6)
        max_lw = max(line_widths) if line_widths else 0
        if max_lw + extra * 2 <= target_w and total_h + extra * 2 <= target_h:
            best = mid
            best_font = font
            best_sw = sw
            lo = mid + 1
        else:
            hi = mid - 1

    work_w = target_w + spad * 2
    work_h = target_h + spad * 2
    canvas = Image.new("RGBA", (work_w, work_h), (0, 0, 0, 0))
    extra_glow = Image.new("RGBA", (work_w, work_h), (0, 0, 0, 0))
    shadow_layer = Image.new("RGBA", (work_w, work_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    gdraw = ImageDraw.Draw(extra_glow)
    sdraw = ImageDraw.Draw(shadow_layer)

    line_metrics = []
    gap = max(2 * scale, best // 6)
    total_h = 0
    for idx_l, ln in enumerate(lines):
        bb = draw.textbbox((0, 0), ln, font=best_font, stroke_width=best_sw)
        lw, lh = bb[2] - bb[0], bb[3] - bb[1]
        line_metrics.append((ln, bb, lw, lh))
        total_h += lh + (gap if idx_l > 0 else 0)

    cy = (work_h - total_h) // 2
    for ln, bb, lw, lh in line_metrics:
        if align == "left":
            cx = spad - bb[0]
        elif align == "right":
            cx = work_w - spad - lw - bb[0]
        else:
            cx = (work_w - lw) // 2 - bb[0]
        ty = cy - bb[1]
        if drop_shadow:
            sdraw.text(
                (cx + shadow_offset[0] * scale, ty + shadow_offset[1] * scale),
                ln,
                font=best_font,
                fill=shadow_color,
                stroke_width=best_sw + scale,
                stroke_fill=shadow_color,
            )
        if glow_color is not None:
            gdraw.text(
                (cx, ty),
                ln,
                font=best_font,
                fill=glow_color,
                stroke_width=best_sw + 2 * scale,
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
        blurred_glow = extra_glow.filter(ImageFilter.GaussianBlur(glow_radius * scale))
        blurred_glow.alpha_composite(canvas)
        canvas = blurred_glow

    if drop_shadow:
        if shadow_blur > 0:
            shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(shadow_blur * scale))
        shadow_layer.alpha_composite(canvas)
        canvas = shadow_layer

    if blur_radius > 0:
        canvas = canvas.filter(ImageFilter.GaussianBlur(blur_radius * scale))

    if vertical:
        canvas = canvas.transpose(Image.Transpose.ROTATE_270)
    if canvas.size != (out_w, out_h):
        canvas = canvas.resize((out_w, out_h), Image.Resampling.LANCZOS)
    # Hard guard: clear outer ring so BC3 never bleeds into neighbour sprites
    ring = 2 if min(out_w, out_h) >= 38 else 1
    arr = np.array(canvas)
    arr[:ring, :, 3] = 0
    arr[-ring:, :, 3] = 0
    arr[:, :ring, 3] = 0
    arr[:, -ring:, 3] = 0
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
    margins = _measure_ink_margins(lbl, thresh=16)
    corner_a = _measure_corner_max_alpha(lbl)
    record_audit_rect(box, text, margins, is_plate=False)
    if _AUDIT_CURRENT_TEX and _AUDIT_RECORDS.get(_AUDIT_CURRENT_TEX):
        _AUDIT_RECORDS[_AUDIT_CURRENT_TEX][-1]["corner_a"] = corner_a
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
    # Per-character result nameplate archives (1P sr_name_pl on Win/Total Result, cp_name_pl/id_name in ui/pl/plNNN.arc,
    # and pl/plNNN/plNNN_def.arc which caches 1P cp_name_pl_NNN before plNNN.arc loads!)
    arc_rels += sorted(p.relative_to(game_rom).as_posix() for p in (game_rom / "ui" / "pl").glob("pl*/pl*_rt.arc"))
    arc_rels += sorted(p.relative_to(game_rom).as_posix() for p in (game_rom / "ui" / "pl").glob("pl*/pl[0-9][0-9][0-9].arc"))
    arc_rels += sorted(p.relative_to(game_rom).as_posix() for p in (game_rom / "pl").glob("pl[0-9][0-9][0-9]/pl[0-9][0-9][0-9].arc"))
    arc_rels += sorted(p.relative_to(game_rom).as_posix() for p in (game_rom / "pl").glob("pl[0-9][0-9][0-9]/pl[0-9][0-9][0-9]_def.arc"))
    # Canonical enemy army archives (em/ar000..ar024/arNNN.arc) holding ALL 25 cp_name_army_000..024
    arc_rels += sorted(p.relative_to(game_rom).as_posix() for p in (game_rom / "em").glob("ar[0-9][0-9][0-9]/ar[0-9][0-9][0-9].arc"))
    # Stage ARCs holding cp_multi_* objective bars & cd040_011_00 (quick TOC filter)
    for st_arc in sorted((game_rom / "st").glob("st*/m*/st*_[0-9][0-9][0-9].arc")):
        arc_rels.append(st_arc.relative_to(game_rom).as_posix())
    # Representative stage ARCs holding cp_name_army_023 & 024 (not present in ui/)
    for extra_st in ("st/st026/m026/m026_00.arc", "st/st028/m028/m028_41.arc"):
        if (game_rom / extra_st).is_file():
            arc_rels.append(extra_st)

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
        "hud_002_ID_HQ_ps4": pat.build_hud_002,
        "hud_012_ID_HQ_ps4": pat.build_hud_012,
        "hud_016_ID_HQ_ps4": pat.build_hud_016,
        "hud_023_ID_HQ_ps4": pat.build_hud_023,
        "hud_027_ID_HQ_ps4": pat.build_hud_027,
        "hud_037_ID_HQ_ps4": pat.build_hud_037,
        "cd040_011_00_ID_HQ_ps4": pat.build_cd040_011_00,
        "mode_006_ID_HQ_ps4": pat.build_mode_006,
        "mode_009_ID_HQ_ps4": pat.build_mode_009,
        "mode_010_ID_HQ_ps4": pat.build_mode_010,
        "mode_014_ID_HQ_ps4": pat.build_mode_014,
        "mode_018_ID_HQ_ps4": pat.build_mode_018,
        "mode_027_ID_HQ_ps4": pat.build_mode_027,
        "setup_001_ID_HQ_ps4": pat.build_setup_001,
        "setup_002_ID_HQ_ps4": pat.build_setup_002,
        "setup_006_ID_HQ_ps4": pat.build_setup_006,
        "setup_007_ID_HQ_ps4": pat.build_setup_007,
        "setup_008_ID_HQ_ps4": pat.build_setup_008,
        "setup_010_ID_HQ_ps4": pat.build_setup_010,
        "setup_012_ID_HQ_ps4": pat.build_setup_012,
        "setup_015_ID_HQ_ps4": pat.build_setup_015,
        "settei_001_ID_HQ_ps4": pat.build_settei_001,
        "settei_003_ID_HQ_ps4": pat.build_settei_003,
        "settei_004_ID_HQ_ps4": pat.build_settei_004,
        "settei_006_ID_HQ_ps4": pat.build_settei_006,
        "stageselect_001_ID_HQ_ps4": pat.build_stageselect_001,
        "coins_001_ID_HQ_ps4": pat.build_coins_001,
        "gallery_000_ID_HQ_ps4": pat.build_gallery_000,
        "gallery_001_ID_HQ_ps4": pat.build_gallery_001,
        "gallery_017_ID_HQ_ps4": pat.build_gallery_017,
        "kassen_000_ID_HQ_ps4": pat.build_kassen_000,
        "kassen_001_ID_HQ_ps4": pat.build_kassen_001,
        "result_000_ID_HQ_ps4": pat.build_result_000,
        "result_002_ID_HQ_ps4": pat.build_result_002,
        "result_010_ID_HQ_ps4": pat.build_result_010,
        "seiryoku_000_ID_HQ_ps4": pat.build_seiryoku_000,
        "seiryoku_004_ID_HQ_ps4": pat.build_seiryoku_004,
        "seiryoku_005_ID_HQ_ps4": pat.build_seiryoku_005,
        "otazunemono_000_ID_HQ_ps4": pat.build_otazunemono_000,
    }

    nameplate_patterns = [
        ("cp_name_pl", re.compile(r"^ui\\tex\\jpn\\cp_name_pl\\cp_name_pl_(\d{3})_ID_HQ_ps4$", re.I), pat.build_cp_name_pl),
        ("cp_name_army", re.compile(r"^ui\\tex\\jpn\\cp_name_army\\cp_name_army_(\d{3})_ID_HQ_ps4$", re.I), pat.build_cp_name_army),
        ("cp_name_han", re.compile(r"^ui\\tex\\jpn\\cp_name_han\\cp_name_han_(\d{3})_ID_HQ_ps4$", re.I), pat.build_cp_name_han),
        ("charasele_01", re.compile(r"^ui\\tex\\jpn\\charasele_01\\charasele_01_(\d{2})_ID_HQ_ps4$", re.I), pat.build_charasele_01),
        ("gallery_name_pl", re.compile(r"^ui\\tex\\jpn\\gallery_name_pl\\gallery_name_pl_(\d{3})_ID_HQ_ps4$", re.I), pat.build_gallery_name_pl),
        ("coin_name", re.compile(r"^ui\\tex\\jpn\\coin_name\\coins_name_(\d{3})_ID_HQ_ps4$", re.I), pat.build_coins_name),
        ("id_name_officer", re.compile(r"^ui\\tex\\jpn\\id_name\\id_name_(1\d{2})_ID_HQ_ps4$", re.I), pat.build_id_name_officer),
        ("id_name", re.compile(r"^ui\\tex\\jpn\\id_name\\id_name_(\d{3})_ID_HQ_ps4$", re.I), pat.build_id_name),
        ("sr_name_pl", re.compile(r"^ui\\tex\\jpn\\sr_name_pl\\sr_name_pl_(\d{3})_ID_HQ_ps4$", re.I), pat.build_sr_name_pl),
        ("nenpyo_name_pl", re.compile(r"^ui\\tex\\jpn\\nenpyo_name_pl\\nenpyo_name_pl_(\d{3})_ID_HQ_ps4$", re.I), pat.build_nenpyo_name_pl),
        ("waza", re.compile(r"^ui\\tex\\jpn\\waza\\waza_(\d{3})_ID_HQ_ps4$", re.I), pat.build_waza),
        ("cp_multi", re.compile(r"^ui\\tex\\jpn\\cp_multi\\cp_multi_([0-9_]+)_ID_HQ_ps4$", re.I), pat.build_cp_multi),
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
                        if gkey == "cp_multi":
                            ckey = m.group(1)
                            if ckey in pat.CP_MULTI_SPECS:
                                group_key = gkey
                                matched_fn = lambda im, k=ckey, f=nfn: f(im, k)
                            break
                        cid = int(m.group(1))
                        ok = (
                            (gkey == "id_name_officer" and cid in pat.OFFICER_NAMES)
                            or (gkey == "cp_name_army" and cid in pat.ARMY_NAMES)
                            or (gkey == "cp_name_han" and cid in pat.HAN_NAMES)
                            or (gkey == "waza" and cid in pat.WAZA_NAMES)
                            or (gkey not in ("id_name_officer", "cp_name_army", "cp_name_han", "waza") and cid in CHARACTER_NAMES)
                        )
                        if ok:
                            group_key = gkey
                            matched_fn = lambda im, c=cid, f=nfn: f(im, c)
                        break
            if matched_fn is not None:
                arc_targets.setdefault(rel, []).append(e.name)
                if e.name not in unique_jobs:
                    unique_jobs[e.name] = (group_key, arc.get_decompressed(e), matched_fn)

    print(f"Matched {len(unique_jobs)} unique TEX assets across {len(arc_targets)} ARCs.")

    reset_audit()
    edited_cache: dict[str, tuple[Image.Image, bytes, str]] = {}
    for ename, (gkey, orig_blob, fn) in unique_jobs.items():
        orig_im, info = tex_blob_to_rgba(orig_blob)
        if info["format_byte"] != 0x2A or info["mip_count"] != 1:
            print(f"SKIP non-0x2A/mip!=1: {ename} fmt={hex(info['format_byte'])} mip={info['mip_count']}")
            continue
        set_audit_tex(ename)
        edited_im = fn(orig_im)
        edited_cache[ename] = (edited_im, orig_blob, gkey)

    gate_issues = run_uv_build_gate()
    if gate_issues:
        print(f"[FAIL] UV Build Gate found {len(gate_issues)} issue(s):")
        for iss in gate_issues[:40]:
            print("  " + iss)
        if len(gate_issues) > 40:
            print(f"  ... and {len(gate_issues) - 40} more.")
        if not getattr(args, "no_gate_fail", False):
            return 2
    else:
        print(f"[PASS] UV Build Gate: 0 overlaps, 0 margin violations across {len(_AUDIT_RECORDS)} textures.")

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
            if ename in encoded_blobs and arc.replace_entry_bytes(ename, encoded_blobs[ename], type_hash=TEX_TYPE_HASH):
                cnt += 1
        dst = safe_write_arc(rel, arc)
        replaced_total += cnt
        print(f"  [ARC] {rel:28s} -> replaced {cnt:3d} TEX entries -> {dst.name}")

    print(f"[PASS] Batch build complete: {len(encoded_blobs)} unique TEX, {replaced_total} total ARC replacements across {len(arc_targets)} ARCs.")
    return 0


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_payload_stamp(mod_root: Path) -> dict:
    hashes = {}
    for nm in ("tex_payload.zip", "dictionary_id.json", "pl_id.json", "st_id.json", "movie_subs_id.json"):
        p = mod_root / nm
        if p.is_file():
            hashes[nm] = _sha256_file(p)
    return {"version": PATCH_VERSION, "hashes": hashes}


def needs_payload_apply(mod_root: Path) -> bool:
    stamp_p = mod_root / ".patch_stamp.json"
    if not stamp_p.is_file():
        return True
    if not (mod_root / "nativePS4" / "rom" / "game_common.arc").is_file():
        return True
    try:
        saved = json.loads(stamp_p.read_text(encoding="utf-8"))
    except Exception:
        return True
    expected = compute_payload_stamp(mod_root)
    return saved.get("version") != expected["version"] or saved.get("hashes") != expected["hashes"]


def _is_junction(path: Path) -> bool:
    try:
        return bool(os.lstat(path).st_file_attributes & 0x400)
    except OSError:
        return False


def _sync_vfs_recursive(src_dir: Path, dst_dir: Path) -> tuple[int, int, int]:
    import _winapi

    linked = junctions = kept_mod = 0
    dst_dir.mkdir(parents=True, exist_ok=True)
    for item in sorted(src_dir.iterdir()):
        dst = dst_dir / item.name
        if item.is_file():
            if dst.exists() or dst.is_symlink():
                try:
                    if dst.stat().st_ino == item.stat().st_ino:
                        linked += 1
                    else:
                        kept_mod += 1
                except OSError:
                    kept_mod += 1
            else:
                os.link(item, dst)
                linked += 1
        elif item.is_dir():
            if dst.exists() or dst.is_symlink():
                if _is_junction(dst):
                    junctions += 1
                else:
                    l2, j2, k2 = _sync_vfs_recursive(item, dst)
                    linked += l2
                    junctions += j2
                    kept_mod += k2
            else:
                _winapi.CreateJunction(str(item), str(dst))
                junctions += 1
    return linked, junctions, kept_mod


def export_payload(game_dir: Path, mod_root: Path, out_zip: Path) -> dict:
    """Export all modified compiled .tex v157 blobs + manifest into an LZMA zip (0 .arc files)."""
    game_rom = game_dir / "nativePS4" / "rom"
    mod_rom = mod_root / "nativePS4" / "rom"

    # Find all standalone (st_nlink == 1) modified ARCs under game_common.arc, ui/, pl/, em/, st/
    mod_arcs: list[str] = []
    gc = mod_rom / "game_common.arc"
    if gc.is_file() and gc.stat().st_nlink == 1:
        mod_arcs.append("game_common.arc")
    for sub in ("ui", "pl", "em"):
        sub_dir = mod_rom / sub
        if not sub_dir.is_dir():
            continue
        for dp, dn, fn in os.walk(sub_dir):
            dn[:] = [d for d in dn if not _is_junction(Path(dp) / d)]
            for f in fn:
                fp = Path(dp) / f
                if f.lower().endswith(".arc") and fp.stat().st_nlink == 1:
                    mod_arcs.append(fp.relative_to(mod_rom).as_posix())

    tex_blobs: dict[str, bytes] = {}
    arc_map: dict[str, list[str]] = {}
    for rel in sorted(mod_arcs):
        gp = game_rom / rel
        mp = mod_rom / rel
        if not gp.is_file():
            continue
        ga = ArcV7.load(gp)
        ma = ArcV7.load(mp)
        g_tex = {e.name: e for e in ga.entries if e.type_hash == TEX_TYPE_HASH}
        changed_names: list[str] = []
        for me in ma.entries:
            if me.type_hash != TEX_TYPE_HASH or me.name not in g_tex:
                continue
            m_raw = ma.get_decompressed(me)
            if me.name in tex_blobs:
                changed_names.append(me.name)
                continue
            g_raw = ga.get_decompressed(g_tex[me.name])
            if m_raw != g_raw:
                tex_blobs[me.name] = m_raw
                changed_names.append(me.name)
        if changed_names and not rel.startswith("em/"):
            arc_map[rel] = changed_names

    # Include stage-only modified TEX blobs (cp_multi_*, cd040_011_00, cp_name_army_023/024)
    st_mod_dir = mod_rom / "st"
    if st_mod_dir.is_dir():
        for dp, dn, fn in os.walk(st_mod_dir):
            dn[:] = [d for d in dn if not _is_junction(Path(dp) / d)]
            for f in fn:
                fp = Path(dp) / f
                if not f.lower().endswith(".arc") or fp.stat().st_nlink != 1:
                    continue
                rel = fp.relative_to(mod_rom).as_posix()
                gp = game_rom / rel
                if not gp.is_file():
                    continue
                ga = ArcV7.load(gp)
                ma = ArcV7.load(fp)
                g_tex = {e.name: e for e in ga.entries if e.type_hash == TEX_TYPE_HASH}
                for me in ma.entries:
                    if me.type_hash != TEX_TYPE_HASH or me.name not in g_tex or me.name in tex_blobs:
                        continue
                    m_raw = ma.get_decompressed(me)
                    if m_raw != ga.get_decompressed(g_tex[me.name]):
                        tex_blobs[me.name] = m_raw

    name_to_id = {nm: f"tex_{i:04d}.bin" for i, nm in enumerate(sorted(tex_blobs))}
    manifest = {
        "version": PATCH_VERSION,
        "tex_count": len(tex_blobs),
        "arc_count": len(arc_map),
        "entries": name_to_id,
        "arcs": arc_map,
    }

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = out_zip.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_LZMA, compresslevel=6) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, separators=(",", ":")))
        for nm, tid in name_to_id.items():
            zf.writestr(f"tex/{tid}", tex_blobs[nm])
    tmp_zip.replace(out_zip)
    return manifest


def apply_payload(
    game_dir: Path,
    mod_root: Path,
    include_st: bool = False,
    progress_cb=None,
) -> dict:
    """Apply pre-compiled .tex payload + GMD JSON dictionaries onto read-only game/ dump (pure stdlib)."""
    game_root = game_dir.resolve()
    game_rom = game_root / "nativePS4" / "rom"
    mod_rom = mod_root.resolve() / "nativePS4" / "rom"
    payload_zip = mod_root / "tex_payload.zip"
    dict_ui = mod_root / "dictionary_id.json"
    dict_pl = mod_root / "pl_id.json"
    dict_st = mod_root / "st_id.json"

    def _emit(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    _emit(2, "Loading localization payload...")
    tex_by_name: dict[str, bytes] = {}
    arc_tex_map: dict[str, list[str]] = {}
    if payload_zip.is_file():
        with zipfile.ZipFile(payload_zip, "r") as zf:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            arc_tex_map = manifest.get("arcs", {})
            for ename, tid in manifest.get("entries", {}).items():
                tex_by_name[ename] = zf.read(f"tex/{tid}")

    # Build UI/game_common GMD patch map: arc_rel -> {gmd_path: [strings]}
    arc_gmd_map: dict[str, dict[str, list[str]]] = {}
    if dict_ui.is_file():
        d_ui = json.loads(dict_ui.read_text(encoding="utf-8"))
        for item in d_ui.get("gmds", d_ui.get("files", [])):
            gmd_path = item["gmd_path"]
            strings = []
            changed = False
            for row in item["strings"]:
                src = row["source"]
                tgt = row.get("target", "")
                if isinstance(tgt, str) and tgt.strip() and tgt != src:
                    strings.append(tgt)
                    changed = True
                else:
                    strings.append(src)
            if changed:
                for arc_rel in item.get("arcs", []):
                    norm_rel = arc_rel.replace("\\", "/")
                    if norm_rel.startswith("rom/"):
                        norm_rel = norm_rel[4:]
                    arc_gmd_map.setdefault(norm_rel, {})[gmd_path] = strings

    # Build pl/ body map
    pl_body_map: dict[str, str] = {}
    if dict_pl.is_file():
        d_pl = json.loads(dict_pl.read_text(encoding="utf-8"))
        for row in d_pl.get("items", []):
            src, tgt = row.get("source", ""), row.get("target", "")
            if src and tgt and tgt != src:
                pl_body_map[src] = tgt

    pl_rels: set[str] = set()
    if pl_body_map and (game_rom / "pl").is_dir():
        for p in sorted((game_rom / "pl").glob("pl[0-9][0-9][0-9]/pl[0-9][0-9][0-9].arc")):
            pl_rels.add(p.relative_to(game_rom).as_posix())

    target_rels = sorted(set(arc_tex_map.keys()) | set(arc_gmd_map.keys()) | pl_rels)
    total_core = max(1, len(target_rels))

    def _safe_dst(rel: str) -> Path:
        dst = mod_rom / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.parent.resolve().is_relative_to(game_root):
            raise RuntimeError(f"Refusing to write inside game/: {rel}")
        return dst

    def _patch_core_one(rel: str) -> int:
        src_arc = game_rom / rel
        if not src_arc.is_file():
            return 0
        arc = ArcV7.load(src_arc)
        changed = False

        # 1. UI/game_common GMD updates
        for gmd_path, new_strings in arc_gmd_map.get(rel, {}).items():
            entry = next((e for e in arc.entries if e.name == gmd_path and e.type_hash == GMD_TYPE_HASH), None)
            if not entry:
                continue
            gmd = GmdV2.parse(arc.get_decompressed(entry))
            if len(new_strings) == gmd.section_count:
                patched_strings = list(new_strings)
                # Align shifted msg_battle_prepare_jpn slots in battle_prepare.arc & pause.arc
                if gmd_path == r"ui\msg\msg_battle_prepare_jpn" and rel in ("ui/battle_prepare.arc", "ui/pause.arc"):
                    bp_slot_fixes = {
                        1: "Kembali",
                        11: "Ganti Panglima",
                        12: "Tutup",
                        13: "Ubah Tampilan",
                        14: "Pilih Panglima",
                        15: "Hentikan Suara",
                        16: "Tidak dapat diperkuat lagi",
                        17: "Putar Suara",
                        18: "Hentikan Suara",
                    }
                    for sidx, sval in bp_slot_fixes.items():
                        if sidx < len(patched_strings):
                            patched_strings[sidx] = sval
                gmd.strings = patched_strings
                arc.replace_entry_bytes(gmd_path, gmd.to_bytes(preserve_header_sec_sz=False), type_hash=GMD_TYPE_HASH)
                changed = True

        # 2. pl/ GMD updates
        if rel in pl_rels and pl_body_map:
            for e in list(arc.entries):
                if e.type_hash != GMD_TYPE_HASH:
                    continue
                gmd = GmdV2.parse(arc.get_decompressed(e))
                new_s = []
                g_chg = False
                for s in gmd.strings:
                    t = _translate_text_with_map(s, pl_body_map)
                    if t is not None and t != s:
                        new_s.append(t)
                        g_chg = True
                    else:
                        new_s.append(s)
                if g_chg:
                    gmd.strings = new_s
                    arc.replace_entry_bytes(e.name, gmd.to_bytes(preserve_header_sec_sz=False), type_hash=GMD_TYPE_HASH)
                    changed = True

        # 3. Pre-compiled TEX v157 payload updates
        for ename in arc_tex_map.get(rel, []):
            blob = tex_by_name.get(ename)
            if blob is not None and arc.replace_entry_bytes(ename, blob, type_hash=TEX_TYPE_HASH):
                changed = True

        if changed:
            dst = _safe_dst(rel)
            if dst.exists() or dst.is_symlink():
                dst.unlink()
            dst.write_bytes(arc.to_bytes())
            return 1
        return 0

    workers = min(8, os.cpu_count() or 4)
    patched_core = 0
    done = 0
    _emit(8, f"Patching UI, nameplates & character ARCs (0/{total_core})...")
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(_patch_core_one, target_rels):
            patched_core += res
            done += 1
            if done % 10 == 0 or done == total_core:
                pct = 8 + int(done / total_core * (40 if include_st else 82))
                _emit(pct, f"Patching UI, nameplates & character ARCs ({done}/{total_core})...")

    # Patch enemy army archives (rom/em/ar000..ar024/*.arc) with all 25 cp_name_army_000..024 blobs
    em_patched = 0
    if tex_by_name and (game_rom / "em").is_dir():
        em_arcs = []
        for ap in sorted((game_rom / "em").rglob("*.arc")):
            with open(ap, "rb") as f:
                hdr = f.read(8)
                if len(hdr) < 8 or hdr[:4] != b"ARC\x00":
                    continue
                _, cnt = struct.unpack_from("<HH", hdr, 4)
                toc = f.read(cnt * 80)
                for i in range(cnt):
                    th = struct.unpack_from("<I", toc, i * 80 + 64)[0]
                    if th == TEX_TYPE_HASH:
                        nm = toc[i * 80 : i * 80 + 64].split(b"\x00", 1)[0].decode("ascii", errors="ignore")
                        if nm in tex_by_name:
                            em_arcs.append(ap.relative_to(game_rom).as_posix())
                            break

        def _patch_em_one(rel: str) -> int:
            arc = ArcV7.load(game_rom / rel)
            arc_chg = False
            for e in list(arc.entries):
                if e.type_hash == TEX_TYPE_HASH and e.name in tex_by_name:
                    if arc.replace_entry_bytes(e.name, tex_by_name[e.name], type_hash=TEX_TYPE_HASH):
                        arc_chg = True
            if arc_chg:
                dst = _safe_dst(rel)
                if dst.exists() or dst.is_symlink():
                    dst.unlink()
                dst.write_bytes(arc.to_bytes())
                return 1
            return 0

        if em_arcs:
            with ThreadPoolExecutor(max_workers=workers) as ex:
                for res in ex.map(_patch_em_one, em_arcs):
                    em_patched += res
        _sync_vfs_recursive(game_rom / "em", mod_rom / "em")

    # Sync VFS hardlinks/junctions for ui and pl
    for sub in ("ui", "pl"):
        if (game_rom / sub).is_dir():
            _sync_vfs_recursive(game_rom / sub, mod_rom / sub)

    st_patched = 0
    if include_st and dict_st.is_file() and (game_rom / "st").is_dir():
        _emit(50, "Loading battle dialogue dictionary (st_id.json)...")
        d_st = json.loads(dict_st.read_text(encoding="utf-8"))
        st_body_map = {
            r["source"]: r["target"]
            for r in d_st.get("items", [])
            if r.get("source") and r.get("target") and r["target"] != r["source"]
        }
        st_arcs = []
        for ap in sorted((game_rom / "st").rglob("*.arc")):
            with open(ap, "rb") as f:
                hdr = f.read(8)
                if len(hdr) < 8 or hdr[:4] != b"ARC\x00":
                    continue
                _, cnt = struct.unpack_from("<HH", hdr, 4)
                toc = f.read(cnt * 80)
                has_match = False
                for i in range(cnt):
                    th = struct.unpack_from("<I", toc, i * 80 + 64)[0]
                    if th == GMD_TYPE_HASH:
                        has_match = True
                        break
                    if th == TEX_TYPE_HASH:
                        nm = toc[i * 80 : i * 80 + 64].split(b"\x00", 1)[0].decode("ascii", errors="ignore")
                        if nm in tex_by_name:
                            has_match = True
                            break
                if has_match:
                    st_arcs.append(ap.relative_to(game_rom).as_posix())

        def _patch_st_one(rel: str) -> int:
            arc = ArcV7.load(game_rom / rel)
            arc_chg = False
            for e in list(arc.entries):
                if e.type_hash == GMD_TYPE_HASH:
                    gmd = GmdV2.parse(arc.get_decompressed(e))
                    new_s = []
                    g_chg = False
                    for s in gmd.strings:
                        t = _translate_text_with_map(s, st_body_map)
                        if t is not None and t != s:
                            new_s.append(t)
                            g_chg = True
                        else:
                            new_s.append(s)
                    if g_chg:
                        gmd.strings = new_s
                        arc.replace_entry_bytes(e.name, gmd.to_bytes(preserve_header_sec_sz=False), type_hash=GMD_TYPE_HASH)
                        arc_chg = True
                elif e.type_hash == TEX_TYPE_HASH and e.name in tex_by_name:
                    if arc.replace_entry_bytes(e.name, tex_by_name[e.name], type_hash=TEX_TYPE_HASH):
                        arc_chg = True
            if arc_chg:
                dst = _safe_dst(rel)
                if dst.exists() or dst.is_symlink():
                    dst.unlink()
                dst.write_bytes(arc.to_bytes())
                return 1
            return 0

        tot_st = max(1, len(st_arcs))
        st_done = 0
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for res in ex.map(_patch_st_one, st_arcs):
                st_patched += res
                st_done += 1
                if st_done % 100 == 0 or st_done == tot_st:
                    pct = 52 + int(st_done / tot_st * 43)
                    _emit(pct, f"Building battle stage subtitles ({st_done}/{tot_st})...")
        _sync_vfs_recursive(game_rom / "st", mod_rom / "st")

    stamp = compute_payload_stamp(mod_root)
    stamp["st_built"] = bool(include_st and st_patched > 0) or bool(
        (mod_root / ".patch_stamp.json").is_file()
        and json.loads((mod_root / ".patch_stamp.json").read_text(encoding="utf-8")).get("st_built")
    )
    stamp["patched_arcs"] = patched_core
    stamp["st_patched_arcs"] = st_patched
    (mod_root / ".patch_stamp.json").write_text(json.dumps(stamp, indent=2), encoding="utf-8")
    _emit(100, "Indonesian localization ready.")
    return stamp


def cmd_export_payload(args) -> int:
    game_dir = Path(args.game_dir)
    mod_root = Path(args.mod_root)
    out_zip = Path(args.out)
    manifest = export_payload(game_dir, mod_root, out_zip)
    sz_mb = out_zip.stat().st_size / (1024 * 1024)
    print(f"[PASS] export-payload -> {out_zip} ({manifest['tex_count']} unique TEX across {manifest['arc_count']} ARCs, {sz_mb:.2f} MB)")
    return 0


def cmd_apply_payload(args) -> int:
    import time
    t0 = time.perf_counter()

    def _p(pct, msg):
        print(f"  [{pct:3d}%] {msg}", flush=True)

    stamp = apply_payload(Path(args.game_dir), Path(args.mod_root), include_st=args.include_st, progress_cb=_p)
    dt = time.perf_counter() - t0
    print(f"[PASS] apply-payload done in {dt:.2f}s (core_arcs={stamp['patched_arcs']}, st_arcs={stamp['st_patched_arcs']})")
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

    p_ep = sub.add_parser("export-payload")
    p_ep.add_argument("--game-dir", default=str(ROOT / "game" / "CUSA01159"))
    p_ep.add_argument("--mod-root", default=str(ROOT / "mods" / "lang_id"))
    p_ep.add_argument("--out", default=str(ROOT / "mods" / "lang_id" / "tex_payload.zip"))
    p_ep.set_defaults(func=cmd_export_payload)

    p_ap = sub.add_parser("apply-payload")
    p_ap.add_argument("--game-dir", default=str(ROOT / "game" / "CUSA01159"))
    p_ap.add_argument("--mod-root", default=str(ROOT / "mods" / "lang_id"))
    p_ap.add_argument("--include-st", action="store_true")
    p_ap.set_defaults(func=cmd_apply_payload)

    args = p.parse_args()
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
