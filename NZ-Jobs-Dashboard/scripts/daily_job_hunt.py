#!/usr/bin/env python3
"""Local daily job-hunt run: sync SEEK data, fetch new job ads, score them, update the tracker.

Deterministic - no model needed. Safe to re-run: tracker rows are de-duplicated by
job URL (job-id aware), and scores.json is regenerated from the JDs on disk.

    python3 NZ-Jobs-Dashboard/scripts/daily_job_hunt.py --limit 10 --min-fit 60

Schedule it daily (OpenCode automation or cron) to keep the tracker current.
Privacy: profile.json, jds/, scores.json and applications.xlsx live in
NZ-Jobs-Dashboard/nz-job-hunt/ and are git-ignored.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent          # NZ-Jobs-Dashboard
REPO_DIR = PROJECT_DIR.parent                                  # repo root
WORKSPACE = PROJECT_DIR / "nz-job-hunt"
SCRIPTS = PROJECT_DIR / ".opencode" / "skills" / "nz-job-hunt" / "scripts"
GOLD = PROJECT_DIR / "data" / "gold" / "analyst_roles.parquet"
PROFILE = WORKSPACE / "profile.json"
JDS = WORKSPACE / "jds"
SCORES = WORKSPACE / "scores.json"
TRACKER = WORKSPACE / "applications.xlsx"


def job_key(value) -> str:
    """SEEK links appear as nz.seek.com and www.seek.co.nz; compare by job id."""
    s = str(value or "").strip()
    m = re.search(r"/job/(\d+)", s)
    return m.group(1) if m else s.lower()


def run(cmd: list) -> int:
    print(f"\n$ {' '.join(str(c) for c in cmd)}")
    return subprocess.run([str(c) for c in cmd], cwd=str(REPO_DIR)).returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=10, help="max new job ads to fetch per run")
    ap.add_argument("--min-fit", type=float, default=60.0, help="minimum fit score to add to the tracker")
    ap.add_argument("--skip-sync", action="store_true", help="do not re-run the SEEK sync first")
    args = ap.parse_args(argv)

    if not PROFILE.exists():
        print(f"profile.json missing at {PROFILE}; run the skill setup first.")
        return 1

    if not args.skip_sync:
        if run([sys.executable, PROJECT_DIR / "scripts" / "sync_nz_jobs.py"]) != 0:
            print("Sync failed; continuing with the existing dataset.")

    if not GOLD.exists():
        print(f"Gold dataset missing at {GOLD}.")
        return 1

    df = pd.read_parquet(GOLD)
    if "Application Link" not in df.columns:
        print("Application Link column missing; cannot fetch ads.")
        return 1
    if "Job Status" in df.columns:
        df = df[df["Job Status"].astype(str) == "Active"]
    df = df.sort_values("Date Posted", ascending=False, na_position="last")

    known = set()
    if SCORES.exists():
        try:
            data = json.loads(SCORES.read_text(encoding="utf-8"))
            items = data if isinstance(data, list) else [data]
            known = {job_key(item.get("jd")) for item in items if isinstance(item, dict)}
        except Exception:
            known = set()

    new_links = []
    seen = set()
    for link in df["Application Link"].astype(str):
        link = link.strip()
        key = job_key(link)
        if not link or key in known or key in seen:
            continue
        seen.add(key)
        new_links.append(link)
    new_links = new_links[: args.limit]

    if new_links:
        JDS.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, SCRIPTS / "fetch_jd.py", "--out-dir", JDS]
        for link in new_links:
            cmd += ["--url", link]
        run(cmd)
    else:
        print("No new job ads to fetch.")

    if not JDS.exists() or not any(JDS.iterdir()):
        print("No job ads on disk; skipping scoring.")
        return 0

    run([sys.executable, SCRIPTS / "score.py", "--profile", PROFILE, "--jd", JDS, "--out", SCORES, "--min", "0"])
    run([sys.executable, SCRIPTS / "tracker.py", "--workspace", WORKSPACE, "import-scores", SCORES, "--min", str(args.min_fit)])

    print("\nDaily job-hunt run complete.")
    print(f"  JDs on disk: {len(list(JDS.glob('*.txt'))) + len(list(JDS.glob('*.json')))}")
    print(f"  Scores: {SCORES}")
    print(f"  Tracker: {TRACKER}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
