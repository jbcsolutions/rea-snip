#!/usr/bin/env python3
"""
REA-Snip Bounded Browser & Web Page Asset Scraper (Light Data Mode).
When snipping inside Chrome/Edge/Brave/Arc/Firefox (or pasting a public URL),
reads at most 160 KB of public HTML to extract real CSS custom properties,
font families, audio/video/image media URLs, scripts, and framework fingerprints.
Never bypasses logins/paywalls; never touches localhost/private-IP secrets unless explicitly passed.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse
import urllib.request
from typing import Any

MAX_HTML_BYTES = 160 * 1024

TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
META_RE = re.compile(r"<meta\s+[^>]*?(?:name|property)=[\"']([^\"']+)[\"'][^>]*?content=[\"']([^\"']+)[\"']", re.I)
CSS_VAR_RE = re.compile(r"(--[a-zA-Z0-9_-]{2,40})\s*:\s*([^;}{]{1,60});")
FONT_FAMILY_RE = re.compile(r"font-family\s*:\s*([^;}{]{2,90})", re.I)
GOOGLE_FONT_RE = re.compile(r"fonts\.googleapis\.com/css2?\?[^\"'\s>]+", re.I)
MEDIA_URL_RE = re.compile(r"(?:src|href)=[\"']([^\"']+\.(?:mp3|wav|ogg|m4a|flac|mp4|webm|mov|m3u8|svg|woff2)(?:\?[^\"']*)?)[\"']", re.I)
AUDIO_VIDEO_TAG_RE = re.compile(r"<(?:audio|video|source)\b[^>]*>", re.I)
SCRIPT_SRC_RE = re.compile(r"<script\b[^>]*src=[\"']([^\"']+)[\"']", re.I)
LINK_CSS_RE = re.compile(r"<link\b[^>]*rel=[\"']stylesheet[\"'][^>]*href=[\"']([^\"']+)[\"']", re.I)


def _is_safe_public_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").lower()
        if not host or host in ("localhost", "127.0.0.1", "::1"):
            return False
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local:
                return False
        except ValueError:
            pass
        return True
    except Exception:
        return False


def scrape_public_page(url: str, timeout_s: float = 3.5) -> dict[str, Any]:
    """Bounded <160 KB public HTML forensic pass (CSS vars, fonts, audio/video/media links, stack)."""
    if not _is_safe_public_url(url):
        return {"ok": False, "skipped": "non_public_or_invalid_url"}

    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            ctype = str(resp.headers.get("Content-Type") or "").lower()
            if "text/html" not in ctype and "application/xhtml" not in ctype:
                return {"ok": True, "url": url, "content_type": ctype, "bytes_read": 0}
            raw = resp.read(MAX_HTML_BYTES)
        html = raw.decode("utf-8", errors="replace")
    except Exception as e:
        return {"ok": False, "url": url, "error": f"{type(e).__name__}: {str(e)[:100]}"}

    title_m = TITLE_RE.search(html)
    title = re.sub(r"\s+", " ", title_m.group(1)).strip()[:160] if title_m else ""

    metas: dict[str, str] = {}
    for k, v in META_RE.findall(html):
        lk = k.lower().strip()
        if lk in ("description", "og:title", "og:description", "og:image", "og:video", "theme-color", "generator"):
            metas[lk] = v.strip()[:220]

    # Resolve relative URLs cleanly
    def abs_u(u: str) -> str:
        return urllib.parse.urljoin(url, u.strip())

    css_vars: dict[str, str] = {}
    for k, v in CSS_VAR_RE.findall(html):
        if len(css_vars) < 28:
            css_vars[k] = v.strip()

    fonts: list[str] = []
    for f in FONT_FAMILY_RE.findall(html):
        clean_f = re.sub(r"\s+", " ", f).strip()
        if clean_f and clean_f not in fonts and len(fonts) < 12:
            fonts.append(clean_f)

    media_assets: list[str] = []
    for m in MEDIA_URL_RE.findall(html):
        au = abs_u(m)
        if au not in media_assets and len(media_assets) < 16:
            media_assets.append(au)

    scripts = [abs_u(s) for s in SCRIPT_SRC_RE.findall(html)[:16]]
    stylesheets = [abs_u(s) for s in LINK_CSS_RE.findall(html)[:10]]

    # Lightweight stack fingerprint
    low = html.lower()
    stack: list[str] = []
    checks = [
        ("Next.js", "__next_data__" in low or "/_next/" in low),
        ("React", "react" in low or "data-reactroot" in low),
        ("Vue/Nuxt", "__nuxt" in low or "data-v-" in low),
        ("Svelte", "__svelte" in low),
        ("Tailwind", "tailwind" in low or "tw-" in low),
        ("Three.js / WebGL", "three.min" in low or "webgl" in low or "<canvas" in low),
        ("GSAP", "gsap" in low or "scrolltrigger" in low),
        ("Framer Motion", "framer" in low),
        ("Cloudflare", "cloudflare" in low or "cf-beacon" in low),
        ("Audio/Video Elements", bool(AUDIO_VIDEO_TAG_RE.search(html))),
    ]
    for name, hit in checks:
        if hit:
            stack.append(name)

    return {
        "ok": True,
        "url": url,
        "bytes_read": len(raw),
        "title": title,
        "meta": metas,
        "stack_hints": stack,
        "css_vars": css_vars,
        "fonts": fonts,
        "google_fonts": GOOGLE_FONT_RE.findall(html)[:4],
        "media_assets": media_assets,
        "stylesheets": stylesheets[:6],
        "script_count": len(scripts),
        "sample_scripts": scripts[:6],
    }
