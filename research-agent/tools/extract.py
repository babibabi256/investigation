#!/usr/bin/env python3
"""Extract structured data from a fetched main HTML.

Inputs:
  --in   /tmp/fetch.json   (envelope written by fetch.py)
  OR
  --cache-path cache/main/<sha>.main.html  + --url URL

Output envelope.data:
  {
    url, title,
    tables: [{index, headers, rows_count, sample_rows[<=5]}],
    fields_detected: [name|address|phone|url|email|...],
    field_hints: {field: {selectors, examples}},
    list_density: rich|name_only|none,
    links_summary: {total, internal, external, prefecture_pages[]}
  }
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools._common import emit, envelope, log, read_json  # noqa: E402

PREFECTURE_EN = [
    "hokkaido", "aomori", "iwate", "miyagi", "akita", "yamagata", "fukushima",
    "ibaraki", "tochigi", "gunma", "saitama", "chiba", "tokyo", "kanagawa",
    "niigata", "toyama", "ishikawa", "fukui", "yamanashi", "nagano",
    "gifu", "shizuoka", "sizuoka", "aichi", "mie", "shiga", "kyoto",
    "osaka", "hyogo", "nara", "wakayama", "tottori", "shimane", "okayama",
    "hiroshima", "yamaguchi", "tokushima", "kagawa", "ehime", "kochi",
    "fukuoka", "saga", "nagasaki", "kumamoto", "oita", "miyazaki",
    "kagoshima", "okinawa",
]

PREFECTURE_JA = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県",
    "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県",
    "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県",
    "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
]

PHONE_RE = re.compile(r"0\d{1,4}[\-(\s)]\d{1,4}[\-\)\s]?\d{3,4}")
ZIP_RE = re.compile(r"\d{3}-?\d{4}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

NAME_HINTS = ("病院", "クリニック", "医院", "メディカル", "診療所", "医療センター")
ADDRESS_HINTS = PREFECTURE_JA
ROLE_HINTS = ("院長", "病院長", "理事長", "事務長", "総長", "事務部長")


def extract(url: str, html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    title = (soup.title.string.strip() if soup.title and soup.title.string else "")

    tables = extract_tables(soup)
    text = soup.get_text(" ", strip=True)
    fields_detected, field_hints = detect_fields(soup, text)
    list_density = decide_density(tables, fields_detected)
    links_summary = analyze_links(soup, url)
    sample_records = extract_sample_records(soup, url, tables)
    count_hint = estimate_record_count(soup, tables, fields_detected)

    return {
        "url": url,
        "title": title,
        "tables": tables,
        "sample_records": sample_records,
        "record_count_hint": count_hint,
        "fields_detected": fields_detected,
        "field_hints": field_hints,
        "list_density": list_density,
        "links_summary": links_summary,
        "role_hits": [r for r in ROLE_HINTS if r in text],
    }


def extract_tables(soup: BeautifulSoup) -> list[dict]:
    out = []
    for i, table in enumerate(soup.find_all("table")):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        headers = []
        head_row = rows[0]
        head_cells = head_row.find_all(["th", "td"])
        if head_cells:
            headers = [_clean(c.get_text(" ")) for c in head_cells]
        body_rows = rows[1:] if headers and head_row.find("th") else rows
        sample_rows = []
        for r in body_rows[:5]:
            cells = [_clean(c.get_text(" ")) for c in r.find_all(["td", "th"])]
            if any(cells):
                sample_rows.append(cells)
        out.append(
            {
                "index": i,
                "headers": headers,
                "rows_count": len(body_rows),
                "sample_rows": sample_rows,
            }
        )
    return out


def extract_sample_records(soup: BeautifulSoup, base_url: str, tables: list[dict]) -> list[dict]:
    """Return up to 5 tiny human-facing sample records.

    This is intentionally heuristic. It gives the report visible proof that
    rows/cards were actually detected without sending the full HTML to Claude.
    """
    samples: list[dict] = []

    for table in tables:
        headers = table.get("headers") or []
        for cells in table.get("sample_rows") or []:
            samples.append(record_from_cells(headers, cells))
            if len(samples) >= 5:
                return samples

    seen: set[str] = set()
    for node in soup.find_all(["tr", "li", "article", "section", "div"]):
        text = _clean(node.get_text(" "))
        if len(text) < 8 or len(text) > 350:
            continue
        if not any(h in text for h in NAME_HINTS):
            continue
        if text in seen:
            continue
        seen.add(text)

        anchor = node.find("a", href=True)
        url = urljoin(base_url, anchor["href"]) if anchor else ""
        name = _clean(anchor.get_text(" ")) if anchor else guess_name(text)
        phone_match = PHONE_RE.search(text)
        zip_match = ZIP_RE.search(text)
        samples.append(
            {
                "name": name,
                "address_hint": guess_address_hint(text),
                "phone": phone_match.group(0) if phone_match else "",
                "url": url,
                "text": text[:160],
                "zip": zip_match.group(0) if zip_match else "",
            }
        )
        if len(samples) >= 5:
            return samples

    return samples


def estimate_record_count(soup: BeautifulSoup, tables: list[dict], fields: list[str]) -> dict:
    if tables:
        row_count = max((t.get("rows_count") or 0) for t in tables)
        if row_count:
            return {"method": "table_rows", "count": row_count, "confidence": "medium"}

    text = soup.get_text(" ", strip=True)
    phones = {m.group(0) for m in PHONE_RE.finditer(text)}
    if "phone" in fields and phones:
        return {"method": "unique_phone_count", "count": len(phones), "confidence": "medium"}

    card_count = count_record_like_nodes(soup)
    if card_count:
        return {"method": "record_like_nodes", "count": card_count, "confidence": "low"}

    external_name_links = []
    page_domain = urlparse(getattr(soup, "_base_url", "") or "").netloc
    for a in soup.find_all("a", href=True):
        label = _clean(a.get_text(" "))
        href = a["href"]
        if not label or not href.startswith("http"):
            continue
        if page_domain and urlparse(href).netloc == page_domain:
            continue
        if any(h in label for h in NAME_HINTS):
            external_name_links.append(href)
    if external_name_links:
        return {"method": "external_name_links", "count": len(set(external_name_links)), "confidence": "low"}

    return {"method": "none", "count": None, "confidence": "low"}


def count_record_like_nodes(soup: BeautifulSoup) -> int:
    seen: set[str] = set()
    count = 0
    for node in soup.find_all(["tr", "li", "article", "section", "div"]):
        text = _clean(node.get_text(" "))
        if len(text) < 8 or len(text) > 350:
            continue
        has_name = any(h in text for h in NAME_HINTS)
        has_contact = bool(PHONE_RE.search(text) or ZIP_RE.search(text))
        if not has_name or not has_contact:
            continue
        key = guess_name(text) + "|" + (PHONE_RE.search(text).group(0) if PHONE_RE.search(text) else text[:40])
        if key in seen:
            continue
        seen.add(key)
        count += 1
    return count


def record_from_cells(headers: list[str], cells: list[str]) -> dict:
    record: dict[str, str] = {}
    for i, cell in enumerate(cells[:6]):
        key = headers[i] if i < len(headers) and headers[i] else f"col{i + 1}"
        record[key] = cell
    record["text"] = " | ".join(cells)[:160]
    return record


def guess_name(text: str) -> str:
    parts = re.split(r"\s{1,}|〒|\d{3}-?\d{4}|TEL|電話|0\d{1,4}[\-(\s)]", text)
    for part in parts:
        part = _clean(part)
        if any(h in part for h in NAME_HINTS):
            return part[:80]
    return text[:80]


def guess_address_hint(text: str) -> str:
    for pref in PREFECTURE_JA:
        idx = text.find(pref)
        if idx >= 0:
            return text[idx : idx + 80]
    zip_match = ZIP_RE.search(text)
    if zip_match:
        idx = zip_match.start()
        return text[idx : idx + 80]
    return ""


def detect_fields(soup: BeautifulSoup, text: str) -> tuple[list[str], dict]:
    fields = []
    hints: dict = {}

    if PHONE_RE.search(text):
        fields.append("phone")
        hints["phone"] = {"examples": list({m.group(0) for m in PHONE_RE.finditer(text)})[:3]}

    if EMAIL_RE.search(text):
        fields.append("email")
        hints["email"] = {"examples": list({m.group(0) for m in EMAIL_RE.finditer(text)})[:3]}

    if any(p in text for p in PREFECTURE_JA):
        fields.append("address")
        hits = [p for p in PREFECTURE_JA if p in text]
        hints["address"] = {"prefectures_seen": sorted(set(hits))[:5]}

    if any(h in text for h in NAME_HINTS):
        fields.append("name")
        # selectors: first row anchor/td if exists
        anchor = soup.select_one("table tr td a") or soup.select_one("a")
        hints["name"] = {
            "selectors": ["table tr td:nth-of-type(1)"] if anchor and anchor.find_parent("td") else [],
            "examples": [_clean(a.get_text(" ")) for a in soup.find_all("a")[:5] if any(h in a.get_text() for h in NAME_HINTS)][:3],
        }

    external_anchors = [a for a in soup.find_all("a", href=True) if a["href"].startswith("http")]
    if external_anchors:
        fields.append("url")
        hints["url"] = {"selectors": ["table tr td a[href^='http']"], "count": len(external_anchors)}

    return sorted(set(fields)), hints


def decide_density(tables: list[dict], fields: list[str]) -> str:
    rich = {"name", "address", "phone"} <= set(fields)
    name_only = {"name", "url"} <= set(fields) and not rich
    if rich:
        return "rich"
    if name_only:
        return "name_only"
    if not tables and not fields:
        return "none"
    return "name_only"


def analyze_links(soup: BeautifulSoup, base_url: str) -> dict:
    parsed_base = urlparse(base_url)
    internal, external, pref = 0, 0, []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        full = urljoin(base_url, href)
        netloc = urlparse(full).netloc
        if netloc == parsed_base.netloc or netloc == "":
            internal += 1
        else:
            external += 1
        lower = full.lower()
        for en, ja in zip(PREFECTURE_EN, PREFECTURE_JA):
            if f"/{en}_" in lower or f"/{en}/" in lower or f"={en}" in lower or ja in full:
                pref.append({"href": full, "prefecture_en": en, "prefecture_ja": ja})
                break
    # dedupe prefecture links
    seen = set()
    pref_unique = []
    for p in pref:
        if p["href"] in seen:
            continue
        seen.add(p["href"])
        pref_unique.append(p)
    return {
        "total": internal + external,
        "internal": internal,
        "external": external,
        "prefecture_pages": pref_unique[:50],
    }


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract tables/fields/samples from fetched HTML")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--in", dest="in_json", help="fetch.py JSON envelope path")
    src.add_argument("--cache-path", dest="cache_path", help="path to main HTML file")
    parser.add_argument("--url", help="URL (only needed when --cache-path is used)")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    t0 = time.time()
    try:
        if args.in_json:
            env = read_json(args.in_json)
            if not env.get("ok"):
                raise RuntimeError(f"fetch envelope not ok: {env.get('error')}")
            fetch_data = env["data"]
            main_path = Path(fetch_data["cache_paths"]["main"])
            url = fetch_data["url"]
        else:
            main_path = Path(args.cache_path)
            url = args.url or ""

        html = main_path.read_text(encoding="utf-8")
        data = extract(url, html)
        emit(envelope(True, data=data, t0=t0), args.out)
        return 0
    except Exception as exc:
        emit(envelope(False, error=str(exc), t0=t0), args.out)
        log(f"FAIL {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
