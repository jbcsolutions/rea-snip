#!/usr/bin/env python3
"""
REA-Snip Main On-Demand Extraction Engine CLI.
- Lazy imports: lightweight commands (`presets`, `test`, `set-config`, `history`, `export-mb`)
  never import OpenCV/NumPy/PIL (<100 ms startup!).
- Universal targets: works seamlessly on ANY screen snip (`--image`), ANY local file
  (`--file`: image, audio, video, code, binary, archive, ASAR), OR ANY browser URL (`--url`)
  plus automatic bounded browser CSS/font/media scraping whenever snipping Chrome/Edge/Arc/Firefox!
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import providers  # Pure stdlib for config/presets/test!


def extract_primary_copy_block(mode: str, markdown_text: str) -> str:
    blocks = re.findall(r"```(?:[a-zA-Z0-9_-]*)\n(.*?)```", markdown_text, flags=re.S)
    if mode == "vibe" and blocks:
        return blocks[0].strip()
    if mode == "deep_ui":
        css_blocks = re.findall(r"```css\n(.*?)```", markdown_text, flags=re.S | re.I)
        if css_blocks:
            return css_blocks[0].strip()
    if blocks:
        return blocks[0].strip()
    return markdown_text.strip()


def run_extraction(
    image_path: str = "",
    mode: str = "auto",
    context_json_path: str = "",
    burst_paths: list[str] | None = None,
    file_path: str = "",
    url: str = "",
    override_privacy: bool = False,
    data_mode_override: str = "",
) -> dict[str, Any]:
    # Lazy-import CV/PIL/Jev modules ONLY during active extraction (0 overhead on config/settings!)
    import browser_scrape
    import forensics
    import jev_classifier
    import local_input
    import prompts

    t0 = time.perf_counter()
    cfg = providers.load_config()
    if data_mode_override:
        cfg["data_mode"] = data_mode_override

    is_offline = (cfg.get("data_mode") == "offline") or (cfg.get("provider") == "offline_local")

    ctx: dict[str, Any] = {}
    if context_json_path and Path(context_json_path).is_file():
        try:
            ctx = json.loads(Path(context_json_path).read_text(encoding="utf-8", errors="replace"))
        except Exception:
            ctx = {}

    actual_image = image_path
    actual_burst = list(burst_paths or [])
    browser_data: dict[str, Any] | None = None

    # Universal source handling: Live Browser DOM Snapshot -> Local File -> Browser URL -> Screen Snip
    if ctx.get("live_dom_snapshot") and not actual_image:
        dom = ctx["live_dom_snapshot"]
        dom_url = str(dom.get("url") or url or "")
        dom_title = str(dom.get("title") or dom_url or "Live Browser Tab")
        pseudo_scraped = {
            "ok": True,
            "url": dom_url,
            "title": dom_title,
            "meta": {"og:image": dom.get("ogImage", "")},
            "stack_hints": dom.get("stack") or ["Live Chrome DOM"],
            "css_vars": dom.get("cssVars") or {},
            "fonts": dom.get("fonts") or [],
            "media_assets": dom.get("media") or [],
        }
        browser_data = pseudo_scraped
        actual_image, url_burst, url_ctx = local_input.prepare_url_input(dom_url, pseudo_scraped)
        ctx = {**url_ctx, **ctx}
        if not actual_burst:
            actual_burst = url_burst
    elif file_path and Path(file_path).is_file():
        actual_image, local_burst, local_ctx = local_input.prepare_local_file_input(file_path)
        ctx = {**local_ctx, **ctx}
        if not actual_burst:
            actual_burst = local_burst
    elif url and not actual_image:
        browser_data = browser_scrape.scrape_public_page(url) if not is_offline else {"ok": False, "skipped": "offline"}
        actual_image, url_burst, url_ctx = local_input.prepare_url_input(url, browser_data or {})
        ctx = {**url_ctx, **ctx}
        if not actual_burst:
            actual_burst = url_burst

    if not actual_image or not Path(actual_image).is_file():
        return {"ok": False, "error": "No valid image, file, or URL supplied to extract."}

    norm_mode = mode.strip().lower().replace(" ", "_")
    if norm_mode not in ("auto", "deep_ui", "vibe", "raw"):
        norm_mode = "auto"

    # 1. Local Deterministic Forensics (0 network bytes, <60 ms)
    forensic_bundle = forensics.build_local_forensic_bundle(
        actual_image,
        context=ctx,
        burst_frames=actual_burst,
        deep_rea=(norm_mode == "raw"),
    )

    local_sensitive = bool((forensic_bundle.get("privacy") or {}).get("sensitive_detected"))

    # Optional bounded browser page CSS/font/media scrape when snipping a browser window
    detected_url = str((forensic_bundle.get("context") or {}).get("browser_url") or url or "").strip()
    if detected_url and browser_data is None and (not is_offline) and (not local_sensitive or override_privacy):
        if norm_mode in ("deep_ui", "raw", "auto"):
            browser_data = browser_scrape.scrape_public_page(detected_url)

    if browser_data and browser_data.get("ok"):
        forensic_bundle["browser_page"] = browser_data

    # 2. TypeSafe Jev System One Vision + Context Categorizer (~220 ms, ~18 KB)
    allow_jev = bool(cfg.get("jev_enabled", True)) and (not is_offline) and (not local_sensitive or override_privacy)
    classification = jev_classifier.classify_snip(
        actual_image,
        forensic_bundle,
        jev_api_key=str(cfg.get("jev_api_key") or ""),
        allow_network=allow_jev,
    )

    privacy_blocked = (
        bool(cfg.get("privacy_guard", True))
        and (not override_privacy)
        and (local_sensitive or bool((classification.get("signals") or {}).get("has_sensitive_secrets")))
    )

    bytes_sent = int(classification.get("bytes_sent") or 0)
    if browser_data and browser_data.get("ok"):
        # Track browser HTML read transparently in telemetry? Keep bytes_sent strictly for upload payload, record html_kb separately
        pass

    vlm_meta: dict[str, Any] = {"ok": False, "provider": cfg.get("provider"), "model": cfg.get("model"), "ms": 0}

    if privacy_blocked:
        markdown_out = prompts.format_offline_report(
            norm_mode,
            forensic_bundle,
            classification,
            reason="Privacy Shield blocked cloud upload — sensitive secret/password detected",
        )
    elif is_offline:
        markdown_out = prompts.format_offline_report(
            norm_mode,
            forensic_bundle,
            classification,
            reason="Offline Light Data Mode selected",
        )
    else:
        sys_p, user_p = prompts.build_mode_prompts(norm_mode, forensic_bundle, classification)
        all_imgs = [actual_image] + [p for p in actual_burst if p != actual_image]
        vlm_meta = providers.call_vision_model(cfg, sys_p, user_p, all_imgs, norm_mode)
        bytes_sent += int(vlm_meta.get("bytes_sent") or 0)
        if vlm_meta.get("ok") and vlm_meta.get("text"):
            markdown_out = vlm_meta["text"]
        else:
            markdown_out = prompts.format_offline_report(
                norm_mode,
                forensic_bundle,
                classification,
                reason=f"Provider fallback ({vlm_meta.get('error', 'unreachable')})",
            )

    total_ms = round((time.perf_counter() - t0) * 1000)
    quick_copy = extract_primary_copy_block(norm_mode, markdown_out)

    result: dict[str, Any] = {
        "ok": True,
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "source_kind": "file" if file_path else ("url" if (url and not image_path) else "screen"),
        "preview_image": actual_image,
        "mode": norm_mode,
        "category": classification.get("category"),
        "category_label": classification.get("category_label"),
        "category_prob": classification.get("category_prob"),
        "recommended_mode": classification.get("recommended_mode"),
        "privacy_blocked": privacy_blocked,
        "privacy_flags": (forensic_bundle.get("privacy") or {}).get("flags") or [],
        "telemetry": {
            "total_ms": total_ms,
            "jev_ms": classification.get("ms", 0),
            "vlm_ms": vlm_meta.get("ms", 0),
            "bytes_sent": bytes_sent,
            "kb_sent": round(bytes_sent / 1024.0, 1),
            "browser_scraped": bool(browser_data and browser_data.get("ok")),
            "jev_engine": classification.get("engine"),
            "vlm_provider": vlm_meta.get("provider") if vlm_meta.get("ok") else "local_forensics",
            "vlm_model": vlm_meta.get("model") if vlm_meta.get("ok") else "deterministic",
            "jev_cost_usd": classification.get("cost_usd", 0.0),
            "data_mode": cfg.get("data_mode", "light"),
        },
        "palette": (forensic_bundle.get("visual") or {}).get("palette", [])[:6],
        "dimensions": (forensic_bundle.get("visual") or {}).get("dimensions", {}),
        "motion": forensic_bundle.get("motion", {}),
        "assets": forensic_bundle.get("assets", {}),
        "browser_page": browser_data if (browser_data and browser_data.get("ok")) else None,
        "quick_copy": quick_copy,
        "markdown": markdown_out,
        "forensics": forensic_bundle,
        "classification": classification,
    }

    if cfg.get("save_history", True):
        try:
            hdir = Path(cfg.get("history_dir") or (providers.CONFIG_DIR / "captures"))
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            slug = re.sub(r"[^a-z0-9]+", "-", str(classification.get("category") or "snip").lower()).strip("-")
            out_dir = hdir / f"{stamp}-{norm_mode}-{slug}"
            out_dir.mkdir(parents=True, exist_ok=True)
            dst_img = out_dir / f"snip{Path(actual_image).suffix or '.png'}"
            if Path(actual_image).resolve() != dst_img.resolve():
                shutil.copy2(actual_image, dst_img)
            (out_dir / "result.md").write_text(markdown_out, encoding="utf-8")
            (out_dir / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
            result["saved_dir"] = str(out_dir)
            result["saved_md"] = str(out_dir / "result.md")
        except Exception as e:
            result["save_warning"] = str(e)[:120]

    return result


def export_markdown_note(result_json_path: str) -> dict[str, Any]:
    cfg = providers.load_config()
    notes_dir = Path(cfg.get("notes_export_dir") or (Path.home() / "Documents" / "REA-Snip-Notes"))
    data = json.loads(Path(result_json_path).read_text(encoding="utf-8"))
    notes_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    stamp = dt.datetime.now().strftime("%H%M%S")
    cat = re.sub(r"[^a-z0-9-]+", "-", str(data.get("category") or "snip").lower()).strip("-")
    mode = str(data.get("mode") or "auto")
    note_path = notes_dir / f"{today}-rea-snip-{mode}-{cat}-{stamp}.md"
    tel = data.get("telemetry") or {}
    front = [
        "---",
        "type: rea-snip",
        f"date: {today}",
        f"mode: {mode}",
        f"category: {data.get('category')}",
        f"kb_sent: {tel.get('kb_sent', 0)}",
        "tags: [rea-snip, extraction]",
        "---",
        "",
        str(data.get("markdown") or ""),
        "",
        f"<!-- Saved by REA-Snip source: {data.get('saved_dir', '')} -->",
        "",
    ]
    note_path.write_text("\n".join(front), encoding="utf-8")
    return {"ok": True, "path": str(note_path)}


def list_history(limit: int = 12) -> list[dict[str, Any]]:
    cfg = providers.load_config()
    hdir = Path(cfg.get("history_dir") or (providers.CONFIG_DIR / "captures"))
    if not hdir.is_dir():
        return []
    items = []
    for d in sorted(hdir.iterdir(), key=lambda p: p.name, reverse=True):
        rj = d / "result.json"
        if not rj.is_file():
            continue
        try:
            data = json.loads(rj.read_text(encoding="utf-8"))
            items.append(
                {
                    "dir": str(d),
                    "timestamp": data.get("timestamp", ""),
                    "mode": data.get("mode", "auto"),
                    "category_label": data.get("category_label", "Snip"),
                    "kb_sent": (data.get("telemetry") or {}).get("kb_sent", 0),
                    "result_json": str(rj),
                }
            )
        except Exception:
            continue
        if len(items) >= limit:
            break
    return items


def main() -> int:
    ap = argparse.ArgumentParser(description="REA-Snip Extraction Engine")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ex = sub.add_parser("extract", help="Extract a snipped image, local file, or browser URL")
    p_ex.add_argument("--image", default="")
    p_ex.add_argument("--file", default="")
    p_ex.add_argument("--url", default="")
    p_ex.add_argument("--mode", default="auto", choices=["auto", "deep_ui", "vibe", "raw"])
    p_ex.add_argument("--context", default="")
    p_ex.add_argument("--burst", nargs="*", default=[])
    p_ex.add_argument("--override-privacy", action="store_true")
    p_ex.add_argument("--data-mode", default="", choices=["", "light", "sharp", "offline"])
    p_ex.add_argument("--out", default="")

    sub.add_parser("presets", help="List available provider presets and active config")
    sub.add_parser("test", help="Test active provider connection")

    p_set = sub.add_parser("set-config", help="Update config fields from JSON string or file")
    p_set.add_argument("--json", default="")
    p_set.add_argument("--file", default="")

    p_hist = sub.add_parser("history", help="List recent captures")
    p_hist.add_argument("--limit", type=int, default=12)

    p_note = sub.add_parser("export-note", help="Export a saved result.json as a Markdown note")
    p_note.add_argument("--result", required=True)

    args = ap.parse_args()
    if args.cmd == "extract":
        res = run_extraction(
            image_path=args.image,
            mode=args.mode,
            context_json_path=args.context,
            burst_paths=args.burst,
            file_path=args.file,
            url=args.url,
            override_privacy=args.override_privacy,
            data_mode_override=args.data_mode,
        )
        if args.out:
            Path(args.out).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if args.cmd == "presets":
        cfg = providers.load_config()
        safe_cfg = {**cfg, "api_key": ("***" if cfg.get("api_key") else ""), "jev_api_key": ("***" if cfg.get("jev_api_key") else "")}
        print(json.dumps({"config": safe_cfg, "presets": providers.PROVIDER_PRESETS}, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "test":
        cfg = providers.load_config()
        res = providers.test_connection(cfg)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    if args.cmd == "set-config":
        cfg = providers.load_config()
        raw_patch = Path(args.file).read_text(encoding="utf-8") if args.file else args.json
        patch = json.loads(raw_patch) if raw_patch else {}
        if isinstance(patch, dict):
            for secret_field in ("api_key", "jev_api_key"):
                if patch.get(secret_field) == "***":
                    patch.pop(secret_field, None)
            cfg.update(patch)
            if "provider" in patch and patch["provider"] in providers.PROVIDER_PRESETS:
                pr = providers.PROVIDER_PRESETS[patch["provider"]]
                if "base_url" not in patch:
                    cfg["base_url"] = pr["base_url"]
                if "model" not in patch:
                    cfg["model"] = pr["default_model"]
            providers.save_config(cfg)
        print(json.dumps({"ok": True, "provider": cfg.get("provider"), "model": cfg.get("model")}, ensure_ascii=False))
        return 0
    if args.cmd == "history":
        print(json.dumps({"items": list_history(args.limit)}, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "export-note":
        print(json.dumps(export_markdown_note(args.result), indent=2, ensure_ascii=False))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
