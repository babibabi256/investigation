"""Offline verification of the list_only flow using a saved AJHA fixture.

No network calls. Confirms that:
  - discover_list_records picks up name + URL rows from a real-looking AJHA table
  - record_from_list_only emits the expected CSV columns
  - is_plausible_url rejects the typo URL observed in AJHA Tokyo data
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from main import (  # noqa: E402
    CSV_COLUMNS,
    Page,
    discover_list_records,
    is_plausible_url,
    record_from_list_only,
)


FIXTURE = ROOT / "tests" / "fixtures" / "ajha_tokyo_excerpt.html"


def make_source() -> dict:
    return {
        "name": "ajha-tokyo",
        "mode": "list_only",
        "prefecture": "東京都",
        "base_url": "https://www.ajha.or.jp",
        "list_urls": ["https://www.ajha.or.jp/search/url/tokyo_url.html"],
        "row_selector": "table tr",
        "row_name_selector": "td:nth-of-type(1)",
        "row_url_selector": "td:nth-of-type(2) a",
        "row_url_attr": "href",
    }


def main() -> int:
    html = FIXTURE.read_text(encoding="utf-8")
    list_url = "https://www.ajha.or.jp/search/url/tokyo_url.html"
    page = Page(url=list_url, html=html)
    source = make_source()

    rows = discover_list_records(source, page)
    print(f"discovered rows: {len(rows)}")
    for row in rows:
        print(f"  - {row['name']} -> {row['website_url']}")

    expected_names = {
        "伊藤病院",
        "日本医科大学付属病院",
        "医療法人社団明芳会 板橋中央総合病院",
        "公益財団法人がん研究会 有明病院",
        "一般財団法人自警会 東京警察病院",
        "医療法人横浜未来ヘルスケアシステム 大田池上病院",
    }
    actual_names = {row["name"] for row in rows}
    missing = expected_names - actual_names
    assert not missing, f"missing names in fixture parse: {missing}"
    assert len(rows) == 6, f"expected 6 rows (1 blank dropped), got {len(rows)}"

    records = [record_from_list_only(source, list_url, raw) for raw in rows]
    assert all(set(r.keys()) >= set(CSV_COLUMNS) for r in records), "record missing required columns"

    ok_records = [r for r in records if r["p1_status"] == "ok"]
    missing_url = [r for r in records if "missing:website_url" in r["p1_status"]]
    print(f"ok records:        {len(ok_records)}")
    print(f"missing website_url: {len(missing_url)}")
    assert len(ok_records) == 5, "expected 5 records with healthy URL"
    assert len(missing_url) == 1, "expected 1 record flagged for the typo URL"

    assert is_plausible_url("https://www.ito-hospital.jp/")
    assert not is_plausible_url("http://www.matsuihsp/or.jp"), \
        "typo URL with no TLD in netloc must be rejected"
    assert not is_plausible_url("")

    print("all assertions passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
