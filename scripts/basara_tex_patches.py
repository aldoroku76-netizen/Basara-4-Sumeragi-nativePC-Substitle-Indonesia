# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""Atlas and character nameplate patch definitions for Basara 4 Sumeragi PS4 UI textures."""
import numpy as np
from PIL import Image, ImageDraw

from basara_tex_tool import (
    CHARACTER_NAMES,
    FONT_SANS,
    FONT_SERIF,
    patch_box,
    record_audit_rect,
    render_fitted_label,
)


# 17 faction officer drama nameplates (ui\tex\jpn\id_name\id_name_1XX_ID_HQ_ps4)
# Mapped from exact visual inspection of game/CUSA01159/nativePS4/rom/ui/pl/pl*/pl*.arc
OFFICER_NAMES: dict[int, list[str]] = {
    100: ["Perwira Date", "Prajurit Date", "Veteran Date"],
    103: ["Prajurit Tokugawa"],
    104: ["Perwira Saika", "Prajurit Saika"],
    105: ["Prajurit Kuroda"],
    107: ["Perwira Kono", "Himiko"],
    109: ["Prajurit Chosokabe", "Pengawal Aniki"],
    110: ["Perwira Shimazu"],
    111: ["Perwira Oda", "Prajurit Oda"],
    112: ["Perwira Mori", "Prajurit Mori"],
    114: ["Perwira Mogami"],
    115: ["Prajurit Otomo"],
    117: ["Perwira Azai"],
    118: ["Perwira Toyotomi", "Prajurit Toyotomi"],
    119: ["Perwira Ronin", "Prajurit Ronin"],
    120: ["Prajurit Amago"],
    121: ["Pasukan Nadeshiko"],
    122: ["Perwira Ashikaga"],
}

# All 40 playable character HUD skill textures (waza_000..041, uniform 9-row 512x512)
# Official Japanese Romaji skill names + concise Indonesian battle motto on row 3.
def _load_waza_names() -> dict[int, list[str]]:
    import json
    from pathlib import Path
    p = Path(__file__).resolve().parent / "waza_names_40.json"
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {int(k): v for k, v in raw.items()}


WAZA_NAMES: dict[int, list[str]] = _load_waza_names()


def _load_army_names() -> dict[int, dict[str, str]]:
    import json
    from pathlib import Path
    p = Path(__file__).resolve().parent / "cp_name_army_25.json"
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {int(k): v for k, v in raw.items()}


ARMY_NAMES: dict[int, dict[str, str]] = _load_army_names()


def _load_han_names() -> dict[int, dict[str, str]]:
    import json
    from pathlib import Path
    p = Path(__file__).resolve().parent / "cp_name_han_3.json"
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {int(k): v for k, v in raw.items()}


HAN_NAMES: dict[int, dict[str, str]] = _load_han_names()


def _clear_full(im: Image.Image) -> Image.Image:
    return Image.new("RGBA", im.size, (0, 0, 0, 0))


def _clear_rects(im: Image.Image, rects: list[tuple[int, int, int, int]]) -> Image.Image:
    arr = np.array(im)
    for x0, y0, x1, y1 in rects:
        arr[max(0, y0):min(im.height, y1), max(0, x0):min(im.width, x1)] = 0
    return Image.fromarray(arr, "RGBA")


def _fill_plate_patch(
    im: Image.Image,
    box: tuple[int, int, int, int],
    plate_sample_xy: tuple[int, int],
    text: str,
    dark_plate: bool = False,
    exact_sample: bool = False,
    solid_rgba: tuple[int, int, int, int] | None = None,
    **kwargs,
) -> Image.Image:
    """Fill inside a solid/textured badge preserving its colored plate, then draw crisp text."""
    x0, y0, x1, y1 = box
    arr = np.array(im)
    if solid_rgba is not None:
        bg_px = np.array(solid_rgba, dtype=np.uint8)
    elif exact_sample:
        sx, sy = plate_sample_xy
        bg_px = arr[sy, sx].copy()
    else:
        region = arr[y0:y1, x0:x1]
        lum = region[:, :, 0].astype(np.int16) + region[:, :, 1] + region[:, :, 2]
        a = region[:, :, 3]
        if dark_plate:
            cand = region[(a > 180) & (lum >= 60) & (lum <= 340)]
        else:
            cand = region[(a > 200) & (lum >= 140) & (lum <= 580)]
        if len(cand) > 0:
            bg_px = np.median(cand, axis=0).astype(np.uint8)
        else:
            sx, sy = plate_sample_xy
            bg_px = arr[sy, sx].copy()
    arr[y0:y1, x0:x1] = bg_px
    out = Image.fromarray(arr, "RGBA")
    lbl = render_fitted_label(text, x1 - x0, y1 - y0, **kwargs)
    record_audit_rect(box, text, None, is_plate=True)
    out.alpha_composite(lbl, (x0, y0))
    return out


def _sample_accent_color(im: Image.Image, max_x: int = 240) -> tuple[int, int, int, int]:
    """Sample saturated accent color from initial kanji strokes (e.g. id_name)."""
    arr = np.array(im)
    sub = arr[:, :min(max_x, im.width)]
    a = sub[:, :, 3]
    r = sub[:, :, 0].astype(np.int16)
    g = sub[:, :, 1].astype(np.int16)
    b = sub[:, :, 2].astype(np.int16)
    chroma = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    mask = (a > 120) & (chroma > 35)
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return (255, 224, 128, 255)
    idx = int(np.argmax(chroma[ys, xs]))
    c = sub[ys[idx], xs[idx]]
    return (int(c[0]), int(c[1]), int(c[2]), 255)


def build_cp_name_pl(orig: Image.Image, cid: int) -> Image.Image:
    """Horizontal nameplate centered at cx=153 inside x=[0..320] (Game UV crop).

    Tightened to x=[66..240] (width=174) so long names never clip or touch the weapon rank
    icon on the right in battle speaker / preparation plates.
    """
    out = _clear_full(orig)
    names = CHARACTER_NAMES[cid]
    row_boxes = [
        (66, 8, 240, 56),
        (66, 64, 240, 120),
        (66, 126, 240, 184),
    ]
    for idx, name in enumerate(names[: len(row_boxes)]):
        patch_box(
            out,
            row_boxes[idx],
            name,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.10,
            drop_shadow=True,
            shadow_offset=(1, 2),
            shadow_blur=1.5,
            vertical=False,
            align="center",
            pad=4,
        )
    return out


_GRID_320_BOXES = (
    (66, 8, 254, 56),    # col 0 (x=0..320, cx=160)
    (386, 8, 574, 56),   # col 1 (x=320..640, cx=480)
    (696, 8, 904, 56),   # col 2 (x=640..960, cx=800)
)


def _draw_320_grid(orig: Image.Image, cells: dict[str, str]) -> Image.Image:
    out = _clear_full(orig)
    for rc_key, label in cells.items():
        r_s, c_s = rc_key.split(",")
        r, c = int(r_s), int(c_s)
        bx0, by0, bx1, by1 = _GRID_320_BOXES[c]
        box = (bx0, r * 64 + by0, bx1, r * 64 + by1)
        patch_box(
            out,
            box,
            label,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            align="center",
            pad=4,
        )
    return out


def build_cp_name_army(orig: Image.Image, aid: int) -> Image.Image:
    """TRUE 3x8 (320x64) grid of enemy/ally faction officers & generals (cp_name_army_000..024)."""
    return _draw_320_grid(orig, ARMY_NAMES.get(aid, {}))


def build_cp_name_han(orig: Image.Image, hid: int) -> Image.Image:
    """TRUE 3x8 (320x64) grid of generic unit/squad captains & formations (cp_name_han_000..002)."""
    return _draw_320_grid(orig, HAN_NAMES.get(hid, {}))


def build_charasele_01(orig: Image.Image, cid: int) -> Image.Image:
    """Large vertical calligraphy name shown beside character portrait on Character Select."""
    out = _clear_full(orig)
    name = CHARACTER_NAMES[cid][0].upper()
    patch_box(
        out,
        (38, 10, 218, 630),
        name,
        font_path=FONT_SERIF,
        fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        glow_color=(255, 220, 150, 165),
        glow_radius=3.0,
        vertical=True,
        pad=6,
    )
    return out


def build_sr_name_pl(orig: Image.Image, cid: int) -> Image.Image:
    """Vertical 1P calligraphy nameplate on Result screen (sr_name_pl_NNN in plNNN_rt.arc).

    Clamped to y=[12..394] (inside original Kanji bright-ink bounds x=16..113, y=8..401)
    so long Latin names never extend downward into the black stage calligraphy.
    """
    out = _clear_full(orig)
    patch_box(
        out,
        (16, 12, min(112, orig.width - 16), min(394, orig.height - 118)),
        CHARACTER_NAMES[cid][0],
        font_path=FONT_SERIF,
        fill=(245, 246, 250, 255),
        stroke_fill=(10, 14, 28, 255),
        stroke_ratio=0.11,
        vertical=True,
        pad=6,
    )
    return out


def build_id_name_officer(orig: Image.Image, cid: int) -> Image.Image:
    """NPC/faction officer drama speaker nameplates (id_name_1XX_ID_HQ_ps4, 512px per cell)."""
    out = _clear_full(orig)
    accent = _sample_accent_color(orig)
    names = OFFICER_NAMES[cid]
    cells = orig.width // 512
    for i in range(min(cells, len(names))):
        cx0 = i * 512
        patch_box(
            out,
            (cx0 + 32, 32, cx0 + 480, 224),
            names[i],
            font_path=FONT_SERIF,
            fill=(245, 245, 248, 255),
            accent_first=accent,
            stroke_fill=(10, 12, 18, 255),
            stroke_ratio=0.09,
            vertical=False,
            align="center",
            pad=6,
        )
    return out


