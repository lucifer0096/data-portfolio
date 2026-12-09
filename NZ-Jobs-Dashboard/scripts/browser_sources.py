#!/usr/bin/env python3
"""Browser-rendered job-board adapters for NZ boards without a public API.

Trade Me Jobs, NZ Government Jobs (jobs.govt.nz) and LinkedIn NZ only render
their listings in a browser, so these adapters drive headless Chromium through
Playwright. Every function returns the same raw schema used by the SEEK adapter
(see ``RAW_COLUMNS``) so the rest of the sync pipeline is source-agnostic.

Usage from ``sync_nz_jobs.py``::

    from browser_sources import fetch_trademe_dataframe, ...

Notes
-----
* Requires ``playwright`` and a Chromium build (``python -m playwright install
  chromium``). When Playwright is missing the adapters raise ``RuntimeError``
  and the sync logs a skip instead of failing the whole run.
* Chromium needs libasound/libnspr/libnss. If those are not installed
  system-wide, extract them to ``~/venvs/pwlibs`` (see the agents guide) and
  this module prepends that directory to ``LD_LIBRARY_PATH``.
* Indeed is intentionally absent: it sits behind a Cloudflare interstitial and
  returns HTTP 403 / a JS challenge to headless browsers.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

LOCAL_LIB_DIR = Path.home() / "venvs" / "pwlibs"
if LOCAL_LIB_DIR.is_dir():
    existing = os.environ.get("LD_LIBRARY_PATH", "")
    if str(LOCAL_LIB_DIR) not in existing.split(":"):
        os.environ["LD_LIBRARY_PATH"] = f"{LOCAL_LIB_DIR}:{existing}" if existing else str(LOCAL_LIB_DIR)

from job_taxonomy import SEARCH_KEYWORDS

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# Same keyword list as SEEK so every board searches the same roles.
BROWSER_KEYWORDS = SEARCH_KEYWORDS

RAW_COLUMNS = [
    "id",
    "job_id",
    "company_id",
    "company",
    "source",
    "title",
    "department",
    "employment_type",
    "workplace_type",
    "country",
    "is_remote",
    "posted_at",
    "apply_url",
    "fetched_time",
    "status",
    "close_time",
]

# How far back a browser-sourced posting is still worth collecting.
MAX_POSTING_AGE_DAYS = 45
MAX_TRADEME_PAGES = 3
MAX_GOVT_PAGES = 8
MAX_LINKEDIN_PAGES = 4


def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "playwright is not installed; run 'pip install playwright' and "
            "'python -m playwright install chromium' to enable browser sources"
        ) from exc
    return sync_playwright


def _new_context(browser):
    return browser.new_context(
        user_agent=USER_AGENT,
        locale="en-NZ",
        viewport={"width": 1366, "height": 900},
    )


def _rows_to_frame(rows: list[dict], source: str) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=RAW_COLUMNS)
    if df.empty:
        return df
    df["source"] = source
    df["country"] = "New Zealand"
    df["status"] = "Active"
    df["fetched_time"] = pd.Timestamp.now("UTC")
    df = df[df["title"].astype(str).str.strip().ne("") & df["apply_url"].astype(str).str.strip().ne("")]
    return df.drop_duplicates(subset=["id"], keep="first").reset_index(drop=True)


def _is_remote(text: str) -> int:
    return 1 if re.search(r"\bremote\b|work from home|wfh", str(text), re.I) else 0


def _parse_day(value: str):
    """Parse '09-Dec-2026' / '2026-12-02' style dates into a date."""
    text = str(value or "").strip()
    if not text:
        return pd.NaT
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d %b %Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return pd.NaT


def _employment_from_url(url: str) -> str:
    match = re.search(r"/(full-time|part-time|contract|casual)/listing/", str(url), re.I)
    if not match:
        return ""
    return {
        "full-time": "Full-time",
        "part-time": "Part-time",
        "contract": "Contract",
        "casual": "Casual",
    }[match.group(1).lower()]


# --------------------------------------------------------------------------- #
# Trade Me Jobs
# --------------------------------------------------------------------------- #

TRADEME_SEARCH = "https://www.trademe.co.nz/a/jobs/search"

TRADEME_JSONLD_JS = """
() => {
  const scripts = [...document.querySelectorAll('script[type="application/ld+json"]')];
  const raw = scripts.map(s => s.textContent).find(t => t.includes('JobPosting'));
  if (!raw) return null;
  try {
    const data = JSON.parse(raw);
    return (data.mentions || []).filter(m => m && m.title && m.url);
  } catch (e) { return null; }
}
"""


def fetch_trademe_dataframe(keywords: list[str] | None = None) -> pd.DataFrame:
    """Collect Trade Me Jobs listings via the page's JSON-LD JobPosting block."""
    sync_playwright = _require_playwright()
    keywords = keywords or BROWSER_KEYWORDS
    cutoff = pd.Timestamp.today().date() - timedelta(days=MAX_POSTING_AGE_DAYS)
    rows: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = _new_context(browser)
        page = ctx.new_page()
        try:
            for keyword in keywords:
                for page_no in range(1, MAX_TRADEME_PAGES + 1):
                    url = f"{TRADEME_SEARCH}?search_string={keyword.replace(' ', '%20')}"
                    if page_no > 1:
                        url += f"&page={page_no}"
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=60000)
                        page.wait_for_timeout(4500)
                        listings = page.evaluate(TRADEME_JSONLD_JS) or []
                    except Exception as exc:
                        print(f"  trademe: {keyword} page {page_no} failed ({str(exc)[:80]})")
                        break
                    if not listings:
                        break
                    added = 0
                    for item in listings:
                        link = str(item.get("url") or "")
                        job_id = (re.search(r"/listing/(\d+)", link) or [None, ""])[1]
                        if not job_id:
                            continue
                        posted = _parse_day(item.get("datePosted"))
                        if pd.notna(posted) and posted < cutoff:
                            continue
                        org = item.get("hiringOrganization") or {}
                        address = ((item.get("jobLocation") or {}).get("address") or {})
                        locality = str(address.get("addressLocality") or "").strip()
                        region = str(address.get("addressRegion") or "").strip()
                        location = ", ".join(part for part in (locality, region) if part)
                        title = str(item.get("title") or "").strip()
                        rows.append({
                            "id": f"trademe-{job_id}",
                            "job_id": job_id,
                            "company_id": None,
                            "company": str(org.get("name") or "").strip(),
                            "source": "trademe",
                            "title": title,
                            "department": "",
                            "employment_type": _employment_from_url(link),
                            "workplace_type": "Remote" if _is_remote(f"{title} {location}") else "",
                            "country": "New Zealand",
                            "is_remote": _is_remote(f"{title} {location}"),
                            "posted_at": posted,
                            "apply_url": link,
                            "fetched_time": None,
                            "status": "Active",
                            "close_time": _parse_day(item.get("validThrough")),
                        })
                        added += 1
                    if added == 0:
                        break
        finally:
            browser.close()

    return _rows_to_frame(rows, "trademe")


