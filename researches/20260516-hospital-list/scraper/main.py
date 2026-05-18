#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser


PREFECTURES = [
    "北海道",
    "青森県",
    "岩手県",
    "宮城県",
    "秋田県",
    "山形県",
    "福島県",
    "茨城県",
    "栃木県",
    "群馬県",
    "埼玉県",
    "千葉県",
    "東京都",
    "神奈川県",
    "新潟県",
    "富山県",
    "石川県",
    "福井県",
    "山梨県",
    "長野県",
    "岐阜県",
    "静岡県",
    "愛知県",
    "三重県",
    "滋賀県",
    "京都府",
    "大阪府",
    "兵庫県",
    "奈良県",
    "和歌山県",
    "鳥取県",
    "島根県",
    "岡山県",
    "広島県",
    "山口県",
    "徳島県",
    "香川県",
    "愛媛県",
    "高知県",
    "福岡県",
    "佐賀県",
    "長崎県",
    "熊本県",
    "大分県",
    "宮崎県",
    "鹿児島県",
    "沖縄県",
]

CSV_COLUMNS = [
    "name",
    "prefecture",
    "address",
    "phone",
    "email",
    "website_url",
    "decision_maker",
    "decision_maker_role",
    "department",
    "source_site",
    "source_url",
    "p2_source_url",
    "p1_status",
    "p2_status",
    "checked_at",
]


@dataclass
class Page:
    url: str
    html: str


class Fetcher:
    def __init__(
        self,
        user_agent: str,
        timeout_seconds: int,
        delay_seconds: float,
        respect_robots: bool,
    ) -> None:
        import requests

        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.timeout_seconds = timeout_seconds
        self.delay_seconds = delay_seconds
        self.respect_robots = respect_robots
        self.robot_cache: dict[str, RobotFileParser] = {}

    def fetch(self, url: str) -> Page:
        if self.respect_robots and not self.allowed(url):
            raise RuntimeError(f"robots.txt disallows fetch: {url}")

        response = self.session.get(url, timeout=self.timeout_seconds)
        response.raise_for_status()
        response.encoding = response.apparent_encoding or response.encoding
        time.sleep(self.delay_seconds)
        return Page(url=url, html=response.text)

    def allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        parser = self.robot_cache.get(origin)
        if parser is None:
            parser = RobotFileParser()
            parser.set_url(urljoin(origin, "/robots.txt"))
            try:
                parser.read()
            except Exception:
                return True
            self.robot_cache[origin] = parser
        user_agent = self.session.headers.get("User-Agent", "*")
        return parser.can_fetch(user_agent, url)


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def normalize_phone(value: str) -> str:
    value = value.replace("TEL", "").replace("電話", "")
    value = value.translate(str.maketrans("０１２３４５６７８９－（）", "0123456789-()"))
    return re.sub(r"[^\d-]", "", value).strip("-")


def normalize_email(value: str) -> str:
    value = value.replace("mailto:", "")
    value = value.split("?")[0]
    return clean_text(value)


def extract_prefecture(address: str) -> str:
    for prefecture in PREFECTURES:
        if prefecture in address:
            return prefecture
    return ""


def select_value(soup: BeautifulSoup, field_config: dict[str, Any]) -> str:
    selectors = field_config.get("selectors", [])
    attr = field_config.get("attr", "text")
    for selector in selectors:
        node = soup.select_one(selector)
        if node is None:
            continue
        if attr == "text":
            return clean_text(node.get_text(" "))
        value = node.get(attr)
        if value:
            return clean_text(str(value))
    return ""


def discover_detail_urls(source: dict[str, Any], list_page: Page) -> list[str]:
    soup = make_soup(list_page.html)
    selector = source["list_item_selector"]
    attr = source.get("detail_url_attr", "href")
    urls: list[str] = []
    for node in soup.select(selector):
        value = node.get(attr)
        if not value:
            continue
        urls.append(urljoin(list_page.url, str(value)))
    return dedupe(urls)


