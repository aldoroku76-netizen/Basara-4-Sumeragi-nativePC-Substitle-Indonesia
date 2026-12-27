# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Timotius (aldoroku76-netizen)

"""Cutscene/Movie Indonesian Subtitle Pipeline (extract via WinRT OCR + translate + GPU NVENC apply)."""
import argparse
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATCH_VERSION = "1.3.0"
SUB_BAND_Y0_FRAC, SUB_BAND_Y1_FRAC = 0.76, 0.97
SUB_BAND_X0_FRAC, SUB_BAND_X1_FRAC = 0.04, 0.96
SAMPLE_FPS = 4.0


def find_ffmpeg() -> str | None:
    """Auto-detect ffmpeg on PATH, tools/, bin/, or common WinGet install locations."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in (
        ROOT / "tools" / "ffmpeg.exe",
        ROOT / "bin" / "ffmpeg.exe",
        Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
    ):
        if cand.is_file():
            return str(cand)
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        winget_dir = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if winget_dir.is_dir():
            for p in winget_dir.rglob("ffmpeg.exe"):
                return str(p)
    return None


def probe_video_encoder(ffmpeg_bin: str) -> tuple[str, list[str]]:
    """Select fastest PS4 sceAvPlayer-compatible H.264 encoder (bf=0, High@L4.0, tv range, ~8 Mbps)."""
    candidates = [
        ("h264_nvenc", [
            "-c:v", "h264_nvenc", "-preset", "p4", "-profile:v", "high", "-level:v", "4.0",
            "-bf", "0", "-rc", "vbr", "-cq", "22", "-b:v", "8M", "-maxrate", "9.5M", "-bufsize", "12M",
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-g", "30",
            "-r", "30000/1001", "-video_track_timescale", "30000",
        ]),
        ("h264_amf", [
            "-c:v", "h264_amf", "-quality", "balanced", "-profile:v", "high", "-level:v", "4.0",
            "-bf", "0", "-rc", "vbr_peak", "-b:v", "8M", "-maxrate", "9.5M", "-bufsize", "12M",
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-g", "30",
            "-r", "30000/1001", "-video_track_timescale", "30000",
        ]),
        ("h264_qsv", [
            "-c:v", "h264_qsv", "-preset", "veryfast", "-profile:v", "high", "-level:v", "4.0",
            "-bf", "0", "-b:v", "8M", "-maxrate", "9.5M", "-bufsize", "12M",
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-g", "30",
            "-r", "30000/1001", "-video_track_timescale", "30000",
        ]),
        ("libx264", [
            "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-level:v", "4.0",
            "-bf", "0", "-crf", "21", "-maxrate", "9.5M", "-bufsize", "12M",
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-g", "30",
            "-r", "30000/1001", "-video_track_timescale", "30000", "-x264-params", "aud=1",
        ]),
    ]
    for name, flags in candidates:
        cmd = [
            ffmpeg_bin, "-v", "error", "-f", "lavfi",
            "-i", "color=c=black:s=256x256:d=0.1:r=30000/1001",
            *flags, "-frames:v", "1", "-f", "null", "-",
        ]
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode == 0:
            return name, flags
    return "libx264", candidates[-1][1]


def _get_stream_map_args(mp4_path: Path) -> list[str]:
    """Preserve exact original stream order (audio,video on evm* vs video,audio on evp*/evs*)."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "stream=index,codec_type", "-of", "json", str(mp4_path)],
            capture_output=True, text=True,
        )
        try:
            streams = json.loads(r.stdout).get("streams", [])
            if streams and streams[0].get("codec_type") == "audio":
                return ["-map", "0:a:0", "-map", "0:v:0"]
        except Exception:
            pass
    return ["-map", "0:v:0", "-map", "0:a:0"]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _get_video_dims(mp4_path: Path) -> tuple[int, int]:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(mp4_path)],
            capture_output=True, text=True,
        )
        try:
            st = json.loads(r.stdout).get("streams", [])
            if st:
                return int(st[0]["width"]), int(st[0]["height"])
        except Exception:
            pass
    return 1920, 1080


def _get_video_fps(mp4_path: Path) -> str:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", str(mp4_path)],
            capture_output=True, text=True,
        )
        if r.returncode == 0 and "/" in r.stdout:
            fr = r.stdout.strip().splitlines()[0].strip()
            if fr and fr != "0/0":
                return fr
    return "30000/1001"


