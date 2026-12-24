# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""Generate 1:1 HD rounded-square obsidian badge icon (basara4.png & 7-layer basara4.ico)."""
import io
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SRC_BG = ROOT / "assets" / "launcherbg.jpg"
OUT_PNG = ROOT / "basara4.png"
OUT_ICO = ROOT / "basara4.ico"

SIZES = [256, 128, 64, 48, 32, 24, 16]


def build_master_icon() -> Image.Image:
    bg = Image.open(SRC_BG).convert("RGB")
    # Exact 1:1 square crop around Date Masamune's face & crescent helmet (no stretch/squish)
    crop = bg.crop((1430, 0, 2330, 900))
    crop = ImageEnhance.Contrast(crop).enhance(1.12)
    crop = ImageEnhance.Color(crop).enhance(1.15)
    crop = ImageEnhance.Sharpness(crop).enhance(1.18)

    # Render master at 2048x2048 (2x supersampling) -> downsample to 1024x1024
    work_sz = 2048
    pad = int(work_sz * 0.05)  # ~5% margin per side => badge fills ~90% of canvas
    badge_sz = work_sz - pad * 2
    radius = int(badge_sz * 0.22)

    canvas = Image.new("RGBA", (work_sz, work_sz), (0, 0, 0, 0))

    # Obsidian base rounded-square plate
    mask = Image.new("L", (badge_sz, badge_sz), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, badge_sz - 1, badge_sz - 1), radius=radius, fill=255
    )

    obsidian = Image.new("RGBA", (badge_sz, badge_sz), (7, 13, 28, 255))
    portrait = crop.resize((badge_sz, badge_sz), Image.Resampling.LANCZOS).convert("RGBA")
    obsidian.alpha_composite(portrait)

    # Subtle bottom/edge vignette for strong contrast against metallic rims
    vig = Image.new("RGBA", (badge_sz, badge_sz), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    vd.rounded_rectangle((0, 0, badge_sz - 1, badge_sz - 1), radius=radius, outline=(7, 13, 28, 175), width=44)
    vig = vig.filter(ImageFilter.GaussianBlur(26))
    obsidian.alpha_composite(vig)

    badge = Image.new("RGBA", (badge_sz, badge_sz), (0, 0, 0, 0))
    badge.paste(obsidian, (0, 0), mask)
    canvas.alpha_composite(badge, (pad, pad))

    # Double metallic rim: outer Gold hairline + inner Samurai Red accent rim
    dr = ImageDraw.Draw(canvas)
    dr.rounded_rectangle(
        (pad + 6, pad + 6, pad + badge_sz - 7, pad + badge_sz - 7),
        radius=radius - 6,
        outline=(232, 190, 90, 255),
        width=18,
    )
    dr.rounded_rectangle(
        (pad + 26, pad + 26, pad + badge_sz - 27, pad + badge_sz - 27),
        radius=radius - 26,
        outline=(214, 40, 40, 235),
        width=14,
    )

    return canvas.resize((1024, 1024), Image.Resampling.LANCZOS)


def encode_bmp_dib_32(im: Image.Image) -> bytes:
    """Encode an RGBA Image as 32-bit BGRA ICO DIB + empty AND mask."""
    w, h = im.size
    rgba = im.convert("RGBA")
    px = rgba.tobytes("raw", "BGRA")
    # Flip vertically for BMP bottom-up row order
    stride = w * 4
    rows = [px[y * stride:(y + 1) * stride] for y in range(h - 1, -1, -1)]
    xor_data = b"".join(rows)
    and_stride = ((w + 31) // 32) * 4
    and_data = b"\x00" * (and_stride * h)
    # BITMAPINFOHEADER with biHeight = 2*h per ICO spec
    bih = struct.pack("<IIIHHIIIIII", 40, w, h * 2, 1, 32, 0, len(xor_data) + len(and_data), 0, 0, 0, 0)
    return bih + xor_data + and_data


def write_multi_ico(master: Image.Image, out_ico: Path) -> None:
    entries: list[tuple[int, bytes]] = []
    for sz in SIZES:
        layer = master.resize((sz, sz), Image.Resampling.LANCZOS)
        if sz in (16, 24, 32):
            layer = layer.filter(ImageFilter.UnsharpMask(radius=0.8, percent=120, threshold=2))
        if sz == 256:
            buf = io.BytesIO()
            layer.save(buf, format="PNG", optimize=True)
            data = buf.getvalue()
        else:
            data = encode_bmp_dib_32(layer)
        entries.append((sz, data))

    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    dir_bytes = bytearray()
    payload = bytearray()
    for sz, data in entries:
        b_sz = 0 if sz >= 256 else sz
        dir_bytes += struct.pack("<BBBBHHII", b_sz, b_sz, 0, 0, 1, 32, len(data), offset)
        payload += data
        offset += len(data)
    out_ico.write_bytes(header + bytes(dir_bytes) + bytes(payload))


def verify_ico(ico_path: Path) -> None:
    raw = ico_path.read_bytes()
    res, typ, count = struct.unpack("<HHH", raw[:6])
    assert res == 0 and typ == 1 and count == len(SIZES), f"Bad ICO header: {res}, {typ}, {count}"
    found = []
    for i in range(count):
        off = 6 + i * 16
        w, h, _, _, _, bpp, size, data_off = struct.unpack("<BBBBHHII", raw[off:off + 16])
        rw = 256 if w == 0 else w
        rh = 256 if h == 0 else h
        assert rw == rh, f"Non-square icon layer: {rw}x{rh}"
        is_png = raw[data_off:data_off + 8] == b"\x89PNG\r\n\x1a\n"
        found.append((rw, bpp, size, is_png))
    print(f"[PASS] {ico_path.name}: {count} layers verified -> {found}")


def main() -> None:
    master = build_master_icon()
    png_512 = master.resize((512, 512), Image.Resampling.LANCZOS)
    png_512.save(OUT_PNG, format="PNG", optimize=True)
    write_multi_ico(master, OUT_ICO)
    verify_ico(OUT_ICO)

    # Check opaque fill ratio on 512x512 master
    alpha = png_512.split()[3]
    nonzero = sum(1 for a in alpha.getdata() if a > 20)
    fill_pct = nonzero / (512 * 512) * 100.0
    print(f"[PASS] {OUT_PNG.name}: {png_512.size} RGBA, opaque_fill={fill_pct:.1f}%")

    import shutil

    for sync_dir in (ROOT / "launcher", ROOT / "_internal"):
        if sync_dir.is_dir():
            shutil.copy2(OUT_PNG, sync_dir / "basara4.png")
            shutil.copy2(OUT_ICO, sync_dir / "basara4.ico")
            print(f"[PASS] Synced basara4.png & basara4.ico -> {sync_dir.name}/")

    # Save small preview strip for visual verification
    prev_dir = ROOT / "scratch" / "icon_plan"
    prev_dir.mkdir(parents=True, exist_ok=True)
    strip = Image.new("RGB", (600, 320), (30, 34, 42))
    dark_row_y = 20
    light_bg = Image.new("RGB", (600, 150), (236, 240, 246))
    strip.paste(light_bg, (0, 170))
    x = 24
    for sz in [256, 64, 48, 32, 24, 16]:
        im = master.resize((sz, sz), Image.Resampling.LANCZOS)
        if sz in (16, 24, 32):
            im = im.filter(ImageFilter.UnsharpMask(radius=0.8, percent=120, threshold=2))
        strip.paste(im, (x, dark_row_y + (130 - sz) // 2 if sz < 130 else 10), im)
        if sz <= 128:
            strip.paste(im, (x, 170 + (140 - sz) // 2), im)
        else:
            im128 = master.resize((128, 128), Image.Resampling.LANCZOS)
            strip.paste(im128, (x, 170 + 10), im128)
        x += max(sz, 36) + 20
    strip.save(prev_dir / "icon_strip.jpg", quality=85)


if __name__ == "__main__":
    main()
