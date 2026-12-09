"""Fetch and clean job descriptions from apply_url links.

Strategy (in order):
  1. schema.org JobPosting JSON-LD  -> cleanest text, title, company, salary
  2. static HTML -> readable text
  3. optional Playwright render for JS-heavy pages (--render)

No third-party HTML library is required; parsing uses html.parser from the
standard library. Playwright is optional.

Examples:
    python fetch_jd.py --url https://nz.seek.com/job/12345
    python fetch_jd.py --urls-file urls.txt --out-dir ../jds
    python fetch_jd.py --from-csv ../data/gold/analyst_roles.parquet \
        --url-col "Application Link" --limit 25 --render
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-NZ,en-GB;q=0.9,en;q=0.8",
}

BLOCK_TAGS = {
    "p", "div", "br", "li", "ul", "ol", "tr", "table", "section", "article",
    "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "hr",
}
SKIP_TAGS = {"script", "style", "noscript", "svg", "canvas", "iframe", "nav", "footer"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0
        self._in_title = False
        self._in_h1 = False
        self.title = ""
        self.h1 = ""
        self._title_buf: list[str] = []
        self._h1_buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self._skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "title":
            self._in_title = True
        elif tag == "h1":
            self._in_h1 = True

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "title":
            self._in_title = False
            self.title = " ".join("".join(self._title_buf).split())
        elif tag == "h1":
            self._in_h1 = False
            self.h1 = " ".join("".join(self._h1_buf).split())

    def handle_data(self, data):
        if self._in_title:
            self._title_buf.append(data)
        if self._in_h1:
            self._h1_buf.append(data)
        if self._skip:
            return
        self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [" ".join(ln.split()) for ln in raw.splitlines()]
        return "\n".join(ln for ln in lines if ln)


def clean_text(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _iter_jsonld(html: str):
    pattern = re.compile(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        re.S | re.I,
    )
    for match in pattern.finditer(html):
        raw = match.group(1).strip()
        try:
            data = json.loads(raw)
        except Exception:
            continue
        stack = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                if item.get("@graph"):
                    stack.extend(item["@graph"])
                yield item


def _html_to_plain(fragment: str) -> str:
    parser = _TextExtractor()
    parser.feed(fragment)
    return clean_text(parser.text())


def _find_jobposting(html: str) -> dict | None:
    for item in _iter_jsonld(html):
        types = item.get("@type")
        types = types if isinstance(types, list) else [types]
        if any(str(t).lower() == "jobposting" for t in types):
            return item
    return None


def _location_from_posting(posting: dict) -> str:
    loc = posting.get("jobLocation")
    if isinstance(loc, list):
        loc = loc[0] if loc else None
    if not isinstance(loc, dict):
        return ""
    address = loc.get("address", {})
    if isinstance(address, str):
        return address
    parts = [
        address.get("addressLocality"),
        address.get("addressRegion"),
        address.get("addressCountry"),
    ]
    return ", ".join(str(p) for p in parts if p)


def _salary_from_posting(posting: dict) -> str:
    salary = posting.get("baseSalary")
    if not salary:
        return ""
    if isinstance(salary, (int, float)):
        return f"NZD {salary:,.0f}"
    if isinstance(salary, dict):
        value = salary.get("value", {})
        if isinstance(value, dict):
            low, high = value.get("minValue"), value.get("maxValue")
            unit = value.get("unitText", "")
            if low and high:
                return f"NZD {low:,.0f} - {high:,.0f} {unit}".strip()
            if low or high:
                return f"NZD {(low or high):,.0f} {unit}".strip()
        amount = salary.get("value") or salary.get("amount")
        if amount:
            return f"NZD {amount}"
    return ""


def fetch_static(url: str, timeout: int = 30) -> tuple[str, str]:
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    encoding = resp.encoding or "utf-8"
    return resp.text, resp.url


def fetch_rendered(url: str, timeout: int = 45) -> str:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError(
            "Playwright is not installed. Run: pip install playwright && playwright install chromium"
        ) from exc
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=UA, locale="en-NZ")
        page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
        page.wait_for_timeout(2500)
        html = page.content()
        browser.close()
    return html


def extract(html: str, url: str) -> dict:
    parser = _TextExtractor()
    parser.feed(html)
    page_text = clean_text(parser.text())

    posting = _find_jobposting(html)
    record = {
        "url": url,
        "title": "",
        "company": "",
        "location": "",
        "salary": "",
        "employment_type": "",
        "date_posted": "",
        "valid_through": "",
        "text": "",
        "source": "html",
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    if posting:
        desc = posting.get("description", "")
        record.update(
            title=str(posting.get("title", "")).strip(),
            company=str(
                (posting.get("hiringOrganization") or {}).get("name", "")
                if isinstance(posting.get("hiringOrganization"), dict)
                else posting.get("hiringOrganization", "")
            ).strip(),
            location=_location_from_posting(posting),
            salary=_salary_from_posting(posting),
            employment_type=str(posting.get("employmentType", "")),
            date_posted=str(posting.get("datePosted", "")),
            valid_through=str(posting.get("validThrough", "")),
            text=_html_to_plain(desc) if desc else page_text,
            source="ld+json",
        )

    if not record["title"]:
        record["title"] = parser.h1 or parser.title
    if not record["text"]:
        record["text"] = page_text
    return record


def slugify(value: str, fallback: str = "job") -> str:
    value = re.sub(r"https?://", "", value)
    value = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-")
    return (value[:80] or fallback).lower()


def save_record(record: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(record["url"].encode("utf-8")).hexdigest()[:8]
    stem = f"{slugify(record.get('title') or record['url'])}-{digest}"
    json_path = out_dir / f"{stem}.json"
    txt_path = out_dir / f"{stem}.txt"

    json_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    header = [
        f"Title: {record.get('title','')}",
        f"Company: {record.get('company','')}",
        f"Location: {record.get('location','')}",
        f"Salary: {record.get('salary','')}",
        f"Employment: {record.get('employment_type','')}",
        f"URL: {record['url']}",
        "",
        "-" * 72,
        "",
    ]
    txt_path.write_text("\n".join(header) + record.get("text", ""), encoding="utf-8")
    return json_path, txt_path


def read_urls(args) -> list[str]:
    urls: list[str] = list(args.url or [])
    if args.urls_file:
        for line in Path(args.urls_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line)
    if args.from_csv:
        path = Path(args.from_csv)
        col = args.url_col
        if path.suffix == ".parquet":
            import pandas as pd  # optional, only for parquet input
            df = pd.read_parquet(path)
            if col not in df.columns:
                raise SystemExit(f"Column {col!r} not found. Columns: {list(df.columns)}")
            urls.extend(str(u).strip() for u in df[col].dropna().tolist())
        else:
            with path.open(newline="", encoding="utf-8-sig") as fh:
                reader = csv.DictReader(fh)
                if col not in (reader.fieldnames or []):
                    raise SystemExit(
                        f"Column {col!r} not found. Columns: {reader.fieldnames}"
                    )
                urls.extend((row.get(col) or "").strip() for row in reader)
    # dedupe, preserve order
    seen, out = set(), []
    for u in urls:
        if u and u not in seen:
            seen.add(u)
            out.append(u)
    if args.limit:
        out = out[: args.limit]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fetch NZ job descriptions from apply URLs.")
    ap.add_argument("--url", nargs="*", help="one or more job URLs")
    ap.add_argument("--urls-file", help="text file with one URL per line")
    ap.add_argument("--from-csv", help="CSV or parquet with a URL column")
    ap.add_argument("--url-col", default="Application Link", help="URL column name")
    ap.add_argument("--out-dir", default="jds", help="output directory")
    ap.add_argument("--limit", type=int, default=0, help="max URLs to fetch")
    ap.add_argument("--render", action="store_true", help="use Playwright for JS pages")
    ap.add_argument("--timeout", type=int, default=30)
    args = ap.parse_args(argv)

    urls = read_urls(args)
    if not urls:
        ap.error("no URLs given (use --url, --urls-file or --from-csv)")

    out_dir = Path(args.out_dir)
    ok = failed = 0
    for i, url in enumerate(urls, 1):
        print(f"[{i}/{len(urls)}] {url}", flush=True)
        try:
            html, final_url = fetch_static(url, args.timeout)
            record = extract(html, final_url)
            if args.render and len(record["text"]) < 400:
                html = fetch_rendered(final_url, args.timeout + 15)
                record = extract(html, final_url)
            if len(record["text"]) < 200:
                print(f"    warning: only {len(record['text'])} chars extracted", flush=True)
            jp, tp = save_record(record, out_dir)
            print(f"    ok: {len(record['text'])} chars -> {tp.name}", flush=True)
            ok += 1
        except Exception as exc:
            print(f"    FAILED: {exc}", flush=True)
            failed += 1

    print(f"\nDone. {ok} saved, {failed} failed. Output: {out_dir.resolve()}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