def _extract_subtitle_frames_one(args: tuple[str, Path, Path]) -> tuple[str, list[tuple[float, str, list[int] | None]]]:
    """Sample lower subtitle strip densely (4 fps), binarize outlined-white text, and record exact full-frame bbox."""
    import numpy as np
    from PIL import Image

    ffmpeg_bin, mp4_path, tmp_dir = args
    vid_w, vid_h = _get_video_dims(mp4_path)
    crop_x = int(vid_w * SUB_BAND_X0_FRAC)
    crop_y = int(vid_h * SUB_BAND_Y0_FRAC)
    crop_w = int(vid_w * (SUB_BAND_X1_FRAC - SUB_BAND_X0_FRAC))
    crop_h = int(vid_h * (SUB_BAND_Y1_FRAC - SUB_BAND_Y0_FRAC))

    vid_tmp = tmp_dir / mp4_path.stem
    vid_tmp.mkdir(parents=True, exist_ok=True)
    pat = str(vid_tmp / "f_%05d.png")
    cmd = [
        ffmpeg_bin, "-v", "error", "-i", str(mp4_path),
        "-vf", f"fps={SAMPLE_FPS},crop={crop_w}:{crop_h}:{crop_x}:{crop_y}",
        pat,
    ]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        return mp4_path.name, []

    kept: list[tuple[float, str, list[int] | None]] = []
    prev_small = None
    for idx, fp in enumerate(sorted(vid_tmp.glob("f_*.png"))):
        t_sec = round(idx / SAMPLE_FPS, 2)
        im = Image.open(fp).convert("RGB")
        arr = np.array(im, dtype=np.int16)
        r_c, g_c, b_c = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        max_c = np.maximum(np.maximum(r_c, g_c), b_c)
        min_c = np.minimum(np.minimum(r_c, g_c), b_c)
        # White subtitle glyph core (low saturation, high luminance)
        white = (r_c > 210) & (g_c > 210) & (b_c > 210) & ((max_c - min_c) < 28)
        n_white = int(white.sum())
        if n_white < 160 or n_white > 95000:
            fp.unlink(missing_ok=True)
            prev_small = None
            continue
        # Adjacent dark outline check within 3 px (vectorized shifts)
        dark = (r_c < 72) & (g_c < 72) & (b_c < 72)
        padded = np.pad(dark, 3, mode="constant", constant_values=False)
        ch, cw = dark.shape
        near_dark = (
            padded[3 : 3 + ch, 0:cw]
            | padded[3 : 3 + ch, 6 : 6 + cw]
            | padded[0:ch, 3 : 3 + cw]
            | padded[6 : 6 + ch, 3 : 3 + cw]
            | padded[1 : 1 + ch, 1 : 1 + cw]
            | padded[1 : 1 + ch, 5 : 5 + cw]
            | padded[5 : 5 + ch, 1 : 1 + cw]
            | padded[5 : 5 + ch, 5 : 5 + cw]
        )
        outlined = white & near_dark
        n_out = int(outlined.sum())
        if n_out < 180 or n_out > 85000:
            fp.unlink(missing_ok=True)
            prev_small = None
            continue

        # Robust tight bbox filtering isolated 1-pixel speckles
        row_cnt = outlined.sum(axis=1)
        col_cnt = outlined.sum(axis=0)
        ys = np.where(row_cnt >= 3)[0]
        xs = np.where(col_cnt >= 2)[0]
        if len(ys) < 6 or len(xs) < 12:
            fp.unlink(missing_ok=True)
            prev_small = None
            continue
        lx0, lx1 = int(xs.min()), int(xs.max())
        ly0, ly1 = int(ys.min()), int(ys.max())
        bw, bh = lx1 - lx0 + 1, ly1 - ly0 + 1
        if bh > int(vid_h * 0.16) or bw < 20:
            fp.unlink(missing_ok=True)
            prev_small = None
            continue
        full_bbox = [crop_x + lx0, crop_y + ly0, bw, bh]

        # Compare downsampled outlined mask to reuse identical frames without redundant OCR
        small = outlined[::4, ::4].astype(np.float32)
        if prev_small is not None and float(np.mean(np.abs(small - prev_small)) * 100.0) < 0.25:
            kept.append((t_sec, "__SAME__", full_bbox))
            fp.unlink(missing_ok=True)
            continue
        prev_small = small

        # Save 2x upscaled high-contrast binarized crop (black text on white bg + padding) for clean WinRT OCR
        sx0 = max(0, lx0 - 12)
        sy0 = max(0, ly0 - 12)
        sx1 = min(cw, lx1 + 13)
        sy1 = min(ch, ly1 + 13)
        sub_mask = white[sy0:sy1, sx0:sx1]
        # Keep only white pixels near the subtitle band's dark outline (dilate outlined region slightly)
        sub_out = outlined[sy0:sy1, sx0:sx1]
        op = np.pad(sub_out, 2, mode="constant", constant_values=False)
        sh_m, sw_m = sub_out.shape
        near_out = np.zeros_like(sub_out)
        for dy in range(5):
            for dx in range(5):
                near_out |= op[dy : dy + sh_m, dx : dx + sw_m]
        glyph = sub_mask & near_out
        bw_arr = np.where(glyph, 0, 255).astype(np.uint8)
        bin_im = Image.fromarray(bw_arr, mode="L")
        # Add generous quiet margin and upscale 2x for crisp WinRT OCR on serif hardsubs
        pad_px = 18
        padded_im = Image.new("L", (bin_im.width + pad_px * 2, bin_im.height + pad_px * 2), 255)
        padded_im.paste(bin_im, (pad_px, pad_px))
        up_im = padded_im.resize((padded_im.width * 2, padded_im.height * 2), Image.Resampling.BICUBIC)
        out_p = vid_tmp / f"ocr_{idx:05d}.png"
        up_im.save(out_p)
        fp.unlink(missing_ok=True)
        kept.append((t_sec, str(out_p), full_bbox))
    return mp4_path.name, kept


def _run_winrt_ocr_batch(img_paths: list[str]) -> dict[str, str]:
    """Run Windows WinRT OcrEngine (en-US) in a single PowerShell session for all candidate strips."""
    if not img_paths:
        return {}
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        for p in img_paths:
            tf.write(p + "\n")
        list_path = tf.name

    out_json_path = list_path + ".json"
    ps_script = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Storage.FileAccessMode, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]
$lang = [Windows.Globalization.Language]::new("en-US")
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }

