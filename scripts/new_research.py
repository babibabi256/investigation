#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import shutil
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"
RESEARCHES = ROOT / "researches"


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"\s+", "-", text)
    text = re.sub(r"[^0-9a-zA-Zぁ-んァ-ン一-龥ー_-]+", "", text)
    return text.strip("-_") or "research"


def create_research(topic: str) -> Path:
    slug = slugify(topic)
    base = RESEARCHES / f"{date.today():%Y%m%d}-{slug}"
    base.mkdir(parents=True, exist_ok=False)

    copies = {
        "research-report.md": "report.md",
        "site-candidate.md": "sites.md",
        "terms-check.md": "terms.md",
        "feasibility.md": "feasibility.md",
        "samples.csv": "samples.csv",
    }
    for src_name, dst_name in copies.items():
        shutil.copyfile(TEMPLATES / src_name, base / dst_name)

    readme = base / "README.md"
    readme.write_text(
        f"# {topic}\n\n"
        "## 入力\n\n"
        f"/research {topic}\n\n"
        "## 作業ファイル\n\n"
        "- report.md: 調査概要、ヒアリング、技術提案、最終評価\n"
        "- sites.md: サイト候補、サンプル、取得件数、技術難易度\n"
        "- terms.md: 利用規約、robots.txt、リスク評価\n"
        "- feasibility.md: P1基本リストとP2追加要望の実現可能性評価\n"
        "- samples.csv: 正規化済みサンプルデータ\n\n"
        "## 優先度\n\n"
        "- P1: 対象リストを作るための基本項目取得\n"
        "- P2: 決裁者・責任者など追加要望の取得可否と期待取得率の測定\n",
        encoding="utf-8",
    )
    return base


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a new research workspace.")
    parser.add_argument("topic", help="Research topic, e.g. 飲食店一覧")
    args = parser.parse_args()

    path = create_research(args.topic)
    print(path)


if __name__ == "__main__":
    main()