def _paint_soft_motto_strip(canvas: Image.Image, box: tuple[int, int, int, int], text: str) -> None:
    """Paint a soft feathered dark translucent strip (matching original waza motto glow) + crisp text."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    # Clear box to transparent first
    arr = np.array(canvas)
    arr[y0:y1, x0:x1] = 0
    canvas.paste(Image.fromarray(arr, "RGBA"))
    # Create feathered vertical alpha gradient matching original motto ribbon (zero harsh black box)
    y_norm = np.linspace(-1.0, 1.0, bh, dtype=np.float32)[:, None]
    v_alpha = np.clip(1.0 - (y_norm ** 2), 0.0, 1.0) ** 0.7
    x_norm = np.linspace(-1.0, 1.0, bw, dtype=np.float32)[None, :]
    h_alpha = np.clip(1.0 - np.maximum(0.0, np.abs(x_norm) - 0.78) / 0.22, 0.0, 1.0)
    mask = (v_alpha * h_alpha * 195.0).astype(np.uint8)
    strip = np.zeros((bh, bw, 4), dtype=np.uint8)
    strip[:, :, 3] = mask
    canvas.alpha_composite(Image.fromarray(strip, "RGBA"), (x0, y0))
    lbl = render_fitted_label(
        text, bw, bh,
        font_path=FONT_SERIF, fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10,
        align="center", pad=4,
    )
    record_audit_rect(box, text, None, is_plate=True)
    canvas.alpha_composite(lbl, (x0, y0))


def build_waza(orig: Image.Image, cid: int) -> Image.Image:
    """Uniform 9-row (512x512) HUD battle skill list texture (waza_000..041)."""
    names = WAZA_NAMES[cid]
    if cid == 0:
        # Preserve original crisp English skill rows on Date Masamune; replace only row 3 motto
        out = orig.copy()
        _paint_soft_motto_strip(out, (4, 172, 508, 220), names[3])
        return out
    out = _clear_full(orig)
    row_ranges = [
        (4, 52), (60, 108), (116, 164),
        (172, 220),
        (228, 276), (284, 332), (340, 388), (396, 444), (452, 500),
    ]
    for idx, (y0, y1) in enumerate(row_ranges):
        if idx >= len(names):
            break
        if idx == 3:
            _paint_soft_motto_strip(out, (4, y0, 508, y1), names[idx])
        else:
            patch_box(
                out, (12, y0, 496, y1), names[idx],
                font_path=FONT_SERIF, fill=(238, 240, 246, 255),
                stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10,
                vertical=False, align="left", pad=4,
            )
    return out


def build_gallery_name_pl(orig: Image.Image, cid: int) -> Image.Image:
    out = _clear_full(orig)
    patch_box(
        out,
        (36, 24, 476, 104),
        CHARACTER_NAMES[cid][0],
        font_path=FONT_SERIF,
        fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        vertical=False,
        align="center",
        pad=4,
    )
    return out


def build_coins_name(orig: Image.Image, cid: int) -> Image.Image:
    """Left-aligned Prize Exchange character nameplate inside x=[8..360]."""
    out = _clear_full(orig)
    patch_box(
        out,
        (8, 12, 360, 86),
        CHARACTER_NAMES[cid][0],
        font_path=FONT_SERIF,
        fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        vertical=False,
        align="left",
        pad=3,
    )
    return out


def build_id_name(orig: Image.Image, cid: int) -> Image.Image:
    """Drama/Result speaker nameplate (id_name_NNN, 512x256).

    Positioned in the upper band y=[18..158] so long Latin names (e.g. Date Masamune)
    keep generous vertical clearance above the first line of result/drama dialogue.
    """
    out = _clear_full(orig)
    accent = _sample_accent_color(orig)
    names = CHARACTER_NAMES[cid]
    patch_box(
        out,
        (32, 18, 480, 158),
        names[0],
        font_path=FONT_SERIF,
        fill=(245, 245, 248, 255),
        accent_first=accent,
        stroke_fill=(10, 12, 18, 255),
        stroke_ratio=0.09,
        vertical=False,
        align="center",
        pad=6,
    )
    if orig.width >= 1024 and len(names) >= 3:
        patch_box(
            out,
            (544, 18, 992, 158),
            names[2],
            font_path=FONT_SERIF,
            fill=(245, 245, 248, 255),
            accent_first=accent,
            stroke_fill=(10, 12, 18, 255),
            stroke_ratio=0.09,
            vertical=False,
            align="center",
            pad=6,
        )
    return out


def build_nenpyo_name_pl(orig: Image.Image, cid: int) -> Image.Image:
    """Preserve dark plaque plate (alpha ~238), clear text area to dark plaque tone."""
    out = orig.copy()
    arr = np.array(out)
    arr[20:492, 20:108] = np.array([10, 12, 12, int(arr[2, 2, 3])], dtype=np.uint8)
    out = Image.fromarray(arr, "RGBA")
    lbl = render_fitted_label(
        CHARACTER_NAMES[cid][0],
        84,
        464,
        font_path=FONT_SERIF,
        fill=(245, 245, 248, 255),
        stroke_fill=(6, 8, 10, 255),
        stroke_ratio=0.08,
        vertical=True,
        pad=4,
    )
    out.alpha_composite(lbl, (22, 24))
    return out


# ---- Step 3 Priority Core UI Atlas Builders ----

def build_title_000(orig: Image.Image) -> Image.Image:
    """Title Screen start prompt: 'Timotius - Tekan Start - Timotius' (2x SSAA, strict 1:1 ratio)."""
    from PIL import Image, ImageDraw, ImageFont

    out = _clear_rects(orig, [(4, 770, 764, 862)])
    x0, y0, x1, y1 = 16, 776, 752, 856
    bw, bh = x1 - x0, y1 - y0
    ss = 2
    sbw, sbh = bw * ss, bh * ss
    pad_x = 14 * ss
    max_w = sbw - pad_x * 2

    left_txt = "Timotius - "
    mid_txt = "Tekan Start"
    right_txt = " - Timotius"

    tmp = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    best_sz = 18 * ss
    for sz in range(44 * ss, 15 * ss, -2):
        f_mid = ImageFont.truetype(str(FONT_SERIF), sz)
        f_side = ImageFont.truetype(str(FONT_SERIF), max(12 * ss, int(round(sz * 0.85))))
        w_tot = (
            td.textlength(left_txt, font=f_side)
            + td.textlength(mid_txt, font=f_mid)
            + td.textlength(right_txt, font=f_side)
        )
        bb_mid = td.textbbox((0, 0), mid_txt, font=f_mid, stroke_width=2 * ss)
        if w_tot + 8 * ss <= max_w and (bb_mid[3] - bb_mid[1]) + 10 * ss <= sbh:
            best_sz = sz
            break

    f_mid = ImageFont.truetype(str(FONT_SERIF), best_sz)
    f_side = ImageFont.truetype(str(FONT_SERIF), max(12 * ss, int(round(best_sz * 0.85))))
    w_l = td.textlength(left_txt, font=f_side)
    w_m = td.textlength(mid_txt, font=f_mid)
    w_r = td.textlength(right_txt, font=f_side)
    w_tot = w_l + w_m + w_r

    canvas = Image.new("RGBA", (sbw, sbh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    bb_m = draw.textbbox((0, 0), mid_txt, font=f_mid, stroke_width=2 * ss)
    bb_s = draw.textbbox((0, 0), left_txt, font=f_side, stroke_width=2 * ss)
    mid_h = bb_m[3] - bb_m[1]
    side_h = bb_s[3] - bb_s[1]

    cx = (sbw - w_tot) / 2.0
    ym = (sbh - mid_h) / 2.0 - bb_m[1]
    ys = (sbh - side_h) / 2.0 - bb_s[1]

    gold_soft = (234, 217, 168, 255)
    dark_stroke = (10, 12, 18, 255)
    draw.text((cx, ys), left_txt, font=f_side, fill=gold_soft, stroke_width=2 * ss, stroke_fill=dark_stroke)
    draw.text((cx + w_l, ym), mid_txt, font=f_mid, fill=(255, 255, 255, 255), stroke_width=2 * ss, stroke_fill=dark_stroke)
    draw.text((cx + w_l + w_m, ys), right_txt, font=f_side, fill=gold_soft, stroke_width=2 * ss, stroke_fill=dark_stroke)

    canvas = canvas.resize((bw, bh), Image.Resampling.LANCZOS)
    record_audit_rect((x0, y0, x1, y1), "Timotius - Tekan Start - Timotius", None, is_plate=True)
    out.alpha_composite(canvas, (x0, y0))
    return out


def build_title_003(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(192, 0, 1024, 1024)])
    descs = [
        ((960, 4, 1022, 926), "Jadilah pahlawan Sengoku dan ciptakan era dengan tekadmu."),
        ((896, 4, 958, 926), "Pilih panglima serta medan tempur secara bebas."),
        ((832, 4, 894, 860), "Nikmati profil panglima, video, dan musik game."),
        ((768, 4, 830, 946), "Atur kontroler serta berbagai pengaturan game."),
        ((704, 4, 766, 720), "Baca panduan elektronik resmi game ini."),
        ((640, 4, 702, 910), "Beli atau kelola konten unduhan (DLC)."),
        ((576, 4, 638, 600), "Lihat profil panglima dan koleksi suara."),
        ((512, 4, 574, 940), "Lihat kronik sejarah panglima yang telah tamat."),
        ((448, 4, 510, 760), "Tonton ulang seluruh video di dalam game."),
        ((384, 4, 446, 740), "Putar seluruh lagu dan musik di dalam game."),
        ((320, 4, 382, 600), "Periksa catatan rekor pertempuran Anda."),
        ((256, 4, 318, 760), "Lihat daftar senjata, inskripsi, dan koleksi."),
        ((192, 4, 254, 780), "Periksa Buku Bingo Buronan."),
    ]
    for box, txt in descs:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(255, 255, 255, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.08,
            vertical=True,
            pad=4,
        )
    return out


def build_charasele_00_01(orig: Image.Image) -> Image.Image:
    # Clear strictly around all text regions, preserving pill (0..186,0..64), "NEW" (380..512,0..64),
    # curved arrow (179..220,188..248), silver bar (222..442,190..280), checkbox (446..512,190..260),
    # and bottom underline (272..512,450..462)
    out = _clear_rects(orig, [
        (190, 0, 380, 62),
        (0, 64, 512, 188),
        (0, 188, 178, 304),
        (178, 224, 222, 304),
        (0, 286, 512, 450),
        (0, 450, 272, 512),
        (272, 462, 512, 512),
    ])
    items = [
        ((192, 2, 288, 60), "Normal", (245, 245, 248, 255)),
        ((292, 2, 376, 60), "Ten", (245, 245, 248, 255)),
        ((2, 66, 126, 124), "Sulit", (245, 245, 248, 255)),
        ((132, 66, 248, 124), "Ekstrem", (245, 245, 248, 255)),
        ((250, 66, 380, 124), "Basara", (245, 245, 248, 255)),
        ((384, 66, 510, 124), "Pilih", (255, 255, 255, 255)),
        ((2, 130, 218, 186), "Mulai Baru", (255, 255, 255, 255)),
        ((220, 130, 366, 186), "Kesulitan", (255, 255, 255, 255)),
        ((368, 130, 510, 186), "Rute", (255, 255, 255, 255)),
        ((2, 190, 176, 246), "Lanjutkan", (255, 255, 255, 255)),
        ((2, 250, 114, 304), "Normal", (245, 245, 248, 255)),
        ((118, 250, 222, 304), "Ekstrem", (245, 245, 248, 255)),
        ((2, 304, 238, 346), "Pilih Rute", (255, 255, 255, 255)),
        ((322, 304, 444, 348), "Sulit", (245, 245, 248, 255)),
        ((448, 304, 510, 348), "Ten", (245, 245, 248, 255)),
        ((2, 362, 254, 408), "Rute Drama", (255, 255, 255, 255)),
        ((322, 356, 510, 402), "Basara", (245, 245, 248, 255)),
        ((2, 412, 254, 458), "Rute Anime", (255, 255, 255, 255)),
        ((326, 404, 510, 450), "Pilih Panglima", (255, 255, 255, 255)),
        ((4, 464, 114, 510), "Ya", (255, 255, 255, 255)),
        ((116, 464, 260, 510), "Tidak", (255, 255, 255, 255)),
        ((290, 464, 510, 510), "Pilih 2P", (255, 255, 255, 255)),
    ]
    for box, txt, col in items:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=col,
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=3,
        )
    return out


def build_charasele_00_04(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(0, 0, 636, 316), (636, 0, 1024, 116)])
    patch_box(
        out,
        (2, 4, 626, 134),
        "2P GABUNG!",
        font_path=FONT_SERIF,
        fill=(255, 245, 245, 255),
        stroke_fill=(12, 8, 10, 255),
        stroke_ratio=0.07,
        glow_color=(255, 160, 160, 190),
        glow_radius=3.5,
        vertical=False,
        pad=6,
    )
    patch_box(
        out,
        (2, 172, 616, 310),
        "2P KELUAR",
        font_path=FONT_SERIF,
        fill=(255, 252, 240, 255),
        stroke_fill=(12, 10, 8, 255),
        stroke_ratio=0.07,
        glow_color=(255, 215, 140, 190),
        glow_radius=3.5,
        vertical=False,
        pad=6,
    )
    patch_box(
        out,
        (642, 4, 1020, 50),
        "Rute Sengoku Creation",
        font_path=FONT_SERIF,
        fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        vertical=False,
        pad=3,
    )
    patch_box(
        out,
        (642, 68, 1020, 112),
        "Rute Tersedia",
        font_path=FONT_SERIF,
        fill=(220, 224, 232, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        vertical=False,
        pad=3,
    )
    return out


def build_pause_000(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [
        (0, 0, 1024, 570),
        (0, 570, 932, 632),
        (0, 634, 190, 694),
        (450, 634, 554, 694),
        (946, 580, 992, 622),
        (952, 642, 1016, 694),
        (8, 786, 74, 856),
        (86, 786, 152, 856),
    ])
    gold_glow = (255, 200, 75, 210)
    rows_pair = [
        ((0, 0, 242, 76), (0, 96, 242, 166), "Daftar Skill"),
        ((246, 0, 540, 76), (246, 96, 540, 166), "Panduan"),
        ((548, 0, 980, 76), (548, 96, 980, 166), "Kontrol"),
        ((0, 184, 296, 272), (0, 284, 296, 358), "Pengaturan"),
        ((300, 184, 530, 272), (300, 284, 530, 358), "Ulangi"),
        ((536, 184, 968, 272), (536, 284, 968, 358), "Pintasan"),
        ((0, 380, 404, 466), (0, 480, 404, 554), "Ke Menu Utama"),
        ((408, 380, 980, 466), (408, 480, 980, 554), "Ke Pilih Stage"),
    ]
    for glow_box, norm_box, txt in rows_pair:
        patch_box(
            out,
            glow_box,
            txt,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(12, 10, 8, 255),
            stroke_ratio=0.08,
            glow_color=gold_glow,
            glow_radius=4.0,
            vertical=False,
            pad=4,
        )
        patch_box(
            out,
            norm_box,
            txt,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=4,
        )
    sub_items = [
        ((4, 574, 186, 624), "Hadiah"),
        ((190, 574, 376, 624), "Perolehan"),
        ((380, 574, 564, 624), "Syarat Menang"),
        ((568, 574, 926, 624), "Bingo Buronan"),
        ((4, 638, 186, 690), "Kartu Game"),
        ((456, 638, 548, 690), "Off"),
        ((948, 582, 990, 620), "x"),
        ((954, 644, 1014, 692), "Poin"),
        ((10, 790, 72, 847), "Mng"),
        ((88, 790, 150, 847), "Klh"),
    ]
    for box, txt in sub_items:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=3,
        )
    return out


def build_common_002(orig: Image.Image) -> Image.Image:
    out = _clear_full(orig)
    patch_box(
        out,
        (12, 18, 244, 110),
        "TAHAN",
        font_path=FONT_SANS,
        fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        vertical=False,
        pad=4,
    )
    return out


def build_common_004(orig: Image.Image) -> Image.Image:
    out = _clear_full(orig)
    ranks = [
        ((0, 0, 308, 64), "Shogun", (255, 232, 130, 255)),
        ((0, 64, 308, 128), "Daimyo", (235, 235, 238, 255)),
        ((0, 148, 308, 240), "Samurai", (235, 235, 238, 255)),
        ((312, 0, 512, 64), "Kapten", (235, 235, 238, 255)),
        ((312, 64, 512, 128), "Ashigaru", (235, 235, 238, 255)),
        ((312, 148, 512, 240), "Ronin", (235, 235, 238, 255)),
    ]
    for (x0, y0, x1, y1), txt, col in ranks:
        # Inset 4px so tall caps (S/D/A) and the left edge of Ashigaru never touch the UV border
        patch_box(
            out,
            (x0 + 4, y0 + 4, x1 - 4, y1 - 4),
            txt,
            font_path=FONT_SERIF,
            fill=col,
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=6,
        )
    return out


def build_common_021(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(0, 0, 512, 124)])
    for box, txt, col in [
        ((52, 4, 212, 60), "Ya", (255, 255, 255, 255)),
        ((52, 64, 212, 120), "Tidak", (255, 255, 255, 255)),
        ((308, 4, 468, 60), "Ya", (220, 224, 230, 255)),
        ((308, 64, 468, 120), "Tidak", (220, 224, 230, 255)),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=col,
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=3,
        )
    return out


def build_common_026(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(0, 48, 121, 176)])
    for box, txt in [
        ((4, 56, 118, 90), "HP"),
        ((4, 92, 118, 126), "Serangan"),
        ((4, 128, 118, 164), "Pertahanan"),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(235, 235, 240, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            align="right",
            pad=2,
        )
    return out


def build_mode_006(orig: Image.Image) -> Image.Image:
    """Bottom currency/material bar (money_ps4 on Result & Map), aligned to exact original ink y=472..505."""
    out = _clear_rects(orig, [(0, 456, 856, 512)])
    for box, txt in [
        ((10, 468, 128, 508), "Koban"),
        ((152, 468, 308, 508), "Inro Penguat"),
        ((330, 468, 418, 508), "Asah"),
        ((440, 468, 528, 508), "Baja"),
        ((550, 468, 684, 508), "Palu"),
        ((800, 468, 848, 508), "x"),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(248, 244, 232, 255),
            stroke_fill=(12, 14, 20, 255),
            stroke_ratio=0.07,
            vertical=False,
            align="left" if txt in ("Asah", "Baja", "Palu") else "center",
            pad=4,
        )
    return out


def build_hud_023(orig: Image.Image) -> Image.Image:
    """Battle buff pop-up atlas (hud_023): patch 体力->HP, 小->(S), 大->(L), 一撃->1-Hit, 来金->Koban+."""
    out = _clear_rects(orig, [
        (20, 68, 174, 122),
        (198, 10, 302, 102),
        (198, 120, 302, 216),
        (16, 196, 148, 254),
        (36, 260, 178, 318),
    ])
    for box, txt in [
        ((24, 70, 170, 120), "HP"),
        ((204, 16, 296, 96), "(S)"),
        ((204, 126, 296, 210), "(L)"),
        ((20, 200, 144, 250), "1-Hit"),
        ((40, 264, 174, 314), "Koban+"),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(6, 8, 14, 255),
            stroke_ratio=0.14,
            drop_shadow=True,
            shadow_offset=(2, 2),
            shadow_blur=1.5,
            vertical=False,
            align="center",
            pad=4,
        )
    return out


def build_hud_002(orig: Image.Image) -> Image.Image:
    """Gate-opened splash calligraphy (開門 -> GERBANG TERBUKA)."""
    out = _clear_full(orig)
    patch_box(
        out,
        (36, 110, 988, 402),
        "GERBANG TERBUKA",
        font_path=FONT_SERIF,
        fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.10,
        drop_shadow=True,
        shadow_offset=(3, 4),
        shadow_blur=2.5,
        vertical=False,
        align="center",
        pad=12,
    )
    return out


def build_hud_037(orig: Image.Image) -> Image.Image:
    """Route-opened splash calligraphy (開通 -> JALUR TERBUKA)."""
    out = _clear_full(orig)
    patch_box(
        out,
        (36, 110, 988, 402),
        "JALUR TERBUKA",
        font_path=FONT_SERIF,
        fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.10,
        drop_shadow=True,
        shadow_offset=(3, 4),
        shadow_blur=2.5,
        vertical=False,
        align="center",
        pad=12,
    )
    return out


def build_hud_012(orig: Image.Image) -> Image.Image:
    """Ally help bubble (救援求む -> Minta / Bantuan!) on opaque black panel x=368..511."""
    out = orig.copy()
    ImageDraw.Draw(out).rectangle((368, 0, 512, 128), fill=(0, 0, 0, 255))
    for box, txt in [
        ((372, 6, 508, 60), "Minta"),
        ((372, 64, 508, 122), "Bantuan!"),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(255, 255, 255, 255),
            stroke_fill=(6, 8, 14, 255),
            stroke_ratio=0.08,
            vertical=False,
            align="center",
            pad=4,
        )
    return out


def build_hud_016(orig: Image.Image) -> Image.Image:
    """Tag-switch disabled indicator (入替不可 -> Tak Bisa Ganti)."""
    out = _clear_rects(orig, [(360, 172, 508, 212)])
    patch_box(
        out,
        (362, 174, 506, 210),
        "Tak Bisa Ganti",
        font_path=FONT_SANS,
        fill=(255, 240, 232, 255),
        stroke_fill=(12, 8, 10, 255),
        stroke_ratio=0.10,
        vertical=False,
        align="center",
        pad=4,
    )
    return out


def build_hud_027(orig: Image.Image) -> Image.Image:
    """Level-up & skill acquisition banner (体力回復, 新技取得, 技LEVELUP)."""
    out = _clear_rects(orig, [
        (578, 2, 892, 76),
        (20, 140, 430, 240),
        (470, 140, 571, 240),
    ])
    for box, txt in [
        ((580, 6, 888, 72), "HP Pulih"),
        ((24, 144, 426, 236), "Jurus Baru"),
        ((472, 152, 569, 228), "Jurus"),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SERIF,
            fill=(255, 248, 216, 255),
            stroke_fill=(10, 10, 16, 255),
            stroke_ratio=0.11,
            drop_shadow=True,
            shadow_offset=(2, 2),
            shadow_blur=1.5,
            vertical=False,
            align="center",
            pad=6,
        )
    return out


def build_cd040_011_00(orig: Image.Image) -> Image.Image:
    """Stage Kimon gate-opened banner (鬼門 開放 -> GERBANG IBLIS TERBUKA)."""
    out = _clear_full(orig)
    patch_box(
        out,
        (520, 16, 1528, 112),
        "GERBANG IBLIS TERBUKA",
        font_path=FONT_SERIF,
        fill=(255, 255, 255, 255),
        stroke_fill=(14, 8, 18, 255),
        stroke_ratio=0.09,
        drop_shadow=True,
        shadow_offset=(2, 3),
        shadow_blur=2.0,
        vertical=False,
        align="center",
        pad=8,
    )
    return out


CP_MULTI_SPECS: dict[str, list[tuple[tuple[int, int, int, int], str, tuple[int, int, int, int]]]] = {
    "040": [
        ((676, 8, 837, 86), "Gerbang", (255, 255, 255, 255)),
        ((841, 22, 1012, 78), "Ketahanan", (255, 244, 196, 255)),
    ],
    "003": [
        ((80, 80, 429, 159), "Pengisian Semangat", (255, 250, 232, 255)),
        ((20, 270, 309, 349), "Semangat", (255, 250, 232, 255)),
        ((325, 275, 504, 329), "Sanada Yukimura", (255, 244, 210, 255)),
    ],
    "009": [
        ((115, 72, 359, 129), "Antusiasme", (255, 250, 226, 255)),
        ((4, 356, 358, 492), "PUNCAK!!", (255, 242, 192, 255)),
    ],
    "010": [
        ((830, 6, 1006, 88), "Sisa", (255, 255, 255, 255)),
        ((830, 92, 952, 146), "org", (255, 244, 210, 255)),
    ],
    "011": [
        ((178, 434, 466, 479), "Honda Tadakatsu Kembali!!", (255, 248, 220, 255)),
    ],
    "019": [
        ((805, 6, 1020, 57), "Menu Hari Ini", (255, 248, 220, 255)),
        ((10, 186, 209, 263), "Nabe Garam", (255, 255, 255, 255)),
        ((270, 186, 469, 263), "Nabe Miso", (255, 255, 255, 255)),
        ((500, 185, 759, 263), "Nabe Kecap", (255, 255, 255, 255)),
    ],
    "020": [
        ((142, 202, 227, 247), "Sisa", (255, 255, 255, 255)),
        ((252, 208, 294, 244), "org", (255, 244, 210, 255)),
    ],
    "022": [
        ((9, 204, 146, 245), "Kabur", (255, 244, 210, 255)),
        ((170, 200, 344, 247), "Mundur", (255, 244, 210, 255)),
        ((346, 198, 396, 247), "Unit", (255, 255, 255, 255)),
    ],
    "025": [
        ((430, 4, 777, 94), "Hadiah Diraih", (255, 248, 210, 255)),
        ((445, 234, 686, 293), "Sisa Hadiah", (255, 248, 210, 255)),
    ],
    "038": [
        ((894, 6, 1006, 68), "Sisa", (255, 255, 255, 255)),
        ((889, 82, 968, 151), "dtk", (255, 244, 210, 255)),
    ],
    "039_001": [
        ((869, 6, 949, 51), "Sisa", (255, 255, 255, 255)),
        ((962, 4, 1018, 53), "dtk", (255, 244, 210, 255)),
    ],
    "047_000": [
        ((415, 16, 497, 62), "Sisa", (255, 255, 255, 255)),
        ((407, 88, 456, 129), "dtk", (255, 244, 210, 255)),
    ],
    "048": [
        ((14, 21, 223, 84), "Jenderal Kanan", (255, 250, 224, 255)),
        ((24, 88, 225, 174), "Jenderal Kiri", (255, 250, 224, 255)),
    ],
    "049": [
        ((605, 228, 662, 269), "org", (255, 244, 210, 255)),
        ((687, 238, 885, 276), "Diselamatkan", (255, 255, 255, 255)),
    ],
}


def build_cp_multi(orig: Image.Image, key: str) -> Image.Image:
    """Stage-specific objective & durability HUD bars (cp_multi_*)."""
    specs = CP_MULTI_SPECS.get(key)
    if not specs:
        return orig.copy()
    out = _clear_rects(orig, [box for box, _, _ in specs])
    for box, txt, fill in specs:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SERIF,
            fill=fill,
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.11,
            drop_shadow=True,
            shadow_offset=(2, 2),
            shadow_blur=1.5,
            vertical=False,
            align="center",
            pad=4,
        )
    return out


def build_mode_009(orig: Image.Image) -> Image.Image:
    # Clear transparent text regions while preserving panels, arrows (left of x=60, y=880..932),
    # silver arrow badge frames (x=832..1020, y=618..754), and 1/2/3 seals at bottom
    # Clear strictly around text rows y=800..892 so the '1P 2P' speaker badge at y=752..796 stays 100% intact.
    # Expanded right/bottom clear for L1 red shadow (y=774..778) and R1 Kanji tip (x=840..860).
    out = _clear_rects(orig, [
        (864, 0, 960, 144),
        (746, 224, 1024, 594),
        (508, 608, 830, 734),
        (450, 734, 878, 782),
        (0, 800, 356, 892),
        (56, 892, 236, 944),
        (792, 782, 1024, 1016),
        (706, 832, 792, 1016),
    ])
    items = [
        ((870, 2, 956, 48), "Kartu"),
        ((870, 48, 956, 94), "BGM"),
        ((870, 94, 956, 140), "Dialog"),
        ((768, 224, 944, 268), "Ganti Panglima"),
        ((768, 270, 896, 308), "Putar"),
        ((900, 270, 984, 308), "Dengar"),
        ((768, 312, 964, 354), "[Kartu Tokoh]"),
        ((768, 358, 964, 404), "[Kartu Laga]"),
        ((768, 408, 904, 456), "Inskripsi"),
        ((768, 460, 924, 506), "Urutkan"),
        ((768, 526, 876, 586), "BGM"),
        ((880, 526, 1002, 586), "Dialog"),
        ((512, 608, 704, 658), "Atur Kartu"),
        ((708, 616, 824, 668), "Lepas"),
        ((512, 660, 704, 712), "Atur BGM"),
        ((456, 738, 618, 780), "Tukar Hadiah"),
        ((646, 738, 846, 778), "Kartu & BGM"),
        ((2, 802, 174, 844), "P1 Aktif"),
        ((178, 802, 348, 844), "P2 Keluar"),
        ((2, 848, 174, 890), "P2 Aktif"),
        ((178, 848, 348, 890), "P2 Gabung"),
        ((60, 894, 232, 938), "Ganti Panglima"),
        ((796, 784, 1004, 832), "Atur Kartu"),
        ((712, 840, 796, 908), "BGM"),
        ((800, 840, 1004, 908), "Atur BGM"),
        ((712, 926, 796, 998), "Dialog"),
        ((800, 926, 1004, 998), "Atur Dialog"),
    ]
    for box, txt in items:
        is_hdr = txt in ("Ganti Panglima", "Tukar Hadiah", "Kartu & BGM")
        is_r2 = txt == "Ganti Panglima"
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(255, 255, 255, 255) if is_r2 else ((248, 248, 252, 255) if is_hdr else (245, 245, 248, 255)),
            stroke_fill=(4, 6, 12, 255) if is_r2 else ((6, 8, 14, 255) if is_hdr else (8, 10, 16, 255)),
            stroke_ratio=0.18 if is_r2 else (0.15 if is_hdr else 0.12),
            glow_color=(6, 8, 14, 210) if is_r2 else None,
            glow_radius=3.5 if is_r2 else 0.0,
            drop_shadow=is_hdr,
            shadow_offset=(2, 2) if is_r2 else (1, 2),
            shadow_blur=2.0 if is_r2 else 1.5,
            vertical=False,
            pad=4,
        )
    # Paint over badge text ONLY inside the three silver/teal arrow ribbon interiors
    for b_box, sxy, b_txt in [
        ((854, 646, 1018, 676), (844, 660), "Terkunci"),
        ((854, 686, 1018, 718), (844, 702), "Terpasang"),
        ((854, 728, 1018, 760), (844, 744), "Diputar"),
    ]:
        out = _fill_plate_patch(
            out,
            b_box,
            sxy,
            b_txt,
            exact_sample=True,
            font_path=FONT_SANS,
            fill=(255, 255, 255, 255),
            stroke_fill=(12, 16, 24, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=2,
        )
    return out


def build_mode_010(orig: Image.Image) -> Image.Image:
    out = _clear_full(orig)
    labels = [
        ((0, 0, 444, 52), "[ Sengoku BASARA 4 ]"),
        ((0, 52, 444, 102), "[ Sengoku BASARA ]"),
        ((0, 102, 444, 152), "[ Sengoku BASARA 2 ]"),
        ((0, 152, 444, 202), "[ Sengoku BASARA 2 Heroes ]"),
        ((0, 202, 444, 254), "[ Sengoku BASARA 4 Sumeragi ]"),
        ((448, 0, 928, 52), "[ Sengoku BASARA X ]"),
        ((448, 52, 928, 102), "[ Sengoku BASARA BH & CH ]"),
        ((448, 102, 928, 152), "[ Sengoku BASARA 3 ]"),
        ((448, 152, 928, 202), "[ Sengoku BASARA 3 Utage ]"),
        ((448, 202, 928, 254), "[ Lagu Artis ]"),
    ]
    for box, txt in labels:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(235, 240, 245, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.08,
            vertical=False,
            pad=3,
        )
    return out


def build_mode_014(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [
        (766, 0, 1024, 628),
        (0, 702, 940, 766),
        (0, 954, 560, 1024),
    ])
    right_items = [
        ((770, 6, 958, 60), "Hadiah", (245, 245, 248, 255), 40, 5),
        ((770, 68, 938, 122), "Hadiah", (245, 245, 248, 255), 40, 5),
        ((768, 128, 896, 182), "Peringkat", (245, 245, 248, 255), 34, 5),
        ((768, 184, 936, 222), "Bonus", (245, 245, 248, 255), 30, 4),
        ((772, 237, 964, 281), "Kesulitan", (245, 245, 248, 255), 36, 5),
        ((970, 237, 1020, 281), "Ten", (245, 245, 248, 255), 26, 2),
        ((768, 290, 864, 334), "Normal", (245, 245, 248, 255), 24, 4),
        ((870, 290, 996, 334), "Sulit", (245, 245, 248, 255), 24, 4),
        ((768, 340, 864, 384), "Ekstrem", (245, 245, 248, 255), 24, 4),
        ((870, 340, 996, 384), "Basara", (245, 245, 248, 255), 24, 4),
        ((772, 394, 956, 440), "Shogun", (255, 232, 130, 255), 36, 5),
        ((772, 452, 936, 500), "Daimyo", (245, 245, 248, 255), 36, 5),
        ((772, 512, 892, 562), "Samurai", (245, 245, 248, 255), 30, 5),
        ((906, 512, 1014, 562), "Ashigaru", (245, 245, 248, 255), 30, 5),
        ((772, 572, 892, 620), "Kapten", (245, 245, 248, 255), 30, 5),
        ((906, 572, 1014, 620), "Ronin", (245, 245, 248, 255), 30, 5),
        ((8, 704, 198, 762), "Daftar Hadiah", (255, 255, 255, 255), 34, 5),
        ((204, 704, 566, 762), "Bingo Buronan", (255, 255, 255, 255), 36, 5),
        ((594, 708, 744, 752), "Aksi Partner", (255, 255, 255, 255), 28, 5),
        ((748, 704, 830, 762), "Auto", (255, 255, 255, 255), 30, 5),
        ((834, 704, 932, 762), "Perintah", (255, 255, 255, 255), 30, 5),
        ((8, 956, 194, 1020), "Daftar Hadiah", (240, 240, 244, 255), 34, 5),
        ((198, 956, 558, 1020), "Bingo Buronan", (240, 240, 244, 255), 36, 5),
    ]
    for box, txt, col, mpx, pad_v in right_items:
        is_hdr = txt in ("Hadiah", "Kesulitan")
        is_diff = txt == "Kesulitan"
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(255, 255, 255, 255) if is_diff else col,
            stroke_fill=(4, 6, 12, 255) if is_diff else ((6, 8, 14, 255) if is_hdr else (8, 10, 16, 255)),
            stroke_ratio=0.19 if is_diff else (0.15 if is_hdr else 0.10),
            glow_color=(6, 8, 14, 230) if is_diff else None,
            glow_radius=4.0 if is_diff else 0.0,
            drop_shadow=is_hdr,
            shadow_offset=(2, 2) if is_diff else (1, 2),
            shadow_blur=2.0 if is_diff else 1.5,
            max_font_px=mpx,
            vertical=False,
            pad=pad_v,
        )
    return out


def build_mode_018(orig: Image.Image) -> Image.Image:
    """R2 Switch Character label aligned to exact original ink (8..149, 447..479), transparent BG."""
    out = _clear_rects(orig, [(0, 440, 236, 512)])
    patch_box(
        out,
        (6, 442, 168, 486),
        "Ganti",
        font_path=FONT_SERIF,
        fill=(255, 255, 255, 255),
        stroke_fill=(4, 6, 12, 255),
        stroke_ratio=0.16,
        drop_shadow=True,
        shadow_offset=(2, 2),
        shadow_blur=1.8,
        vertical=False,
        align="left",
        pad=4,
    )
    return out


def build_mode_027(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(958, 0, 1024, 356)])
    patch_box(
        out,
        (960, 4, 1022, 348),
        "Sintesis & Bongkar",
        font_path=FONT_SERIF,
        fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        vertical=True,
        pad=4,
    )
    return out


def build_setup_001(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(0, 0, 380, 188)])
    for box, txt in [
        ((2, 2, 240, 62), "Naik Lv 10"),
        ((2, 64, 240, 124), "Naik Lv 1"),
        ((2, 126, 206, 186), "Ke Lv Berikut"),
        ((212, 126, 376, 186), "Inro Penguat"),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=3,
        )
    return out


def build_setup_002(orig: Image.Image) -> Image.Image:
    # Preserve 1/2/3 seal icons at x>=204, y>=64; only clear exact kanji boxes
    out = _clear_rects(orig, [(0, 0, 404, 62), (0, 62, 198, 128), (114, 130, 496, 200)])
    items = [
        ((4, 2, 188, 60), "Basara Art", (255, 255, 255, 255)),
        # Shortened: the red 改 icon sits immediately right of this sprite in-game
        ((192, 2, 330, 60), "Skill", (255, 255, 255, 255)),
        # 固有技・改
        ((4, 66, 188, 124), "Skill Khas+", (255, 255, 255, 255)),
    ]
    for box, txt, col in items:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=col,
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=3,
        )
    patch_box(
        out,
        (118, 150, 466, 198),
        "Ubah Basara Art Awal",
        font_path=FONT_SANS,
        fill=(245, 245, 248, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        vertical=False,
        pad=3,
    )
    def _blend_blue_panel(img: Image.Image, box: tuple[int, int, int, int], text: str, fg: tuple[int, int, int, int]) -> None:
        # Seamlessly fill erased Kanji area using row-wise clean blue parchment median (0 black spots!)
        x0, y0, x1, y1 = box
        arr = np.array(img)
        clean_strip = arr[y0:y1, 34:54]  # clean blue parchment column left of text
        row_med = np.median(clean_strip, axis=1).astype(np.uint8)
        for ry in range(y1 - y0):
            arr[y0 + ry, x0:x1] = row_med[ry]
        img.paste(Image.fromarray(arr, "RGBA"))
        lbl = render_fitted_label(
            text, x1 - x0, y1 - y0,
            font_path=FONT_SANS, fill=fg,
            stroke_fill=(8, 12, 20, 255), stroke_ratio=0.12,
            vertical=False, align="center", pad=4,
        )
        record_audit_rect(box, text, None, is_plate=True)
        img.alpha_composite(lbl, (x0, y0))

    # Seamlessly cover the stray vertical 'I' sliver right of the Basara Art label using blue parchment fill
    _blend_blue_panel(out, (194, 226, 488, 282), "Ganti Saat Tempur", (255, 232, 130, 255))
    _blend_blue_panel(out, (194, 284, 412, 326), "Basara Art", (255, 255, 255, 255))
    _blend_blue_panel(out, (94, 380, 248, 428), "Basara Art", (255, 255, 255, 255))
    _blend_blue_panel(out, (322, 380, 484, 428), "Basara Art", (255, 255, 255, 255))
    _blend_blue_panel(out, (70, 444, 446, 494), "*Saat tombol default", (248, 248, 252, 255))
    return out


def build_setup_006(orig: Image.Image) -> Image.Image:
    """Weapon/Shop Sort & Filter button prompts (並び替え [ / 項目変更 /), preserving borders, [ and /."""
    out = _clear_rects(orig, [
        (4, 130, 162, 174),
        (4, 192, 162, 232),
    ])
    for box, txt in [
        ((8, 134, 130, 170), "Urutkan"),
        ((8, 194, 152, 230), "Filter"),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(248, 248, 252, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.11,
            vertical=False,
            align="left",
            pad=3,
        )
    return out


def build_setup_007(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [
        (0, 0, 320, 294),
        (160, 224, 306, 294),
        (760, 64, 898, 174),
        (728, 200, 892, 314),
        (898, 0, 1024, 260),
        (412, 432, 562, 478),
    ])
    items = [
        ((2, 2, 158, 48), "Tipe Senjata"),
        ((2, 50, 158, 96), "Level Asah"),
        ((2, 98, 158, 144), "Kelangkaan"),
        ((2, 146, 158, 192), "Panglima"),
        ((2, 194, 158, 242), "Level"),
        ((2, 244, 158, 292), "Pasukan"),
        ((198, 4, 316, 46), "Jml Senjata"),
        ((198, 52, 316, 94), "Jml Item"),
        ((194, 98, 318, 144), "Panglima"),
        ((194, 146, 318, 192), "Pertempuran"),
        ((162, 228, 304, 288), "Jml Dimiliki"),
        ((780, 68, 888, 110), "Diskon"),
        ((776, 120, 888, 166), "Langka"),
        ((744, 204, 868, 254), "Terbeli"),
        ((812, 260, 892, 310), "Sisa"),
        ((900, 4, 1018, 60), "Disk 10%"),
        ((900, 68, 1018, 124), "Disk 20%"),
        ((900, 132, 1018, 188), "Disk 50%"),
        ((900, 196, 1018, 254), "Gratis"),
        ((416, 435, 556, 475), "Pilih Semua"),
    ]
    for box, txt in items:
        is_sel = txt == "Pilih Semua"
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(248, 248, 252, 255) if is_sel else (245, 245, 248, 255),
            stroke_fill=(6, 8, 14, 255) if is_sel else (8, 10, 16, 255),
            stroke_ratio=0.11 if is_sel else 0.09,
            drop_shadow=is_sel,
            shadow_offset=(1, 1),
            shadow_blur=1.2,
            vertical=False,
            pad=4 if is_sel else 2,
        )
    # Paint ribbon & pill button interiors preserving exact original colored backgrounds
    ribbons = [
        ((362, 6, 488, 52), (370, 28), "Bahan", (255, 255, 255, 255), (10, 12, 18, 255), None),
        ((362, 70, 488, 116), (370, 92), "Terpasang", (255, 255, 255, 255), (10, 12, 18, 255), None),
        ((362, 134, 488, 180), (370, 156), "Dasar", (255, 255, 255, 255), (10, 12, 18, 255), None),
        ((524, 6, 634, 52), (534, 28), "Bongkar", (255, 255, 255, 255), (10, 12, 18, 255), None),
        ((524, 70, 634, 116), (534, 92), "Perkuat", (255, 255, 255, 255), (10, 12, 18, 255), None),
        ((524, 134, 634, 180), (534, 156), "Didapat", (255, 255, 255, 255), (10, 12, 18, 255), None),
        ((300, 316, 403, 355), (304, 335), "Semua", (20, 22, 26, 255), (245, 245, 245, 180), (252, 250, 240, 200)),
        ((428, 316, 531, 355), (432, 335), "Senjata", (20, 22, 26, 255), (245, 245, 245, 180), (254, 248, 195, 165)),
        ((556, 316, 659, 355), (560, 335), "Bahan", (20, 22, 26, 255), (245, 245, 245, 180), (254, 226, 226, 135)),
        ((300, 380, 403, 419), (304, 399), "Kartu", (20, 22, 26, 255), (245, 245, 245, 180), (254, 252, 190, 175)),
        ((428, 380, 531, 419), (432, 399), "BGM", (20, 22, 26, 255), (245, 245, 245, 180), (254, 230, 254, 135)),
        ((556, 380, 659, 419), (560, 399), "Dialog", (20, 22, 26, 255), (245, 245, 245, 180), (238, 254, 202, 165)),
    ]
    for rbox, sxy, rtxt, fg, st, sol in ribbons:
        out = _fill_plate_patch(
            out, rbox, sxy, rtxt,
            solid_rgba=sol,
            font_path=FONT_SANS, fill=fg, stroke_fill=st, stroke_ratio=0.08, pad=4 if sol else 2,
        )
    return out


def build_setup_008(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [
        (0, 0, 2048, 384),
        (0, 384, 1160, 400),
        (500, 400, 1184, 522),
        (0, 400, 500, 464),
        (0, 464, 508, 548),
        (0, 766, 508, 894),
    ])
    gold_glow = (255, 200, 75, 200)
    glow_items = [
        ((2, 2, 496, 92), "Upgrade"),
        ((2, 94, 496, 186), "Daftar Skill"),
        ((2, 188, 496, 280), "Perkuat Senjata"),
        ((2, 282, 496, 374), "Bongkar Senjata"),
        ((14, 792, 418, 876), "Ganti Kostum"),
        ((1024, 2, 1528, 92), "Senjata"),
        ((1024, 94, 1528, 186), "Beli"),
        ((1024, 188, 1528, 280), "Sintesis"),
        ((1024, 282, 1528, 374), "Toko Basara"),
    ]
    for box, txt in glow_items:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(6, 8, 14, 255),
            stroke_ratio=0.11,
            glow_color=gold_glow,
            glow_radius=4.0,
            drop_shadow=True,
            shadow_offset=(2, 2),
            shadow_blur=2.0,
            vertical=False,
            pad=5,
        )

    norm_exact = [
        ((512, 2, 1016, 76), "Upgrade"),
        ((512, 78, 1016, 154), "Daftar Skill"),
        ((512, 156, 1016, 232), "Perkuat Senjata"),
        ((512, 234, 1016, 308), "Bongkar Senjata"),
        ((512, 310, 1016, 380), "Ganti Kostum"),
        ((1536, 2, 2040, 84), "Senjata"),
        ((1536, 86, 2040, 168), "Beli"),
        ((1536, 170, 2040, 256), "Sintesis"),
        ((1540, 262, 2036, 338), "Toko Basara"),
        ((6, 396, 242, 456), "Persiapan"),
        ((6, 470, 242, 538), "Toko Basara"),
        ((258, 396, 494, 456), "Pilih Partner"),
        ((254, 466, 498, 542), "Pilih 2P"),
    ]
    for box, txt in norm_exact:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(6, 8, 14, 255),
            stroke_ratio=0.15,
            drop_shadow=True,
            shadow_offset=(2, 3),
            shadow_blur=2.0,
            vertical=False,
            pad=5,
        )

    # Exact L1-R1 tab ink clusters measured from original setup_008:
    # normal row y=410..455, highlighted row y=471..521, X cols shifted right to exact sprite centres.
    tabs = [
        ((558, 409, 658, 456), "Equip"),
        ((682, 409, 784, 456), "Beli"),
        ((816, 409, 918, 456), "Perkuat"),
        ((940, 409, 1042, 456), "Sintesis"),
        ((1068, 409, 1170, 456), "Bongkar"),
        ((558, 470, 658, 521), "Equip"),
        ((682, 470, 784, 521), "Beli"),
        ((816, 470, 918, 521), "Perkuat"),
        ((940, 470, 1042, 521), "Sintesis"),
        ((1068, 470, 1170, 521), "Bongkar"),
    ]
    for (x0, y0, x1, y1), txt in tabs:
        patch_box(
            out,
            (x0, y0, x1, y1),
            txt,
            font_path=FONT_SANS,
            fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=4,
        )
    return out


def build_setup_010(orig: Image.Image) -> Image.Image:
    # Clear exact left & right stat label columns (y=512..896, x=0..496) without touching bars/stars at x>=500
    out = _clear_rects(orig, [(0, 510, 498, 898)])
    labels = [
        ((6, 514, 240, 568), (256, 514, 494, 568), "Serangan"),
        ((6, 588, 240, 644), (256, 588, 494, 644), "HP"),
        ((6, 672, 240, 728), (256, 672, 494, 728), "Pertahanan"),
        ((6, 756, 240, 812), (256, 756, 494, 812), "Semangat"),
        ((6, 832, 240, 892), (256, 832, 494, 892), "Basara"),
    ]
    for b_left, b_right, txt in labels:
        patch_box(
            out,
            b_left,
            txt,
            font_path=FONT_SANS,
            fill=(235, 235, 240, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=3,
        )
        patch_box(
            out,
            b_right,
            txt,
            font_path=FONT_SANS,
            fill=(255, 224, 150, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=3,
        )
    return out


def build_setup_012(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [
        (0, 0, 254, 652),
        (254, 0, 502, 244),
        (316, 244, 508, 330),
        (0, 696, 512, 764),
        (254, 552, 642, 616),
    ])
    items = [
        ((8, 2, 148, 54), "Palu"),
        ((88, 66, 210, 118), "Asah"),
        ((88, 130, 210, 182), "Baja"),
        ((88, 194, 210, 246), "Koban"),
        ((68, 268, 186, 308), "Stok:"),
        ((4, 384, 252, 440), "Total"),
        ((4, 448, 252, 504), "Biaya"),
        ((4, 512, 252, 568), "Item Didapat"),
        ((8, 574, 248, 636), "MULAI"),
        ((264, 20, 352, 60), "Asah"),
        ((264, 99, 352, 140), "Baja"),
        ((264, 179, 368, 219), "Palu"),
        ((322, 248, 502, 326), "Buang"),
        ((258, 560, 344, 610), "Kuat"),
        ((350, 560, 438, 610), "Gabung"),
        ((444, 560, 524, 610), "???"),
        ((530, 560, 622, 610), "Ubah"),
        ((2, 704, 126, 760), "Tukar"),
        ((130, 704, 254, 760), "Berubah!"),
        ((260, 704, 378, 760), "Senjata"),
        ((382, 704, 442, 760), "Ryo"),
        ((444, 704, 508, 760), "x"),
    ]
    for box, txt in items:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            align="left" if (box[0] >= 256 and txt in ("Asah", "Baja", "Palu")) or txt in ("Stok:", "Palu", "Asah", "Baja", "Koban") else "center",
            pad=4,
        )
    # Ribbon badges on setup_012 preserve their ribbon background fill
    for rbox, sxy, rtxt in [
        ((334, 344, 432, 376), (324, 360), "Dasar"),
        ((334, 422, 432, 454), (324, 438), "Bahan"),
        ((334, 504, 432, 536), (324, 520), "Terpasang"),
        ((554, 504, 666, 536), (546, 520), "Bongkar"),
    ]:
        out = _fill_plate_patch(
            out, rbox, sxy, rtxt,
            exact_sample=True,
            font_path=FONT_SANS,
            fill=(255, 255, 255, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            pad=2,
        )
    return out


def build_setup_015(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(380, 102, 512, 234), (308, 250, 512, 318)])
    out = _fill_plate_patch(
        out, (36, 130, 140, 176), (26, 152), "Dipakai",
        font_path=FONT_SANS, fill=(255, 255, 255, 255), stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09, pad=2,
    )
    for box, txt in [
        ((384, 106, 506, 164), "Kostum"),
        ((384, 172, 506, 230), "Kostum"),
        ((310, 254, 510, 314), "[Jml Dimiliki]"),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=2,
        )
    return out


def build_settei_001(orig: Image.Image) -> Image.Image:
    """Exact y-runs from original settei_001 (prevents Atur Tombol bleeding into Pengaturan glow)."""
    out = _clear_rects(orig, [(40, 0, 460, 320), (508, 0, 1024, 320)])
    gold_glow = (255, 200, 75, 200)
    norm = [
        ((52, 4, 446, 52), "Pengaturan"),
        ((52, 59, 446, 109), "Kontroler"),
        ((52, 115, 446, 165), "Pintasan"),
        ((52, 170, 446, 220), "Atur Tombol"),
        ((514, 190, 758, 242), "Panduan"),
        ((514, 252, 758, 310), "Pengaturan"),
    ]
    for box, txt in norm:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(6, 8, 14, 255),
            stroke_ratio=0.15,
            drop_shadow=True,
            shadow_offset=(2, 3),
            shadow_blur=2.0,
            vertical=False,
            pad=4,
        )
    glows = [
        ((52, 228, 446, 308), "Pengaturan"),
        ((514, 4, 1018, 86), "Kontroler"),
        ((514, 96, 1018, 180), "Pintasan"),
    ]
    for box, txt in glows:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(6, 8, 14, 255),
            stroke_ratio=0.12,
            glow_color=gold_glow,
            glow_radius=3.5,
            drop_shadow=True,
            shadow_offset=(2, 2),
            shadow_blur=2.0,
            vertical=False,
            pad=4,
        )
    return out


def build_settei_003(orig: Image.Image) -> Image.Image:
    """Exact 48px row pitch across all 10 rows (fixes row drift, pill overlap, ON/OFF dots, Auto Lock-On)."""
    # Preserve L1 + X + R icons (x=586..776, y=288..336) and hollow button pill (x=780..1024, y=432..512)
    out = _clear_rects(orig, [
        (0, 0, 586, 480),
        (586, 192, 780, 288),
        (586, 336, 780, 480),
        (780, 0, 1024, 432),
    ])
    left_labels = [
        "Volume BGM", "Volume SFX", "Volume Suara", "Tampilkan Bar HP", "Lewati Panduan",
        "Kamera Atas/Bawah", "Kamera Kiri/Kanan", "Kamera Tangkis", "Tombol Tangkis", "Auto Lock-On",
    ]
    for r, txt in enumerate(left_labels):
        y0, y1 = r * 48 + 3, r * 48 + 45
        patch_box(
            out,
            (6, y0, 338, y1),
            txt,
            font_path=FONT_SANS,
            fill=(248, 248, 252, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.10,
            vertical=False,
            align="left",
            pad=3,
        )
    mid_exact = [
        ((352, 3, 570, 45), "Serangan Biasa"),
        ((352, 51, 570, 93), "Skill Khas 1"),
        ((352, 99, 570, 141), "Basara Attack"),
        ((352, 147, 570, 189), "Lompat"),
        ((352, 195, 468, 237), "Tangkis"),
        ((474, 195, 650, 237), "Skill Khas 2"),
        ((352, 243, 504, 285), "Perintah Rekan"),
        ((508, 243, 668, 285), "Ganti Rekan"),
        ((674, 243, 774, 285), "Aksi"),
        ((352, 291, 570, 333), "Basara Art"),
        ((352, 339, 690, 381), "Basara Berikut"),
        ((710, 339, 856, 381), "Perintah Rekan"),
        ((868, 339, 1016, 381), "Ganti Rekan"),
        ((352, 387, 690, 429), "Basara Sebelum"),
        ((711, 387, 850, 429), "Sengoku Drive"),
        ((861, 387, 936, 429), "Aktif"),
        ((357, 435, 470, 477), "Kosong"),
        ((486, 435, 626, 477), "Kamera Skill"),
    ]
    right_exact = [
        ((840, 3, 984, 45), "ON"),
        ((840, 51, 984, 93), "OFF"),
        ((790, 99, 1018, 141), "Mulai Ke-2"),
        ((790, 147, 1018, 189), "Normal"),
        ((790, 195, 1018, 237), "Terbalik"),
        ((790, 243, 1018, 285), "Prioritas Tangkis"),
        ((790, 291, 1018, 333), "Prioritas Hindar"),
    ]
    for box, txt in mid_exact + right_exact:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(248, 248, 252, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.10,
            vertical=False,
            align="left" if box[0] < 670 else "center",
            pad=3,
        )
    return out


def build_settei_006(orig: Image.Image) -> Image.Image:
    """Shortcut screen blue badge '設定中' ('Aktif') and 'はずす' ('Lepas') button."""
    out = _clear_rects(orig, [(622, 210, 782, 260)])
    # Preserve blue arrow frame left of x=670; paint interior of 設定中 pill cleanly
    out = _fill_plate_patch(
        out, (670, 164, 794, 202), (674, 182), "Aktif",
        exact_sample=True, font_path=FONT_SANS,
        fill=(255, 255, 255, 255), stroke_fill=(8, 16, 28, 255),
        stroke_ratio=0.11, pad=3,
    )
    patch_box(
        out, (626, 212, 778, 256), "Lepas",
        font_path=FONT_SERIF, fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255), stroke_ratio=0.12,
        vertical=False, align="center", pad=4,
    )
    return out


def build_settei_004(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(520, 232, 1024, 512)])
    for box, txt, col in [
        ((580, 240, 956, 304), "Selesai", (220, 224, 232, 255)),
        ((580, 312, 956, 374), "Selesai", (255, 255, 255, 255)),
        ((580, 382, 956, 444), "Ke Atur Tombol", (220, 224, 232, 255)),
        ((580, 448, 956, 510), "Ke Atur Tombol", (255, 255, 255, 255)),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SERIF,
            fill=col,
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=3,
        )
    return out


def build_stageselect_001(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(0, 0, 200, 512), (232, 0, 404, 64)])
    for i in range(8):
        y0 = i * 64 + 11
        patch_box(
            out,
            (22, y0, 196, y0 + 44),
            f"Babak {i+1}",
            font_path=FONT_SERIF,
            fill=(255, 245, 210, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=4,
        )
    patch_box(
        out,
        (238, 4, 396, 60),
        "Babak Akhir",
        font_path=FONT_SERIF,
        fill=(255, 245, 210, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        vertical=False,
        pad=3,
    )
    arr = np.array(out)
    paper1 = np.median(arr[245:255, 266:272], axis=(0, 1)).astype(np.uint8)
    arr[240:464, 260:307] = paper1
    paper2 = np.median(arr[245:255, 376:382], axis=(0, 1)).astype(np.uint8)
    arr[240:464, 370:417] = paper2
    out = Image.fromarray(arr, "RGBA")

    lbl1 = render_fitted_label(
        "Rute Anime",
        40,
        192,
        font_path=FONT_SERIF,
        fill=(28, 24, 22, 255),
        stroke_fill=(235, 232, 226, 180),
        stroke_ratio=0.05,
        vertical=True,
        pad=6,
    )
    out.alpha_composite(lbl1, (263, 260))

    lbl2 = render_fitted_label(
        "Rute Drama",
        40,
        192,
        font_path=FONT_SERIF,
        fill=(28, 24, 22, 255),
        stroke_fill=(235, 232, 226, 180),
        stroke_ratio=0.05,
        vertical=True,
        pad=6,
    )
    out.alpha_composite(lbl2, (373, 260))
    return out


def build_coins_001(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(1236, 640, 1484, 718), (1486, 600, 2044, 740)])
    patch_box(
        out,
        (1240, 644, 1480, 714),
        "Tukar Hadiah",
        font_path=FONT_SERIF,
        fill=(245, 245, 248, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
        vertical=False,
        pad=3,
    )
    patch_box(
        out,
        (1490, 604, 2036, 736),
        "Hadiah Didapat!",
        font_path=FONT_SERIF,
        fill=(255, 238, 170, 255),
        stroke_fill=(12, 10, 8, 255),
        stroke_ratio=0.08,
        vertical=False,
        pad=6,
    )
    return out


def build_gallery_000(orig: Image.Image) -> Image.Image:
    """Main Gallery headers & menu items (preserving 1st..40th, 0..9 digits, and y=896..948 glow bar)."""
    out = _clear_rects(orig, [
        (56, 0, 446, 734),
        (526, 12, 1014, 788),
        (968, 836, 1496, 1016),
        (18, 956, 212, 1012),
    ])
    gold_glow = (255, 200, 75, 200)
    glow_items = [
        ((92, 4, 412, 86), "Panglima"),
        ((100, 100, 410, 174), "Video"),
        ((100, 184, 410, 266), "Musik"),
        ((100, 274, 410, 362), "Rekor"),
        ((90, 372, 430, 452), "Koleksi"),
        ((90, 458, 430, 536), "Senjata"),
        ((90, 550, 430, 626), "Inskripsi"),
        ((60, 638, 444, 720), "Kartu Laga"),
        ((972, 840, 1490, 920), "Kartu BGM"),
        ((972, 932, 1490, 1010), "Bingo Buronan"),
    ]
    for box, txt in glow_items:
        patch_box(
            out, box, txt,
            font_path=FONT_SERIF, fill=(255, 255, 255, 255),
            stroke_fill=(12, 10, 8, 255), stroke_ratio=0.08,
            glow_color=gold_glow, glow_radius=3.5, vertical=False, pad=5,
        )
    plain_items = [
        ((560, 14, 960, 68), "Profil Panglima"),
        ((580, 96, 940, 140), "Video"),
        ((620, 174, 900, 224), "Musik"),
        ((620, 254, 900, 304), "Rekor"),
        ((580, 336, 940, 380), "Koleksi"),
        ((620, 416, 900, 464), "Senjata"),
        ((620, 496, 900, 542), "Inskripsi"),
        ((560, 574, 960, 624), "Kartu Laga"),
        ((560, 652, 960, 704), "Kartu BGM"),
        ((528, 734, 1012, 784), "Bingo Buronan"),
        ((24, 962, 202, 1004), "Galeri"),
    ]
    for box, txt in plain_items:
        is_gal = txt == "Galeri"
        patch_box(
            out, box, txt,
            font_path=FONT_SERIF, fill=(255, 255, 255, 255) if is_gal else (245, 245, 248, 255),
            stroke_fill=(6, 8, 14, 255) if is_gal else (8, 10, 16, 255),
            stroke_ratio=0.14 if is_gal else 0.09,
            drop_shadow=is_gal,
            shadow_offset=(1, 2),
            shadow_blur=1.5,
            vertical=False, pad=4,
        )
    return out


def build_gallery_001(orig: Image.Image) -> Image.Image:
    """Gallery Battle Record stats labels (preserving << arrows at x>=1953)."""
    out = _clear_rects(orig, [
        (1804, 1602, 1940, 1690),
        (1738, 1698, 1940, 1786),
    ])
    for box, txt in [
        ((1806, 1604, 1938, 1646), "Jml Lagu"),
        ((1806, 1650, 1938, 1688), "Kartu"),
        ((1740, 1700, 1938, 1738), "Jml Video"),
        ((1806, 1746, 1938, 1784), "Kesulitan"),
    ]:
        patch_box(
            out, box, txt,
            font_path=FONT_SANS, fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09,
            vertical=False, align="right", pad=3,
        )
    return out


def build_gallery_017(orig: Image.Image) -> Image.Image:
    """Gallery Movie category/sort tabs (preserving outer [ and ] brackets)."""
    out = _clear_rects(orig, [
        (24, 4, 344, 187),
        (392, 4, 712, 91),
    ])
    items = [
        ((26, 5, 342, 42), "Urutan Panglima"),
        ((26, 53, 342, 90), "Ending Sengoku"),
        ((26, 101, 342, 138), "Ending Drama"),
        ((26, 149, 342, 186), "Ending Anime"),
        ((394, 5, 710, 42), "Drama Rival"),
        ((394, 53, 710, 90), "Relay Pawai"),
    ]
    for box, txt in items:
        patch_box(
            out, box, txt,
            font_path=FONT_SANS, fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09,
            vertical=False, align="center", pad=3,
        )
    return out


def build_kassen_000(orig: Image.Image) -> Image.Image:
    """5 left map menu items + 2P Select on Battle Map (battle_prepare.arc)."""
    out = _clear_rects(orig, [(0, 0, 1024, 456)])
    gold_glow = (255, 200, 75, 210)
    glow_items = [
        ((6, 4, 504, 80), "Ke Persiapan"),
        ((522, 4, 836, 80), "Partner"),
        ((852, 4, 1018, 80), "Maju"),
        ((12, 96, 324, 172), "Toko Basara"),
        ((344, 96, 662, 172), "Persiapan"),
        ((680, 96, 1000, 172), "Pengaturan"),
        ((28, 190, 298, 250), "Pilih 2P"),
    ]
    for box, txt in glow_items:
        patch_box(
            out, box, txt,
            font_path=FONT_SERIF, fill=(255, 255, 255, 255),
            stroke_fill=(6, 8, 14, 255), stroke_ratio=0.12,
            glow_color=gold_glow, glow_radius=3.5,
            drop_shadow=True, shadow_offset=(2, 2), shadow_blur=2.0,
            vertical=False, pad=6,
        )
    norm_items = [
        ((64, 278, 268, 328), "Pilih 2P"),
        ((6, 333, 362, 386), "Ke Persiapan"),
        ((58, 391, 276, 440), "Toko Basara"),
        ((394, 184, 612, 237), "Partner"),
        ((394, 241, 612, 294), "Persiapan"),
        ((730, 186, 948, 236), "Pengaturan"),
        ((738, 242, 938, 294), "Maju"),
    ]
    for box, txt in norm_items:
        patch_box(
            out, box, txt,
            font_path=FONT_SERIF, fill=(255, 255, 255, 255),
            stroke_fill=(6, 8, 14, 255), stroke_ratio=0.15,
            drop_shadow=True, shadow_offset=(2, 3), shadow_blur=2.0,
            vertical=False, pad=6,
        )
    return out


def build_kassen_001(orig: Image.Image) -> Image.Image:
    """Sortie ('Serang!') + Rare Find + Victory Conditions + Free Battle labels."""
    out = _clear_rects(orig, [(520, 0, 772, 272), (10, 276, 446, 338), (208, 360, 414, 440)])
    gold_glow = (255, 200, 75, 200)
    patch_box(
        out, (530, 8, 766, 134), "Serang!",
        font_path=FONT_SERIF, fill=(255, 245, 210, 255),
        stroke_fill=(12, 10, 8, 255), stroke_ratio=0.09,
        glow_color=gold_glow, glow_radius=4.0, vertical=False, pad=6,
    )
    patch_box(
        out, (530, 138, 766, 266), "Serang!",
        font_path=FONT_SERIF, fill=(255, 255, 255, 255),
        stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10, vertical=False, pad=6,
    )
    for box, txt, col in [
        ((14, 282, 146, 334), "Diskon", (255, 232, 130, 255)),
        ((248, 282, 438, 334), "Syarat Menang", (255, 255, 255, 255)),
        ((216, 368, 412, 434), "Bebas", (255, 255, 255, 255)),
    ]:
        patch_box(
            out, box, txt,
            font_path=FONT_SANS, fill=col,
            stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10, vertical=False, pad=4,
        )
    return out


def build_result_000(orig: Image.Image) -> Image.Image:
    """Post-battle Result Screen headers, tabs, stats, and footer buttons."""
    out = _clear_rects(orig, [
        (0, 0, 1004, 58),
        (0, 58, 470, 308),
        (472, 58, 1004, 444),
        (0, 754, 1020, 892),
        (0, 894, 362, 990),
        (610, 896, 930, 966),
    ])
    gold_glow = (255, 200, 75, 200)
    tabs = [
        ((4, 2, 236, 56), (260, 2, 468, 56), "Ringkasan"),
        ((4, 62, 236, 116), (260, 62, 468, 116), "Hadiah"),
        ((4, 122, 236, 178), (260, 122, 468, 178), "Rincian Skor"),
        ((4, 184, 236, 240), (260, 184, 468, 240), "Taktik"),
        ((4, 248, 236, 304), (260, 248, 468, 304), "Imbalan"),
    ]
    for nb, gb, txt in tabs:
        patch_box(out, nb, txt, font_path=FONT_SERIF, fill=(255, 255, 255, 255),
                  stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10, vertical=False, pad=4)
        patch_box(out, gb, txt, font_path=FONT_SERIF, fill=(255, 255, 255, 255),
                  stroke_fill=(12, 10, 8, 255), stroke_ratio=0.09, glow_color=gold_glow,
                  glow_radius=3.5, vertical=False, pad=4)

    table_labels = [
        ((478, 4, 676, 50), "Level"),
        ((682, 4, 846, 50), "Inro"),
        ((852, 4, 988, 50), "EXP"),
        ((478, 64, 644, 110), "Skor Dasar"),
        ((650, 64, 816, 110), "Skor Khusus"),
        ((822, 64, 992, 110), "Peringkat"),
        ((478, 120, 796, 162), "Item Senjata"),
        ((800, 113, 892, 158), "Koban"),
        ((895, 113, 988, 160), "Kartu"),
        ((478, 180, 622, 222), "KO"),
        ((628, 180, 798, 222), "Kombo Maks"),
        ((804, 175, 890, 219), "Asah"),
        ((902, 173, 986, 217), "Baja"),
        ((478, 234, 620, 274), "Daftar Skor"),
        ((628, 234, 822, 274), "Bonus Kartu"),
        ((478, 282, 556, 322), "Didapat"),
        ((562, 282, 644, 322), "Total"),
        ((670, 285, 914, 330), "Palu"),
        ((478, 330, 586, 372), "Peringkat"),
        ((592, 330, 766, 372), "Hadiah Didapat"),
        ((478, 382, 564, 436), "Total"),
        ((572, 382, 726, 436), "Taktik"),
    ]
    for box, txt in table_labels:
        patch_box(out, box, txt, font_path=FONT_SANS, fill=(240, 242, 248, 255),
                  stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10, vertical=False, pad=3)

    for rbox, sxy, rtxt in [
        ((152, 408, 232, 454), (150, 430), "Selesai"),
        ((264, 408, 344, 454), (262, 430), "Batal"),
    ]:
        out = _fill_plate_patch(
            out, rbox, sxy, rtxt, exact_sample=True, font_path=FONT_SANS,
            fill=(255, 255, 255, 255), stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10, pad=3,
        )

    footer_pairs = [
        ((4, 758, 188, 814), (4, 830, 188, 886), "Ulangi"),
        ((212, 758, 668, 814), (212, 830, 668, 886), "Ke Pilih Stage"),
        ((694, 758, 1016, 814), (694, 830, 1016, 886), "Ke Judul"),
    ]
    for gb, nb, txt in footer_pairs:
        patch_box(out, gb, txt, font_path=FONT_SERIF, fill=(255, 255, 255, 255),
                  stroke_fill=(12, 10, 8, 255), stroke_ratio=0.09, glow_color=gold_glow,
                  glow_radius=3.5, vertical=False, pad=4)
        patch_box(out, nb, txt, font_path=FONT_SERIF, fill=(245, 245, 248, 255),
                  stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10, vertical=False, pad=4)

    for box, txt in [
        ((4, 898, 240, 938), "Koin Tenka"),
        ((246, 898, 310, 938), "x"),
        ((8, 948, 350, 982), "Stok Palu"),
        ((618, 904, 916, 958), "Ke Laga Berikutnya..."),
    ]:
        patch_box(out, box, txt, font_path=FONT_SANS, fill=(245, 245, 248, 255),
                  stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10, vertical=False, pad=3)
    return out


def build_result_002(orig: Image.Image) -> Image.Image:
    """Return to Stage Select banner text in Result Screen (top-left of 2048x2048)."""
    out = _clear_rects(orig, [(0, 0, 616, 180)])
    patch_box(
        out, (8, 4, 608, 90), "Ke Pilih Stage",
        font_path=FONT_SERIF, fill=(255, 255, 255, 255),
        stroke_fill=(12, 10, 8, 255), stroke_ratio=0.09,
        glow_color=(255, 200, 75, 200), glow_radius=3.5, vertical=False, pad=5,
    )
    patch_box(
        out, (8, 104, 608, 174), "Ke Pilih Stage",
        font_path=FONT_SERIF, fill=(245, 245, 248, 255),
        stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10, vertical=False, pad=5,
    )
    return out


def build_result_010(orig: Image.Image) -> Image.Image:
    """Result Screen medal popup & Retry/Title buttons."""
    out = _clear_rects(orig, [(616, 0, 1018, 400)])
    gold_glow = (255, 200, 75, 200)
    for gb, nb, txt in [
        ((730, 4, 970, 96), (730, 104, 970, 172), "Ulangi"),
        ((622, 188, 1012, 294), (622, 310, 1012, 392), "Ke Judul"),
    ]:
        patch_box(out, gb, txt, font_path=FONT_SERIF, fill=(255, 255, 255, 255),
                  stroke_fill=(12, 10, 8, 255), stroke_ratio=0.09, glow_color=gold_glow,
                  glow_radius=3.5, vertical=False, pad=5)
        patch_box(out, nb, txt, font_path=FONT_SERIF, fill=(245, 245, 248, 255),
                  stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10, vertical=False, pad=5)
    # Exact ribbon inside result_010 (y=216..303, glyph runs 枚 78..140 + 獲得！ 158..360)
    out = _fill_plate_patch(
        out, (70, 224, 366, 294), (56, 258), "Didapat!",
        exact_sample=True, font_path=FONT_SERIF, fill=(255, 238, 170, 255),
        stroke_fill=(10, 12, 18, 255), stroke_ratio=0.11, pad=6,
    )
    return out


def build_seiryoku_000(orig: Image.Image) -> Image.Image:
    """Post-battle Map War Report (seiryoku_000_ID_HQ_ps4, 1024x1024)."""
    out = _clear_rects(orig, [
        (0, 0, 265, 768),
        (0, 795, 355, 1024),
        (430, 610, 600, 1024),
        (845, 118, 1018, 285),
    ])
    # Top-right: Kurir & 確認完了 button ("Selesai")
    patch_box(out, (868, 118, 1016, 170), "Kurir", font_path=FONT_SERIF,
              fill=(255, 245, 210, 255), stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10,
              vertical=False, pad=4)
    patch_box(out, (844, 226, 1020, 284), "Selesai", font_path=FONT_SERIF,
              fill=(255, 255, 255, 255), stroke_fill=(8, 10, 16, 255), stroke_ratio=0.11,
              vertical=False, pad=5)
    # Left vertical event banners (mapped strictly to original JP .gui UV segments)
    patch_box(out, (8, 8, 92, 382), "Buronan Muncul!", font_path=FONT_SERIF,
              fill=(255, 240, 180, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    # Col 0 bottom: split around dynamic round number — top UV 第 (y=408..470) = "Babak", bottom UV 戦目終了 (y=484..696) = "Selesai"
    patch_box(out, (8, 408, 92, 470), "Babak", font_path=FONT_SERIF,
              fill=(255, 255, 255, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=4)
    patch_box(out, (8, 484, 92, 696), "Selesai", font_path=FONT_SERIF,
              fill=(255, 255, 255, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    patch_box(out, (108, 8, 182, 382), "Maju ke", font_path=FONT_SERIF,
              fill=(245, 245, 248, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    # Col 1 bottom: generous top padding (y=444..730) so "Perang Meluas!" never touches castle name above
    patch_box(out, (112, 444, 178, 730), "Perang Meluas!", font_path=FONT_SERIF,
              fill=(255, 220, 150, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    # Col 2 top: exact 2 JP UV segments — y=22..188 (を撃破) = "Kalah!", y=230..320 (にて) = "di"
    patch_box(out, (202, 22, 264, 188), "Kalah!", font_path=FONT_SERIF,
              fill=(245, 245, 248, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=5)
    patch_box(out, (202, 230, 264, 320), "di", font_path=FONT_SERIF,
              fill=(245, 245, 248, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=5)
    patch_box(out, (194, 392, 260, 558), "Pecah!", font_path=FONT_SERIF,
              fill=(255, 190, 120, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.11,
              vertical=True, pad=5)
    # Bottom outcomes & routes
    patch_box(out, (6, 804, 120, 1018), "MENANG", font_path=FONT_SERIF,
              fill=(255, 238, 170, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    patch_box(out, (132, 804, 242, 1018), "GUGUR", font_path=FONT_SERIF,
              fill=(255, 150, 150, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    patch_box(out, (254, 804, 348, 1018), "di", font_path=FONT_SERIF,
              fill=(245, 245, 248, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    patch_box(out, (434, 616, 504, 1016), "Rute Drama Baru", font_path=FONT_SERIF,
              fill=(255, 240, 190, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    patch_box(out, (512, 616, 594, 1016), "Rute Anime Baru", font_path=FONT_SERIF,
              fill=(200, 232, 255, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    return out


def build_seiryoku_004(orig: Image.Image) -> Image.Image:
    """Post-battle banner: '敵勢力に動きあり' -> 'Pasukan Musuh Bergerak!'."""
    out = _clear_rects(orig, [(0, 0, 834, 420)])
    patch_box(
        out, (16, 20, 818, 400),
        "PASUKAN MUSUH\nBERGERAK!",
        font_path=FONT_SERIF,
        fill=(245, 245, 250, 255),
        stroke_fill=(10, 12, 18, 255),
        stroke_ratio=0.08,
        glow_color=(255, 190, 120, 140),
        glow_radius=3.0,
        vertical=False,
        pad=10,
    )
    return out


def build_seiryoku_005(orig: Image.Image) -> Image.Image:
    """Post-battle status phrase grid (8 cols x 3 vertical slots per col on 1024x1024)."""
    out = _clear_full(orig)
    cols_text = [
        ["Dikuasai", "Dipukul Mundur", "Kabur dari"],
        ["Didominasi", "Dikalahkan", "Bertemu"],
        ["Menyebar di", "Hancur di", "Terlibat"],
        ["Ditaklukkan", "Dirampas", "Didapat"],
        ["Sukses di", "Kabur dari", "Mengetahui"],
        ["Kejam di", "Berlaga dengan", "Bersama"],
        ["Tuntas", "Dikuasai Penuh", ""],
        ["Menghadap", "Jalan-jalan", ""],
    ]
    row_ys = [(12, 336), (348, 672), (684, 1012)]
    for ci, phrases in enumerate(cols_text):
        x0 = ci * 128 + 10
        x1 = (ci + 1) * 128 - 10
        for ri, txt in enumerate(phrases):
            if not txt:
                continue
            y0, y1 = row_ys[ri]
            patch_box(
                out, (x0, y0, x1, y1), txt,
                font_path=FONT_SERIF,
                fill=(240, 242, 248, 255),
                stroke_fill=(10, 12, 18, 255),
                stroke_ratio=0.10,
                vertical=True,
                pad=6,
            )
    return out


def build_otazunemono_000(orig: Image.Image) -> Image.Image:
    """Wanted Fugitive Bingo labels: 達成! ('Tercapai!'), あと人! ('Sisa'), difficulty seals."""
    out = _clear_rects(orig, [
        (1096, 760, 1222, 828),
        (876, 872, 1020, 940),
    ])
    patch_box(out, (1098, 762, 1220, 826), "Tercapai!", font_path=FONT_SERIF,
              fill=(255, 240, 160, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.11,
              vertical=False, pad=4)
    patch_box(out, (878, 874, 1018, 938), "Sisa:", font_path=FONT_SERIF,
              fill=(255, 245, 220, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.11,
              vertical=False, pad=4)
    # Paint difficulty vertical banners preserving parchment interior
    for dbox, sxy, dtxt in [
        ((1294, 72, 1394, 304), (1302, 86), "Normal"),
        ((1416, 56, 1518, 320), (1426, 72), "Sulit"),
        ((1548, 72, 1648, 304), (1558, 86), "Ekstrem"),
        ((1672, 40, 1776, 320), (1682, 56), "Basara"),
        ((1884, 592, 1978, 738), (1894, 608), "Ten"),
    ]:
        out = _fill_plate_patch(
            out, dbox, sxy, dtxt,
            exact_sample=True, font_path=FONT_SERIF,
            fill=(28, 24, 20, 255), stroke_fill=(240, 232, 205, 190),
            stroke_ratio=0.06, vertical=True, pad=6,
        )
    return out
