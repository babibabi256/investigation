#!/usr/bin/env python3
"""Collapse fetch+extract into the small JSON Claude reads (schemas/summary.json).

This is the ONLY file in the pipeline whose output is intended for the LLM.
Keep `data` tiny: drop tables, drop sample rows, drop link lists.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools._common import domain_of, emit, envelope, load_site_profile, log, read_json, site_profile_path  # noqa: E402

RISK_RANK = {"low": 0, "medium": 1, "high": 2, "unknown": 1}


def summarize(extract_env: dict, fetch_env: dict, category: str | None) -> dict:
    e = extract_env["data"]
    f = fetch_env["data"]

    fields = e.get("fields_detected", [])
    density = e.get("list_density", "unknown")

    estimated = estimate_records(e)
    count_hint = e.get("record_count_hint") or {}
    requires_js = bool(f.get("requires_js_hint", False))
    robots_allowed = (f.get("robots") or {}).get("allowed", True)
    scraping_possible = decide_scraping(
        requires_js=requires_js,
        robots_allowed=robots_allowed,
        list_density=density,
        tables=e.get("tables", []),
    )
    risk_level = "medium" if requires_js or not robots_allowed else "low"

    # Inject terms knowledge from site_profile if available. This is the bridge
    # that prevents Claude from forgetting prior regulatory findings.
    profile = load_site_profile(f["url"]) or {}
    terms_block = extract_terms(profile)
    if terms_block:
        # Raise risk if profile says so (never lower it).
        profile_risk = terms_block.get("risk_level", "unknown")
        if RISK_RANK.get(profile_risk, 1) > RISK_RANK.get(risk_level, 1):
            risk_level = profile_risk

    notes = build_notes(e, f, density, terms_block)
    sp = site_profile_path(f["url"])
    site_profile_ref = str(sp) if sp.exists() else None

    recommended = recommend_verdict(
        scraping_possible=scraping_possible,
        requires_js=requires_js,
        list_density=density,
        risk_level=risk_level,
        terms_block=terms_block,
    )

    return {
        "url": f["url"],
        "title": (e.get("title") or f.get("title") or "")[:200],
        "fields": fields,
        "estimated_records": estimated,
        "estimate_method": count_hint.get("method", ""),
        "estimate_confidence": count_hint.get("confidence", ""),
        "scraping_possible": scraping_possible,
        "requires_js": requires_js,
        "risk_level": risk_level,
        "list_density": density,
        "category": category or "",
        "notes": notes[:400],
        "extract_ref": "",   # filled below
        "site_profile_ref": site_profile_ref,
        "recommended_verdict": recommended,
        "terms": terms_block,
    }


def extract_terms(profile: dict) -> dict | None:
    """Pull only the small terms subset we want in summary.json."""
    if not profile:
        return None
    terms = profile.get("terms") or {}
    if not terms:
        return None
    return {
        "risk_level": terms.get("risk_level", "unknown"),
        "scraping_verdict": terms.get("scraping_verdict", "unknown"),
        "url": terms.get("url", ""),
        "reason": (terms.get("reason") or "")[:200],
    }


def recommend_verdict(*, scraping_possible: str, requires_js: bool, list_density: str, risk_level: str, terms_block: dict | None) -> str:
    """Combine extract signals + terms into a single verdict suggestion."""
    # Hard override 1: terms explicitly say exclude
    if terms_block and terms_block.get("scraping_verdict") == "exclude":
        return "exclude"
    # Hard override 2: terms risk = high
    if risk_level == "high":
        return "exclude"
    # No data
    if scraping_possible == "no":
        return "exclude"
    if scraping_possible == "unknown" or list_density == "none":
        return "fallback"
    if requires_js or scraping_possible == "conditional":
        return "fallback"
    if list_density == "rich":
        return "primary"
    if list_density == "name_only":
        return "secondary"
    return "pending"


def estimate_records(extract_data: dict) -> int | None:
    hint = extract_data.get("record_count_hint") or {}
    if hint.get("count") is not None:
        return hint.get("count")

    tables = extract_data.get("tables", [])
    if tables:
        return max((t.get("rows_count") or 0) for t in tables)
    pref_pages = extract_data.get("links_summary", {}).get("prefecture_pages", [])
    if pref_pages:
        # rough: 47 prefectures × 50 rows lower-bound
        return len(pref_pages) * 50
    return None


def decide_scraping(*, requires_js: bool, robots_allowed: bool, list_density: str, tables: list) -> str:
    if not robots_allowed:
        return "no"
    if requires_js:
        return "conditional"
    if list_density == "rich":
        return "yes"
    if list_density == "name_only" and tables:
        return "yes"
    if list_density == "none":
        return "unknown"
    return "conditional"


def build_notes(extract_data: dict, fetch_data: dict, density: str, terms_block: dict | None = None) -> str:
    parts = []
    if density == "rich":
        parts.append("住所/電話まで一覧で完結")
    elif density == "name_only":
        parts.append("名称+URLのみ、詳細は各サイト訪問")
    role_hits = extract_data.get("role_hits", [])
    if role_hits:
        parts.append("P2候補: " + "/".join(role_hits[:3]))
    pref = extract_data.get("links_summary", {}).get("prefecture_pages", [])
    if pref:
        parts.append(f"県別ページ {len(pref)}件検出")
    if fetch_data.get("from_cache"):
        parts.append("cache HIT")
    if terms_block:
        verdict = terms_block.get("scraping_verdict", "")
        risk = terms_block.get("risk_level", "")
        reason = terms_block.get("reason", "")
        bits = []
        if risk and risk != "unknown":
            bits.append(f"規約risk={risk}")
        if verdict and verdict != "unknown":
            bits.append(f"規約判定={verdict}")
        if reason:
            bits.append(reason[:60])
        if bits:
            parts.append(" / ".join(bits))
    return " | ".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compress fetch+extract into Claude-facing summary")
    parser.add_argument("--in", dest="extract_json", required=True, help="extract.py JSON envelope")
    parser.add_argument("--fetch", dest="fetch_json", required=True, help="fetch.py JSON envelope")
    parser.add_argument("--category", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    t0 = time.time()
    try:
        ext = read_json(args.extract_json)
        fet = read_json(args.fetch_json)
        if not ext.get("ok") or not fet.get("ok"):
            raise RuntimeError("upstream envelope not ok")
        data = summarize(ext, fet, args.category)
        data["extract_ref"] = args.extract_json
        emit(envelope(True, data=data, t0=t0), args.out)
        return 0
    except Exception as exc:
        emit(envelope(False, error=str(exc), t0=t0), args.out)
        log(f"FAIL {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
