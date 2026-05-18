#!/usr/bin/env python3
"""Normalization utilities + CSV schema generator.

CLI:
  python tools/normalize.py phone "(03)1234-5678"
  python tools/normalize.py address "東京都新宿区西新宿"
  python tools/normalize.py url "http://www.matsuihsp/or.jp"
  python tools/normalize.py schema --fields name,prefecture,address,phone,website_url --out outputs/schema.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools._common import emit, envelope, log  # noqa: E402

PREFECTURES = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県",
    "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県",
    "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県",
    "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
]


def normalize_phone(value: str) -> str:
    if not value:
        return ""
    value = value.translate(str.maketrans("０１２３４５６７８９－（）", "0123456789-()"))
    value = re.sub(r"(TEL|電話|Tel\.?)", "", value, flags=re.IGNORECASE)
    digits = re.sub(r"\D", "", value)
    return digits


def extract_prefecture(address: str) -> str:
    if not address:
        return ""
    for p in PREFECTURES:
        if p in address:
            return p
    return ""


def normalize_address(address: str) -> dict:
    address = re.sub(r"\s+", " ", (address or "")).strip()
    address = re.sub(r"^〒?\s*\d{3}-?\d{4}\s*", "", address)
    return {"prefecture": extract_prefecture(address), "address": address}


def is_plausible_url(value: str) -> bool:
    if not value or " " in value:
        return False
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https"):
        return False
    netloc = parsed.netloc
    if not netloc or "." not in netloc:
        return False
    tld = netloc.rsplit(".", 1)[-1].lower()
    return 2 <= len(tld) <= 6 and tld.isalpha()


DEFAULT_FIELDS = [
    "name", "prefecture", "address", "phone", "email", "website_url",
    "decision_maker", "decision_maker_role", "department",
    "source_site", "source_url", "p1_status", "p2_status", "checked_at",
]


def build_csv_schema(fields: list[str] | None = None) -> dict:
    cols = fields or DEFAULT_FIELDS
    required = {"name", "source_site", "source_url", "p1_status", "checked_at"}
    return {
        "columns": [{"name": c, "required": c in required} for c in cols],
        "encoding": "utf-8-sig",
        "header": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalization + CSV schema utility")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for op in ("phone", "address", "url"):
        sp = sub.add_parser(op)
        sp.add_argument("value")
        sp.add_argument("--out", default=None)
    sp = sub.add_parser("schema")
    sp.add_argument("--fields", default=None, help="comma-separated; default = standard hospital schema")
    sp.add_argument("--out", default=None)

    args = parser.parse_args()
    t0 = time.time()
    try:
        if args.cmd == "phone":
            data = {"input": args.value, "normalized": normalize_phone(args.value)}
        elif args.cmd == "address":
            data = {"input": args.value, **normalize_address(args.value)}
        elif args.cmd == "url":
            data = {"input": args.value, "plausible": is_plausible_url(args.value)}
        else:  # schema
            fields = [f.strip() for f in args.fields.split(",")] if args.fields else None
            data = build_csv_schema(fields)
        emit(envelope(True, data=data, t0=t0), args.out)
        return 0
    except Exception as exc:
        emit(envelope(False, error=str(exc), t0=t0), args.out)
        log(f"FAIL {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
