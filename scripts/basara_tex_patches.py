# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""Atlas and character nameplate patch definitions for Basara 4 Sumeragi PS4 UI textures."""
import numpy as np
from PIL import Image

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

# Verified uniform 9-row (512x512, 56px per row) HUD skill textures (waza_NNN_ID_HQ_ps4)
# Rows: 0,1,2 = active skills | 3 = banner tagline | 4,5,6,7,8 = remaining skills
WAZA_NAMES: dict[int, list[str]] = {
    0: [
        "WAR DANCE",
        "HELL DRAGON",
        "TESTAMENT",
        "Hancurkan musuh dengan Enam Cakar!",
        "PHANTOM DIVE",
        "DEATH FANG",
        "JET-X",
        "MAGNUM STEP",
        "CRAZY STORM",
    ],
    1: [
        "Gurenkyaku",
        "Nekketsu Daifunka",
        "Koen",
        "Bakar medan laga dengan tombak kembar!",
        "Daisharin",
        "Hibashiri",
        "Rekka",
        "Ohoraku",
        "Senryo Hanabi",
    ],
    2: [
        "Zanmetsu",
        "Kyoko",
        "Zanshu",
        "Tebas cepat demi membalas dendam!",
        "Battogiri",
        "Danzai",
        "Gokoku",
        "Zankai",
        "Ukkutsu",
    ],
    3: [
        "Aoi no Kiwami",
        "Taishin Banjaku",
        "Kizuna Ichigan",
        "Hancurkan musuh dengan kekuatan ikatan!",
        "Konshin Ichigeki",
        "Tendozuki",
        "Koga Genten",
        "Yoganwari",
        "Kochi no Ranbu",
    ],
    4: [
        "Sodan: Kawasemi",
        "Setsudan: Kaitsuburi",
        "Endan: Yatagarasu",
        "Kuasai perang dengan ragam senjata api!",
        "Tengeki",
        "Shodan: Kurotsugumi",
        "Sodan: Joubitaki",
        "Kadan: Hirenjaku",
        "Rendan: Sankouchou",
    ],
    5: [
        "Wazawai Tenjite",
        "Utsusemi",
        "Yakubara",
        "Giling musuh dengan bola besi berat!",
        "Hakai no Tsuchi",
        "Unmei no Wa",
        "Fugai",
        "Danzai no Kusari",
        "Metsu no Hi",
    ],
    6: [
        "Toromeku Ichidai",
        "Koi no Kakehashi",
        "Mugen no Tsuki",
        "Guncang medan laga dengan jurus cinta!",
        "Koitsuzuri",
        "Hitomebore",
        "Yumeutsutsu",
        "Oshioki",
        "Koi no Kakurenbo",
    ],
}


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
    """Horizontal nameplate centered at cx=160 inside x=[0..320] (Game UV crop)."""
    out = _clear_full(orig)
    names = CHARACTER_NAMES[cid]
    # Right edge pulled in 4px (centre shifts ~2px left) so long names clear the weapon icon
    row_boxes = [
        (60, 8, 300, 56),
        (60, 64, 300, 120),
        (60, 126, 300, 184),
    ]
    for idx, name in enumerate(names[: len(row_boxes)]):
        patch_box(
            out,
            row_boxes[idx],
            name,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            align="center",
            pad=3,
        )
    return out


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


