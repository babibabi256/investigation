"""Shared helpers for all tools/*.py workers.

Design rules:
  * Every tool writes a JSON envelope: {"ok": bool, "data": ..., "error": str|null, "elapsed_ms": int}.
  * Tools NEVER print HTML/extracted text to stdout. They write files and return paths.
  * Claude reads only summary.json (small). Cache paths are for downstream tools, not Claude.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"
HTML_DIR = CACHE_DIR / "html"
MAIN_DIR = CACHE_DIR / "main"
META_DIR = CACHE_DIR / "meta"
SITE_PROFILES_DIR = ROOT / "site_profiles"
SESSIONS_DIR = ROOT / "sessions"
REPORTS_DIR = ROOT / "reports"
OUTPUTS_DIR = ROOT / "outputs"

for d in (HTML_DIR, MAIN_DIR, META_DIR, SITE_PROFILES_DIR, SESSIONS_DIR, REPORTS_DIR, OUTPUTS_DIR):
    d.mkdir(parents=True, exist_ok=True)


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def cache_paths(url: str) -> dict[str, Path]:
    h = url_hash(url)
    return {
        "hash": h,
        "html": HTML_DIR / f"{h}.html",
        "main": MAIN_DIR / f"{h}.main.html",
        "meta": META_DIR / f"{h}.json",
    }


def domain_of(url: str) -> str:
    return urlparse(url).netloc.lower()


def site_profile_path(url: str) -> Path:
    return SITE_PROFILES_DIR / f"{domain_of(url)}.yaml"


def load_site_profile(url: str) -> dict | None:
    """Load site_profiles/<domain>.yaml if it exists. Returns None otherwise."""
    p = site_profile_path(url)
    if not p.exists():
        return None
    try:
        import yaml  # local import: only paid by tools that use this
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        log(f"site_profile load failed {p}: {exc}")
        return None


def read_json(path: Path | str) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path | str, payload: dict[str, Any]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=_default),
        encoding="utf-8",
    )


def _default(obj: Any) -> Any:
    if is_dataclass(obj):
        return asdict(obj)
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, set):
        return sorted(obj)
    raise TypeError(f"not serializable: {type(obj).__name__}")


def envelope(ok: bool, data: Any = None, error: str | None = None, t0: float | None = None) -> dict[str, Any]:
    elapsed_ms = int((time.time() - t0) * 1000) if t0 is not None else None
    return {"ok": ok, "data": data, "error": error, "elapsed_ms": elapsed_ms}


def emit(payload: dict[str, Any], out: str | None) -> None:
    """Write JSON to --out file if given, else stdout. Always one JSON object."""
    text = json.dumps(payload, ensure_ascii=False, indent=2, default=_default)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8")
        # On stdout, print only the path so Claude reads a single short line.
        print(out)
    else:
        sys.stdout.write(text)
        sys.stdout.write("\n")


def log(msg: str) -> None:
    """All progress/debug output goes to stderr to keep stdout JSON-only."""
    sys.stderr.write(f"[{Path(sys.argv[0]).name}] {msg}\n")