# --------------------------------------------------------------------------- #
# NZ Government Jobs (jobs.govt.nz)
# --------------------------------------------------------------------------- #

GOVT_SEARCH = "https://jobs.govt.nz/jobtools/jncustomsearch.searchResults?in_organid=16563&in_jobDate=All"

GOVT_ROWS_JS = """
() => [...document.querySelectorAll('table.job_results tr')]
  .filter(tr => tr.querySelectorAll('td').length >= 3)
  .map(tr => {
    const link = tr.querySelector('td.job_title a');
    const titleDiv = tr.querySelector('td.job_title .position');
    const companyDiv = tr.querySelector('td.job_title div:nth-of-type(2)');
    const highlight = tr.querySelector('td.job_title .highlight');
    return {
      href: link ? link.getAttribute('href') : null,
      title: titleDiv ? titleDiv.innerText.trim() : '',
      company: companyDiv ? companyDiv.innerText.replace(/^at\\s+/i, '').trim() : '',
      location: (tr.querySelector('td.job_location') || {}).innerText || '',
      posted: (tr.querySelector('td.job_listed') || {}).innerText || '',
      closing: (tr.querySelector('td.job_closing') || {}).innerText || '',
      kind: highlight ? highlight.innerText.trim() : '',
    };
  })
"""


def _govt_apply_url(href: str, base: str = "https://jobs.govt.nz/jobtools/") -> str:
    href = str(href or "").strip()
    if not href:
        return ""
    if href.startswith("http"):
        return href
    if href.startswith("/jobs/"):
        return f"https://jobs.govt.nz{href}"
    return f"{base}{href}"


def _govt_job_id(href: str, url: str) -> str:
    match = re.search(r"in_jnCounter=(\d+)", str(href))
    if match:
        return match.group(1)
    match = re.search(r"/jobs/(?:[^/]+/)?([^/?#]+)", str(url))
    return match.group(1) if match else ""


