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
SUB_CROP_W, SUB_CROP_H = 1680, 220
SUB_CROP_X, SUB_CROP_Y = 120, 835
SAMPLE_FPS = 2.0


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


def _extract_subtitle_frames_one(args: tuple[str, Path, Path]) -> tuple[str, list[tuple[float, str]]]:
    """Sample lower subtitle strip of one MP4, keep only candidate white-on-dark subtitle frames."""
    import numpy as np
    from PIL import Image

    ffmpeg_bin, mp4_path, tmp_dir = args
    vid_tmp = tmp_dir / mp4_path.stem
    vid_tmp.mkdir(parents=True, exist_ok=True)
    pat = str(vid_tmp / "f_%05d.png")
    cmd = [
        ffmpeg_bin, "-v", "error", "-i", str(mp4_path),
        "-vf", f"fps={SAMPLE_FPS},crop={SUB_CROP_W}:{SUB_CROP_H}:{SUB_CROP_X}:{SUB_CROP_Y}",
        pat,
    ]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        return mp4_path.name, []

    kept: list[tuple[float, str]] = []
    prev_mask = None
    for idx, fp in enumerate(sorted(vid_tmp.glob("f_*.png"))):
        t_sec = round(idx / SAMPLE_FPS, 2)
        im = Image.open(fp).convert("RGB")
        arr = np.array(im, dtype=np.uint8)
        # Hardsub detection: crisp bright-white text (R,G,B > 215) in center horizontal band
        bright = (arr[:, :, 0] > 215) & (arr[:, :, 1] > 215) & (arr[:, :, 2] > 215)
        n_bright = int(bright.sum())
        if n_bright < 220 or n_bright > 140000:
            fp.unlink(missing_ok=True)
            prev_mask = None
            continue
        # Compare downsampled binary mask to deduplicate identical consecutive subtitle frames
        small = bright[::4, ::4].astype(np.float32)
        if prev_mask is not None and float(np.mean(np.abs(small - prev_mask)) * 100.0) < 0.45:
            # Keep same cue alive via timestamp marker without re-OCRing
            kept.append((t_sec, "__SAME__"))
            fp.unlink(missing_ok=True)
            continue
        prev_mask = small
        # Save unmodified raw RGB crop for much higher WinRT OCR accuracy on stylized serif hardsubs
        out_p = vid_tmp / f"ocr_{idx:05d}.png"
        fp.replace(out_p)
        kept.append((t_sec, str(out_p)))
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


