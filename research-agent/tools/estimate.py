#!/usr/bin/env python3
"""Estimate total records from a fetched page (pagination + total badges + geo).

Inputs:
  --in   /tmp/extract.json
  --fetch /tmp/fetch.json (optional, used for HTML if needed)

Output:
  {
    method: "pagination" | "badge" | "table_rowcount" | "prefecture_links" | "none",
    total: int | null,
    per_page: int | null,
    pages: int | null,
    geo_breakdown: [{prefecture, urls_count}],
    confidence: "high" | "medium" | "low"
  }
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools._common import emit, envelope, log, read_json  # noqa: E402

TOTAL_BADGE_PATTERNS = [
    re.compile(r"(?:全|計|該当|該当件数|検索結果)\s*([0-9,]{1,7})\s*件"),
    re.compile(r"([0-9,]{1,7})\s*件中"),
    re.compile(r"results?\s*[:：]\s*([0-9,]{1,7})", re.IGNORECASE),
]
PAGINATION_HINT_PATTERNS = [
    re.compile(r"次の?ページ|次へ|Next"),
    re.compile(r"\b\d+\s*/\s*\d+\b"),
]


def estimate(extract_data: dict, html: str | None) -> dict:
    text = ""
    if html:
        text = BeautifulSoup(html, "lxml").get_text(" ", strip=True)

    badge = find_total_badge(text)
    if badge is not None:
        return _result("badge", badge, confidence="high")

    pagination = find_pagination(text)
    if pagination:
        per_page = pagination.get("per_page") or _max_rowcount(extract_data)
        pages = pagination.get("pages")
        total = per_page * pages if per_page and pages else None
        return _result("pagination", total, per_page=per_page, pages=pages, confidence="medium" if total else "low")

    rowcount = _max_rowcount(extract_data)
    if rowcount:
        return _result("table_rowcount", rowcount, confidence="medium")

    pref_pages = extract_data.get("links_summary", {}).get("prefecture_pages", [])
    if pref_pages:
        geo = _geo_breakdown(pref_pages)
        total = len(pref_pages) * 50  # crude lower bound
        return _result("prefecture_links", total, geo_breakdown=geo, confidence="low")

    return _result("none", None, confidence="low")


def find_total_badge(text: str) -> int | None:
    if not text:
        return None
    for pat in TOTAL_BADGE_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                return int(m.group(1).replace(",", ""))
            except ValueError:
                continue
    return None


def find_pagination(text: str) -> dict | None:
    if not text:
        return None
    for pat in PAGINATION_HINT_PATTERNS:
        m = pat.search(text)
        if m:
            # rough pages extraction from "1/10" style
            mm = re.search(r"(\d+)\s*/\s*(\d+)", text)
            if mm:
                return {"per_page": None, "pages": int(mm.group(2))}
            return {"per_page": None, "pages": None}
    return None


def _max_rowcount(extract_data: dict) -> int:
    tables = extract_data.get("tables", [])
    return max((t.get("rows_count") or 0) for t in tables) if tables else 0


def _geo_breakdown(pref_pages: list[dict]) -> list[dict]:
    counts = Counter(p.get("prefecture_ja", "") for p in pref_pages if p.get("prefecture_ja"))
    return [{"prefecture": k, "urls_count": v} for k, v in counts.most_common()]


def _result(method: str, total: int | None, **kw) -> dict:
    return {"method": method, "total": total, "per_page": None, "pages": None, **kw}


def main() -> int:
    parser = argparse.ArgumentParser(description="Estimate record counts")
    parser.add_argument("--in", dest="extract_json", required=True, help="extract.py envelope")
    parser.add_argument("--fetch", dest="fetch_json", default=None, help="fetch.py envelope (for HTML)")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    t0 = time.time()
    try:
        ext = read_json(args.extract_json)
        if not ext.get("ok"):
            raise RuntimeError("extract envelope not ok")
        html = None
        if args.fetch_json:
            fet = read_json(args.fetch_json)
            if fet.get("ok"):
                main_path = Path(fet["data"]["cache_paths"]["main"])
                html = main_path.read_text(encoding="utf-8")
        data = estimate(ext["data"], html)
        emit(envelope(True, data=data, t0=t0), args.out)
        return 0
    except Exception as exc:
        emit(envelope(False, error=str(exc), t0=t0), args.out)
        log(f"FAIL {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