def fetch_govt_dataframe() -> pd.DataFrame:
    """Collect jobs.govt.nz listings, paging until postings age out."""
    sync_playwright = _require_playwright()
    cutoff = pd.Timestamp.today().date() - timedelta(days=MAX_POSTING_AGE_DAYS)
    rows: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = _new_context(browser)
        page = ctx.new_page()
        try:
            page.goto(GOVT_SEARCH, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(6000)

            for page_no in range(1, MAX_GOVT_PAGES + 1):
                if page_no > 1:
                    try:
                        page.get_by_role("link", name=f"Page {page_no}").click()
                        page.wait_for_timeout(5500)
                    except Exception:
                        break
                try:
                    listings = page.evaluate(GOVT_ROWS_JS) or []
                except Exception as exc:
                    print(f"  govt: page {page_no} parse failed ({str(exc)[:80]})")
                    break
                if not listings:
                    break

                fresh = 0
                for item in listings:
                    posted = _parse_day(item.get("posted"))
                    if pd.notna(posted) and posted < cutoff:
                        continue
                    url = _govt_apply_url(item.get("href"))
                    job_id = _govt_job_id(item.get("href"), url)
                    if not job_id or not url:
                        continue
                    title = str(item.get("title") or "").strip()
                    location = re.sub(r"\s+", " ", str(item.get("location") or "")).strip()
                    rows.append({
                        "id": f"govt-{job_id}",
                        "job_id": job_id,
                        "company_id": None,
                        "company": str(item.get("company") or "").strip(),
                        "source": "govt",
                        "title": title,
                        "department": "",
                        "employment_type": str(item.get("kind") or ""),
                        "workplace_type": "Remote" if _is_remote(f"{title} {location}") else "",
                        "country": "New Zealand",
                        "is_remote": _is_remote(f"{title} {location}"),
                        "posted_at": posted,
                        "apply_url": url,
                        "fetched_time": None,
                        "status": "Active",
                        "close_time": _parse_day(item.get("closing")),
                    })
                    fresh += 1
                if fresh == 0:
                    break
        finally:
            browser.close()

    return _rows_to_frame(rows, "govt")


# --------------------------------------------------------------------------- #
# LinkedIn NZ (public guest endpoint)
# --------------------------------------------------------------------------- #

LINKEDIN_GUEST = (
    "https://nz.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    "?keywords={kw}&location=New%20Zealand&start={start}"
)

LINKEDIN_ROWS_JS = """
() => [...document.querySelectorAll('li')].map(li => {
  const link = li.querySelector('a.base-card__full-link') || li.querySelector('a[href*="/jobs/view/"]');
  const time = li.querySelector('time');
  return {
    href: link ? link.href : null,
    title: (li.querySelector('.base-search-card__title') || {}).innerText || '',
    company: (li.querySelector('.base-search-card__subtitle') || {}).innerText || '',
    location: (li.querySelector('.job-search-card__location') || {}).innerText || '',
    posted: time ? (time.getAttribute('datetime') || time.innerText) : '',
  };
})
"""


def fetch_linkedin_dataframe(keywords: list[str] | None = None) -> pd.DataFrame:
    """Collect LinkedIn NZ public listings through the guest search endpoint."""
    sync_playwright = _require_playwright()
    keywords = keywords or BROWSER_KEYWORDS
    cutoff = pd.Timestamp.today().date() - timedelta(days=MAX_POSTING_AGE_DAYS)
    rows: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = _new_context(browser)
        page = ctx.new_page()
        try:
            for keyword in keywords:
                for page_no in range(MAX_LINKEDIN_PAGES):
                    url = LINKEDIN_GUEST.format(kw=keyword.replace(" ", "%20"), start=page_no * 10)
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=60000)
                        page.wait_for_timeout(1800)
                        listings = page.evaluate(LINKEDIN_ROWS_JS) or []
                    except Exception as exc:
                        print(f"  linkedin: {keyword} page {page_no + 1} failed ({str(exc)[:80]})")
                        break
                    if not listings:
                        break
                    added = 0
                    for item in listings:
                        link = str(item.get("href") or "").split("?")[0]
                        job_id = (re.search(r"/jobs/view/(?:[^/]*-)?(\d+)", link) or [None, ""])[1]
                        if not job_id:
                            continue
                        posted = _parse_day(item.get("posted"))
                        if pd.notna(posted) and posted < cutoff:
                            continue
                        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
                        location = re.sub(r"\s+", " ", str(item.get("location") or "")).strip()
                        rows.append({
                            "id": f"linkedin-{job_id}",
                            "job_id": job_id,
                            "company_id": None,
                            "company": re.sub(r"\s+", " ", str(item.get("company") or "")).strip(),
                            "source": "linkedin",
                            "title": title,
                            "department": "",
                            "employment_type": "",
                            "workplace_type": "Remote" if _is_remote(f"{title} {location}") else "",
                            "country": "New Zealand",
                            "is_remote": _is_remote(f"{title} {location}"),
                            "posted_at": posted,
                            "apply_url": link,
                            "fetched_time": None,
                            "status": "Active",
                            "close_time": pd.NaT,
                        })
                        added += 1
                    if added == 0:
                        break
        finally:
            browser.close()

    return _rows_to_frame(rows, "linkedin")


if __name__ == "__main__":
    import sys

    targets = sys.argv[1:] or ["trademe", "govt", "linkedin"]
    for name in targets:
        fetcher = {
            "trademe": fetch_trademe_dataframe,
            "govt": fetch_govt_dataframe,
            "linkedin": fetch_linkedin_dataframe,
        }[name]
        frame = fetcher()
        print(f"{name}: {len(frame)} rows")
        if not frame.empty:
            print(frame[["title", "company", "posted_at", "apply_url"]].head(3).to_string(index=False))
