#!/usr/bin/env python3
"""Close the tracker in Excel only if the open copy's Applications sheet matches the file on disk.

Usage: python3 excel_close_if_clean.py <path to applications.xlsx>

Exit 0 = tracker not open, or open with no real edits and now closed (safe to write).
Exit 2 = real unsaved edits; ask the user to save and close it first.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from openpyxl import load_workbook


def default_path() -> Path:
    env = os.environ.get("JOB_HUNT_DIR", os.path.expanduser("~/Documents/job-hunt"))
    return Path(env) / "Job_Applications_Tracker.xlsx"


def main(argv=None) -> int:
    ap_args = argv if argv is not None else sys.argv[1:]
    path = Path(ap_args[0]) if ap_args else default_path()
    name = path.name

    if shutil.which("osascript") is None:
        # Not macOS: no Microsoft Excel automation available, treat as not open.
        print("osascript not available; assuming tracker is not open.")
        return 0

    script = (
        'tell application "Microsoft Excel" to get name of every workbook'
    )
    res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    open_books = [b.strip() for b in res.stdout.split("\n") if b.strip()] if res.returncode == 0 else []
    if name not in open_books:
        print("closed (no real changes)")
        return 0

    wb = load_workbook(path, read_only=True)
    ws = wb["Applications"]
    disk = [f"{r[1] or ''}|{r[2] or ''}|{r[10] or ''}|{len(str(r[11] or ''))}" for r in ws.iter_rows(min_row=2, values_only=True) if r[1]]
    n = len(disk) + 1
    payload = (
        'tell application "Microsoft Excel"\n'
        f'set ws to worksheet "Applications" of workbook "{name}"\n'
        'set out to ""\n'
        f'repeat with r from 2 to {n + 5}\n'
        'set b to value of range ("B" & r) of ws\n'
        'if b is not "" then set out to out & b & "|" & (value of range ("C" & r) of ws) & "|" & (value of range ("K" & r) of ws) & "|" & (length of ((value of range ("L" & r) of ws) as text)) & linefeed\n'
        'end repeat\n'
        "return out\n"
        "end tell"
    )
    res = subprocess.run(["osascript", "-e", payload], capture_output=True, text=True)
    excel = [l for l in res.stdout.strip("\n").split("\n") if l]
    if res.returncode != 0 or excel != disk:
        print("Open tracker differs from disk (real unsaved edits) - ask the user to save and close it.")
        return 2
    subprocess.run(["osascript", "-e", f'tell application "Microsoft Excel" to close workbook "{name}" saving no'], capture_output=True, text=True)
    print("closed (no real changes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
