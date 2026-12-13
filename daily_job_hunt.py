#!/usr/bin/env python3
"""Deterministic local job-hunt run: sync SEEK data, fetch new job ads, score them, update tracker.

    python3 daily_job_hunt.py --limit 5 --min-fit 60

Schedule it daily (GitHub Actions cron or cron) to keep the tracker current.
Privacy: profile.json is local-only and git-ignored in this public repo --
copy profile.example.json to profile.json and fill in your own details.
jds/, scores.json and applications.xlsx live in nz-job-hunt/ and are git-ignored.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

PROFILE = Path("profile.json")
WORKSPACE = Path(".")
SCRIPTS = WORKSPACE / ".opencode" / "skills" / "nz-job-hunt" / "scripts"
GOLD = WORKSPACE / "data" / "gold" / "analyst_roles.parquet"
JDS = WORKSPACE / "jds"
SCORES = WORKSPACE / "scores.json"
TRACKER = WORKSPACE / "applications.xlsx"

if not SCRIPTS.is_dir():
    # try common locations
    for p in [Path("NZ-Jobs-Dashboard"), Path("../NZ-Jobs-Dashboard"), Path("/mnt/e/data-portfolio/NZ-Jobs-Dashboard")]:
        if p.is_dir():
            SCRIPTS = p / "scripts"
            break

if not SCRIPTS.is_dir():
    print(f"scripts not found at {SCRIPTS}; cannot run scoring.")
    sys.exit(1)

def job_key(value) -> str:
    s = str(value or "").strip()
    m = __import__("re").search(r"/job/(\d+)", s)
    return m.group(1) if m else s.lower()

def run(cmd):
    print(f"$ {' '.join(str(c) for c in cmd)}")
    return subprocess.run([str(c) for c in cmd], cwd=str(WORKSPACE)).returncode

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=5, help="max new job ads to fetch per run")
    ap.add_argument("--min-fit", type=float, default=60.0, help="minimum fit score to add to the tracker")
    ap.add_argument("--skip-sync", action="store_true", help="do not re-run the SEEK sync first")
    args = ap.parse_args(argv)

    if not PROFILE.exists():
        print(f"profile.json missing at {PROFILE}; copy profile.example.json to profile.json and fill in your details.")
        return 1

    if not args.skip_sync:
        if run([sys.executable, str(SCRIPTS / "sync_nz_jobs.py")]) != 0:
            print("Sync failed; continuing with existing dataset.")

    if not GOLD.exists():
        print(f"Gold dataset missing at {GOLD}.")
        return 1

    df = pd.read_parquet(GOLD)
    if "Application Link" not in df.columns:
        print("Application Link column missing; cannot fetch ads.")
        return 1
    df = df.sort_values("Date Posted", ascending=False, na_position="last")

    known = set()
    if SCORES.exists():
        try:
            data = json.loads(SCORES.read_text(encoding="utf-8"))
            items = data if isinstance(data, list) else [data]
            known = {s.split("/")[-1] for item in items if isinstance(item, dict) for s in [item.get("jd")] if s}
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
        cmd = [sys.executable, str(SCRIPTS / "fetch_jd.py"), "--out-dir", JDS]
        for link in new_links:
            cmd += ["--url", link]
        run(cmd)
    else:
        print("No new job ads to fetch.")

    if not JDS.exists() or not any(JDS.iterdir()):
        print("No job ads on disk; skipping scoring.")
        return 0

    run([sys.executable, str(SCRIPTS / "score.py"), "--profile", str(PROFILE), "--jd", JDS, "--out", SCORES, "--min", "0"])
    run([sys.executable, str(SCRIPTS / "tracker.py"), "--workspace", str(WORKSPACE), "import-scores", SCORES, "--min", str(args.min_fit)])

    print("Daily job-hunt run complete.")
    print(f"  JDs on disk: {len(list(JDS.glob('*.txt'))) + len(list(JDS.glob('*.json')))}")
    print(f"  Scores: {SCORES}")
    print(f"  Tracker: {TRACKER}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
