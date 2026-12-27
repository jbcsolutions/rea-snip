#!/usr/bin/env python3
"""
REA-Snip Mode Prompts & Offline Fallback Formatters.
Zero generic AI filler. Measured forensic facts are injected directly into prompts
so models never hallucinate hex colors, dimensions, or file metadata.
"""
from __future__ import annotations

import json
from typing import Any

SYSTEM_BASE = (
    "You are REA-Snip, a Silicon Valley principal-level reverse-engineering, visual forensics, "
    "and design-systems extraction engine. Rules:\n"
    "1. Never invent measurements when exact measured values are supplied in FORENSIC_DATA.\n"
    "2. Separate observed facts from inferences clearly.\n"
    "3. Zero fluff, zero filler ('stunning', 'seamless', 'masterpiece', '8k', 'elevate', 'next-level').\n"
    "4. Output crisp, copy-ready Markdown with plain `## Heading` lines (never bold headings like `**## Heading**`) so the user can immediately use or paste it.\n"
    "5. If `preview_is_diagnostic_card` is true, the image is only a local diagnostic placeholder card — NEVER describe the placeholder card UI itself; analyze the actual target file, audio DSP, code, or website data in FORENSIC_DATA."
)


def build_mode_prompts(mode: str, forensics: dict[str, Any], classification: dict[str, Any]) -> tuple[str, str]:
    compact_forensics = json.dumps(
        {
            "category": classification.get("category_label"),
            "app": (forensics.get("context") or {}).get("process_name"),
            "window_title": (forensics.get("context") or {}).get("window_title"),
            "url": (forensics.get("context") or {}).get("browser_url"),
            "preview_is_diagnostic_card": (forensics.get("context") or {}).get("preview_is_diagnostic_card", False),
            "live_dom_snapshot": (forensics.get("context") or {}).get("live_dom_snapshot"),
            "dimensions": (forensics.get("visual") or {}).get("dimensions"),
            "theme": (forensics.get("visual") or {}).get("theme_polarity"),
            "palette": (forensics.get("visual") or {}).get("palette", [])[:6],
            "color_science": (forensics.get("visual") or {}).get("color_science"),
            "structure": (forensics.get("visual") or {}).get("structure"),
            "attention_map": (forensics.get("visual") or {}).get("attention_map"),
            "jev_focal_box": classification.get("focal_box"),
            "motion": forensics.get("motion"),
            "uia_sample": (forensics.get("context") or {}).get("uia_sample", [])[:16],
            "assets": forensics.get("assets"),
            "browser_page": forensics.get("browser_page"),
        },
        ensure_ascii=False,
    )

    if mode == "deep_ui":
        user = (
            "MODE: DEEP UI FORENSIC SCRAPE\n"
            f"FORENSIC_DATA:\n{compact_forensics}\n\n"
            "Analyze the captured UI thoroughly using both the image(s) and measured FORENSIC_DATA. "
            "Produce these exact Markdown sections:\n"
            "## 1. Visual Identity & Craft Thesis\n"
            "- Exact design school/lineage, visual tone, and the ONE bold signature move holding the screen together.\n"
            "## 2. Measured Color & Surface System\n"
            "- Map measured hex swatches to roles (`--ground`, `--surface`, `--ink`, `--accent`, `--hairline`) with WCAG contrast notes.\n"
            "- Describe glass/acrylic/blur, border hairlines, specular rim highlights, and elevation shadows.\n"
            "## 3. Typography & Optical Hierarchy\n"
            "- Observed display/UI/mono type style, closest free open-source face swaps (never Inter/Roboto/Arial), weights, tracking, tabular-nums usage, and type scale.\n"
            "## 4. Layout Geometry, Spacing & Density\n"
            "- Grid structure, alignment rails, base spacing unit (px), corner radii & concentric nesting, whitespace rhythm.\n"
            "## 5. Lighting, Materiality & Micro-Texture\n"
            "- Key light direction, surface sheen/roughness, dithering/grain/halftone or flat vector finish.\n"
            "## 6. Animation & Interaction Choreography\n"
            "- If motion burst frames are present, report exact observed easing/duration/region; otherwise infer exact micro-interaction physics (durations ms, cubic-bezier curves, hover/press states, stagger).\n"
            "## 7. Focus & Visual Attention Flow\n"
            "- Primary eye-entry anchor (align with measured salience centroid / focal box), 1->2->3 scan order, CTA pull, and any visual friction.\n"
            "## 8. Copy-Ready CSS Tokens\n"
            "```css\n:root { ... }\n```"
        )
        return SYSTEM_BASE, user

    if mode == "vibe":
        ar = ((forensics.get("visual") or {}).get("dimensions") or {}).get("closest_mj_ar", "16:9")
        user = (
            "MODE: VIBE — HYPER-SPECIFIC VISUAL DIVERGENCE DESCRIPTOR GENERATOR\n"
            f"FORENSIC_DATA:\n{compact_forensics}\n\n"
            "Your job is to extract EVERY subtle, high-divergence visual text detail required to regenerate this exact "
            "aesthetic/style in Midjourney, Flux, Grok Imagine, Seedance, Kling, Veo, or Runway — WITHOUT generic AI clichés "
            "(FORBIDDEN words: cinematic, masterpiece, stunning, hyperrealistic, 8k, ultra detailed, trending on artstation, best quality).\n"
            "Produce these exact Markdown sections:\n"
            "## 1. Visual Divergence DNA (5 Defining Signatures)\n"
            "- The 5 ultra-specific aesthetic traits that separate this look from generic outputs.\n"
            "## 2. Camera, Optics & Composition\n"
            "- Lens focal length (mm), aperture/depth-of-field falloff, camera height & angle, sensor/film emulsion, halation/chromatic aberration/vignette, framing geometry.\n"
            "## 3. Lighting Rig & Color Grade\n"
            "- Light source shape/direction/hardness, key-to-fill contrast ratio, Kelvin temperature split, shadow toe tint, highlight roll-off, exact measured hex anchors.\n"
            "## 4. Material, Surface & Render Physics\n"
            "- Surface microstructure (matte/anodized/wet/velvet/glass/CRT/2x2 Bayer dither/risograph/film weave/cel-shade), noise grain size, edge treatment.\n"
            "## 5. Ready-to-Paste Image Prompt (Midjourney / Flux / Grok)\n"
            f"```text\n<single dense, hyper-specific prompt ending with --ar {ar} --style raw>\n```\n"
            "## 6. Ready-to-Paste Video Prompt (Seedance / Kling / Veo / Grok Video)\n"
            "```text\n<single prompt specifying camera move, temporal lighting continuity, micro-motion physics, and cadence>\n```\n"
            "## 7. Divergent Keyword Bank (Comma-Separated)\n"
            "```text\n<25-35 hyper-specific comma-separated style/optics/material/color/atmosphere keywords>\n```\n"
            "## 8. Negative Prompt (What Breaks This Vibe)\n"
            "```text\n<10-15 exact artifacts/styles to exclude>\n```"
        )
        return SYSTEM_BASE, user

    if mode == "raw":
        user = (
            "MODE: RAW REA — COMPLETE FORENSIC REVERSE-ENGINEERING SCRAPE\n"
            f"FORENSIC_DATA:\n{compact_forensics}\n\n"
            "Perform a ruthless, exhaustive REA scrape of EVERYTHING visible AND every underlying system/file/media/code "
            "artifact present in FORENSIC_DATA + image(s). Produce these exact Markdown sections:\n"
            "## 1. Scraped Artifacts, Files & Media Inventory\n"
            "- App/process, URLs, files, audio/video streams (codecs/SR/bitrate/duration), binaries/ASAR/packages, and visible text/data extracted verbatim where short.\n"
            "## 2. Code, Functions & Algorithms\n"
            "- Reconstruct any visible code/formulas/queries/UI logic cleanly. Name underlying algorithms, data structures, state flow, and complexity.\n"
            "## 3. Physics, Math & System Mechanics\n"
            "- Break down underlying physics, DSP/audio routing, shader/render math, motion springs, layout constraints, or protocol mechanics shown or implied.\n"
            "## 4. Strengths (What Works Well)\n"
            "- Concrete, evidence-backed engineering or design strengths.\n"
            "## 5. Weaknesses & Hidden Risks\n"
            "- Real bottlenecks, UX friction, edge cases, perf/memory/security flaws, or visual slop.\n"
            "## 6. What I Would Improve (Concrete Blueprint)\n"
            "- Top 4 ranked, immediately actionable upgrades with exact technical/design changes."
        )
        return SYSTEM_BASE, user

    # Default: AUTO / SMART categorized extraction
    cat = classification.get("category_label") or "Media"
    user = (
        f"MODE: AUTO SMART EXTRACT (Categorized as: {cat})\n"
        f"FORENSIC_DATA:\n{compact_forensics}\n\n"
        "Deliver a super clean, idiot-proof, high-signal extraction tailored to this media category.\n"
        "Produce these exact Markdown sections:\n"
        "## 1. What This Is\n"
        "- Crisp 1-2 sentence plain-English identification (category, source app/URL, core purpose).\n"
        "## 2. Extracted Payload\n"
        "- The exact usable content extracted cleanly (clean text/table/code block if text/code; key UI tokens if UI; key style/subject details if art/photo; track/plugin/settings if DAW/audio; file specs if files).\n"
        "## 3. Key Signals & Measurements\n"
        "- Bullet list of the sharpest measured facts (dominant hex colors, dimensions, files/URLs, notable patterns).\n"
        "## 4. Quick Reuse / Next Action\n"
        "- One immediately useful copyable snippet, command, prompt, or improvement suggestion."
    )
    return SYSTEM_BASE, user


