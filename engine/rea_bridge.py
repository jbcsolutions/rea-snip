#!/usr/bin/env python3
"""
REA-Snip Optional REA CLI Bridge (Counter-REA Safe & Bounded).
If the user has the open-source `rea` CLI (github.com/morluto/rea) on PATH or configured
via REA_CLI_PATH and snips an Electron ASAR or JS directory in RAW mode, runs bounded
summary-first inspection with strict timeouts and size caps.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

MAX_ASAR_BYTES_DEFAULT = 16 * 1024 * 1024


def find_rea_command() -> list[str] | None:
    custom = os.environ.get("REA_CLI_PATH", "").strip()
    if custom and Path(custom).is_file():
        if custom.lower().endswith(".js"):
            node = shutil.which("node")
            return [node, custom] if node else None
        return [custom]
    exe = shutil.which("rea") or shutil.which("rea.cmd")
    if exe:
        return [exe]
    return None


def inspect_target_bounded(target_path: str | Path, timeout_s: float = 7.0) -> dict[str, Any]:
    """Run bounded summary-first REA inspection on a local ASAR or JS/web directory."""
    p = Path(target_path)
    if not p.exists():
        return {"ok": False, "reason": "target_missing"}

    if p.is_file() and p.suffix.lower() == ".asar":
        size = p.stat().st_size
        if size > MAX_ASAR_BYTES_DEFAULT:
            return {
                "ok": True,
                "hardened_warning": True,
                "reason": f"ASAR exceeds 16 MiB cap ({round(size / (1024*1024), 1)} MiB); static header only.",
            }

    cmd = find_rea_command()
    if not cmd:
        return {"ok": False, "reason": "rea_cli_not_installed"}

    if p.suffix.lower() == ".asar" or p.is_dir():
        full_cmd = cmd + ["analyze-javascript-application", str(p.resolve()), "--json"]
    else:
        return {"ok": False, "reason": f"unsupported_direct_ext:{p.suffix}"}

    try:
        proc = subprocess.run(
            full_cmd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        if proc.returncode != 0:
            return {"ok": False, "reason": (proc.stderr or proc.stdout or f"exit {proc.returncode}")[:200]}
        raw = proc.stdout.strip()
        if not raw:
            return {"ok": False, "reason": "empty_output"}
        data = json.loads(raw)
        return {
            "ok": True,
            "summary": {
                "keys": list(data.keys())[:12] if isinstance(data, dict) else [],
                "snippet": json.dumps(data, ensure_ascii=False)[:1400],
            },
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": f"rea_timeout_{timeout_s}s"}
    except Exception as e:
        return {"ok": False, "reason": f"{type(e).__name__}: {str(e)[:120]}"}
