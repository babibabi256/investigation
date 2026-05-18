#!/usr/bin/env python3
"""Run fetch -> extract -> summarize -> estimate for one or more candidate URLs.

Examples:
  python tools/evaluate.py --url URL --category "業界団体（全国）"
  python tools/evaluate.py --topic "病院リスト" --candidates candidates/hospital.csv --report
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import time
import traceback
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools._common import OUTPUTS_DIR, REPORTS_DIR, emit, envelope, url_hash, write_json  # noqa: E402
from tools.estimate import estimate  # noqa: E402
from tools.extract import extract  # noqa: E402
from tools.fetch import DEFAULT_TIMEOUT, DEFAULT_TTL_HOURS, DEFAULT_UA, fetch  # noqa: E402
from tools.report import build as build_report  # noqa: E402
from tools.session import cmd_add, cmd_init, cmd_status  # noqa: E402
from tools.summarize import summarize  # noqa: E402


def evaluate_one(
    *,
    url: str,
    category: str,
    out_dir: Path,
    session_id: str | None,
    timeout: int,
    delay: float,
    ttl_hours: int,
    ignore_robots: bool,
    force: bool,
) -> dict[str, Any]:
    prefix = safe_name(category) + "-" + url_hash(url)[:10]
    fetch_path = out_dir / f"{prefix}.fetch.json"
    extract_path = out_dir / f"{prefix}.extract.json"
    summary_path = out_dir / f"{prefix}.summary.json"
    estimate_path = out_dir / f"{prefix}.estimate.json"

    fetch_data = fetch(
        url=url,
        user_agent=DEFAULT_UA,
        timeout=timeout,
        delay=delay,
        ttl_hours=ttl_hours,
        respect_robots=not ignore_robots,
        force=force,
    )
    fetch_env = envelope(True, data=fetch_data)
    write_json(fetch_path, fetch_env)

    main_path = Path(fetch_data["cache_paths"]["main"])
    extract_data = extract(url, main_path.read_text(encoding="utf-8"))
    extract_env = envelope(True, data=extract_data)
    write_json(extract_path, extract_env)

    summary_data = summarize(extract_env, fetch_env, category)
    summary_data["extract_ref"] = str(extract_path)
    summary_env = envelope(True, data=summary_data)
    write_json(summary_path, summary_env)

    estimate_data = estimate(extract_data, main_path.read_text(encoding="utf-8"))
    estimate_env = envelope(True, data=estimate_data)
    write_json(estimate_path, estimate_env)

    node_id = None
    if session_id:
        node_id = cmd_add(session_id, url, category, parent=None, summary_ref=str(summary_path))["node_id"]
        cmd_status(
            session_id,
            node_id,
            status="evaluated",
            verdict=summary_data.get("recommended_verdict") or "pending",
            summary_ref=str(summary_path),
            notes=summary_data.get("notes") or "",
        )

    return {
        "url": url,
        "category": category,
        "node_id": node_id,
        "summary": {
            "title": summary_data.get("title"),
            "fields": summary_data.get("fields"),
            "list_density": summary_data.get("list_density"),
            "estimated_records": summary_data.get("estimated_records"),
            "risk_level": summary_data.get("risk_level"),
            "recommended_verdict": summary_data.get("recommended_verdict"),
            "notes": summary_data.get("notes"),
        },
        "estimate": estimate_data,
        "paths": {
            "fetch": str(fetch_path),
            "extract": str(extract_path),
            "summary": str(summary_path),
            "estimate": str(estimate_path),
        },
    }


def load_candidates(path: Path) -> list[dict[str, str]]:
    rows = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        required = {"category", "url"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"candidates CSV missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            url = (row.get("url") or "").strip()
            category = (row.get("category") or "").strip()
            if url and category:
                rows.append({"url": url, "category": category})
    if not rows:
        raise ValueError(f"no candidates found: {path}")
    return rows


def safe_name(value: str) -> str:
    value = re.sub(r"\s+", "-", value.strip())
    value = re.sub(r"[^0-9A-Za-zぁ-んァ-ン一-龥ー_-]+", "", value)
    return value.strip("-_") or "candidate"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate candidate sites in one command")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--url", help="Candidate URL for single-site evaluation")
    mode.add_argument("--candidates", type=Path, help="CSV with columns: category,url")
    parser.add_argument("--category", help="Category for --url mode")
    parser.add_argument("--topic", help="Create a new session for this topic")
    parser.add_argument("--session", help="Existing session id to update")
    parser.add_argument("--out-dir", type=Path, default=None, help="Directory for output JSON files")
    parser.add_argument("--report", action="store_true", help="Build markdown report after evaluation")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--ttl-hours", type=int, default=DEFAULT_TTL_HOURS)
    parser.add_argument("--ignore-robots", action="store_true")
    parser.add_argument("--force", action="store_true", help="Bypass fetch cache")
    parser.add_argument("--out", default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    t0 = time.time()
    try:
        if args.url and not args.category:
            raise ValueError("--category is required when --url is used")
        if args.topic and args.session:
            raise ValueError("Use either --topic or --session, not both")

        session_id = args.session
        if args.topic:
            session_id = cmd_init(args.topic)["session_id"]

        out_dir = args.out_dir
        if out_dir is None:
            folder = session_id or "single"
            out_dir = OUTPUTS_DIR / "evaluations" / folder
        out_dir.mkdir(parents=True, exist_ok=True)

        candidates = load_candidates(args.candidates) if args.candidates else [{"url": args.url, "category": args.category}]
        results = []
        for candidate in candidates:
            results.append(
                evaluate_one(
                    url=candidate["url"],
                    category=candidate["category"],
                    out_dir=out_dir,
                    session_id=session_id,
                    timeout=args.timeout,
                    delay=args.delay,
                    ttl_hours=args.ttl_hours,
                    ignore_robots=args.ignore_robots,
                    force=args.force,
                )
            )

        report_path = None
        if args.report:
            if not session_id:
                raise ValueError("--report requires --topic or --session")
            report_path = REPORTS_DIR / f"{session_id}.md"
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(build_report(session_id), encoding="utf-8")

        data = {
            "session_id": session_id,
            "out_dir": str(out_dir),
            "report_path": str(report_path) if report_path else None,
            "results": results,
        }
        emit(envelope(True, data=data, t0=t0), args.out)
        return 0
    except Exception as exc:
        payload = envelope(False, error=str(exc), t0=t0)
        payload["traceback"] = traceback.format_exc(limit=8)
        emit(payload, args.out)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
