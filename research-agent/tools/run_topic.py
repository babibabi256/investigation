#!/usr/bin/env python3
"""Local entrypoint for running a research topic.

This script is intentionally boring: it keeps execution on the user's machine.
If a candidates CSV exists, it runs evaluate.py. If not, it creates a template
CSV and tells the user to fill URLs before running again.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CANDIDATES_DIR = ROOT / "candidates"
TEMPLATE = CANDIDATES_DIR / "template.csv"


def slugify(text: str) -> str:
    safe = []
    for ch in text.strip().lower():
        if ch.isalnum() or "\u3040" <= ch <= "\u9fff":
            safe.append(ch)
        elif ch in ("-", "_"):
            safe.append(ch)
        else:
            safe.append("-")
    slug = "".join(safe).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug or "topic"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a local research topic")
    parser.add_argument("topic", help="Topic name, e.g. 病院リスト / ホテル / ゴルフ場")
    parser.add_argument("--candidates", type=Path, default=None, help="Candidate CSV. Defaults to candidates/<topic>.csv")
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--ignore-robots", action="store_true")
    parser.add_argument("--out", type=Path, default=None, help="Result JSON path. Defaults to outputs/<topic>_eval.json")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    candidate_path = args.candidates or (CANDIDATES_DIR / f"{slugify(args.topic)}.csv")
    out_path = args.out or (ROOT / "outputs" / f"{slugify(args.topic)}_eval.json")

    if not candidate_path.exists():
        candidate_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TEMPLATE, candidate_path)
        print(f"候補CSVを作成しました: {candidate_path}")
        print("category,url を案件に合わせて5件以上に編集してから、同じコマンドを再実行してください。")
        print("")
        print(f"次に実行するコマンド例:")
        print(f"  python tools/run_topic.py \"{args.topic}\"")
        return 2

    cmd = [
        sys.executable,
        str(ROOT / "tools" / "evaluate.py"),
        "--topic",
        args.topic,
        "--candidates",
        str(candidate_path),
        "--report",
        "--out",
        str(out_path),
        "--delay",
        str(args.delay),
    ]
    if args.force:
        cmd.append("--force")
    if args.ignore_robots:
        cmd.append("--ignore-robots")

    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode == 0:
        print("")
        print(f"結果JSON: {out_path}")
        print("report_path に報告文の場所が入っています。")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())