def build_waza(orig: Image.Image, cid: int) -> Image.Image:
    """Uniform 9-row (512x512) HUD battle skill list texture (waza_NNN_ID_HQ_ps4)."""
    names = WAZA_NAMES[cid]
    if cid == 0:
        # Preserve original crisp English skill rows on Date Masamune; replace only row 3 tagline
        out = orig.copy()
        out = _fill_plate_patch(
            out, (8, 174, 504, 218), (0, 0), names[3],
            solid_rgba=(0, 0, 0, 255),
            font_path=FONT_SERIF, fill=(255, 255, 255, 255),
            stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09,
            align="center", pad=4,
        )
        return out
    out = _clear_full(orig)
    # Exact uniform 56px row spacing measured from pl004 waza_004_ID_HQ_ps4
    row_ranges = [
        (4, 52), (60, 108), (116, 164),
        (172, 220),
        (228, 276), (284, 332), (340, 388), (396, 444), (452, 500),
    ]
    for idx, (y0, y1) in enumerate(row_ranges):
        if idx >= len(names):
            break
        if idx == 3:
            out = _fill_plate_patch(
                out, (8, y0, 504, y1), (0, 0), names[idx],
                solid_rgba=(0, 0, 0, 255),
                font_path=FONT_SERIF, fill=(255, 255, 255, 255),
                stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09,
                align="center", pad=4,
            )
        else:
            patch_box(
                out, (12, y0, 496, y1), names[idx],
                font_path=FONT_SERIF, fill=(235, 238, 245, 255),
                stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09,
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
    out = _clear_full(orig)
    accent = _sample_accent_color(orig)
    names = CHARACTER_NAMES[cid]
    patch_box(
        out,
        (32, 32, 480, 224),
        names[0],
        font_path=FONT_SERIF,
        fill=(245, 245, 248, 255),
        accent_first=accent,
        stroke_fill=(10, 12, 18, 255),
        stroke_ratio=0.08,
        vertical=False,
        align="center",
        pad=6,
    )
    if orig.width >= 1024 and len(names) >= 3:
        patch_box(
            out,
            (544, 32, 992, 224),
            names[2],
            font_path=FONT_SERIF,
            fill=(245, 245, 248, 255),
            accent_first=accent,
            stroke_fill=(10, 12, 18, 255),
            stroke_ratio=0.08,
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
    from PIL import ImageDraw, ImageFont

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
        ((10, 466, 128, 510), "Koban"),
        ((152, 466, 308, 510), "Inro Penguat"),
        ((330, 466, 418, 510), "Asah"),
        ((440, 466, 528, 510), "Baja"),
        ((550, 466, 684, 510), "Palu"),
        ((800, 466, 848, 510), "x"),
    ]:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(240, 236, 222, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.10,
            vertical=False,
            align="left" if txt in ("Asah", "Baja", "Palu") else "center",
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
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.12,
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
        ((770, 6, 958, 60), "Hadiah", (245, 245, 248, 255)),
        ((770, 68, 938, 122), "Hadiah", (245, 245, 248, 255)),
        ((768, 128, 896, 186), "Peringkat", (245, 245, 248, 255)),
        ((768, 188, 936, 232), "Bonus", (245, 245, 248, 255)),
        ((772, 237, 964, 281), "Kesulitan", (245, 245, 248, 255)),
        ((978, 240, 1020, 278), "Ten", (245, 245, 248, 255)),
        ((768, 288, 864, 336), "Normal", (245, 245, 248, 255)),
        ((868, 288, 996, 336), "Sulit", (245, 245, 248, 255)),
        ((768, 338, 864, 386), "Ekstrem", (245, 245, 248, 255)),
        ((868, 338, 996, 386), "Basara", (245, 245, 248, 255)),
        ((772, 394, 956, 440), "Shogun", (255, 232, 130, 255)),
        ((772, 452, 936, 500), "Daimyo", (245, 245, 248, 255)),
        ((772, 512, 892, 562), "Samurai", (245, 245, 248, 255)),
        ((906, 512, 1014, 562), "Ashigaru", (245, 245, 248, 255)),
        ((772, 572, 892, 620), "Kapten", (245, 245, 248, 255)),
        ((906, 572, 1014, 620), "Ronin", (245, 245, 248, 255)),
        ((2, 704, 198, 762), "Daftar Hadiah", (255, 255, 255, 255)),
        ((204, 704, 566, 762), "Bingo Buronan", (255, 255, 255, 255)),
        ((594, 708, 744, 752), "Aksi Partner", (255, 255, 255, 255)),
        ((748, 704, 830, 762), "Auto", (255, 255, 255, 255)),
        ((834, 704, 932, 762), "Perintah", (255, 255, 255, 255)),
        ((4, 956, 194, 1020), "Daftar Hadiah", (240, 240, 244, 255)),
        ((198, 956, 558, 1020), "Bingo Buronan", (240, 240, 244, 255)),
    ]
    for box, txt, col in right_items:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=col,
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.15 if txt in ("Hadiah", "Kesulitan") else 0.11,
            vertical=False,
            pad=5,
        )
    return out