$paths = Get-Content -LiteralPath $args[0] -Encoding UTF8
$results = @{}
foreach ($p in $paths) {
    if (-not (Test-Path -LiteralPath $p)) { continue }
    try {
        $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($p)) ([Windows.Storage.StorageFile])
        $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bmp = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $ocr = Await ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
        $results[$p] = $ocr.Text
        $stream.Dispose()
    } catch {
        $results[$p] = ""
    }
}
$results | ConvertTo-Json -Compress | Set-Content -LiteralPath $args[1] -Encoding UTF8
"""
    ps_path = list_path + ".ps1"
    Path(ps_path).write_text(ps_script, encoding="utf-8")
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps_path, list_path, out_json_path],
            check=True,
        )
        raw = Path(out_json_path).read_text(encoding="utf-8-sig")
        return json.loads(raw) if raw.strip() else {}
    finally:
        for fp in (list_path, out_json_path, ps_path):
            Path(fp).unlink(missing_ok=True)


_OCR_FIXES = [
    (r"\bbecanne\b", "became"),
    (r"\bBecanne\b", "Became"),
    (r"\beverytilne\b", "everytime"),
    (r"\bEverytilne\b", "Everytime"),
    (r"\btilne\b", "time"),
    (r"\bTilne\b", "Time"),
    (r"\btilnes\b", "times"),
    (r"\bI'ni\b", "I'm"),
    (r"\bi'ni\b", "I'm"),
    (r"\bniy\b", "my"),
    (r"\bNiy\b", "My"),
    (r"\bfroni\b", "from"),
    (r"\bFroni\b", "From"),
    (r"\bconie\b", "come"),
    (r"\bConie\b", "Come"),
    (r"\bnianie\b", "name"),
    (r"\bnanie\b", "name"),
    (r"\bsanie\b", "same"),
    (r"\bgarnie\b", "game"),
    (r"\bganie\b", "game"),
    (r"\bsonie\b", "some"),
    (r"\bSonie\b", "Some"),
    (r"\bhiniself\b", "himself"),
    (r"\bthernselves\b", "themselves"),
    (r"\bI-I", "H"),
    (r"\bvv", "w"),
    (r"\bVv", "W"),
    (r"\brn(?=[aeiouy])", "m"),
    (r"\bvh(?=[eao])", "th"),
    (r"\bVh(?=[eao])", "Th"),
]


def _clean_ocr_text(txt: str) -> str:
    txt = re.sub(r"\s+", " ", txt or "").strip()
    txt = txt.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    txt = txt.replace("—", "-").replace("–", "-").replace("…", "...")
    txt = "".join(c for c in txt if 32 <= ord(c) <= 126)
    txt = txt.strip(" |~`^_")
    for pat, repl in _OCR_FIXES:
        txt = re.sub(pat, repl, txt)
    txt = re.sub(r"\s{2,}", " ", txt).strip(" |~`^_")
    # Require >= 3 letters and mostly alpha/space so stray symbols/noise frames are discarded
    letters = len(re.findall(r"[A-Za-z]", txt))
    if letters < 3:
        return ""
    alpha_space = len(re.findall(r"[A-Za-z\s'.,!?-]", txt))
    if alpha_space / max(1, len(txt)) < 0.55:
        return ""
    return txt


def _norm_en_key(txt: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", txt.lower())


_BASARA_GLOSSARY = [
    (r"\bTanggal Masamune\b", "Date Masamune"),
    (r"\bTgl\.?\s*Masamune\b", "Date Masamune"),
    (r"\bKurma Masamune\b", "Date Masamune"),
    (r"\bSanada Yukimura\b", "Sanada Yukimura"),
    (r"\bOda Nobunaga\b", "Oda Nobunaga"),
    (r"\bTakeda Shingen\b", "Takeda Shingen"),
    (r"\bToyotomi Hideyoshi\b", "Toyotomi Hideyoshi"),
    (r"\bIshida Mitsunari\b", "Ishida Mitsunari"),
    (r"\bTokugawa Ieyasu\b", "Tokugawa Ieyasu"),
    (r"\bSaika Magoichi\b", "Saika Magoichi"),
    (r"\bIi Naotora\b", "Ii Naotora"),
    (r"\bAshikaga Yoshiteru\b", "Ashikaga Yoshiteru"),
    (r"\bsengoku\b", "Sengoku"),
]


def _apply_basara_glossary(txt: str) -> str:
    for pat, repl in _BASARA_GLOSSARY:
        txt = re.sub(pat, repl, txt, flags=re.IGNORECASE)
    return txt


def _gtx_request(query: str, retries: int = 3) -> str:
    url = (
        "https://translate.googleapis.com/translate_a/single?"
        + urllib.parse.urlencode({"client": "gtx", "sl": "en", "tl": "id", "dt": "t", "q": query})
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    last_err = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
            if isinstance(parsed, list) and parsed and isinstance(parsed[0], list):
                return "".join(seg[0] for seg in parsed[0] if seg and seg[0])
            raise RuntimeError(f"Unexpected gtx response shape: {str(parsed)[:120]}")
        except Exception as exc:
            last_err = exc
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"gtx translation failed after {retries} attempts: {last_err}")


def _translate_batch_en_to_id(texts: list[str]) -> dict[str, str]:
    """Translate unique English cutscene lines to natural Indonesian via gtx endpoint."""
    result: dict[str, str] = {}
    if not texts:
        return result
    chunk_size = 12
    for i in range(0, len(texts), chunk_size):
        chunk = texts[i : i + chunk_size]
        joined = "\n".join(chunk)
        translated_lines: list[str] = []
        try:
            raw_tr = _gtx_request(joined)
            split_tr = [ln.strip() for ln in raw_tr.splitlines()]
            if len(split_tr) == len(chunk) and all(split_tr):
                translated_lines = split_tr
        except Exception as exc:
            print(f"  [warn] batch {i}-{i+len(chunk)} gtx failed ({exc}), retrying per-line...", flush=True)
        if not translated_lines:
            for src in chunk:
                try:
                    tr_one = _gtx_request(src).replace("\n", " ").strip()
                    translated_lines.append(tr_one if tr_one else src)
                except Exception:
                    translated_lines.append(src)
                time.sleep(0.18)
        for src, tr in zip(chunk, translated_lines):
            tr = _apply_basara_glossary(str(tr))
            result[src] = _wrap_sub_id(tr)
        if (i + chunk_size) % 120 == 0 or (i + chunk_size) >= len(texts):
            print(f"  translated {min(i + chunk_size, len(texts))}/{len(texts)} unique cues", flush=True)
        time.sleep(0.25)

    # Strict verification guard: fail loudly if too many lines stayed English
    eligible = [s for s in texts if len(s) >= 8]
    if eligible:
        changed = sum(
            1 for s in eligible
            if result.get(s, "").replace("\\N", " ").strip().lower() != s.strip().lower()
        )
        ratio = changed / len(eligible)
        print(f"  translation ratio (len>=8): {changed}/{len(eligible)} ({ratio*100:.1f}%)", flush=True)
        if ratio < 0.85:
            raise RuntimeError(
                f"Translation verification failed: only {changed}/{len(eligible)} ({ratio*100:.1f}%) cues changed from English (<85%)."
            )
    return result


def _wrap_sub_id(text: str, max_line: int = 54) -> str:
    text = text.replace("…", "...").replace("—", "-").replace("–", "-")
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = "".join(c for c in text if 32 <= ord(c) <= 126)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_line:
        return text
    # Wrap cleanly into <= 2 balanced lines
    words = text.split(" ")
    mid = len(text) // 2
    best_i, best_d = 1, 9999
    cur = 0
    for i in range(1, len(words)):
        cur += len(words[i - 1]) + (1 if i > 1 else 0)
        d = abs(cur - mid)
        if d < best_d:
            best_d = d
            best_i = i
    l1 = " ".join(words[:best_i])
    l2 = " ".join(words[best_i:])
    if len(l1) > max_line + 14 or len(l2) > max_line + 14:
        return l1[:max_line + 10] + "\\N" + l2[:max_line + 10]
    return l1 + "\\N" + l2


def _union_bbox(b1: list[int] | None, b2: list[int] | None) -> list[int] | None:
    if not b1:
        return list(b2) if b2 else None
    if not b2:
        return list(b1)
    x0 = min(b1[0], b2[0])
    y0 = min(b1[1], b2[1])
    x1 = max(b1[0] + b1[2], b2[0] + b2[2])
    y1 = max(b1[1] + b1[3], b2[1] + b2[3])
    return [x0, y0, x1 - x0, y1 - y0]


def cmd_extract(args) -> int:
    t0 = time.perf_counter()
    ffmpeg_bin = find_ffmpeg()
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg not found on PATH or local tools/bin/")
    movie_dir = Path(args.game_dir) / "nativePS4" / "movie"
    only_filter = {x.strip() for x in (getattr(args, "only", "") or "").split(",") if x.strip()}
    mp4s = [p for p in sorted(movie_dir.glob("*.mp4")) if (not only_filter or p.name in only_filter)]
    print(f"Scanning {len(mp4s)} movie files at {SAMPLE_FPS} fps via ffmpeg + binarized WinRT OCR...")

    with tempfile.TemporaryDirectory(prefix="bsr4_mv_") as tmp:
        tmp_dir = Path(tmp)
        all_vid_frames: dict[str, list[tuple[float, str, list[int] | None]]] = {}
        ocr_paths: list[str] = []
        workers = min(6, os.cpu_count() or 4)
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for idx, (nm, frames) in enumerate(
                ex.map(_extract_subtitle_frames_one, [(ffmpeg_bin, p, tmp_dir) for p in mp4s]), 1
            ):
                all_vid_frames[nm] = frames
                for _, fp, _ in frames:
                    if fp != "__SAME__":
                        ocr_paths.append(fp)
                if idx % 20 == 0 or idx == len(mp4s):
                    print(f"  sampled {idx}/{len(mp4s)} videos ({len(ocr_paths)} candidate frames)", flush=True)

        print(f"Running batched WinRT OCR on {len(ocr_paths)} unique binarized frames...", flush=True)
        ocr_map = _run_winrt_ocr_batch(ocr_paths)

    step = 1.0 / SAMPLE_FPS
    movies_raw: dict[str, list[dict]] = {}
    unique_en: set[str] = set()
    for nm, frames in sorted(all_vid_frames.items()):
        cues: list[dict] = []
        cur_txt = ""
        cur_start = 0.0
        cur_end = 0.0
        cur_bbox: list[int] | None = None
        for t_sec, fp, fbox in frames:
            if fp == "__SAME__":
                if cur_txt:
                    cur_end = round(t_sec + step, 2)
                    cur_bbox = _union_bbox(cur_bbox, fbox)
                continue
            cleaned = _clean_ocr_text(ocr_map.get(fp, ""))
            if not cleaned:
                if cur_txt:
                    cues.append({"start": cur_start, "end": max(cur_end, round(cur_start + 0.5, 2)), "en": cur_txt, "bbox": cur_bbox})
                    cur_txt = ""
                    cur_bbox = None
                continue
            if cur_txt:
                sim = difflib.SequenceMatcher(None, _norm_en_key(cur_txt), _norm_en_key(cleaned)).ratio()
                if sim >= 0.72:
                    if len(re.findall(r"[A-Za-z]", cleaned)) > len(re.findall(r"[A-Za-z]", cur_txt)):
                        cur_txt = cleaned
                    cur_end = round(t_sec + step, 2)
                    cur_bbox = _union_bbox(cur_bbox, fbox)
                else:
                    cues.append({"start": cur_start, "end": max(cur_end, round(cur_start + 0.5, 2)), "en": cur_txt, "bbox": cur_bbox})
                    cur_txt = cleaned
                    cur_start = t_sec
                    cur_end = round(t_sec + step, 2)
                    cur_bbox = fbox
            else:
                cur_txt = cleaned
                cur_start = t_sec
                cur_end = round(t_sec + step, 2)
                cur_bbox = fbox
        if cur_txt:
            cues.append({"start": cur_start, "end": max(cur_end, round(cur_start + 0.5, 2)), "en": cur_txt, "bbox": cur_bbox})

        merged_cues: list[dict] = []
        for c in cues:
            if merged_cues and (c["start"] - merged_cues[-1]["end"]) <= 0.45:
                prev = merged_cues[-1]
                sim = difflib.SequenceMatcher(None, _norm_en_key(prev["en"]), _norm_en_key(c["en"])).ratio()
                if sim >= 0.72:
                    if len(re.findall(r"[A-Za-z]", c["en"])) > len(re.findall(r"[A-Za-z]", prev["en"])):
                        prev["en"] = c["en"]
                    prev["end"] = max(prev["end"], c["end"])
                    prev["bbox"] = _union_bbox(prev.get("bbox"), c.get("bbox"))
                    continue
            merged_cues.append(c)

        # Ensure non-overlapping timestamps
        for i in range(1, len(merged_cues)):
            if merged_cues[i]["start"] < merged_cues[i - 1]["end"]:
                merged_cues[i - 1]["end"] = round(max(merged_cues[i - 1]["start"] + 0.25, merged_cues[i]["start"] - 0.04), 2)

        clean_cues = [
            c for c in merged_cues
            if c.get("bbox") and c["end"] > c["start"] and not ((c["end"] - c["start"] < 0.35) and len(c["en"]) < 6) and len(c["en"]) >= 3
        ]
        if clean_cues:
            movies_raw[nm] = clean_cues
            for c in clean_cues:
                unique_en.add(c["en"])

    print(f"Found {len(movies_raw)}/{len(mp4s)} subtitled movies, {len(unique_en)} unique English cues.")
    if getattr(args, "no_translate", False):
        tr_map = {}
    else:
        tr_map = _translate_batch_en_to_id(sorted(unique_en))

    out_movies: dict[str, list[dict]] = {}
    for nm, cues in movies_raw.items():
        out_movies[nm] = [
            {
                "start": c["start"],
                "end": c["end"],
                "en": c["en"],
                "id": tr_map.get(c["en"], "") if tr_map else "",
                "bbox": c["bbox"],
            }
            for c in cues
        ]

    payload = {
        "version": PATCH_VERSION,
        "total_movies_scanned": len(mp4s),
        "subtitled_movies": len(out_movies),
        "unique_cues": len(unique_en),
        "movies": out_movies,
    }
    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    dt = time.perf_counter() - t0
    sz_kb = out_p.stat().st_size / 1024.0
    print(f"[PASS] extract done in {dt:.1f}s -> {out_p} ({sz_kb:.1f} KB, {len(out_movies)} subtitled movies, {len(unique_en)} cues)")
    return 0


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _build_ass(cues: list[dict], out_ass: Path, vid_w: int = 1920, vid_h: int = 1080) -> None:
    """Render clean transparent BorderStyle=1 subtitles (0 black background boxes).

    When a cue masks baked-in hardsubs via the feathered blur layer, its baseline is aligned
    directly over the feathered blur region so Indonesian text reads crisply with zero box clutter.
    """
    sx = 1920.0 / max(1, vid_w)
    sy = 1080.0 / max(1, vid_h)
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1920\n"
        "PlayResY: 1080\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Palatino Linotype,45,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3.0,1.5,2,60,60,96,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    for c in cues:
        txt = str(c.get("id", "")).replace("\r\n", "\\N").replace("\n", "\\N").strip()
        if not txt:
            continue
        t_st = _fmt_ass_time(c["start"])
        t_et = _fmt_ass_time(c["end"])
        if c.get("overlay_only"):
            lines.append(f"Dialogue: 0,{t_st},{t_et},Default,,0,0,0,,{txt}\n")
            continue
        bbox = c.get("bbox")
        if bbox and len(bbox) == 4:
            bx, by, bw, bh = [float(v) for v in bbox]
            cx = int(round((bx + bw * 0.5) * sx))
            cy = int(round((by + bh * 0.5) * sy))
            if c.get("cover_exact_bbox") or bh >= 65:
                lines.append(
                    f"Dialogue: 0,{t_st},{t_et},Default,,0,0,0,,{{\\an5\\pos({cx},{cy})}}{txt}\n"
                )
            else:
                margin_v = max(16, min(920, int(round(1080 - (by + bh) * sy)) + 2))
                lines.append(
                    f"Dialogue: 0,{t_st},{t_et},Default,,0,0,{margin_v},,{txt}\n"
                )
        else:
            lines.append(f"Dialogue: 0,{t_st},{t_et},Default,,0,0,110,,{txt}\n")
    out_ass.write_text("".join(lines), encoding="utf-8")


def _build_feathered_mask_concat(cues: list[dict], vid_w: int, vid_h: int, td: Path) -> Path | None:
    """Build a lightweight concat-demuxer sequence of 480x270 feathered grayscale alpha PNGs.

    Active only during each non-overlay cue's [mask_start..mask_end] (padded +-0.08s, +10px H, +6px V).
    GaussianBlur(3.2) at 480x270 scales bilinearly to a silky ~12-14px feathered edge at 1920x1080.
    """
    from PIL import Image, ImageDraw, ImageFilter

    masked = [c for c in cues if not c.get("overlay_only") and c.get("bbox") and len(c["bbox"]) == 4]
    if not masked:
        return None

    mw, mh = 480, 270
    sx = mw / max(1, vid_w)
    sy = mh / max(1, vid_h)

    # Collect sorted event timepoints
    intervals: list[tuple[float, float, list[int]]] = []
    for c in masked:
        st = max(0.0, float(c.get("mask_start", float(c["start"]) - 0.08)))
        et = max(st + 0.1, float(c.get("mask_end", float(c["end"]) + 0.08)))
        intervals.append((st, et, [int(v) for v in c["bbox"]]))

    pts = sorted({0.0} | {s for s, _, _ in intervals} | {e for _, e, _ in intervals})
    blank_p = td / "m_blank.png"
    Image.new("L", (mw, mh), 0).save(blank_p)

    concat_lines: list[str] = []
    cache: dict[tuple, Path] = {}
    for i in range(len(pts) - 1):
        t0, t1 = pts[i], pts[i + 1]
        dur = t1 - t0
        if dur < 0.01:
            continue
        mid = (t0 + t1) * 0.5
        active_boxes = tuple(tuple(bb) for s, e, bb in intervals if s <= mid < e)
        if not active_boxes:
            img_p = blank_p
        else:
            img_p = cache.get(active_boxes)
            if img_p is None:
                im = Image.new("L", (mw, mh), 0)
                dr = ImageDraw.Draw(im)
                for bx, by, bw, bh in active_boxes:
                    x0 = max(0, int(round((bx - 10) * sx)))
                    y0 = max(0, int(round((by - 6) * sy)))
                    x1 = min(mw - 1, int(round((bx + bw + 10) * sx)))
                    y1 = min(mh - 1, int(round((by + bh + 6) * sy)))
                    dr.rounded_rectangle([x0, y0, x1, y1], radius=4, fill=255)
                im = im.filter(ImageFilter.GaussianBlur(radius=3.2))
                img_p = td / f"m_{len(cache):03d}.png"
                im.save(img_p)
                cache[active_boxes] = img_p
        concat_lines.append(f"file '{img_p.as_posix()}'\n")
        concat_lines.append(f"duration {dur:.3f}\n")
    # Hold final blank frame past EOF
    concat_lines.append(f"file '{blank_p.as_posix()}'\n")
    concat_lines.append("duration 600.000\n")
    concat_lines.append(f"file '{blank_p.as_posix()}'\n")
    concat_p = td / "mask_concat.txt"
    concat_p.write_text("".join(concat_lines), encoding="utf-8")
    return concat_p


def sync_movie_non_mp4(game_dir: Path, mod_root: Path) -> int:
    """Hardlink all non-.mp4 files (e.g. RenderTargetTexture_ps4.rtex, *.sfk) into mod movie dir."""
    src_dir = game_dir.resolve() / "nativePS4" / "movie"
    dst_dir = mod_root.resolve() / "nativePS4" / "movie"
    if not src_dir.is_dir():
        return 0
    if dst_dir.resolve().is_relative_to(game_dir.resolve()):
        raise RuntimeError("Refusing to write inside game/!")
    dst_dir.mkdir(parents=True, exist_ok=True)
    linked = 0
    for p in sorted(src_dir.iterdir()):
        if not p.is_file() or p.suffix.lower() == ".mp4":
            continue
        dst = dst_dir / p.name
        if dst.exists():
            try:
                if dst.stat().st_ino == p.stat().st_ino and dst.stat().st_size == p.stat().st_size:
                    linked += 1
                    continue
            except OSError:
                pass
            dst.unlink()
        os.link(p, dst)
        linked += 1
    return linked


def apply_movie_subtitles(game_dir: Path, mod_root: Path, progress_cb=None) -> dict:
    """Apply Indonesian movie subtitles via GPU NVENC (fallback libx264); hardlink unsubtitled MP4s and non-MP4 assets."""
    t0 = time.perf_counter()
    ffmpeg_bin = find_ffmpeg()
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg not found. Install FFmpeg or place ffmpeg.exe in tools/.")

    subs_json = mod_root / "movie_subs_id.json"
    if not subs_json.is_file():
        raise FileNotFoundError(f"Missing subtitle payload: {subs_json}")

    data = json.loads(subs_json.read_text(encoding="utf-8"))
    movies_map: dict[str, list[dict]] = data.get("movies", {})
    src_dir = game_dir.resolve() / "nativePS4" / "movie"
    dst_dir = mod_root.resolve() / "nativePS4" / "movie"
    if dst_dir.resolve().is_relative_to(game_dir.resolve()):
        raise RuntimeError("Refusing to write inside game/!")
    dst_dir.mkdir(parents=True, exist_ok=True)

    enc_name, enc_flags = probe_video_encoder(ffmpeg_bin)
    mp4s = sorted(src_dir.glob("*.mp4"))
    total = max(1, len(mp4s))

    def _emit(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    _emit(2, f"Encoder: {enc_name} | Preparing {len(mp4s)} cutscenes...")
    encoded_cnt = 0
    linked_cnt = 0
    non_mp4_linked = sync_movie_non_mp4(game_dir, mod_root)
    to_encode: list[Path] = []

    for p in mp4s:
        if p.name in movies_map and movies_map[p.name]:
            to_encode.append(p)
        else:
            dst = dst_dir / p.name
            if dst.exists():
                dst.unlink()
            os.link(p, dst)
            linked_cnt += 1

    def _encode_one(mp4_path: Path) -> str:
        cues = [c for c in movies_map[mp4_path.name] if str(c.get("id", "")).strip() and c["end"] > c["start"]]
        dst = dst_dir / mp4_path.name
        if not cues:
            if dst.exists():
                dst.unlink()
            os.link(mp4_path, dst)
            return mp4_path.name
        vid_w, vid_h = _get_video_dims(mp4_path)
        vid_fps = _get_video_fps(mp4_path)
        dyn_enc_flags = list(enc_flags)
        for fi in range(len(dyn_enc_flags) - 1):
            if dyn_enc_flags[fi] == "-r":
                dyn_enc_flags[fi + 1] = vid_fps
        tmp_out = dst_dir / (mp4_path.stem + ".tmp.mp4")
        with tempfile.TemporaryDirectory(prefix="bsr4_ass_") as td:
            td_p = Path(td)
            ass_p = td_p / "sub.ass"
            _build_ass(cues, ass_p, vid_w, vid_h)
            ass_esc = ass_p.as_posix().replace(":", r"\:")
            mask_concat = _build_feathered_mask_concat(cues, vid_w, vid_h, td_p)
            map_args = _get_stream_map_args(mp4_path)
            if mask_concat is not None:
                # Preserve original stream ordering (video vs audio) while routing [vout] as the video stream
                fc = (
                    f"[0:v:0]split[orig][b];"
                    f"[b]gblur=sigma=15:steps=2,format=yuva420p[bl];"
                    f"[1:v]scale={vid_w}:{vid_h}:flags=bilinear,format=gray[mk];"
                    f"[bl][mk]alphamerge[bm];"
                    f"[orig][bm]overlay=shortest=1:eof_action=pass,format=yuv420p,ass='{ass_esc}'[vout]"
                )
                fc_map_args: list[str] = []
                for idx_m in range(0, len(map_args), 2):
                    val = map_args[idx_m + 1]
                    fc_map_args += ["-map", "[vout]" if val == "0:v:0" else val]
                in_args = ["-i", str(mp4_path), "-f", "concat", "-safe", "0", "-i", str(mask_concat), "-filter_complex", fc, *fc_map_args]
            else:
                in_args = ["-i", str(mp4_path), "-vf", f"ass='{ass_esc}'", *map_args]
            cmd = [
                ffmpeg_bin, "-y", "-v", "error",
                *in_args,
                *dyn_enc_flags,
                "-c:a", "copy",
                "-brand", "mp42", "-use_editlist", "0", "-movflags", "+faststart",
                str(tmp_out),
            ]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode != 0 or not tmp_out.is_file():
                fb_cmd = [
                    ffmpeg_bin, "-y", "-v", "error",
                    *in_args,
                    "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-level:v", "4.0",
                    "-bf", "0", "-crf", "21", "-maxrate", "9.5M", "-bufsize", "12M",
                    "-pix_fmt", "yuv420p", "-color_range", "tv", "-g", "30",
                    "-r", vid_fps, "-video_track_timescale", "30000", "-x264-params", "aud=1",
                    "-c:a", "copy", "-brand", "mp42", "-use_editlist", "0", "-movflags", "+faststart",
                    str(tmp_out),
                ]
                r2 = subprocess.run(fb_cmd, capture_output=True, text=True)
                if r2.returncode != 0 or not tmp_out.is_file():
                    raise RuntimeError(f"Encode failed for {mp4_path.name}: {r2.stderr[:240]}")
        if dst.exists():
            dst.unlink()
        tmp_out.replace(dst)
        return mp4_path.name

    workers = 2 if enc_name == "h264_nvenc" else min(4, os.cpu_count() or 2)
    tot_enc = max(1, len(to_encode))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for nm in ex.map(_encode_one, to_encode):
            encoded_cnt += 1
            pct = 5 + int(encoded_cnt / tot_enc * 92)
            _emit(pct, f"Subtitling cutscenes ({encoded_cnt}/{len(to_encode)}): {nm}")

    dt = time.perf_counter() - t0
    stamp = {
        "version": PATCH_VERSION,
        "subs_sha256": _sha256_file(subs_json),
        "encoder": enc_name,
        "total_movies": len(mp4s),
        "encoded_movies": encoded_cnt,
        "hardlinked_movies": linked_cnt,
        "non_mp4_linked": non_mp4_linked,
        "duration_sec": round(dt, 2),
    }
    (mod_root / ".movie_patch_stamp.json").write_text(json.dumps(stamp, indent=2), encoding="utf-8")
    _emit(100, f"Cutscene subtitles ready ({encoded_cnt} encoded, {linked_cnt} linked).")
    return stamp


_EN_LEAK_RE = re.compile(
    r"(?i)\b(?:won't|can't|don't|didn't|doesn't|isn't|aren't|wasn't|weren't|you're|we're|they're|i'm|it's|"
    r"that is|until|people|something|nothing|everything|should|would|could|their|there|where|which|about|"
    r"through|before|after|never|always|myself|yourself|himself|herself|the|and|with|from|this|that|have|"
    r"your|what|when|will|into|only|just|very|much|more|than|then|them|they|were|been|does|did|are|not|"
    r"for|but|you|his|her|our|who|how|why|dey|tik|ooo|like|short|walk|royal|road|hot|give|gave|lift|louds|"
    r"rotu|nove|tilkeda|bullshito|goblog|sia|aha)\b"
)
_OCR_GARBAGE_RE = re.compile(r"\('|\.ln|[|~^_]|[A-Za-z]\d+[A-Za-z]|[a-z][A-Z]|\bs\.\.\.|^(?!\.\.\.|['\"(])[^\w\s]+|\bJM\s+a\b|\bKoj\s+uno\b")
_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9f]")


def cmd_audit_movie_subs(args) -> int:
    subs_p = Path(args.subs)
    data = json.loads(subs_p.read_text(encoding="utf-8"))
    movies = data.get("movies", {})
    total = empty = false_positive = bad_time = bad_bbox = non_ascii = cjk = en_leak = garbage = over_lines = over_len = late_onset = 0
    samples: list[str] = []
    for nm, cues in sorted(movies.items()):
        for idx, c in enumerate(cues):
            total += 1
            id_txt = str(c.get("id", "")).strip()
            en_txt = str(c.get("en", "")).strip()
            st = float(c.get("start", 0.0))
            et = float(c.get("end", 0.0))
            bb = c.get("bbox")
            if not c.get("overlay_only") and "mask_start" in c:
                if (st - float(c["mask_start"])) > 0.35:
                    late_onset += 1
                    if len(samples) < 12:
                        samples.append(f"LATE {nm}#{idx}: st={st} mask_st={c['mask_start']}")
            if not id_txt:
                empty += 1
                if len(samples) < 12:
                    samples.append(f"EMPTY {nm}#{idx}")
            if et <= st:
                bad_time += 1
                if len(samples) < 12:
                    samples.append(f"TIME {nm}#{idx}: {st}->{et}")
            if (et - st) < 0.35 and len(id_txt) < 6:
                false_positive += 1
                if len(samples) < 12:
                    samples.append(f"FP {nm}#{idx}: {id_txt!r}")
            if not c.get("overlay_only") and (not bb or len(bb) != 4 or bb[2] < 20 or bb[3] < 12):
                bad_bbox += 1
                if len(samples) < 12:
                    samples.append(f"BBOX {nm}#{idx}: {bb}")
            if any(ord(ch) > 127 for ch in id_txt):
                non_ascii += 1
            if _CJK_RE.search(id_txt):
                cjk += 1
            if _EN_LEAK_RE.search(id_txt):
                en_leak += 1
                if len(samples) < 12:
                    samples.append(f"EN_LEAK {nm}#{idx}: {id_txt!r}")
            if _OCR_GARBAGE_RE.search(id_txt):
                garbage += 1
                if len(samples) < 12:
                    samples.append(f"GARBAGE {nm}#{idx}: {id_txt!r}")
            lines = id_txt.split("\\N")
            if len(lines) > 2:
                over_lines += 1
            if max((len(ln) for ln in lines), default=0) > 64:
                over_len += 1
                if len(samples) < 12:
                    samples.append(f"LONG {nm}#{idx}: {max(len(ln) for ln in lines)}ch {id_txt!r}")
    print(f"=== Movie Subtitle Audit ({subs_p.name}) ===")
    print(f"  Movies={len(movies)} | Cues={total}")
    print(f"  empty={empty} false_positive={false_positive} bad_time={bad_time} bad_bbox={bad_bbox} non_ascii={non_ascii} cjk={cjk}")
    print(f"  en_leak={en_leak} garbage={garbage} over_lines={over_lines} over_len={over_len} late_onset_over_0.35s={late_onset}")
    for sm in samples:
        print(" ", sm)
    errs = empty + false_positive + bad_time + bad_bbox + non_ascii + cjk + en_leak + garbage + over_lines + over_len + late_onset
    return 1 if errs else 0


def cmd_apply(args) -> int:
    def _p(pct: int, msg: str):
        print(f"  [{pct:3d}%] {msg}", flush=True)

    stamp = apply_movie_subtitles(Path(args.game_dir), Path(args.mod_root), progress_cb=_p)
    print(f"[PASS] movie apply done in {stamp['duration_sec']}s (enc={stamp['encoder']}, encoded={stamp['encoded_movies']}, linked={stamp['hardlinked_movies']})")
    return 0


def main():
    p = argparse.ArgumentParser(description="Basara 4 Sumeragi Cutscene/Movie Subtitle Tool")
    sub = p.add_subparsers(dest="cmd", required=True)
    pe = sub.add_parser("extract")
    pe.add_argument("--game-dir", default=str(ROOT / "game" / "CUSA01159"))
    pe.add_argument("--out", default=str(ROOT / "mods" / "lang_id" / "movie_subs_id.json"))
    pe.add_argument("--only", default="")
    pe.add_argument("--no-translate", action="store_true")
    pe.set_defaults(func=cmd_extract)

    pa = sub.add_parser("apply")
    pa.add_argument("--game-dir", default=str(ROOT / "game" / "CUSA01159"))
    pa.add_argument("--mod-root", default=str(ROOT / "mods" / "lang_id"))
    pa.set_defaults(func=cmd_apply)

    pv = sub.add_parser("audit-movie-subs")
    pv.add_argument("--subs", default=str(ROOT / "mods" / "lang_id" / "movie_subs_id.json"))
    pv.set_defaults(func=cmd_audit_movie_subs)

    args = p.parse_args()
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
