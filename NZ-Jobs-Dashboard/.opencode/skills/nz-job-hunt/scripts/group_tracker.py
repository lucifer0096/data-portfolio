#!/usr/bin/env python3
"""Rebuild the per-status sheets in the job tracker from the master "Applications" sheet.

"Applications" stays the master log (always append new rows there). This script
regenerates one sheet per status group and refreshes Summary counts.
Run after every tracker change:

    python3 group_tracker.py <path to applications.xlsx>

Exit behaviour mirrors the source plugin: exit 0 = safe to use, prints counts.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from openpyxl import load_workbook

from tracker import GROUPS, LAST, MASTER_SHEET, STATUS_COL, rebuild_workbook


def default_path() -> Path:
    env = os.environ.get("JOB_HUNT_DIR", os.path.expanduser("~/Documents/job-hunt"))
    return Path(env) / "Job_Applications_Tracker.xlsx"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Rebuild job-tracker group sheets from the master Applications sheet.")
    ap.add_argument("path", nargs="?", default=None, help="path to applications.xlsx")
    args = ap.parse_args(argv)
    path = Path(args.path) if args.path else default_path()
    wb = load_workbook(path)
    counts, total = rebuild_workbook(wb, path)
    for name, count in counts.items():
        print(f"{name}: {count}")
    print(f"total: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
