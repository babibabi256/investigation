#!/usr/bin/env python3
"""Build the final markdown report from a session's exploration tree + summaries.

Usage:
  python tools/report.py --session <id> [--out reports/<id>.md]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools._common import REPORTS_DIR, SESSIONS_DIR, emit, envelope, log, read_json  # noqa: E402

VERDICT_RANK = {"primary": 0, "secondary": 1, "fallback": 2, "pending": 3, "exclude": 4}


def build(session_id: str) -> str:
    tree_path = SESSIONS_DIR / session_id / "exploration_tree.json"
    tree = read_json(tree_path)

    nodes = sorted(
        tree["nodes"],
        key=lambda n: (VERDICT_RANK.get(n.get("verdict", "pending"), 99), n["category"]),
    )

    lines = []
    lines.append(f"# 調査: {tree.get('topic', '')}")
    lines.append(f"session: `{session_id}` / started: {tree.get('started_at', '')}")
    lines.append("")

    summaries = [(n, _load_summary(n)) for n in nodes]
    primary_total = sum_estimates(s for n, s in summaries if n.get("verdict") == "primary")
    adopted_total = sum_estimates(
        s for n, s in summaries if n.get("verdict") in ("primary", "secondary", "fallback")
    )
    known_count = sum(1 for _, s in summaries if s.get("estimated_records") is not None)
    samples_count = sum(1 for _, s in summaries if _load_samples(s))
    decentralized_count = sum(1 for n, _ in summaries if n.get("category") in DECENTRALIZED_CATEGORIES)
    primary_count = sum(1 for n, _ in summaries if n.get("verdict") == "primary")

    lines.append("## 取得件数見込み")
    lines.append("")
    lines.append("| 対象 | 推定件数 | 備考 |")
    lines.append("|---|---:|---|")
    lines.append(f"| primary候補の単純合算 | {primary_total if primary_total is not None else '?'} | 重複未除去。高密度候補のみ |")
    lines.append(f"| 採用候補全体の単純合算 | {adopted_total if adopted_total is not None else '?'} | primary/secondary/fallback合算、重複未除去 |")
    lines.append(f"| 件数推定できた候補 | {known_count}/{len(nodes)} | `?` は追加実装またはページ構造確認が必要 |")
    lines.append("")

    lines.append("## 調査品質チェック")
    lines.append("")
    lines.append("| チェック | 状態 | 判断 |")
    lines.append("|---|---|---|")
    lines.append(quality_row("候補5件以上", len(nodes) >= 5, f"{len(nodes)}件"))
    lines.append(quality_row("分散型候補あり", decentralized_count >= 1, f"{decentralized_count}件"))
    lines.append(quality_row("primary候補あり", primary_count >= 1, f"{primary_count}件"))
    lines.append(quality_row("件数推定あり", known_count >= 1, f"{known_count}/{len(nodes)}件"))
    lines.append(quality_row("5件サンプルあり", samples_count >= 1, f"{samples_count}/{len(nodes)}候補"))
    lines.append("")

    lines.append("## 探索カテゴリ網羅状況")
    lines.append("")
    lines.append("| カテゴリ | 候補数 | 採用 |")
    lines.append("|---|---:|---|")
    for cat in tree.get("categories_planned", []):
        cands = [n for n in tree["nodes"] if n["category"] == cat]
        adopted = sum(1 for n in cands if n.get("verdict") in ("primary", "secondary", "fallback"))
        flag = "✓" if cat in tree.get("categories_explored", []) else "—"
        lines.append(f"| {cat} | {len(cands)} | {adopted} {flag} |")
    lines.append("")

    lines.append("## 候補サイト評価")
    lines.append("")
    lines.append("| 評価 | カテゴリ | URL | density | 件数推定 | 推定方法 | risk | notes |")
    lines.append("|---|---|---|---|---:|---|---|---|")
    for n, s in summaries:
        verdict = n.get("verdict", "pending")
        lines.append(
            "| {verdict} | {cat} | {url} | {density} | {est} | {method} | {risk} | {notes} |".format(
                verdict=verdict,
                cat=n["category"],
                url=n["url"],
                density=s.get("list_density", "?"),
                est=str(s.get("estimated_records") if s.get("estimated_records") is not None else "?"),
                method=s.get("estimate_method") or "?",
                risk=s.get("risk_level", "?"),
                notes=(s.get("notes") or "").replace("|", "/")[:80],
            )
        )

    lines.append("")
    lines.append("## サンプル抽出")
    lines.append("")
    for n, s in summaries:
        samples = _load_samples(s)
        if not samples:
            continue
        lines.append(f"### {n['url']}")
        lines.append("")
        lines.append("| # | sample |")
        lines.append("|---:|---|")
        for i, sample in enumerate(samples[:5], start=1):
            text = sample.get("text") or " / ".join(str(v) for v in sample.values() if v)
            text = text.replace("|", "/")[:180]
            lines.append(f"| {i} | {text} |")
        lines.append("")

    lines.append("")
    lines.append("## 推奨アクション")
    lines.append("")
    primaries = [n for n in nodes if n.get("verdict") == "primary"]
    secondaries = [n for n in nodes if n.get("verdict") == "secondary"]
    fallbacks = [n for n in nodes if n.get("verdict") == "fallback"]
    if primaries:
        lines.append("1. **第1候補**:")
        for n in primaries:
            lines.append(f"   - {n['url']} ({n['category']})")
    if secondaries:
        lines.append("2. **第2候補**:")
        for n in secondaries:
            lines.append(f"   - {n['url']} ({n['category']})")
    if fallbacks:
        lines.append("3. **フォールバック**:")
        for n in fallbacks:
            lines.append(f"   - {n['url']} ({n['category']})")

    excluded = [n for n in nodes if n.get("verdict") == "exclude"]
    if excluded:
        lines.append("")
        lines.append("## 除外候補")
        for n in excluded:
            lines.append(f"- {n['url']} ({n['category']}) — {n.get('notes', '')}")

    return "\n".join(lines) + "\n"


def _load_summary(node: dict) -> dict:
    ref = node.get("summary_ref")
    if not ref:
        return {}
    try:
        env = read_json(ref)
        return (env.get("data") or {}) if env.get("ok") else {}
    except Exception:
        return {}


def _load_samples(summary: dict) -> list[dict]:
    ref = summary.get("extract_ref")
    if not ref:
        return []
    try:
        env = read_json(ref)
        data = env.get("data", {}) if env.get("ok") else {}
        return data.get("sample_records") or []
    except Exception:
        return []


def sum_estimates(summaries) -> int | None:
    total = 0
    found = False
    for summary in summaries:
        value = summary.get("estimated_records")
        if value is None:
            continue
        found = True
        total += int(value)
    return total if found else None


def quality_row(label: str, ok: bool, value: str) -> str:
    return f"| {label} | {value} | {'OK' if ok else '要追加調査'} |"


DECENTRALIZED_CATEGORIES = {
    "都道府県DB",
    "市区町村DB",
    "地方協会（都道府県/市町村）",
    "地域別一覧ページ",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build markdown report from session tree")
    parser.add_argument("--session", required=True)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    t0 = time.time()
    try:
        md = build(args.session)
        out_path = Path(args.out) if args.out else REPORTS_DIR / f"{args.session}.md"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        emit(envelope(True, data={"report_path": str(out_path), "bytes": len(md.encode("utf-8"))}, t0=t0), None)
        return 0
    except Exception as exc:
        emit(envelope(False, error=str(exc), t0=t0), None)
        log(f"FAIL {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
