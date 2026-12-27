#!/usr/bin/env python3
"""
REA-Snip Local Deterministic Forensics Engine (0 network bytes, <80 ms).
Extracts measured ground truth from snipped images, optional motion bursts,
Win32/UIA window context, local files, audio/video streams (ffprobe), and REA CLI.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

try:
    import cv2  # type: ignore
except Exception:
    cv2 = None

# Secret & sensitive-content patterns (local deterministic shield — runs BEFORE any cloud call)
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("openai_key", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{20,}\b")),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("bearer_secret", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{24,}\b", re.I)),
    ("credit_card", re.compile(r"\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|3[47][0-9]{13})\b")),
]

VAULT_APPS_RE = re.compile(
    r"\b(?:1password|bitwarden|keepass|keychain|lastpass|dashlane|proton\s*pass|authenticator|nordpass)\b",
    re.I,
)

FILE_PATH_RE = re.compile(
    r"(?:[A-Za-z]:\\(?:[^\\/:*?\"<>|\r\n]+\\)*[^\\/:*?\"<>|\r\n]+\.[A-Za-z0-9]{1,8})",
)
URL_RE = re.compile(r"https?://[^\s<>\"'`\)\]]{4,300}", re.I)

AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".aiff", ".opus", ".wma"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".gif"}
CODE_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".cs", ".cpp", ".c", ".h", ".rs", ".go",
    ".java", ".kt", ".swift", ".html", ".css", ".scss", ".json", ".yaml", ".yml",
    ".toml", ".sql", ".sh", ".ps1", ".md", ".glsl", ".wgsl", ".hlsl",
}
REA_EXTS = {".exe", ".dll", ".asar", ".zip", ".apk", ".ipa", ".wasm", ".pyc", ".jar", ".nupkg", ".vsix"}


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def _rgb_to_hsl(r: int, g: int, b: int) -> tuple[int, int, int]:
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    mx, mn = max(rf, gf, bf), min(rf, gf, bf)
    l = (mx + mn) / 2.0
    if mx == mn:
        return (0, 0, round(l * 100))
    d = mx - mn
    s = d / (2.0 - mx - mn) if l > 0.5 else d / (mx + mn)
    if mx == rf:
        h = (gf - bf) / d + (6.0 if gf < bf else 0.0)
    elif mx == gf:
        h = (bf - rf) / d + 2.0
    else:
        h = (rf - gf) / d + 4.0
    return (round(h * 60) % 360, round(s * 100), round(l * 100))


def _relative_luminance(r: int, g: int, b: int) -> float:
    def lin(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    l1 = _relative_luminance(*c1)
    l2 = _relative_luminance(*c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _wcag_badge(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA-large"
    return "low"


def redact_secrets(text: str) -> tuple[str, list[str]]:
    """Deterministically mask secrets before any text enters a cloud prompt."""
    found: list[str] = []
    out = text or ""
    for name, rx in SECRET_PATTERNS:
        if rx.search(out):
            found.append(name)
            out = rx.sub(f"[REDACTED_{name.upper()}]", out)
    return out, found


def scan_privacy(context: dict[str, Any]) -> dict[str, Any]:
    """Scan window title, app name, URLs, and UIA elements for secrets/vaults."""
    app = str(context.get("process_name") or "")
    title = str(context.get("window_title") or "")
    hits: list[str] = []
    if VAULT_APPS_RE.search(f"{app} {title}"):
        hits.append("password_vault_window")

    has_password_field = False
    clean_elements: list[dict[str, Any]] = []
    for el in context.get("uia_elements") or []:
        if not isinstance(el, dict):
            continue
        if el.get("is_password"):
            has_password_field = True
            hits.append("uia_password_field")
            clean_elements.append({**el, "name": "[REDACTED_PASSWORD]", "value": ""})
            continue
        name_clean, h1 = redact_secrets(str(el.get("name") or ""))
        val_clean, h2 = redact_secrets(str(el.get("value") or ""))
        hits.extend(h1)
        hits.extend(h2)
        clean_elements.append({**el, "name": name_clean, "value": val_clean})

    title_clean, ht = redact_secrets(title)
    hits.extend(ht)
    url_clean, hu = redact_secrets(str(context.get("browser_url") or ""))
    hits.extend(hu)

    unique_hits = sorted(set(hits))
    return {
        "sensitive_detected": bool(unique_hits),
        "flags": unique_hits,
        "has_password_field": has_password_field,
        "sanitized_title": title_clean,
        "sanitized_url": url_clean,
        "sanitized_elements": clean_elements,
    }


def analyze_image_forensics(image_path: str | Path) -> dict[str, Any]:
    """Fast deterministic visual, color, WCAG, saliency, and texture telemetry (<50ms)."""
    img = Image.open(image_path).convert("RGB")
    orig_w, orig_h = img.size

    # Downscale working copy for fast <40ms CV math while preserving exact color distribution
    max_dim = 320
    scale = min(1.0, max_dim / max(orig_w, orig_h, 1))
    work_w = max(8, int(orig_w * scale))
    work_h = max(8, int(orig_h * scale))
    small = img.resize((work_w, work_h), Image.Resampling.LANCZOS)
    arr = np.asarray(small, dtype=np.uint8)

    if cv2 is not None:
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        pixels = arr.reshape(-1, 3).astype(np.float32)
        k = min(7, max(2, len(pixels) // 64))
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 16, 1.0)
        _, labels, centers = cv2.kmeans(pixels, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
        counts = np.bincount(labels.flatten(), minlength=k)
        total = float(counts.sum()) or 1.0
        order = np.argsort(-counts)
        raw_swatches = [([int(round(v)) for v in centers[idx]], round(100.0 * counts[idx] / total, 1)) for idx in order]
        edges = cv2.Canny(gray, 70, 160)
        edge_density = round(float((edges > 0).mean()), 4)
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        grad_mag = cv2.magnitude(gx, gy)
        lap = cv2.Laplacian(gray, cv2.CV_32F)
        high_freq_energy = round(float(np.std(lap)), 2)
        blur = cv2.GaussianBlur(gray.astype(np.float32), (15, 15), 0)
        sat_norm = hsv[:, :, 1].astype(np.float32)
        mean_sat = float(hsv[:, :, 1].mean()) / 255.0
    else:
        # Pure Pillow + NumPy zero-OpenCV fallback
        gray = np.asarray(small.convert("L"), dtype=np.uint8)
        hsv_arr = np.asarray(small.convert("HSV"), dtype=np.uint8)
        sat_norm = hsv_arr[:, :, 1].astype(np.float32)
        mean_sat = float(sat_norm.mean()) / 255.0
        q_im = small.quantize(colors=7, method=Image.Quantize.MEDIANCUT)
        q_pal = q_im.getpalette() or []
        q_counts = sorted(q_im.getcolors() or [], key=lambda x: -x[0])
        tot_q = float(sum(c for c, _ in q_counts)) or 1.0
        raw_swatches = [
            ([q_pal[i * 3], q_pal[i * 3 + 1], q_pal[i * 3 + 2]], round(100.0 * c / tot_q, 1))
            for c, i in q_counts[:7]
            if i * 3 + 2 < len(q_pal)
        ]
        gf = gray.astype(np.float32)
        gx = np.diff(gf, axis=1, prepend=gf[:, :1])
        gy = np.diff(gf, axis=0, prepend=gf[:1, :])
        grad_mag = np.hypot(gx, gy)
        edge_density = round(float((grad_mag > 28.0).mean()), 4)
        high_freq_energy = round(float(np.std(np.diff(gf, n=2, axis=1))), 2) if work_w > 4 else 0.0
        blur = np.full_like(gf, float(gf.mean()))

    palette: list[dict[str, Any]] = []
    ground_rgb: tuple[int, int, int] = (20, 20, 20)
    for rank, (rgb_list, pct) in enumerate(raw_swatches):
        r, g, b = rgb_list
        rgb = (r, g, b)
        h, s, l = _rgb_to_hsl(r, g, b)
        if rank == 0:
            ground_rgb = rgb
        cr = contrast_ratio(rgb, ground_rgb) if rank > 0 else 1.0
        role = "ground" if rank == 0 else ("accent" if s >= 45 and pct < 25 else ("ink" if cr >= 4.5 else "surface"))
        palette.append(
            {
                "hex": _rgb_to_hex(rgb),
                "rgb": [r, g, b],
                "hsl": f"hsl({h}, {s}%, {l}%)",
                "coverage_pct": pct,
                "role_hint": role,
                "contrast_vs_ground": cr,
                "wcag": _wcag_badge(cr) if rank > 0 else "base",
            }
        )

    # 2. Luminance, Dark Mode, Dynamic Range, Color Temp
    mean_luma = float(gray.mean())
    p5 = float(np.percentile(gray, 5))
    p95 = float(np.percentile(gray, 95))
    r_mean, g_mean, b_mean = float(arr[:, :, 0].mean()), float(arr[:, :, 1].mean()), float(arr[:, :, 2].mean())
    warmth = round((r_mean - b_mean) / 255.0, 3)  # >0 warm, <0 cool
    is_dark = mean_luma < 118.0

    # 3. Structural & Texture Fingerprint (edges, whitespace, dither/grain, specular highlights)
    whitespace_ratio = round(float((grad_mag < 12.0).mean()), 3)
    if work_h >= 16 and work_w >= 16:
        diff_x = np.abs(gray[:, 1:].astype(np.float32) - gray[:, :-1].astype(np.float32))
        diff_x2 = np.abs(gray[:, 2:].astype(np.float32) - gray[:, :-2].astype(np.float32))
        dither_ratio = round(float(diff_x.mean() / (diff_x2.mean() + 1e-3)), 3)
    else:
        dither_ratio = 1.0

    specular_peak_pct = round(float((gray > 242).mean() * 100.0), 2)

    flip_h = gray[:, ::-1]
    sym_h = round(1.0 - float(np.abs(gray.astype(np.float32) - flip_h.astype(np.float32)).mean()) / 255.0, 3)

    # 4. Visual Attention / Salience Centroid
    local_contrast = np.abs(gray.astype(np.float32) - blur)
    salience = 0.55 * local_contrast + 0.30 * sat_norm + 0.15 * np.clip(grad_mag, 0, 255)
    sal_sum = float(salience.sum()) or 1.0
    yy, xx = np.mgrid[0:work_h, 0:work_w]
    cx_pct = round(float((salience * xx).sum() / sal_sum) / work_w * 100.0, 1)
    cy_pct = round(float((salience * yy).sum() / sal_sum) / work_h * 100.0, 1)

    mh, mw = work_h // 2, work_w // 2
    quad_energy = {
        "top_left": round(float(salience[:mh, :mw].sum() / sal_sum * 100.0), 1),
        "top_right": round(float(salience[:mh, mw:].sum() / sal_sum * 100.0), 1),
        "bottom_left": round(float(salience[mh:, :mw].sum() / sal_sum * 100.0), 1),
        "bottom_right": round(float(salience[mh:, mw:].sum() / sal_sum * 100.0), 1),
    }

    # Closest standard aspect ratio label
    ar = orig_w / max(orig_h, 1)
    known_ars = [(16 / 9, "16:9"), (9 / 16, "9:16"), (4 / 3, "4:3"), (3 / 2, "3:2"), (1.0, "1:1"), (4 / 5, "4:5"), (21 / 9, "21:9")]
    closest_ar = min(known_ars, key=lambda pair: abs(pair[0] - ar))[1]

    return {
        "dimensions": {"width": orig_w, "height": orig_h, "aspect_ratio": round(ar, 3), "closest_mj_ar": closest_ar},
        "theme_polarity": "dark" if is_dark else "light",
        "luminance": {"mean": round(mean_luma, 1), "p5": round(p5, 1), "p95": round(p95, 1), "dynamic_range": round(p95 - p5, 1)},
        "color_science": {
            "mean_saturation": round(mean_sat, 3),
            "warmth_index": warmth,
            "temperature_label": "warm" if warmth > 0.04 else ("cool" if warmth < -0.04 else "neutral"),
            "specular_peak_pct": specular_peak_pct,
        },
        "palette": palette,
        "structure": {
            "edge_density": edge_density,
            "whitespace_ratio": whitespace_ratio,
            "horizontal_symmetry": sym_h,
            "high_freq_texture": high_freq_energy,
            "ordered_dither_ratio": dither_ratio,
            "surface_hint": (
                "ordered_dither_or_pixel_art"
                if dither_ratio > 1.18 and high_freq_energy > 28
                else ("crisp_ui_or_text" if whitespace_ratio > 0.52 and edge_density > 0.03 else "organic_photo_or_render")
            ),
        },
        "attention_map": {
            "focal_centroid_pct": {"x": cx_pct, "y": cy_pct},
            "quadrant_pull_pct": quad_energy,
        },
    }


def analyze_motion_burst(frame_paths: list[str | Path], interval_ms: int = 250) -> dict[str, Any]:
    """Measure real animation/video motion curves across captured burst frames."""
    valid = [Path(p) for p in frame_paths if Path(p).is_file()]
    if len(valid) < 2:
        return {"has_motion": False, "frame_count": len(valid)}

    grays: list[np.ndarray] = []
    for p in valid[:8]:
        im = Image.open(p).convert("L").resize((240, 160), Image.Resampling.BILINEAR)
        grays.append(np.asarray(im, dtype=np.float32))

    energies: list[float] = []
    union_mask = np.zeros_like(grays[0], dtype=np.uint8)
    for i in range(1, len(grays)):
        diff = np.abs(grays[i] - grays[i - 1])
        changed = (diff > 10.0).astype(np.uint8)
        union_mask = np.maximum(union_mask, changed)
        energies.append(round(float(diff.mean()), 2))

    max_e = max(energies) if energies else 0.0
    has_motion = max_e >= 1.2
    ys, xs = np.where(union_mask > 0)
    motion_box = None
    if len(xs) > 10:
        motion_box = {
            "x_pct": round(float(xs.min() / 240.0 * 100.0), 1),
            "y_pct": round(float(ys.min() / 160.0 * 100.0), 1),
            "w_pct": round(float((xs.max() - xs.min()) / 240.0 * 100.0), 1),
            "h_pct": round(float((ys.max() - ys.min()) / 160.0 * 100.0), 1),
        }

    # Estimate temporal easing curve from energy profile
    cadence = "static"
    if has_motion and len(energies) >= 2:
        if energies[0] > energies[-1] * 1.4:
            cadence = "ease-out_decelerating"
        elif energies[-1] > energies[0] * 1.4:
            cadence = "ease-in_accelerating"
        elif max(energies) - min(energies) < max_e * 0.35:
            cadence = "steady_or_looping"
        else:
            cadence = "keyframed_or_pulsing"

    active_steps = sum(1 for e in energies if e >= 0.8)
    return {
        "has_motion": has_motion,
        "frame_count": len(grays),
        "interval_ms": interval_ms,
        "span_ms": (len(grays) - 1) * interval_ms,
        "step_energies": energies,
        "peak_energy": max_e,
        "active_duration_est_ms": active_steps * interval_ms,
        "cadence_profile": cadence,
        "active_region_pct": motion_box,
    }


def _sha256_head(path: Path, max_bytes: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    read = 0
    with path.open("rb") as f:
        while read < max_bytes:
            chunk = f.read(min(65536, max_bytes - read))
            if not chunk:
                break
            h.update(chunk)
            read += len(chunk)
    return h.hexdigest()[:16]


def _probe_audio_dsp(path: Path) -> dict[str, Any]:
    """Zero-ML DSP loudness & spectral balance telemetry via ffmpeg mono PCM + NumPy (<120ms)."""
    try:
        proc = subprocess.run(
            ["ffmpeg", "-v", "quiet", "-i", str(path), "-t", "15", "-ac", "1", "-ar", "22050", "-f", "f32le", "-"],
            capture_output=True,
            timeout=5,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        if proc.returncode != 0 or len(proc.stdout) < 4096:
            return {}
        samples = np.frombuffer(proc.stdout, dtype=np.float32)
        if len(samples) == 0:
            return {}
        peak = float(np.max(np.abs(samples)))
        rms = float(np.sqrt(np.mean(samples ** 2)))
        peak_db = round(20.0 * math.log10(max(peak, 1e-6)), 1)
        rms_db = round(20.0 * math.log10(max(rms, 1e-6)), 1)
        crest_db = round(peak_db - rms_db, 1)

        # Coarse 3-band spectral energy balance (Sub/Low <250Hz, Mid 250-4kHz, Air >4kHz)
        n = min(len(samples), 65536)
        spec = np.abs(np.fft.rfft(samples[:n] * np.hanning(n))) ** 2
        freqs = np.fft.rfftfreq(n, 1.0 / 22050.0)
        tot = float(spec.sum()) or 1.0
        low_pct = round(float(spec[freqs < 250].sum() / tot * 100.0), 1)
        mid_pct = round(float(spec[(freqs >= 250) & (freqs < 4000)].sum() / tot * 100.0), 1)
        air_pct = round(float(spec[freqs >= 4000].sum() / tot * 100.0), 1)
        return {
            "peak_dbfs": peak_db,
            "rms_dbfs": rms_db,
            "crest_factor_db": crest_db,
            "band_energy_pct": {"low_sub": low_pct, "mid": mid_pct, "high_air": air_pct},
        }
    except Exception:
        return {}


def _probe_media_ffprobe(path: Path) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {"ffprobe": "unavailable"}
        data = json.loads(proc.stdout)
        fmt = data.get("format") or {}
        streams = []
        for s in (data.get("streams") or [])[:4]:
            streams.append(
                {
                    "type": s.get("codec_type"),
                    "codec": s.get("codec_name"),
                    "sample_rate": s.get("sample_rate"),
                    "channels": s.get("channels"),
                    "width": s.get("width"),
                    "height": s.get("height"),
                    "fps": s.get("r_frame_rate"),
                    "bit_rate": s.get("bit_rate"),
                }
            )
        return {
            "duration_s": round(float(fmt.get("duration") or 0), 2),
            "bit_rate_kbps": round(float(fmt.get("bit_rate") or 0) / 1000.0, 1),
            "format_name": fmt.get("format_name"),
            "streams": streams,
        }
    except Exception as e:
        return {"ffprobe_error": str(e)[:120]}


def _inspect_code_file(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
        lines = raw.splitlines()
        defs = [
            ln.strip()[:100]
            for ln in lines
            if re.match(r"^\s*(?:def |async def |class |function |export |public |private |static |fn |func )", ln)
        ][:20]
        clean_preview, _ = redact_secrets("\n".join(lines[:35]))
        return {
            "line_count": len(lines),
            "symbols_sample": defs,
            "head_preview": clean_preview[:1500],
        }
    except Exception as e:
        return {"read_error": str(e)[:120]}


def _inspect_binary_or_archive(path: Path) -> dict[str, Any]:
    ext = path.suffix.lower()
    info: dict[str, Any] = {"sha256_prefix": _sha256_head(path)}
    try:
        if ext in {".zip", ".apk", ".ipa", ".jar", ".nupkg", ".vsix"} and zipfile.is_zipfile(path):
            with zipfile.ZipFile(path, "r") as zf:
                names = zf.namelist()
                info["archive_member_count"] = len(names)
                info["sample_members"] = names[:20]
        elif ext in {".exe", ".dll"}:
            with path.open("rb") as f:
                hdr = f.read(4096)
            info["is_pe"] = hdr[:2] == b"MZ"
            # Check for Electron/ASAR sibling
            asar = path.parent / "resources" / "app.asar"
            if asar.is_file():
                info["electron_app_asar"] = str(asar)
                info["electron_asar_mb"] = round(asar.stat().st_size / (1024 * 1024), 2)
        elif ext == ".asar":
            # Read bounded ASAR JSON header (never loads full blob; counter-REA safe)
            with path.open("rb") as f:
                pre = f.read(16)
                if len(pre) >= 16:
                    hdr_len = int.from_bytes(pre[12:16], "little")
                    if 0 < hdr_len < 2 * 1024 * 1024:
                        hdr_json = json.loads(f.read(hdr_len).decode("utf-8", errors="replace"))
                        files = list((hdr_json.get("files") or {}).keys())[:25]
                        info["asar_top_entries"] = files
            try:
                import rea_bridge
                rea_res = rea_bridge.inspect_target_bounded(path, timeout_s=6.0)
                if rea_res.get("ok"):
                    info["rea_cli"] = rea_res
            except Exception:
                pass
    except Exception as e:
        info["inspect_error"] = str(e)[:120]
    return info


def discover_and_scrape_files(context: dict[str, Any], deep_rea: bool = False) -> dict[str, Any]:
    """
    Discover files, URLs, process binaries, and media referenced under the snip rectangle.
    Never modifies anything; strictly bounded read-only inspection.
    """
    candidates: list[str] = []
    urls: list[str] = []

    for key in ("selected_files", "dropped_files"):
        for item in context.get(key) or []:
            if isinstance(item, str) and item.strip():
                candidates.append(item.strip())

    # Scan title, URL, and UIA labels for real file paths & URLs
    text_blobs = [str(context.get("window_title") or ""), str(context.get("browser_url") or "")]
    for el in (context.get("uia_elements") or [])[:80]:
        if isinstance(el, dict):
            text_blobs.append(str(el.get("name") or ""))
            text_blobs.append(str(el.get("value") or ""))

    joined = "\n".join(text_blobs)
    for m in URL_RE.findall(joined):
        if m not in urls:
            urls.append(m)
    for m in FILE_PATH_RE.findall(joined):
        if m not in candidates:
            candidates.append(m)

    proc_exe = str(context.get("process_path") or "").strip()
    scraped_files: list[dict[str, Any]] = []
    seen: set[str] = set()

    for raw_p in candidates[:8]:
        norm = os.path.normpath(raw_p)
        if norm.lower() in seen:
            continue
        p = Path(norm)
        if not p.is_file():
            continue
        seen.add(norm.lower())
        ext = p.suffix.lower()
        size_kb = round(p.stat().st_size / 1024.0, 1)
        entry: dict[str, Any] = {
            "path": str(p),
            "name": p.name,
            "ext": ext,
            "size_kb": size_kb,
            "kind": (
                "audio" if ext in AUDIO_EXTS else
                "video" if ext in VIDEO_EXTS else
                "code" if ext in CODE_EXTS else
                "binary_or_package" if ext in REA_EXTS else
                "file"
            ),
        }
        if ext in AUDIO_EXTS or ext in VIDEO_EXTS:
            entry["media_specs"] = _probe_media_ffprobe(p)
            if ext in AUDIO_EXTS:
                dsp = _probe_audio_dsp(p)
                if dsp:
                    entry["audio_dsp"] = dsp
        elif ext in CODE_EXTS and p.stat().st_size <= 512 * 1024:
            entry["code_summary"] = _inspect_code_file(p)
        elif ext in REA_EXTS:
            entry["rea_static"] = _inspect_binary_or_archive(p)
        scraped_files.append(entry)

    process_artifact: dict[str, Any] | None = None
    if deep_rea and proc_exe:
        pp = Path(proc_exe)
        if pp.is_file():
            process_artifact = {
                "exe": pp.name,
                "path": str(pp),
                "size_mb": round(pp.stat().st_size / (1024 * 1024), 2),
                "rea_static": _inspect_binary_or_archive(pp),
            }

    return {
        "urls": urls[:10],
        "files": scraped_files,
        "process_artifact": process_artifact,
    }


def build_local_forensic_bundle(
    image_path: str | Path,
    context: dict[str, Any] | None = None,
    burst_frames: list[str | Path] | None = None,
    deep_rea: bool = False,
) -> dict[str, Any]:
    ctx = context or {}
    privacy = scan_privacy(ctx)
    sanitized_ctx = {
        "process_name": ctx.get("process_name") or "",
        "process_path": ctx.get("process_path") or "",
        "window_title": privacy["sanitized_title"],
        "browser_url": privacy["sanitized_url"],
        "snip_rect": ctx.get("snip_rect") or {},
        "uia_elements": privacy["sanitized_elements"][:60],
        "selected_files": ctx.get("selected_files") or [],
        "dropped_files": ctx.get("dropped_files") or [],
    }
    visual = analyze_image_forensics(image_path)
    motion = analyze_motion_burst(burst_frames or [], interval_ms=int(ctx.get("burst_interval_ms") or 250))
    assets = discover_and_scrape_files(sanitized_ctx, deep_rea=deep_rea)
    return {
        "privacy": {
            "sensitive_detected": privacy["sensitive_detected"],
            "flags": privacy["flags"],
            "has_password_field": privacy["has_password_field"],
        },
        "context": {
            "process_name": sanitized_ctx["process_name"],
            "window_title": sanitized_ctx["window_title"],
            "browser_url": sanitized_ctx["browser_url"],
            "snip_rect": sanitized_ctx["snip_rect"],
            "preview_is_diagnostic_card": bool(ctx.get("preview_is_diagnostic_card")),
            "preview_is_real_og_image": bool(ctx.get("preview_is_real_og_image")),
            "live_dom_snapshot": ctx.get("live_dom_snapshot"),
            "uia_count": len(sanitized_ctx["uia_elements"]),
            "uia_sample": [
                {"role": e.get("role", ""), "name": str(e.get("name", ""))[:90]}
                for e in sanitized_ctx["uia_elements"][:24]
                if e.get("name")
            ],
        },
        "visual": visual,
        "motion": motion,
        "assets": assets,
    }