def format_offline_report(mode: str, forensics: dict[str, Any], classification: dict[str, Any], reason: str = "") -> str:
    """Zero-network deterministic Markdown report so REA-Snip is ALWAYS useful even offline."""
    ctx = forensics.get("context") or {}
    vis = forensics.get("visual") or {}
    dims = vis.get("dimensions") or {}
    pal = vis.get("palette") or []
    cs = vis.get("color_science") or {}
    st = vis.get("structure") or {}
    att = vis.get("attention_map") or {}
    mot = forensics.get("motion") or {}
    assets = forensics.get("assets") or {}
    priv = forensics.get("privacy") or {}

    cat = classification.get("category_label") or "Media"
    lines = [
        f"# REA-Snip · {mode.upper().replace('_', ' ')} ({cat})",
        "",
    ]
    if reason:
        lines.append(f"> Running in **Local Forensics Mode** ({reason}) — 0 bytes sent to cloud VLM.")
        lines.append("")
    if priv.get("sensitive_detected"):
        lines.append(f"> **Privacy Shield Triggered:** `{', '.join(priv.get('flags') or [])}` — cloud upload blocked automatically.")
        lines.append("")

    lines.extend([
        "## 1. Target & Context",
        f"- **Category:** {cat} (confidence {int(round(float(classification.get('category_prob', 0.65)) * 100))}%)",
        f"- **App / Process:** `{ctx.get('process_name') or 'unknown'}` — {ctx.get('window_title') or 'untitled'}",
        f"- **Capture:** `{dims.get('width', 0)}×{dims.get('height', 0)}` (`{dims.get('closest_mj_ar', '16:9')}`) · `{vis.get('theme_polarity', 'dark')}` polarity · `{cs.get('temperature_label', 'neutral')}` tone",
    ])
    if ctx.get("browser_url"):
        lines.append(f"- **URL:** {ctx['browser_url']}")

    lines.extend(["", "## 2. Measured Palette & Contrast"])
    for sw in pal[:6]:
        lines.append(
            f"- `{sw['hex']}` (`{sw['hsl']}`) — {sw['coverage_pct']}% · role `{sw['role_hint']}` · contrast `{sw['contrast_vs_ground']}:1` ({sw['wcag']})"
        )

    lines.extend([
        "",
        "## 3. Structure, Surface & Visual Attention",
        f"- **Surface signature:** `{st.get('surface_hint')}` (edge density `{st.get('edge_density')}`, whitespace `{st.get('whitespace_ratio')}`, micro-texture `{st.get('high_freq_texture')}`, dither ratio `{st.get('ordered_dither_ratio')}`)",
        f"- **Focal attention centroid:** `({(att.get('focal_centroid_pct') or {}).get('x', 50)}%, {(att.get('focal_centroid_pct') or {}).get('y', 50)}%)` · symmetry `{st.get('horizontal_symmetry')}`",
        f"- **Dynamic range:** luma mean `{(vis.get('luminance') or {}).get('mean')}` (p5 `{(vis.get('luminance') or {}).get('p5')}` → p95 `{(vis.get('luminance') or {}).get('p95')}`), specular peaks `{cs.get('specular_peak_pct')}%`",
    ])

    if mot.get("has_motion"):
        lines.extend([
            "",
            "## 4. Measured Motion Burst",
            f"- **Frames:** {mot.get('frame_count')} over `{mot.get('span_ms')} ms` · cadence `{mot.get('cadence_profile')}` · active duration ~`{mot.get('active_duration_est_ms')} ms`",
            f"- **Energy curve:** `{mot.get('step_energies')}`",
        ])

    if mode == "deep_ui" and pal:
        ground = pal[0]["hex"]
        ink = next((p["hex"] for p in pal[1:] if p["role_hint"] == "ink"), "#ECEBE6")
        accent = next((p["hex"] for p in pal[1:] if p["role_hint"] == "accent"), pal[min(1, len(pal) - 1)]["hex"])
        surface = next((p["hex"] for p in pal[1:] if p["role_hint"] == "surface"), ground)
        lines.extend([
            "",
            "## Copy-Ready Measured CSS Tokens",
            "```css",
            ":root {",
            f"  --ground: {ground};",
            f"  --surface: {surface};",
            f"  --ink: {ink};",
            f"  --accent: {accent};",
            "}",
            "```",
        ])

    if mode == "vibe":
        hexes = ", ".join(p["hex"] for p in pal[:4])
        lines.extend([
            "",
            "## Measured Visual Divergence Seed (Offline)",
            "```text",
            f"{vis.get('theme_polarity', 'dark')} key {cs.get('temperature_label', 'neutral')} color grade, palette anchors {hexes}, "
            f"{st.get('surface_hint', '').replace('_', ' ')}, dynamic range {(vis.get('luminance') or {}).get('dynamic_range', 0):.0f}, "
            f"specular peak {cs.get('specular_peak_pct', 0)}%, focal anchor ({(att.get('focal_centroid_pct') or {}).get('x', 50)}%, {(att.get('focal_centroid_pct') or {}).get('y', 50)}%) "
            f"--ar {dims.get('closest_mj_ar', '16:9')} --style raw",
            "```",
        ])

    files = assets.get("files") or []
    uia = ctx.get("uia_sample") or []
    if files or assets.get("process_artifact") or uia:
        lines.extend(["", "## Scraped System, Files & UIA Elements"])
        for f in files:
            extra = f.get("media_specs") or f.get("rea_static") or f.get("code_summary") or {}
            lines.append(f"- **File ({f['kind']}):** `{f['name']}` ({f['size_kb']} KB) — `{json.dumps(extra, ensure_ascii=False)[:180]}`")
        if assets.get("process_artifact"):
            pa = assets["process_artifact"]
            lines.append(f"- **Process Binary:** `{pa['exe']}` ({pa['size_mb']} MB) — `{json.dumps(pa.get('rea_static') or {}, ensure_ascii=False)[:180]}`")
        if uia:
            labels = ", ".join(f"{u['role']}: \"{u['name']}\"" for u in uia[:10])
            lines.append(f"- **UIA Elements ({ctx.get('uia_count', len(uia))}):** {labels}")

    bp = forensics.get("browser_page") or {}
    if bp.get("ok"):
        lines.extend(["", "## Scraped Browser Page Anatomy"])
        if bp.get("stack_hints"):
            lines.append(f"- **Stack:** {', '.join(bp['stack_hints'])}")
        if bp.get("fonts"):
            lines.append(f"- **Fonts:** {', '.join(bp['fonts'][:6])}")
        if bp.get("css_vars"):
            sample_vars = ", ".join(f"`{k}: {v}`" for k, v in list(bp["css_vars"].items())[:8])
            lines.append(f"- **CSS Variables ({len(bp['css_vars'])}):** {sample_vars}")
        if bp.get("media_assets"):
            lines.append(f"- **Media Assets ({len(bp['media_assets'])}):** " + ", ".join(bp["media_assets"][:5]))

    return "\n".join(lines).strip()
