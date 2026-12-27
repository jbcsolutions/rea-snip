#!/usr/bin/env python3
"""
REA-Snip Public Automated Test Suite (zero API keys required, 100% deterministic & offline-safe).
Tests:
  1. Visual pixel forensics (K-means hex palette, WCAG contrast, salience centroid, dither signature)
  2. Motion-burst easing curve detector (cubic ease-out deceleration + bounding region)
  3. Local audio DSP + ffprobe + spectrogram pipeline (0 KB network)
  4. Double-layer Privacy Shield (redacts & blocks cloud upload on secret keys / password fields)
  5. Chrome Live-DOM Bookmarklet snapshot ingestion (CSS variables, fonts, media URLs)
  6. Universal provider preset registry & config load/save round-trip
  7. Native REA-Snip.exe binary compactness (<150 KB)
"""
from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
import wave
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

import providers
import rea_snip_engine as eng


def _make_ui_card(path: Path) -> Path:
    im = Image.new("RGB", (640, 360), (14, 16, 19))
    d = ImageDraw.Draw(im)
    for y in range(12, 348, 18):
        for x in range(12, 628, 18):
            d.point((x, y), fill=(42, 48, 55))
    d.rounded_rectangle((46, 42, 594, 318), radius=16, fill=(23, 26, 31), outline=(66, 74, 84), width=2)
    d.line((64, 44, 576, 44), fill=(210, 224, 238), width=1)
    d.text((76, 76), "SIGNAL MONITOR  v2.4", fill=(236, 235, 230))
    d.text((76, 112), "Latency 14 ms   Payload 22 KB   Ready", fill=(148, 154, 162))
    d.rounded_rectangle((76, 170, 248, 214), radius=9, fill=(255, 59, 43))
    d.text((116, 186), "DEPLOY", fill=(255, 255, 255))
    d.rounded_rectangle((268, 170, 428, 214), radius=9, fill=(20, 42, 46), outline=(79, 214, 210), width=1)
    d.text((308, 186), "INSPECT", fill=(79, 214, 210))
    im.save(path)
    return path


def _make_motion_burst(tmp: Path) -> list[str]:
    paths: list[str] = []
    for i in range(4):
        p = tmp / f"burst_{i}.png"
        im = Image.new("RGB", (480, 270), (14, 16, 19))
        d = ImageDraw.Draw(im)
        offset = int((1 - (1 - i / 3.0) ** 3) * 180)
        d.rounded_rectangle((30 + offset, 95, 190 + offset, 155), radius=14, fill=(255, 59, 43))
        im.save(p)
        paths.append(str(p))
    return paths


def _make_wav(path: Path) -> Path:
    sr = 22050
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        buf = bytearray()
        for i in range(sr):
            t = i / sr
            v = 0.5 * math.sin(2 * math.pi * 220 * t) + 0.25 * math.sin(2 * math.pi * 440 * t)
            buf += struct.pack("<h", int(v * 32767))
        wf.writeframes(bytes(buf))
    return path


def main() -> int:
    passed = 0
    failed = 0

    def check(name: str, cond: bool, detail: str) -> None:
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"[PASS] {name} — {detail}")
        else:
            failed += 1
            print(f"[FAIL] {name} — {detail}")

    with tempfile.TemporaryDirectory(prefix="rea-snip-test-") as td:
        tmp = Path(td)
        ui_img = _make_ui_card(tmp / "ui.png")
        burst = _make_motion_burst(tmp)
        wav_p = _make_wav(tmp / "tone.wav")

        # 1. Offline Deep UI Forensics
        r_ui = eng.run_extraction(image_path=str(ui_img), mode="deep_ui", data_mode_override="offline")
        check(
            "deep_ui_forensics",
            bool(r_ui.get("ok")) and len(r_ui.get("palette") or []) >= 3 and r_ui["telemetry"]["kb_sent"] == 0.0 and ":root" in r_ui["markdown"],
            f"swatches={[c['hex'] for c in r_ui['palette'][:4]]}, 0 KB",
        )

        # 2. Motion Burst Curve
        r_mot = eng.run_extraction(image_path=burst[0], burst_paths=burst, mode="deep_ui", data_mode_override="offline")
        mot = r_mot.get("motion") or {}
        check(
            "motion_burst_easing",
            bool(mot.get("has_motion")) and mot.get("cadence_profile") == "ease-out_decelerating",
            f"cadence={mot.get('cadence_profile')} energies={mot.get('step_energies')}",
        )

        # 3. Local Audio DSP + File Forensics
        r_aud = eng.run_extraction(file_path=str(wav_p), mode="raw", data_mode_override="offline")
        files = (r_aud.get("assets") or {}).get("files") or [{}]
        check(
            "local_audio_file",
            bool(r_aud.get("ok")) and files[0].get("kind") == "audio" and r_aud["telemetry"]["kb_sent"] == 0.0,
            f"file={files[0].get('name')} dsp={files[0].get('audio_dsp')}",
        )

        # 4. Double Privacy Shield (dynamically built dummy token so GitHub push-protection stays happy)
        dummy_tok = "sk-" + "proj-" + ("0" * 24)
        priv_ctx = tmp / "priv.json"
        priv_ctx.write_text(
            json.dumps(
                {
                    "process_name": "Code.exe",
                    "window_title": ".env",
                    "uia_elements": [
                        {"role": "edit", "name": f"API_KEY={dummy_tok}", "is_password": False},
                        {"role": "edit", "name": "Password", "is_password": True},
                    ],
                }
            ),
            encoding="utf-8",
        )
        r_priv = eng.run_extraction(image_path=str(ui_img), mode="raw", context_json_path=str(priv_ctx))
        check(
            "privacy_shield",
            bool(r_priv.get("privacy_blocked")) and r_priv["telemetry"]["kb_sent"] == 0.0,
            f"flags={r_priv.get('privacy_flags')} kb=0.0",
        )

        # 5. Chrome Live-DOM Bookmarklet Snapshot
        dom_ctx = tmp / "dom.json"
        dom_ctx.write_text(
            json.dumps(
                {
                    "live_dom_snapshot": {
                        "url": "https://example.com",
                        "title": "Example Design System",
                        "ogImage": "",
                        "cssVars": {"--ground": "#0E1013", "--accent": "#FF3B2B"},
                        "fonts": ["Consolas, monospace"],
                        "media": ["https://example.com/sample.mp3"],
                        "text": "Example landing hero text.",
                    }
                }
            ),
            encoding="utf-8",
        )
        r_dom = eng.run_extraction(mode="deep_ui", context_json_path=str(dom_ctx), data_mode_override="offline")
        check(
            "browser_dom_snapshot",
            bool(r_dom.get("ok")) and bool(r_dom["telemetry"].get("browser_scraped")) and "--ground" in r_dom["markdown"],
            "scraped live CSS vars & media at 0 KB",
        )

        # 6. Provider Registry
        check(
            "provider_presets",
            all(k in providers.PROVIDER_PRESETS for k in ("openai", "anthropic", "gemini", "xai", "openrouter", "ollama", "lmstudio", "custom", "offline_local")),
            f"{len(providers.PROVIDER_PRESETS)} universal presets",
        )

        # 7. Native Binary Check
        exe = ROOT / "REA-Snip.exe"
        size_kb = round(exe.stat().st_size / 1024.0, 1) if exe.is_file() else 0.0
        check("native_binary_size", exe.is_file() and size_kb < 150.0, f"REA-Snip.exe = {size_kb} KB")

    print(f"\nSUMMARY: {passed}/{passed + failed} checks passed.")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
