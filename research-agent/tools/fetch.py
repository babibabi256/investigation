#!/usr/bin/env python3
"""Fetch a URL with cache + boilerplate removal.

Output JSON (envelope.data):
  {
    url, status, from_cache, cache_paths: {html, main, meta},
    title, content_length, main_length, robots: {allowed, txt_url, status},
    requires_js_hint: bool, fetched_at, elapsed_ms
  }

Notes:
  * HTML itself is NEVER in the JSON; Claude reads only summary.json.
  * requests by default; --js triggers Playwright path (skipped if unavailable).
  * boilerplate removal strips script/style/nav/footer/aside/header.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools._common import cache_paths, emit, envelope, log, read_json, write_json  # noqa: E402

DEFAULT_UA = "research-agent/0.1 (+local feasibility research)"
DEFAULT_TIMEOUT = 20
DEFAULT_TTL_HOURS = 24 * 7
BOILERPLATE_TAGS = ("script", "style", "noscript", "nav", "footer", "aside", "form", "header")
BOILERPLATE_CLASSES_RE = re.compile(
    r"(sidebar|menu|footer|header|breadcrumb|cookie|banner|advert|nav)",
    re.IGNORECASE,
)
JS_HINTS = (
    "<noscript",
    "this page requires javascript",
    "javascriptを有効",
    "data-react",
    "ng-app",
    "id=\"__next\"",
    "id=\"root\">",
)


def fetch(
    url: str,
    user_agent: str,
    timeout: int,
    delay: float,
    ttl_hours: int,
    respect_robots: bool,
    force: bool,
) -> dict:
    paths = cache_paths(url)
    now = datetime.now(timezone.utc)
    cache_fresh = is_cache_fresh(paths["meta"], ttl_hours) if not force else False

    if cache_fresh:
        log(f"cache HIT {url}")
        meta = read_json(paths["meta"])
        meta["from_cache"] = True
        meta["cache_paths"] = {k: str(v) for k, v in paths.items() if k != "hash"}
        return meta

    robots = check_robots(url, user_agent) if respect_robots else {"allowed": True, "status": "skipped"}
    if respect_robots and not robots.get("allowed", True):
        raise RuntimeError(f"robots.txt disallows: {url}")

    session = requests.Session()
    session.headers.update({"User-Agent": user_agent, "Accept-Language": "ja,en;q=0.8"})
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    response.encoding = response.apparent_encoding or response.encoding
    html = response.text

    paths["html"].write_text(html, encoding="utf-8")
    title, main_html = strip_boilerplate(html)
    paths["main"].write_text(main_html, encoding="utf-8")

    requires_js_hint = detect_js_only(html, main_html)

    meta = {
        "url": url,
        "status": response.status_code,
        "from_cache": False,
        "cache_paths": {k: str(v) for k, v in paths.items() if k != "hash"},
        "title": title,
        "content_length": len(html),
        "main_length": len(main_html),
        "requires_js_hint": requires_js_hint,
        "robots": robots,
        "fetched_at": now.isoformat(),
        "user_agent": user_agent,
    }
    write_json(paths["meta"], meta)

    if delay > 0:
        time.sleep(delay)
    return meta


def is_cache_fresh(meta_path: Path, ttl_hours: int) -> bool:
    if not meta_path.exists():
        return False
    try:
        meta = read_json(meta_path)
        fetched = datetime.fromisoformat(meta["fetched_at"])
    except Exception:
        return False
    age_h = (datetime.now(timezone.utc) - fetched).total_seconds() / 3600
    return age_h < ttl_hours


def check_robots(url: str, ua: str) -> dict:
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    robots_url = urljoin(origin, "/robots.txt")
    rp = RobotFileParser()
    rp.set_url(robots_url)
    try:
        rp.read()
        return {"allowed": rp.can_fetch(ua, url), "txt_url": robots_url, "status": "ok"}
    except Exception as exc:
        return {"allowed": True, "txt_url": robots_url, "status": f"unreadable:{exc}"}


def strip_boilerplate(html: str) -> tuple[str, str]:
    """Return (title, main_html). Removes nav/footer/script and noisy class regions."""
    soup = BeautifulSoup(html, "lxml")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""

    for tag in soup(list(BOILERPLATE_TAGS)):
        tag.decompose()

    for el in list(soup.find_all(True)):
        if not getattr(el, "attrs", None):
            continue
        cls = " ".join(el.get("class", []) or [])
        eid = el.get("id", "") or ""
        if BOILERPLATE_CLASSES_RE.search(cls) or BOILERPLATE_CLASSES_RE.search(eid):
            el.decompose()

    main = soup.find("main") or soup.find("article") or soup.body or soup
    return title, str(main)


def detect_js_only(html: str, main_html: str) -> bool:
    """Heuristic: if main content is tiny and original has JS markers, probably SPA."""
    text_len = len(BeautifulSoup(main_html, "lxml").get_text(strip=True))
    if text_len > 400:
        return False
    lowered = html.lower()
    return any(hint in lowered for hint in JS_HINTS)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch URL with cache + boilerplate removal")
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", default=None, help="Where to write the JSON envelope")
    parser.add_argument("--user-agent", default=DEFAULT_UA)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--ttl-hours", type=int, default=DEFAULT_TTL_HOURS)
    parser.add_argument("--ignore-robots", action="store_true")
    parser.add_argument("--force", action="store_true", help="Bypass cache")
    parser.add_argument("--js", action="store_true", help="Use Playwright (not implemented in MVP)")
    args = parser.parse_args()

    t0 = time.time()
    try:
        if args.js:
            raise NotImplementedError("--js path not implemented in MVP; install Playwright and extend")
        data = fetch(
            url=args.url,
            user_agent=args.user_agent,
            timeout=args.timeout,
            delay=args.delay,
            ttl_hours=args.ttl_hours,
            respect_robots=not args.ignore_robots,
            force=args.force,
        )
        emit(envelope(True, data=data, t0=t0), args.out)
        return 0
    except Exception as exc:
        emit(envelope(False, error=str(exc), t0=t0), args.out)
        log(f"FAIL {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
