#!/usr/bin/env python3
"""Session + exploration_tree manager.

Commands:
  init     --topic "病院リスト"               → creates sessions/<id>/exploration_tree.json
  add      --session <id> --url URL --category CAT [--parent ID] [--summary-ref PATH]
  status   --session <id> --node <node_id> --status STATUS [--verdict V]
  show     --session <id>
  check    --session <id>   → exits 0 if stop_conditions met, 1 otherwise
"""
from __future__ import annotations

import argparse
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools._common import SESSIONS_DIR, emit, envelope, log, read_json, write_json  # noqa: E402

DEFAULT_CATEGORIES = [
    "全国統一DB",
    "都道府県DB",
    "市区町村DB",
    "業界団体（全国）",
    "地方協会（都道府県/市町村）",
    "民間ポータル",
    "API",
    "オープンデータ",
    "PDF/Excel公開資料",
    "地域別一覧ページ",
]

DECENTRALIZED = {"都道府県DB", "市区町村DB", "地方協会（都道府県/市町村）", "地域別一覧ページ"}


def session_dir(session_id: str) -> Path:
    p = SESSIONS_DIR / session_id
    (p / "summaries").mkdir(parents=True, exist_ok=True)
    return p


def tree_path(session_id: str) -> Path:
    return session_dir(session_id) / "exploration_tree.json"


def cmd_init(topic: str, categories: list[str] | None = None) -> dict:
    sid = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    now = datetime.now(timezone.utc).isoformat()
    tree = {
        "session_id": sid,
        "topic": topic,
        "started_at": now,
        "updated_at": now,
        "categories_planned": categories or DEFAULT_CATEGORIES,
        "categories_explored": [],
        "hearing_answers": {},
        "nodes": [],
        "stop_conditions": {
            "min_candidates": 5,
            "min_decentralized": 1,
            "min_categories": 5,
        },
    }
    write_json(tree_path(sid), tree)
    return {"session_id": sid, "tree_path": str(tree_path(sid))}


def cmd_add(session: str, url: str, category: str, parent: str | None, summary_ref: str | None) -> dict:
    tree = read_json(tree_path(session))
    node_id = f"n{len(tree['nodes']) + 1}"
    node = {
        "id": node_id,
        "url": url,
        "category": category,
        "status": "queued",
        "verdict": "pending",
        "parent": parent,
        "summary_ref": summary_ref or "",
        "notes": "",
    }
    tree["nodes"].append(node)
    if category and category not in tree["categories_explored"]:
        tree["categories_explored"].append(category)
    tree["updated_at"] = datetime.now(timezone.utc).isoformat()
    write_json(tree_path(session), tree)
    return {"node_id": node_id}


def cmd_status(session: str, node_id: str, status: str, verdict: str | None, summary_ref: str | None, notes: str | None) -> dict:
    tree = read_json(tree_path(session))
    for n in tree["nodes"]:
        if n["id"] == node_id:
            n["status"] = status
            if verdict:
                n["verdict"] = verdict
            if summary_ref:
                n["summary_ref"] = summary_ref
            if notes:
                n["notes"] = notes
            break
    else:
        raise KeyError(node_id)
    tree["updated_at"] = datetime.now(timezone.utc).isoformat()
    write_json(tree_path(session), tree)
    return {"node_id": node_id, "status": status}


def cmd_show(session: str) -> dict:
    return read_json(tree_path(session))


def cmd_check(session: str) -> dict:
    tree = read_json(tree_path(session))
    sc = tree.get("stop_conditions", {})
    evaluated = [n for n in tree["nodes"] if n["status"] == "evaluated" and n["verdict"] != "exclude"]
    decentralized = [n for n in evaluated if n["category"] in DECENTRALIZED]
    cats = {n["category"] for n in evaluated}
    ready = (
        len(evaluated) >= sc.get("min_candidates", 5)
        and len(decentralized) >= sc.get("min_decentralized", 1)
        and len(cats) >= sc.get("min_categories", 5)
    )
    return {
        "ready": ready,
        "evaluated_count": len(evaluated),
        "decentralized_count": len(decentralized),
        "category_count": len(cats),
        "stop_conditions": sc,
        "missing": {
            "candidates_short_by": max(0, sc.get("min_candidates", 5) - len(evaluated)),
            "decentralized_short_by": max(0, sc.get("min_decentralized", 1) - len(decentralized)),
            "categories_short_by": max(0, sc.get("min_categories", 5) - len(cats)),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Session / exploration tree manager")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init")
    p.add_argument("--topic", required=True)
    p.add_argument("--out", default=None)

    p = sub.add_parser("add")
    p.add_argument("--session", required=True)
    p.add_argument("--url", required=True)
    p.add_argument("--category", required=True)
    p.add_argument("--parent", default=None)
    p.add_argument("--summary-ref", default=None)
    p.add_argument("--out", default=None)

    p = sub.add_parser("status")
    p.add_argument("--session", required=True)
    p.add_argument("--node", required=True)
    p.add_argument("--status", required=True)
    p.add_argument("--verdict", default=None)
    p.add_argument("--summary-ref", default=None)
    p.add_argument("--notes", default=None)
    p.add_argument("--out", default=None)

    p = sub.add_parser("show")
    p.add_argument("--session", required=True)
    p.add_argument("--out", default=None)

    p = sub.add_parser("check")
    p.add_argument("--session", required=True)
    p.add_argument("--out", default=None)

    args = parser.parse_args()
    t0 = time.time()
    try:
        if args.cmd == "init":
            data = cmd_init(args.topic)
        elif args.cmd == "add":
            data = cmd_add(args.session, args.url, args.category, args.parent, args.summary_ref)
        elif args.cmd == "status":
            data = cmd_status(args.session, args.node, args.status, args.verdict, args.summary_ref, args.notes)
        elif args.cmd == "show":
            data = cmd_show(args.session)
        elif args.cmd == "check":
            data = cmd_check(args.session)
        else:
            raise ValueError(args.cmd)
        emit(envelope(True, data=data, t0=t0), args.out)
        if args.cmd == "check":
            return 0 if data.get("ready") else 1
        return 0
    except Exception as exc:
        emit(envelope(False, error=str(exc), t0=t0), args.out)
        log(f"FAIL {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
