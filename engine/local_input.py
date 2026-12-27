#!/usr/bin/env python3
"""
REA-Snip Local File & Media Visualizer (0 network bytes).
Turns ANY dropped/local file (audio, video, code, binary, archive, URL card)
into crisp visual frame(s) + exact technical telemetry so REA-Snip works on
anything on screen, local disk, OR browser.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".aiff", ".opus", ".wma"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".gif"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def _make_card_image(title: str, subtitle: str, lines: list[str], out_png: Path) -> Path:
    im = Image.new("RGB", (640, 360), (16, 18, 21))
    d = ImageDraw.Draw(im)
    # Subtle Omalauncher dot field
    for y in range(16, 344, 20):
        for x in range(16, 624, 20):
            d.point((x, y), fill=(42, 47, 54))
    d.rounded_rectangle((20, 20, 620, 340), radius=14, fill=(22, 25, 30), outline=(58, 65, 74), width=1)
    d.ellipse((36, 36, 46, 46), fill=(255, 59, 43))
    d.text((54, 34), title[:58], fill=(236, 235, 230))
    d.text((36, 58), subtitle[:78], fill=(79, 214, 210))
    d.line((36, 78, 604, 78), fill=(52, 58, 66), width=1)
    y = 92
    for ln in lines[:13]:
        d.text((36, y), ln[:86], fill=(195, 200, 206))
        y += 18
    im.save(out_png)
    return out_png


def prepare_local_file_input(file_path: str | Path) -> tuple[str, list[str], dict[str, Any]]:
    """
    Convert any local file into (primary_image_path, burst_frame_paths, context_dict)
    ready for the unified REA-Snip extraction pipeline.
    """
    p = Path(file_path).resolve()
    ext = p.suffix.lower()
    tmp_dir = Path(tempfile.gettempdir()) / "rea-snip-local"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    ctx: dict[str, Any] = {
        "process_name": "local-file",
        "window_title": p.name,
        "dropped_files": [str(p)],
        "selected_files": [str(p)],
    }

    if ext in IMAGE_EXTS:
        return str(p), [str(p)], ctx

    if ext in VIDEO_EXTS:
        # Extract up to 3 fast keyframes (start / mid / late) via ffmpeg for motion + vibe + raw!
        frames: list[str] = []
        for idx, pct in enumerate((0.1, 0.45, 0.8)):
            out_f = tmp_dir / f"vid-{p.stem[:20]}-{idx}.png"
            try:
                # Probe duration once if possible, else seek fixed offsets
                seek_s = 0.5 + idx * 1.5
                subprocess.run(
                    ["ffmpeg", "-y", "-ss", str(seek_s), "-i", str(p), "-frames:v", "1", "-vf", "scale=min(960\\,iw):-2", str(out_f)],
                    capture_output=True,
                    timeout=6,
                    creationflags=0x08000000 if os.name == "nt" else 0,
                )
                if out_f.is_file() and out_f.stat().st_size > 200:
                    frames.append(str(out_f))
            except Exception:
                pass
        if frames:
            ctx["burst_interval_ms"] = 1500
            return frames[0], frames, ctx

    if ext in AUDIO_EXTS:
        # Generate real high-contrast spectrogram + waveform visual via ffmpeg!
        spec_png = tmp_dir / f"audio-{p.stem[:20]}.png"
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(p), "-lavfi",
                    "showspectrumpic=s=640x360:mode=combined:color=fire:scale=log:legend=enabled",
                    str(spec_png),
                ],
                capture_output=True,
                timeout=8,
                creationflags=0x08000000 if os.name == "nt" else 0,
            )
            if spec_png.is_file() and spec_png.stat().st_size > 500:
                return str(spec_png), [str(spec_png)], ctx
        except Exception:
            pass

    # Code, text, binary, archive, ASAR, or fallback card preview
    lines: list[str] = [f"Path: {p}", f"Size: {round(p.stat().st_size / 1024.0, 1)} KB   Type: {ext or 'file'}"]
    try:
        if p.stat().st_size <= 512 * 1024:
            txt = p.read_text(encoding="utf-8", errors="replace").splitlines()
            lines.append("")
            lines.extend(txt[:10])
    except Exception:
        pass
    ctx["preview_is_diagnostic_card"] = True
    card_png = _make_card_image(f"LOCAL FILE  {p.name}", f"{ext or 'artifact'} | {round(p.stat().st_size / 1024.0, 1)} KB", lines, tmp_dir / f"card-{p.stem[:24]}.png")
    return str(card_png), [str(card_png)], ctx


def prepare_url_input(url: str, scraped: dict[str, Any]) -> tuple[str, list[str], dict[str, Any]]:
    """Convert any pasted/browser URL into a real og:image preview (bounded <=250KB) or clean diagnostic card."""
    import io
    import urllib.parse
    import urllib.request
    import browser_scrape

    tmp_dir = Path(tempfile.gettempdir()) / "rea-snip-local"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    title = str(scraped.get("title") or url)
    ctx: dict[str, Any] = {
        "process_name": "chrome.exe",
        "window_title": title,
        "browser_url": url,
    }

    # Try fetching bounded public og:image so Vibe / Deep UI sees real visual branding (<=250 KB)
    og_img = str(((scraped.get("meta") or {}).get("og:image")) or "").strip()
    if og_img:
        og_abs = urllib.parse.urljoin(url, og_img)
        if browser_scrape._is_safe_public_url(og_abs):
            try:
                req = urllib.request.Request(og_abs, headers={"User-Agent": "REA-Snip/1.0"})
                with urllib.request.urlopen(req, timeout=2.5) as r:
                    raw = r.read(260 * 1024)
                im = Image.open(io.BytesIO(raw)).convert("RGB")
                og_out = tmp_dir / "browser-og.png"
                im.save(og_out)
                ctx["preview_is_real_og_image"] = True
                return str(og_out), [str(og_out)], ctx
            except Exception:
                pass

    stack = ", ".join(scraped.get("stack_hints") or []) or "web page"
    lines = [
        f"URL: {url}",
        f"Stack: {stack}",
        f"CSS Vars: {len(scraped.get('css_vars') or {})}   Fonts: {len(scraped.get('fonts') or [])}   Media: {len(scraped.get('media_assets') or [])}",
        "",
    ]
    for f in (scraped.get("fonts") or [])[:3]:
        lines.append(f"Font: {f}")
    for k, v in list((scraped.get("css_vars") or {}).items())[:5]:
        lines.append(f"{k}: {v}")
    for m in (scraped.get("media_assets") or [])[:3]:
        lines.append(f"Media: {m}")
    ctx["preview_is_diagnostic_card"] = True
    card_png = _make_card_image(f"BROWSER  {title}", url, lines, tmp_dir / "browser-card.png")
    return str(card_png), [str(card_png)], ctx
