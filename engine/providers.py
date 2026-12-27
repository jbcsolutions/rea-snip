#!/usr/bin/env python3
"""
REA-Snip Universal Model / Subscription / Local Provider Connector.
Connects to any cloud API, subscription proxy, local model server (Ollama / LM Studio / vLLM),
or runs in strict 0-byte Offline Local Forensics mode out of the box.
"""
from __future__ import annotations

import base64
import io
import json
import os
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

CONFIG_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "REA-Snip"
CONFIG_PATH = CONFIG_DIR / "config.json"

PROVIDER_PRESETS: dict[str, dict[str, Any]] = {
    "openai": {
        "label": "OpenAI / ChatGPT API",
        "kind": "openai_compat",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4.1-mini",
        "needs_key": True,
        "env_key": "OPENAI_API_KEY",
        "hint": "Connect with your OpenAI key (gpt-4.1-mini, gpt-4o, o4-mini)",
    },
    "anthropic": {
        "label": "Anthropic / Claude API",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com/v1/messages",
        "default_model": "claude-sonnet-4-20250514",
        "needs_key": True,
        "env_key": "ANTHROPIC_API_KEY",
        "hint": "Native Claude Messages Vision API",
    },
    "gemini": {
        "label": "Google Gemini API",
        "kind": "openai_compat",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": "gemini-2.5-flash",
        "needs_key": True,
        "env_key": "GEMINI_API_KEY",
        "hint": "Fast vision extraction via Google AI Studio key",
    },
    "xai": {
        "label": "xAI / Grok API",
        "kind": "openai_compat",
        "base_url": "https://api.x.ai/v1",
        "default_model": "grok-2-vision-latest",
        "needs_key": True,
        "env_key": "XAI_API_KEY",
        "hint": "Direct xAI Grok vision API",
    },
    "openrouter": {
        "label": "OpenRouter (Any Model)",
        "kind": "openai_compat",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "google/gemini-2.5-flash",
        "needs_key": True,
        "env_key": "OPENROUTER_API_KEY",
        "hint": "Switch between Claude, GPT, Gemini, Qwen, Grok with one key",
    },
    "ollama": {
        "label": "Ollama (Local Vision)",
        "kind": "openai_compat",
        "base_url": "http://127.0.0.1:11434/v1",
        "default_model": "qwen2.5vl",
        "needs_key": False,
        "env_key": "",
        "hint": "Connect to an existing local Ollama server (downloads nothing automatically)",
    },
    "lmstudio": {
        "label": "LM Studio (Local)",
        "kind": "openai_compat",
        "base_url": "http://127.0.0.1:1234/v1",
        "default_model": "local-model",
        "needs_key": False,
        "env_key": "",
        "hint": "Connect to an existing LM Studio OpenAI-compatible server",
    },
    "custom": {
        "label": "Custom URL (Proxy / Sub / vLLM)",
        "kind": "openai_compat",
        "base_url": "http://127.0.0.1:8080/v1",
        "default_model": "default",
        "needs_key": False,
        "env_key": "",
        "hint": "Any OpenAI-compatible subscription proxy, LiteLLM, vLLM, llama.cpp, or VPS URL",
    },
    "offline_local": {
        "label": "Offline Forensics Only (0 KB)",
        "kind": "offline",
        "base_url": "",
        "default_model": "local-forensics",
        "needs_key": False,
        "env_key": "",
        "hint": "Zero network bytes: exact palette, WCAG, saliency, motion, UIA, audio DSP & static REA",
    },
}


def _port_open(host: str, port: int, timeout: float = 0.2) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def auto_detect_default_provider() -> str:
    """Zero-setup auto-discovery of local servers or configured API keys, else Offline 0-KB mode."""
    if _port_open("127.0.0.1", 11434):
        return "ollama"
    if _port_open("127.0.0.1", 1234):
        return "lmstudio"
    for pid in ("openai", "anthropic", "gemini", "xai", "openrouter"):
        env_k = PROVIDER_PRESETS[pid].get("env_key") or ""
        if env_k and os.environ.get(env_k, "").strip():
            return pid
    return "offline_local"


def default_config() -> dict[str, Any]:
    pid = auto_detect_default_provider()
    preset = PROVIDER_PRESETS[pid]
    return {
        "provider": pid,
        "base_url": preset["base_url"],
        "model": preset["default_model"],
        "api_key": "",
        "jev_enabled": True,
        "jev_api_key": "",
        "default_mode": "auto",
        "data_mode": "light",  # "light" (default) | "sharp" | "offline"
        "instant_release_extract": False,
        "privacy_guard": True,
        "hotkey": "Ctrl+Alt+S",
        "save_history": True,
        "history_dir": str(CONFIG_DIR / "captures"),
        "notes_export_dir": str(Path.home() / "Documents" / "REA-Snip-Notes"),
    }