def build_mode_018(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [(0, 442, 236, 512)])
    patch_box(
        out,
        (8, 448, 160, 504),
        "Ganti",
        font_path=FONT_SERIF,
        fill=(245, 245, 248, 255),
        stroke_fill=(8, 10, 16, 255),
        stroke_ratio=0.09,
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
    out = _fill_plate_patch(out, (194, 226, 488, 284), (34, 240), "Ganti Saat Tempur",
                            exact_sample=True, font_path=FONT_SANS, fill=(255, 226, 120, 255),
                            stroke_fill=(12, 16, 24, 255), stroke_ratio=0.09, pad=3)
    # Wipe the stray vertical 'I' sliver right of the Basara Art plate
    out = _clear_rects(out, [(396, 280, 412, 330)])
    out = _fill_plate_patch(out, (194, 282, 396, 326), (0, 0), "Basara Art",
                            solid_rgba=(18, 22, 30, 235), font_path=FONT_SANS, fill=(255, 255, 255, 255),
                            stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09, pad=3)
    out = _fill_plate_patch(out, (92, 378, 248, 430), (0, 0), "Basara Art",
                            solid_rgba=(18, 22, 30, 235), font_path=FONT_SANS, fill=(255, 255, 255, 255),
                            stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09, pad=3)
    out = _fill_plate_patch(out, (320, 378, 486, 430), (0, 0), "Basara Art",
                            solid_rgba=(18, 22, 30, 235), font_path=FONT_SANS, fill=(255, 255, 255, 255),
                            stroke_fill=(8, 10, 16, 255), stroke_ratio=0.09, pad=3)
    out = _fill_plate_patch(out, (70, 444, 446, 496), (34, 240), "*Saat tombol default",
                            exact_sample=True, font_path=FONT_SANS, fill=(245, 245, 248, 255),
                            stroke_fill=(12, 16, 24, 255), stroke_ratio=0.09, pad=3)
    return out


def build_setup_007(orig: Image.Image) -> Image.Image:
    out = _clear_rects(orig, [
        (0, 0, 320, 294),
        (160, 224, 306, 294),
        (760, 64, 892, 174),
        (728, 200, 892, 314),
        (896, 0, 1024, 260),
        (392, 432, 594, 496),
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
        ((396, 434, 588, 490), "Pilih Banyak"),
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
            pad=2,
        )
    # Paint ribbon & pill button interiors preserving colored backgrounds
    ribbons = [
        ((362, 6, 488, 52), (370, 28), "Bahan", (255, 255, 255, 255), (10, 12, 18, 255)),
        ((362, 70, 488, 116), (370, 92), "Terpasang", (255, 255, 255, 255), (10, 12, 18, 255)),
        ((362, 134, 488, 180), (370, 156), "Dasar", (255, 255, 255, 255), (10, 12, 18, 255)),
        ((524, 6, 634, 52), (534, 28), "Bongkar", (255, 255, 255, 255), (10, 12, 18, 255)),
        ((524, 70, 634, 116), (534, 92), "Perkuat", (255, 255, 255, 255), (10, 12, 18, 255)),
        ((524, 134, 634, 180), (534, 156), "Didapat", (255, 255, 255, 255), (10, 12, 18, 255)),
        ((296, 322, 404, 364), (300, 340), "Semua", (20, 22, 26, 255), (245, 245, 245, 180)),
        ((422, 322, 530, 364), (428, 340), "Senjata", (20, 22, 26, 255), (245, 245, 245, 180)),
        ((548, 322, 656, 364), (554, 340), "Penguat", (20, 22, 26, 255), (245, 245, 245, 180)),
        ((296, 382, 404, 424), (300, 400), "Kartu", (20, 22, 26, 255), (245, 245, 245, 180)),
        ((422, 382, 530, 424), (428, 400), "BGM", (20, 22, 26, 255), (245, 245, 245, 180)),
        ((548, 382, 656, 424), (554, 400), "Dialog", (20, 22, 26, 255), (245, 245, 245, 180)),
    ]
    for rbox, sxy, rtxt, fg, st in ribbons:
        out = _fill_plate_patch(
            out, rbox, sxy, rtxt,
            font_path=FONT_SANS, fill=fg, stroke_fill=st, stroke_ratio=0.08, pad=2,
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
            stroke_fill=(12, 10, 8, 255),
            stroke_ratio=0.08,
            glow_color=gold_glow,
            glow_radius=4.0,
            vertical=False,
            pad=4,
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
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.12,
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
        (0, 696, 512, 764),
        (254, 552, 642, 616),
    ])
    items = [
        ((4, 2, 252, 54), "Palu Hoki"),
        ((4, 64, 252, 120), "Batu Asah"),
        ((4, 128, 252, 184), "Baja"),
        ((4, 192, 252, 248), "Koban"),
        ((68, 268, 186, 308), "Stok:"),
        ((4, 384, 252, 440), "Total"),
        ((4, 448, 252, 504), "Biaya"),
        ((4, 512, 252, 568), "Item Didapat"),
        ((4, 574, 252, 644), "MULAI"),
        ((264, 20, 348, 60), "Asah"),
        ((264, 99, 348, 140), "Baja"),
        ((264, 179, 360, 219), "Palu"),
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
            align="left" if (box[0] >= 256 and txt in ("Asah", "Baja", "Palu")) or txt == "Stok:" else "center",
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
    out = _clear_rects(orig, [(40, 0, 450, 322), (508, 0, 1024, 322)])
    gold_glow = (255, 200, 75, 200)
    norm = [
        ((56, 2, 444, 56), "Pengaturan"),
        ((56, 60, 444, 120), "Kontroler"),
        ((56, 124, 444, 184), "Pintasan"),
        ((56, 188, 444, 244), "Atur Tombol"),
        ((514, 190, 758, 248), "Panduan"),
        ((514, 256, 758, 316), "Pengaturan"),
    ]
    for box, txt in norm:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SERIF,
            fill=(255, 255, 255, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            pad=3,
        )
    glows = [
        ((56, 250, 444, 318), "Pengaturan"),
        ((514, 2, 1018, 86), "Kontroler"),
        ((514, 98, 1018, 184), "Pintasan"),
    ]
    for box, txt in glows:
        patch_box(
            out,
            box,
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
    return out


def build_settei_003(orig: Image.Image) -> Image.Image:
    # Exact row spans across 10 rows (clear completely, preserving ON/OFF top right & L1+X+R button icons)
    out = _clear_rects(orig, [
        (0, 0, 780, 304),
        (0, 304, 592, 512),
        (586, 320, 1024, 444),
        (780, 96, 1024, 350),
    ])
    # Exact y centers for rows 0..9 observed in settei_003_grid.png (y pitch ~49px)
    rows = [
        (0, 46), (48, 94), (96, 144), (146, 194), (196, 244),
        (246, 296), (298, 348), (350, 396), (398, 444), (446, 502),
    ]
    left_labels = [
        "Volume BGM", "Volume SFX", "Volume Suara", "Tampilkan Bar HP", "Lewati Panduan",
        "Kamera Atas/Bawah", "Kamera Kiri/Kanan", "Kamera Tangkis", "Tombol Tangkis", "Auto Lock-On",
    ]
    for (y0, y1), txt in zip(rows, left_labels):
        patch_box(
            out,
            (4, y0, 338, y1),
            txt,
            font_path=FONT_SANS,
            fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            align="left",
            pad=2,
        )
    mid_exact = [
        ((352, 0, 570, 46), "Serangan Biasa"),
        ((352, 48, 570, 94), "Skill Khas 1"),
        ((352, 96, 570, 144), "Basara Attack"),
        ((352, 146, 570, 194), "Lompat"),
        ((352, 196, 468, 244), "Tangkis"),
        ((474, 196, 650, 244), "Skill Khas 2"),
        ((352, 246, 504, 296), "Perintah Rekan"),
        ((508, 246, 668, 296), "Ganti Rekan"),
        ((674, 246, 770, 296), "Aksi"),
        ((352, 298, 570, 348), "Basara Art"),
        ((352, 350, 668, 396), "Basara Art Berikut"),
        ((674, 350, 830, 396), "Perintah"),
        ((834, 350, 1018, 396), "Ganti Rekan"),
        ((352, 398, 668, 444), "Basara Art Sebelum"),
        ((674, 398, 840, 444), "Sengoku Drive"),
        ((844, 398, 1018, 444), "Aktifkan"),
        ((352, 446, 474, 502), "Kosong"),
        ((478, 446, 680, 502), "Kamera Skill"),
    ]
    right_exact = [
        ((790, 114, 1018, 162), "Mulai Ke-2"),
        ((790, 166, 1018, 214), "Normal"),
        ((790, 218, 1018, 264), "Terbalik"),
        ((790, 268, 1018, 314), "Prioritas Tangkis"),
        ((790, 318, 1018, 364), "Prioritas Hindar"),
    ]
    for box, txt in mid_exact + right_exact:
        patch_box(
            out,
            box,
            txt,
            font_path=FONT_SANS,
            fill=(245, 245, 248, 255),
            stroke_fill=(8, 10, 16, 255),
            stroke_ratio=0.09,
            vertical=False,
            align="left" if box[0] < 780 else "center",
            pad=2,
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
            stroke_fill=(12, 10, 8, 255), stroke_ratio=0.09,
            glow_color=gold_glow, glow_radius=3.5, vertical=False, pad=6,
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
            stroke_fill=(8, 10, 16, 255), stroke_ratio=0.10,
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
    # Left vertical event banners
    patch_box(out, (8, 8, 92, 382), "Buronan Muncul!", font_path=FONT_SERIF,
              fill=(255, 240, 180, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    patch_box(out, (8, 392, 96, 760), "Babak Selesai", font_path=FONT_SERIF,
              fill=(255, 255, 255, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    patch_box(out, (108, 8, 182, 382), "Maju ke", font_path=FONT_SERIF,
              fill=(245, 245, 248, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    patch_box(out, (108, 392, 182, 760), "Perang Meluas!", font_path=FONT_SERIF,
              fill=(255, 220, 150, 255), stroke_fill=(10, 12, 18, 255), stroke_ratio=0.10,
              vertical=True, pad=6)
    patch_box(out, (194, 8, 256, 382), "Kalahkan di", font_path=FONT_SERIF,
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
