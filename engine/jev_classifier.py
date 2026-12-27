#!/usr/bin/env python3
"""
REA-Snip TypeSafe Jev System One Vision + Context Categorizer (Optional).
If TYPESAFE_API_KEY (or JEV_API_KEY) is configured, sends ONE compact bundled request
(~18-28 KB thumbnail, ~200 ms) with TypeSafe-Danger-Zone-Images: true to categorize
media types, locate the primary focal attention box, and guard visible secrets.
Seamlessly falls back to fast 0-byte local heuristic categorization when unconfigured or offline.
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import os
import time
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image

JEV_API_BASE = os.environ.get("TYPESAFE_BASE_URL", "https://api.typesafe.ai").rstrip("/")
JEV_SYSTEMONE_URL = f"{JEV_API_BASE}/v1/systemone"
JEV_MODEL = os.environ.get("TYPESAFE_DEFAULT_MODEL", "jev-latest")

MEDIA_CATEGORIES: dict[str, str] = {
    "ui_interface": "App screen, website, dashboard, mobile UI, button/card/component layout, or interactive software chrome",
    "visual_art_photo_video": "Photograph, illustration, 3D render, poster, album cover, movie/video still, animation frame, or aesthetic artwork",
    "code_algorithm_terminal": "Source code editor, terminal, stack trace, math formula, shader code, JSON/config, or architecture diagram",
    "audio_daw_media": "Audio DAW, plugin/VST, waveform, mixer, sheet music, or media player",
    "document_chart_data": "Article, PDF, spreadsheet, table, graph/chart, post text, receipt, or structured notes",
    "file_binary_app": "File explorer list, desktop icons, package/archive/installer, inspector window, or system/binary tool",
    "game_3d_physics": "Video game scene, HUD, physics simulation, 3D viewport, sprite sheet, or interactive canvas",
    "mixed_workspace": "Multi-pane desktop workspace combining two or more distinct media types evenly",
}

CATEGORY_LABELS: dict[str, str] = {
    "ui_interface": "UI / Interface",
    "visual_art_photo_video": "Art / Photo / Video",
    "code_algorithm_terminal": "Code / Algorithm",
    "audio_daw_media": "Audio / DAW / Media",
    "document_chart_data": "Document / Data",
    "file_binary_app": "Files / App / Binary",
    "game_3d_physics": "Game / 3D / Physics",
    "mixed_workspace": "Mixed Workspace",
}


def load_jev_key(explicit_key: str = "") -> str:
    if explicit_key.strip():
        return explicit_key.strip()
    for var in ("TYPESAFE_API_KEY", "JEV_API_KEY"):
        val = os.environ.get(var, "").strip()
        if val:
            return val
    # Optional local .env beside the project root
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if env_file.is_file():
        try:
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                for prefix in ("TYPESAFE_API_KEY=", "JEV_API_KEY="):
                    if line.startswith(prefix):
                        v = line.split("=", 1)[1].strip().strip('"').strip("'")
                        if v:
                            return v
        except Exception:
            pass
    return ""


def _make_jev_thumbnail(image_path: str | Path, max_dim: int = 512, quality: int = 72) -> tuple[str, int]:
    im = Image.open(image_path).convert("RGB")
    w, h = im.size
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        im = im.resize((max(16, int(w * scale)), max(16, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    raw = buf.getvalue()
    return base64.b64encode(raw).decode("ascii"), len(raw)


def _local_fallback_classify(forensics: dict[str, Any]) -> dict[str, Any]:
    ctx = forensics.get("context") or {}
    vis = forensics.get("visual") or {}
    assets = forensics.get("assets") or {}
    app = str(ctx.get("process_name") or "").lower()
    title = str(ctx.get("window_title") or "").lower()
    surf = str((vis.get("structure") or {}).get("surface_hint") or "")
    files = assets.get("files") or []

    cat = "ui_interface"
    rec = "deep_ui"
    if any(k in app for k in ("fl64", "ableton", "reaper", "audacity", "spotify", "cubase", "studioone")) or any(
        f.get("kind") == "audio" for f in files
    ):
        cat, rec = "audio_daw_media", "raw"
    elif any(k in app for k in ("code", "windowsterminal", "powershell", "cmd", "wt", "cursor", "devenv", "idea")) or any(
        f.get("kind") == "code" for f in files
    ):
        cat, rec = "code_algorithm_terminal", "raw"
    elif "explorer" in app or any(f.get("kind") == "binary_or_package" for f in files):
        cat, rec = "file_binary_app", "raw"
    elif surf == "organic_photo_or_render" or any(k in title for k in ("midjourney", "pinterest", "behance", "youtube", "vimeo")):
        cat, rec = "visual_art_photo_video", "vibe"
    elif any(k in app for k in ("excel", "word", "acrobat", "notion", "logseq", "notepad")):
        cat, rec = "document_chart_data", "auto"
    elif surf == "crisp_ui_or_text":
        cat, rec = "ui_interface", "deep_ui"

    return {
        "ok": True,
        "engine": "local_heuristic",
        "category": cat,
        "category_label": CATEGORY_LABELS.get(cat, cat),
        "category_prob": 0.65,
        "recommended_mode": rec,
        "signals": {
            "has_ui_design": cat == "ui_interface",
            "has_distinctive_vibe": cat in {"visual_art_photo_video", "game_3d_physics"},
            "has_code_or_files": cat in {"code_algorithm_terminal", "file_binary_app"},
            "has_audio_or_video": cat == "audio_daw_media",
            "has_sensitive_secrets": bool((forensics.get("privacy") or {}).get("sensitive_detected")),
            "needs_vision_llm": True,
        },
        "focal_box": None,
        "bytes_sent": 0,
        "ms": 1,
        "cost_usd": 0.0,
    }


def classify_snip(
    image_path: str | Path,
    forensics: dict[str, Any],
    *,
    jev_api_key: str = "",
    allow_network: bool = True,
) -> dict[str, Any]:
    """Classify snipped media with optional TypeSafe Jev Vision + Context (or local fallback)."""
    if not allow_network:
        return _local_fallback_classify(forensics)

    key = load_jev_key(jev_api_key)
    if not key:
        return _local_fallback_classify(forensics)

    b64, img_bytes = _make_jev_thumbnail(image_path, max_dim=512, quality=72)
    ctx = forensics.get("context") or {}
    vis = forensics.get("visual") or {}
    assets = forensics.get("assets") or {}

    state = {
        "snip_image": "snip_thumb",
        "app": ctx.get("process_name") or "unknown",
        "window_title": str(ctx.get("window_title") or "")[:140],
        "url": str(ctx.get("browser_url") or "")[:160],
        "detected_files": [f.get("name") for f in (assets.get("files") or [])[:5]],
        "surface_hint": (vis.get("structure") or {}).get("surface_hint", ""),
        "has_motion": bool((forensics.get("motion") or {}).get("has_motion")),
    }

    questions: dict[str, Any] = {
        "media_category": {
            "type": "choice",
            "instructions": "Which media category best describes the primary content shown in `snip_image`?",
            "criteria": MEDIA_CATEGORIES,
        },
        "best_mode": {
            "type": "choice",
            "instructions": "Which REA-Snip extraction mode would give the user the highest-value output for `snip_image`?",
            "criteria": {
                "deep_ui": "UI screens, websites, apps, design systems, components, typography, or interactive layouts",
                "vibe": "Artwork, photos, film/video stills, illustration, lighting/aesthetic references for image or video regeneration",
                "raw": "Code, algorithms, math/physics, DAW/audio tools, files, binaries, technical systems, or engineering breakdowns",
                "auto": "General notes, documents, charts, or mixed screenshots needing a clean categorized summary",
            },
        },
        "has_ui_design": {
            "type": "noul",
            "instructions": "Does `snip_image` show a software user interface, web layout, or design component?",
        },
        "has_distinctive_vibe": {
            "type": "noul",
            "instructions": "Does `snip_image` have a distinctive visual style, art direction, photography, or film look suitable for regeneration prompts?",
        },
        "has_code_or_files": {
            "type": "noul",
            "instructions": "Does `snip_image` show source code, terminal commands, algorithms, equations, or file/system artifacts?",
        },
        "has_audio_or_video": {
            "type": "noul",
            "instructions": "Does `snip_image` show an audio DAW, waveform, synth/plugin, or video player timeline?",
        },
        "has_sensitive_secrets": {
            "type": "noul",
            "instructions": "Does `snip_image` visibly display passwords, API keys, bank/credit-card numbers, private seed phrases, or authentication secrets?",
        },
        "focal_box": {
            "type": "box",
            "instructions": "Locate the single primary visual focal subject or main hero element in `snip_image`.",
        },
    }

    payload = {
        "model": JEV_MODEL,
        "state": state,
        "assets": {
            "snip_thumb": {"type": "image", "format": "jpg", "data_base64": b64},
        },
        "questions": questions,
    }

    raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        JEV_SYSTEMONE_URL,
        data=raw_body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept-Encoding": "gzip",
            "TypeSafe-Danger-Zone-Images": "true",
            "User-Agent": "REA-Snip/1.0",
        },
        method="POST",
    )

    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=6.5) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            data = json.loads(raw.decode("utf-8", errors="replace"))
    except Exception as e:
        fb = _local_fallback_classify(forensics)
        fb["jev_fallback_reason"] = f"{type(e).__name__}: {str(e)[:120]}"
        return fb

    ms = round((time.perf_counter() - t0) * 1000)
    ans = data.get("answers") or {}
    usage = data.get("usage") or {}
    in_tok = int(usage.get("input_tokens") or 0)
    cost = round((in_tok / 1_000_000.0) * 0.042, 7)

    cat_ans = ans.get("media_category") or {}
    cat = str(cat_ans.get("choice") or "mixed_workspace")
    cat_probs = cat_ans.get("probabilities") or {}
    cat_prob = round(float(cat_probs.get(cat, cat_ans.get("confidence", 0.5)) or 0.5), 3)

    mode_ans = ans.get("best_mode") or {}
    rec_mode = str(mode_ans.get("choice") or "auto")
    mode_probs = mode_ans.get("probabilities") or {}
    rec_prob = round(float(mode_probs.get(rec_mode, 0.5)) or 0.5, 3)

    def noul_val(k: str) -> float:
        return round(float((ans.get(k) or {}).get("noul", 0.0) or 0.0), 3)

    focal_raw = (ans.get("focal_box") or {}).get("box")
    secret_p = noul_val("has_sensitive_secrets")
    local_secret = bool((forensics.get("privacy") or {}).get("sensitive_detected"))

    if cat_prob < 0.45:
        cat = _local_fallback_classify(forensics)["category"]

    return {
        "ok": True,
        "engine": f"jev:{data.get('model') or JEV_MODEL}",
        "category": cat,
        "category_label": CATEGORY_LABELS.get(cat, cat),
        "category_prob": cat_prob,
        "recommended_mode": rec_mode if rec_prob >= 0.45 else "auto",
        "recommended_mode_prob": rec_prob,
        "signals": {
            "has_ui_design": noul_val("has_ui_design") >= 0.65,
            "has_distinctive_vibe": noul_val("has_distinctive_vibe") >= 0.65,
            "has_code_or_files": noul_val("has_code_or_files") >= 0.65,
            "has_audio_or_video": noul_val("has_audio_or_video") >= 0.65,
            "has_sensitive_secrets": local_secret or (secret_p >= 0.68),
            "secret_prob": secret_p,
        },
        "focal_box": focal_raw,
        "bytes_sent": img_bytes,
        "input_tokens": in_tok,
        "ms": ms,
        "cost_usd": cost,
    }