def load_config() -> dict[str, Any]:
    cfg = default_config()
    if CONFIG_PATH.is_file():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update(saved)
        except Exception:
            pass
    # Keep unknown/removed provider ids gracefully mapped to custom or offline
    if cfg.get("provider") not in PROVIDER_PRESETS:
        cfg["provider"] = "custom" if cfg.get("base_url") else "offline_local"
    return cfg


def save_config(cfg: dict[str, Any]) -> dict[str, Any]:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return cfg


def resolve_api_key(cfg: dict[str, Any]) -> str:
    explicit = str(cfg.get("api_key") or "").strip()
    if explicit:
        return explicit
    pid = str(cfg.get("provider") or "")
    env_k = (PROVIDER_PRESETS.get(pid) or {}).get("env_key") or ""
    if env_k:
        v = os.environ.get(env_k, "").strip()
        if v:
            return v
        # Optional local .env file next to project root
        env_file = Path(__file__).resolve().parent.parent / ".env"
        if env_file.is_file():
            try:
                for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if line.startswith(env_k + "="):
                        return line.split("=", 1)[1].strip().strip('"').strip("'")
            except Exception:
                pass
    return ""


def encode_image_budgeted(image_path: str | Path, mode: str, data_mode: str = "light") -> tuple[str, int, tuple[int, int]]:
    """Compress snipped image cleanly to honor Light Data Mode budgets."""
    from PIL import Image

    im = Image.open(image_path).convert("RGB")
    w, h = im.size
    if data_mode == "sharp":
        max_dim = 1280
        quality = 86
    else:
        max_dim = 960 if mode in ("deep_ui", "vibe") else 800
        quality = 80 if mode in ("deep_ui", "vibe") else 76

    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        im = im.resize((max(16, int(w * scale)), max(16, int(h * scale))), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    raw = buf.getvalue()
    return base64.b64encode(raw).decode("ascii"), len(raw), im.size


def _urlopen(req: urllib.request.Request, timeout: float):
    """Bypass Windows system proxy for localhost/127.0.0.1 to prevent loopback hangs."""
    url = req.full_url or ""
    if "127.0.0.1" in url or "localhost" in url:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return opener.open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def test_connection(cfg: dict[str, Any]) -> dict[str, Any]:
    """Quick 1-click connection health test from the Setup drawer."""
    pid = str(cfg.get("provider") or "offline_local")
    preset = PROVIDER_PRESETS.get(pid) or PROVIDER_PRESETS["custom"]
    if preset["kind"] == "offline" or cfg.get("data_mode") == "offline":
        return {"ok": True, "provider": pid, "ms": 0, "message": "Offline local forensics active (0 bytes network)."}

    base = str(cfg.get("base_url") or preset["base_url"]).rstrip("/")
    key = resolve_api_key(cfg)
    if preset.get("needs_key") and not key:
        return {"ok": False, "provider": pid, "ms": 0, "message": f"API key needed ({preset.get('env_key') or 'api_key'})."}

    t0 = time.perf_counter()
    try:
        if preset["kind"] == "anthropic":
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/models",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01", "User-Agent": "REA-Snip/1.0"},
            )
            with _urlopen(req, timeout=6.0) as r:
                ok = 200 <= r.status < 300
            ms = round((time.perf_counter() - t0) * 1000)
            return {"ok": ok, "provider": pid, "ms": ms, "message": f"Connected to Anthropic ({ms} ms)"}

        url = f"{base}/models"
        headers = {"User-Agent": "REA-Snip/1.0"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        req = urllib.request.Request(url, headers=headers)
        try:
            with _urlopen(req, timeout=5.0) as r:
                body = r.read(4096).decode("utf-8", errors="replace")
            ms = round((time.perf_counter() - t0) * 1000)
            return {"ok": True, "provider": pid, "ms": ms, "message": f"Connected ({ms} ms)", "sample": body[:160]}
        except urllib.error.HTTPError as he:
            ms = round((time.perf_counter() - t0) * 1000)
            if he.code in (404, 405) and ("127.0.0.1" in base or "localhost" in base):
                return {"ok": True, "provider": pid, "ms": ms, "message": f"Local endpoint listening ({ms} ms)"}
            return {"ok": False, "provider": pid, "ms": ms, "message": f"HTTP {he.code}: {he.read(120).decode('utf-8', 'replace')}"}
    except Exception as e:
        ms = round((time.perf_counter() - t0) * 1000)
        return {"ok": False, "provider": pid, "ms": ms, "message": f"{type(e).__name__}: {str(e)[:120]}"}


def call_vision_model(
    cfg: dict[str, Any],
    system_prompt: str,
    user_prompt: str,
    image_paths: list[str | Path],
    mode: str,
) -> dict[str, Any]:
    """Call configured vision model (OpenAI-compat or Anthropic Messages) with strict byte tracking."""
    pid = str(cfg.get("provider") or "offline_local")
    preset = PROVIDER_PRESETS.get(pid) or PROVIDER_PRESETS["custom"]
    data_mode = str(cfg.get("data_mode") or "light")

    if preset["kind"] == "offline" or data_mode == "offline":
        return {"ok": False, "offline": True, "bytes_sent": 0, "ms": 0, "error": "offline_mode"}

    base = str(cfg.get("base_url") or preset["base_url"]).rstrip("/")
    model = str(cfg.get("model") or preset["default_model"]).strip()
    key = resolve_api_key(cfg)
    if preset.get("needs_key") and not key:
        return {"ok": False, "bytes_sent": 0, "ms": 0, "error": f"Missing API key for {preset['label']}"}

    encoded_images: list[tuple[str, int]] = []
    total_img_bytes = 0
    selected_paths = image_paths[:1] if len(image_paths) <= 1 else [image_paths[0], image_paths[len(image_paths) // 2], image_paths[-1]]
    for idx, p in enumerate(selected_paths):
        b64, b_len, _ = encode_image_budgeted(p, mode if idx == 0 else "auto", data_mode=data_mode)
        encoded_images.append((b64, b_len))
        total_img_bytes += b_len

    t0 = time.perf_counter()
    try:
        if preset["kind"] == "anthropic":
            content: list[dict[str, Any]] = []
            for b64, _ in encoded_images:
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}})
            content.append({"type": "text", "text": user_prompt})
            body = {
                "model": model,
                "max_tokens": 1400 if data_mode == "light" else 2200,
                "temperature": 0.25,
                "system": system_prompt,
                "messages": [{"role": "user", "content": content}],
            }
            raw_body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                base,
                data=raw_body,
                headers={
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                    "User-Agent": "REA-Snip/1.0",
                },
                method="POST",
            )
            with _urlopen(req, timeout=45.0) as r:
                resp_data = json.loads(r.read().decode("utf-8", errors="replace"))
            blocks = resp_data.get("content") or []
            text_out = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
            ms = round((time.perf_counter() - t0) * 1000)
            return {
                "ok": True,
                "text": text_out,
                "model": resp_data.get("model") or model,
                "provider": pid,
                "bytes_sent": total_img_bytes + len(user_prompt.encode("utf-8")),
                "ms": ms,
            }

        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        user_content: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
        for b64, _ in encoded_images:
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high" if data_mode == "sharp" else "auto"},
                }
            )
        body = {
            "model": model,
            "temperature": 0.25,
            "max_tokens": 1400 if data_mode == "light" else 2200,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        raw_body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "User-Agent": "REA-Snip/1.0"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        if pid == "openrouter":
            headers["HTTP-Referer"] = "https://github.com/jbcsolutions/rea-snip"
            headers["X-Title"] = "REA-Snip"

        req = urllib.request.Request(url, data=raw_body, headers=headers, method="POST")
        with _urlopen(req, timeout=45.0) as r:
            resp_data = json.loads(r.read().decode("utf-8", errors="replace"))
        choices = resp_data.get("choices") or []
        msg = (choices[0].get("message") or {}) if choices else {}
        text_out = str(msg.get("content") or "").strip()
        ms = round((time.perf_counter() - t0) * 1000)
        return {
            "ok": bool(text_out),
            "text": text_out,
            "model": resp_data.get("model") or model,
            "provider": pid,
            "bytes_sent": total_img_bytes + len(user_prompt.encode("utf-8")),
            "ms": ms,
            "error": "" if text_out else "Empty model response",
        }
    except urllib.error.HTTPError as he:
        ms = round((time.perf_counter() - t0) * 1000)
        err_txt = he.read(300).decode("utf-8", errors="replace")
        return {
            "ok": False,
            "provider": pid,
            "model": model,
            "bytes_sent": total_img_bytes,
            "ms": ms,
            "error": f"HTTP {he.code}: {err_txt}",
        }
    except Exception as e:
        ms = round((time.perf_counter() - t0) * 1000)
        return {
            "ok": False,
            "provider": pid,
            "model": model,
            "bytes_sent": total_img_bytes,
            "ms": ms,
            "error": f"{type(e).__name__}: {str(e)[:180]}",
        }