def discover_list_records(source: dict[str, Any], list_page: Page) -> list[dict[str, str]]:
    """Extract name + website_url directly from a list page (list_only mode).

    Used by sources where the list page itself is a directory table (e.g. AJHA
    prefecture pages), so no per-hospital detail page exists on the source site.
    """
    soup = make_soup(list_page.html)
    row_selector = source["row_selector"]
    name_selector = source["row_name_selector"]
    url_selector = source["row_url_selector"]
    url_attr = source.get("row_url_attr", "href")
    records: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for row in soup.select(row_selector):
        name_node = row.select_one(name_selector)
        url_node = row.select_one(url_selector)
        if not name_node or not url_node:
            continue
        name = clean_text(name_node.get_text(" "))
        raw_url = url_node.get(url_attr)
        if not name or not raw_url:
            continue
        website_url = urljoin(list_page.url, str(raw_url))
        key = (name, website_url)
        if key in seen:
            continue
        seen.add(key)
        records.append({"name": name, "website_url": website_url})
    return records


def discover_list_records_rich(source: dict[str, Any], list_page: Page) -> list[dict[str, str]]:
    """Extract name + address + phone + URL from a high-density list page.

    Used by prefecture hospital associations (e.g. 神奈川県病院協会) that publish
    full contact info in the directory page itself, so no per-hospital detail
    fetch is required.
    """
    soup = make_soup(list_page.html)
    row_selector = source["row_selector"]
    name_selector = source["row_name_selector"]
    address_selector = source.get("row_address_selector")
    phone_selector = source.get("row_phone_selector")
    url_selector = source["row_url_selector"]
    url_attr = source.get("row_url_attr", "href")
    records: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for row in soup.select(row_selector):
        name_node = row.select_one(name_selector)
        url_node = row.select_one(url_selector)
        if not name_node or not url_node:
            continue
        name = clean_text(name_node.get_text(" "))
        if not name:
            continue
        raw_url = url_node.get(url_attr)
        if not raw_url:
            continue
        website_url = urljoin(list_page.url, str(raw_url))
        address = ""
        phone = ""
        if address_selector:
            addr_node = row.select_one(address_selector)
            if addr_node:
                address = clean_text(addr_node.get_text(" "))
        if phone_selector:
            phone_node = row.select_one(phone_selector)
            if phone_node:
                phone = normalize_phone(phone_node.get_text(" "))
        key = (name, website_url)
        if key in seen:
            continue
        seen.add(key)
        records.append(
            {
                "name": name,
                "address": address,
                "phone": phone,
                "website_url": website_url,
            }
        )
    return records


def record_from_list_rich(
    source: dict[str, Any],
    list_url: str,
    raw: dict[str, str],
) -> dict[str, str]:
    """Build a CSV record from a rich list row (name + address + phone + URL)."""
    prefecture = source.get("prefecture", "") or extract_prefecture(raw.get("address", ""))
    website_url = raw.get("website_url", "")
    p1_missing = []
    if not raw.get("name", ""):
        p1_missing.append("name")
    if not raw.get("address", ""):
        p1_missing.append("address")
    if not is_plausible_url(website_url):
        p1_missing.append("website_url")
    p1_status = "ok" if not p1_missing else "missing:" + ",".join(p1_missing)
    return {
        "name": raw.get("name", ""),
        "prefecture": prefecture,
        "address": raw.get("address", ""),
        "phone": raw.get("phone", ""),
        "email": "",
        "website_url": website_url,
        "decision_maker": "",
        "decision_maker_role": "",
        "department": "",
        "source_site": source["name"],
        "source_url": list_url,
        "p2_source_url": "",
        "p1_status": p1_status,
        "p2_status": "not_attempted",
        "checked_at": date.today().isoformat(),
    }


def record_from_list_only(
    source: dict[str, Any],
    list_url: str,
    raw: dict[str, str],
) -> dict[str, str]:
    """Build a CSV record from a list-only row (no detail page fetch)."""
    prefecture = source.get("prefecture", "")
    website_url = raw.get("website_url", "")
    p1_missing = []
    if not raw.get("name", ""):
        p1_missing.append("name")
    if not is_plausible_url(website_url):
        p1_missing.append("website_url")
    p1_status = "ok" if not p1_missing else "missing:" + ",".join(p1_missing)
    return {
        "name": raw.get("name", ""),
        "prefecture": prefecture,
        "address": "",
        "phone": "",
        "email": "",
        "website_url": website_url,
        "decision_maker": "",
        "decision_maker_role": "",
        "department": "",
        "source_site": source["name"],
        "source_url": list_url,
        "p2_source_url": "",
        "p1_status": p1_status,
        "p2_status": "not_attempted",
        "checked_at": date.today().isoformat(),
    }