def cmd_extract(args) -> int:
    t0 = time.perf_counter()
    ffmpeg_bin = find_ffmpeg()
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg not found on PATH or local tools/bin/")
    movie_dir = Path(args.game_dir) / "nativePS4" / "movie"
    mp4s = sorted(movie_dir.glob("*.mp4"))
    print(f"Scanning {len(mp4s)} movie files via ffmpeg + WinRT OCR...")

    with tempfile.TemporaryDirectory(prefix="bsr4_mv_") as tmp:
        tmp_dir = Path(tmp)
        all_vid_frames: dict[str, list[tuple[float, str]]] = {}
        ocr_paths: list[str] = []
        workers = min(6, os.cpu_count() or 4)
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for idx, (nm, frames) in enumerate(
                ex.map(_extract_subtitle_frames_one, [(ffmpeg_bin, p, tmp_dir) for p in mp4s]), 1
            ):
                all_vid_frames[nm] = frames
                for _, fp in frames:
                    if fp != "__SAME__":
                        ocr_paths.append(fp)
                if idx % 25 == 0 or idx == len(mp4s):
                    print(f"  sampled {idx}/{len(mp4s)} videos ({len(ocr_paths)} candidate frames)", flush=True)

        print(f"Running batched WinRT OCR on {len(ocr_paths)} unique candidate frames...", flush=True)
        ocr_map = _run_winrt_ocr_batch(ocr_paths)

    # Collapse per-video frames into clean (start, end, en) cues
    movies_raw: dict[str, list[dict]] = {}
    unique_en: set[str] = set()
    for nm, frames in sorted(all_vid_frames.items()):
        cues: list[dict] = []
        cur_txt = ""
        cur_start = 0.0
        cur_end = 0.0
        for t_sec, fp in frames:
            if fp == "__SAME__":
                if cur_txt:
                    cur_end = round(t_sec + 0.5, 2)
                continue
            cleaned = _clean_ocr_text(ocr_map.get(fp, ""))
            if not cleaned:
                if cur_txt:
                    cues.append({"start": cur_start, "end": max(cur_end, round(cur_start + 0.8, 2)), "en": cur_txt})
                    cur_txt = ""
                continue
            if cur_txt:
                sim = difflib.SequenceMatcher(None, _norm_en_key(cur_txt), _norm_en_key(cleaned)).ratio()
                if sim >= 0.78:
                    # Keep the longer / cleaner OCR read of the pair
                    if len(re.findall(r"[A-Za-z]", cleaned)) > len(re.findall(r"[A-Za-z]", cur_txt)):
                        cur_txt = cleaned
                    cur_end = round(t_sec + 0.5, 2)
                else:
                    cues.append({"start": cur_start, "end": max(cur_end, round(cur_start + 0.8, 2)), "en": cur_txt})
                    cur_txt = cleaned
                    cur_start = t_sec
                    cur_end = round(t_sec + 0.5, 2)
            else:
                cur_txt = cleaned
                cur_start = t_sec
                cur_end = round(t_sec + 0.5, 2)
        if cur_txt:
            cues.append({"start": cur_start, "end": max(cur_end, round(cur_start + 0.8, 2)), "en": cur_txt})
        # Merge any adjacent fuzzy-duplicate cues that survived blank-frame gaps or tiny drifts
        merged_cues: list[dict] = []
        for c in cues:
            if merged_cues and (c["start"] - merged_cues[-1]["end"]) <= 0.6:
                prev = merged_cues[-1]
                sim = difflib.SequenceMatcher(None, _norm_en_key(prev["en"]), _norm_en_key(c["en"])).ratio()
                if sim >= 0.78:
                    if len(re.findall(r"[A-Za-z]", c["en"])) > len(re.findall(r"[A-Za-z]", prev["en"])):
                        prev["en"] = c["en"]
                    prev["end"] = max(prev["end"], c["end"])
                    continue
            merged_cues.append(c)
        # Filter ultra-short OCR blips (< 0.45s with < 6 chars)
        clean_cues = [c for c in merged_cues if not ((c["end"] - c["start"] < 0.45) and len(c["en"]) < 6) and len(c["en"]) >= 4]
        if clean_cues:
            movies_raw[nm] = clean_cues
            for c in clean_cues:
                unique_en.add(c["en"])

    print(f"Found {len(movies_raw)}/{len(mp4s)} subtitled movies, {len(unique_en)} unique English cues. Translating...")
    tr_map = _translate_batch_en_to_id(sorted(unique_en))

    out_movies: dict[str, list[dict]] = {}
    for nm, cues in movies_raw.items():
        out_movies[nm] = [
            {"start": c["start"], "end": c["end"], "en": c["en"], "id": tr_map.get(c["en"], _wrap_sub_id(c["en"]))}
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


def _build_ass(cues: list[dict], out_ass: Path) -> None:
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
        "Style: Default,Georgia,44,&H00FFFFFF,&H000000FF,&H000A0C12,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,2,90,90,72,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    for c in cues:
        txt = c["id"].replace("\r\n", "\\N").replace("\n", "\\N")
        lines.append(f"Dialogue: 0,{_fmt_ass_time(c['start'])},{_fmt_ass_time(c['end'])},Default,,0,0,0,,{txt}\n")
    out_ass.write_text("".join(lines), encoding="utf-8")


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
        cues = movies_map[mp4_path.name]
        dst = dst_dir / mp4_path.name
        tmp_out = dst_dir / (mp4_path.stem + ".tmp.mp4")
        with tempfile.TemporaryDirectory(prefix="bsr4_ass_") as td:
            ass_p = Path(td) / "sub.ass"
            _build_ass(cues, ass_p)
            # Escape Windows path for ffmpeg subtitles filter
            ass_esc = ass_p.as_posix().replace(":", r"\:")
            # Merge overlapping cue windows before building enable expression
            raw_intervals = sorted((max(0.0, c["start"] - 0.15), c["end"] + 0.15) for c in cues)
            merged_iv: list[list[float]] = []
            for s_t, e_t in raw_intervals:
                if merged_iv and s_t <= merged_iv[-1][1] + 0.05:
                    merged_iv[-1][1] = max(merged_iv[-1][1], e_t)
                else:
                    merged_iv.append([s_t, e_t])
            enable_expr = "+".join(f"between(t,{s_t:.2f},{e_t:.2f})" for s_t, e_t in merged_iv)
            # Feathered two-layer dark cinema strip so 0% of original white English hardsubs bleed through
            vf = (
                f"drawbox=x=100:y=830:w=1720:h=224:color=0x07090F@0.65:t=fill:enable='{enable_expr}',"
                f"drawbox=x=120:y=844:w=1680:h=196:color=0x07090F@0.98:t=fill:enable='{enable_expr}',"
                f"subtitles='{ass_esc}'"
            )
            map_args = _get_stream_map_args(mp4_path)
            cmd = [
                ffmpeg_bin, "-y", "-v", "error",
                "-i", str(mp4_path),
                "-vf", vf,
                *map_args,
                *enc_flags,
                "-c:a", "copy",
                "-brand", "mp42", "-use_editlist", "0", "-movflags", "+faststart",
                str(tmp_out),
            ]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode != 0 or not tmp_out.is_file():
                # Fallback to PS4-compatible libx264 on single-file hardware encode glitch
                fb_cmd = [
                    ffmpeg_bin, "-y", "-v", "error",
                    "-i", str(mp4_path), "-vf", vf,
                    *map_args,
                    "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-level:v", "4.0",
                    "-bf", "0", "-crf", "21", "-maxrate", "9.5M", "-bufsize", "12M",
                    "-pix_fmt", "yuv420p", "-color_range", "tv", "-g", "30",
                    "-r", "30000/1001", "-video_track_timescale", "30000", "-x264-params", "aud=1",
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
    pe.set_defaults(func=cmd_extract)

    pa = sub.add_parser("apply")
    pa.add_argument("--game-dir", default=str(ROOT / "game" / "CUSA01159"))
    pa.add_argument("--mod-root", default=str(ROOT / "mods" / "lang_id"))
    pa.set_defaults(func=cmd_apply)

    args = p.parse_args()
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