def is_plausible_url(value: str) -> bool:
    """Reject obvious typos and malformed URLs without a real TLD.

    Catches AJHA-observed cases like ``http://www.matsuihsp/or.jp`` where the
    user mistyped a dot as a slash, so the netloc has no real TLD.
    """
    if not value or " " in value:
        return False
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"}:
        return False
    netloc = parsed.netloc
    if not netloc or "." not in netloc:
        return False
    tld = netloc.rsplit(".", 1)[-1].lower()
    # Real TLDs we expect for Japanese hospital sites; rejects "matsuihsp" etc.
    if not (2 <= len(tld) <= 6) or not tld.isalpha():
        return False
    return True


def extract_record(source: dict[str, Any], detail_page: Page, p2_terms: list[str]) -> dict[str, str]:
    soup = make_soup(detail_page.html)
    fields = source.get("fields", {})

    name = select_value(soup, fields.get("name", {}))
    address = select_value(soup, fields.get("address", {}))
    phone = normalize_phone(select_value(soup, fields.get("phone", {})))
    website_url = select_value(soup, fields.get("website_url", {}))
    email = normalize_email(select_value(soup, fields.get("email", {})))
    if website_url:
        website_url = urljoin(detail_page.url, website_url)

    p2 = scan_p2(soup, source.get("p2_scan_selectors", ["body"]), p2_terms)
    decision_maker_role = p2.get("role", "")
    decision_maker = p2.get("person", "")
    department = p2.get("department", "")

    p1_missing = [key for key, value in {"name": name, "address": address}.items() if not value]
    p1_status = "ok" if not p1_missing else "missing:" + ",".join(p1_missing)
    p2_status = "found" if p2.get("matched_terms") else "not_found"

    return {
        "name": name,
        "prefecture": extract_prefecture(address),
        "address": address,
        "phone": phone,
        "email": email,
        "website_url": website_url,
        "decision_maker": decision_maker,
        "decision_maker_role": decision_maker_role,
        "department": department,
        "source_site": source["name"],
        "source_url": detail_page.url,
        "p2_source_url": detail_page.url if p2.get("matched_terms") else "",
        "p1_status": p1_status,
        "p2_status": p2_status,
        "checked_at": date.today().isoformat(),
    }


def scan_p2(soup: BeautifulSoup, selectors: list[str], terms: list[str]) -> dict[str, str]:
    texts: list[str] = []
    for selector in selectors:
        for node in soup.select(selector):
            text = clean_text(node.get_text(" "))
            if text:
                texts.append(text)

    joined = " ".join(texts)
    matched_terms = [term for term in terms if term and term in joined]
    if not matched_terms:
        return {}

    role = matched_terms[0]
    person = find_person_near_role(joined, role)
    department_terms = ["総務", "購買", "調達", "管理部", "経営企画", "事務部"]
    department = next((term for term in department_terms if term in joined), "")

    return {
        "role": role,
        "person": person,
        "department": department,
        "matched_terms": ",".join(matched_terms),
    }


def find_person_near_role(text: str, role: str) -> str:
    index = text.find(role)
    if index < 0:
        return ""
    window = text[max(0, index - 30) : index + 80]
    candidates = re.findall(r"[\u4e00-\u9fff]{2,4}(?:\s+[\u4e00-\u9fff]{1,4})?", window)
    ignored = {role, "病院", "医療法人", "法人", "概要", "挨拶", "部門", "担当", "メール"}
    for candidate in candidates:
        candidate = clean_text(candidate)
        if candidate not in ignored and role not in candidate:
            return candidate
    return ""


def make_soup(html: str) -> BeautifulSoup:
    from bs4 import BeautifulSoup

    return BeautifulSoup(html, "html.parser")


def dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def dedupe_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[tuple[str, str, str]] = set()
    result: list[dict[str, str]] = []
    for record in records:
        key = (record["name"], record["address"], record["source_url"])
        if key in seen:
            continue
        seen.add(key)
        result.append(record)
    return result


def write_csv(path: Path, rows: list[dict[str, str]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in columns})


def write_feasibility(path: Path, records: list[dict[str, str]]) -> None:
    total = len(records)
    rows = []
    for field in ["name", "prefecture", "address", "phone", "website_url", "email", "decision_maker", "decision_maker_role", "department"]:
        present = sum(1 for record in records if record.get(field))
        rows.append(
            {
                "field": field,
                "present_count": str(present),
                "total_count": str(total),
                "coverage_rate": f"{(present / total * 100):.1f}%" if total else "0.0%",
                "priority": "P1" if field in {"name", "prefecture", "address", "phone", "website_url"} else "P2",
            }
        )
    write_csv(path, rows, ["field", "priority", "present_count", "total_count", "coverage_rate"])


def run(config: dict[str, Any], output: Path, feasibility: Path, limit: int | None, respect_robots: bool) -> None:
    fetcher = Fetcher(
        user_agent=config.get("user_agent", "hospital-list-research/0.1"),
        timeout_seconds=int(config.get("timeout_seconds", 20)),
        delay_seconds=float(config.get("delay_seconds", 1.0)),
        respect_robots=respect_robots,
    )
    p2_terms = [str(term) for term in config.get("p2_terms", [])]
    records: list[dict[str, str]] = []

    for source in config.get("sources", []):
        mode = source.get("mode", "follow_links")

        if mode == "list_only":
            # Sources where the list page IS the data (e.g. AJHA prefecture tables).
            # No per-hospital detail page exists on the source site; the only
            # detail URL we know is the hospital's external website.
            for list_url in source.get("list_urls", []):
                try:
                    list_page = fetcher.fetch(list_url)
                except Exception as exc:
                    print(f"[warn] skipped list {list_url}: {exc}", file=sys.stderr)
                    continue
                for raw in discover_list_records(source, list_page):
                    if limit is not None and len(records) >= limit:
                        break
                    records.append(record_from_list_only(source, list_url, raw))
            continue

        detail_urls: list[str] = []
        for list_url in source.get("list_urls", []):
            list_page = fetcher.fetch(list_url)
            detail_urls.extend(discover_detail_urls(source, list_page))

        for detail_url in dedupe(detail_urls):
            if limit is not None and len(records) >= limit:
                break
            try:
                detail_page = fetcher.fetch(detail_url)
                record = extract_record(source, detail_page, p2_terms)
                if source.get("scan_website_url") and record.get("p2_status") == "not_found" and record.get("website_url"):
                    enrich_record_from_website(fetcher, source, record, p2_terms)
                records.append(record)
            except Exception as exc:
                print(f"[warn] skipped {detail_url}: {exc}", file=sys.stderr)

    records = dedupe_records(records)
    write_csv(output, records, CSV_COLUMNS)
    write_feasibility(feasibility, records)
    print(f"wrote {len(records)} records to {output}")
    print(f"wrote feasibility report to {feasibility}")


def enrich_record_from_website(
    fetcher: Fetcher,
    source: dict[str, Any],
    record: dict[str, str],
    p2_terms: list[str],
) -> None:
    try:
        page = fetcher.fetch(record["website_url"])
        soup = make_soup(page.html)
        p2 = scan_p2(soup, source.get("p2_scan_selectors", ["body"]), p2_terms)
        if not p2.get("matched_terms"):
            return
        record["decision_maker_role"] = p2.get("role", "")
        record["decision_maker"] = p2.get("person", "")
        record["department"] = p2.get("department", "")
        record["p2_source_url"] = page.url
        record["p2_status"] = "found"
    except Exception as exc:
        print(f"[warn] p2 website scan failed {record['website_url']}: {exc}", file=sys.stderr)


def parse_args() -> argparse.Namespace:
    default_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Create a hospital list CSV and P2 feasibility report.")
    parser.add_argument(
        "--config",
        default=default_dir / "config.json",
        type=Path,
        help="Path to config JSON. Defaults to ./config.json next to main.py.",
    )
    parser.add_argument(
        "--output",
        default=default_dir.parent / "output" / "hospitals.csv",
        type=Path,
        help="Output CSV path. Defaults to ../output/hospitals.csv.",
    )
    parser.add_argument(
        "--feasibility",
        default=default_dir.parent / "output" / "feasibility.csv",
        type=Path,
        help="Feasibility CSV path. Defaults to ../output/feasibility.csv.",
    )
    parser.add_argument("--limit", type=int, default=None, help="Maximum records for test runs.")
    parser.add_argument("--ignore-robots", action="store_true", help="Disable robots.txt checks.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.config.exists():
        example = args.config.with_name("config.example.json")
        raise SystemExit(
            f"Config file not found: {args.config}\n"
            f"Create it first, for example:\n"
            f"  cp {example} {args.config}\n"
            f"Then edit list_urls and CSS selectors for the target site."
        )
    config = json.loads(args.config.read_text(encoding="utf-8"))
    run(
        config=config,
        output=args.output,
        feasibility=args.feasibility,
        limit=args.limit,
        respect_robots=not args.ignore_robots,
    )


if __name__ == "__main__":
    main()
