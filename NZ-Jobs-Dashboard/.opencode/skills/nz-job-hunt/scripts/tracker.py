"""Application tracker (.xlsx) for the NZ job hunt.

Sheets: Shortlist, Ready, Submitted, Interviews, Skipped, Read Me.
Rows can be added by hand, imported from score.py output, or moved between
sheets as an application progresses.

    python tracker.py init
    python tracker.py import-scores ../scores.json
    python tracker.py add --company Acme --role "Data Analyst" --url https://... --fit 82
    python tracker.py move --url https://... --to Submitted --status Applied
    python tracker.py list --sheet Shortlist
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "openpyxl is required for the tracker. Install it with:\n"
        "  pip install openpyxl"
    ) from exc

SHEETS = ["Shortlist", "Ready", "Submitted", "Interviews", "Skipped"]
COLUMNS = [
    ("Date Added", 12),
    ("Company", 22),
    ("Role", 34),
    ("Location", 18),
    ("Work Mode", 12),
    ("Fit Score", 10),
    ("ATS Score", 10),
    ("Status", 14),
    ("Application Link", 46),
    ("JD File", 26),
    ("CV File", 26),
    ("Cover Letter File", 26),
    ("Next Action", 24),
    ("Deadline", 12),
    ("Notes", 40),
]
HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True)
READ_ME = [
    ("Workflow", ""),
    ("1", "Import a shortlist from score.py, or add rows by hand."),
    ("2", "Move a row to Ready once the CV and cover letter are built."),
    ("3", "Move it to Submitted after you apply, and log the date."),
    ("4", "Move it to Interviews when you hear back."),
    ("5", "Move it to Skipped if you decide not to apply."),
    ("", ""),
    ("Field", "Meaning"),
    ("Fit Score", "0-100 from score.py (skills, title, seniority, location, salary, rights)."),
    ("ATS Score", "0-100 keyword match from ats_score.py for the tailored CV."),
    ("Status", "Free text: Shortlisted, Tailoring, Applied, Interview, Offer, Rejected."),
    ("Honesty", "Never add a skill on your never_claim list. Log real gaps in Notes."),
]


def tracker_path(workspace: str | Path) -> Path:
    return Path(workspace) / "applications.xlsx"


def _style_sheet(ws) -> None:
    for idx, (name, width) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=idx, value=name)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{max(ws.max_row, 1)}"


def init_workbook(workspace: str | Path, force: bool = False) -> Path:
    path = tracker_path(workspace)
    if path.exists() and not force:
        print(f"Tracker already exists: {path}")
        return path
    wb = Workbook()
    wb.remove(wb.active)
    for sheet in SHEETS:
        ws = wb.create_sheet(sheet)
        _style_sheet(ws)
    readme = wb.create_sheet("Read Me")
    readme.column_dimensions["A"].width = 18
    readme.column_dimensions["B"].width = 90
    for row, (a, b) in enumerate(READ_ME, start=1):
        readme.cell(row=row, column=1, value=a).font = Font(bold=(row == 1 or a in {"Field", "Honesty"}))
        readme.cell(row=row, column=2, value=b)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    print(f"Created {path}")
    return path


def _open(workspace: str | Path):
    path = tracker_path(workspace)
    if not path.exists():
        init_workbook(workspace)
    return load_workbook(path), path


def _find_row(ws, url: str):
    for row in ws.iter_rows(min_row=2):
        if row[8].value and str(row[8].value).strip() == url.strip():
            return row[0].row
    return None


def add_row(workspace: str | Path, sheet: str, values: dict) -> bool:
    wb, path = _open(workspace)
    if sheet not in wb.sheetnames:
        raise SystemExit(f"Unknown sheet {sheet!r}. Choose from {SHEETS}")
    ws = wb[sheet]
    url = str(values.get("url", "")).strip()
    if url and _find_row(ws, url):
        print(f"Already in {sheet}: {url}")
        return False
    row = [
        values.get("date_added") or date.today().isoformat(),
        values.get("company", ""),
        values.get("role", ""),
        values.get("location", ""),
        values.get("work_mode", ""),
        values.get("fit", ""),
        values.get("ats", ""),
        values.get("status", ""),
        url,
        values.get("jd_file", ""),
        values.get("cv_file", ""),
        values.get("cover_file", ""),
        values.get("next_action", ""),
        values.get("deadline", ""),
        values.get("notes", ""),
    ]
    ws.append(row)
    _style_sheet(ws)
    wb.save(path)
    print(f"Added to {sheet}: {values.get('role','')} @ {values.get('company','')}")
    return True


def import_scores(workspace: str | Path, scores_path: str | Path, sheet: str = "Shortlist",
                  min_score: float = 0) -> None:
    data = json.loads(Path(scores_path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = [data]
    added = 0
    for item in data:
        if float(item.get("fit_score", 0)) < min_score:
            continue
        if add_row(workspace, sheet, {
            "company": item.get("company", ""),
            "role": item.get("title", ""),
            "location": item.get("location", ""),
            "fit": item.get("fit_score", ""),
            "ats": item.get("ats_score", ""),
            "url": item.get("jd", ""),
            "notes": item.get("summary", ""),
            "status": "Shortlisted",
        }):
            added += 1
    print(f"Imported {added} new row(s) into {sheet}.")


def move_row(workspace: str | Path, url: str, to_sheet: str, status: str | None = None) -> None:
    wb, path = _open(workspace)
    if to_sheet not in wb.sheetnames:
        raise SystemExit(f"Unknown sheet {to_sheet!r}")
    for sheet in SHEETS:
        ws = wb[sheet]
        row_idx = _find_row(ws, url)
        if not row_idx:
            continue
        values = [c.value for c in ws[row_idx]]
        ws.delete_rows(row_idx, 1)
        if status:
            values[7] = status
        target = wb[to_sheet]
        target.append(values)
        _style_sheet(ws)
        _style_sheet(target)
        wb.save(path)
        print(f"Moved {url} from {sheet} to {to_sheet}")
        return
    raise SystemExit(f"URL not found in any sheet: {url}")


def list_rows(workspace: str | Path, sheet: str) -> None:
    wb, _ = _open(workspace)
    ws = wb[sheet]
    print(f"{sheet}: {max(ws.max_row - 1, 0)} row(s)")
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not any(row):
            continue
        print(f"  {row[5] or '-':>5}  {row[1] or '':<22}  {row[2] or ''}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="NZ job application tracker.")
    ap.add_argument("--workspace", default=".", help="folder holding applications.xlsx")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--force", action="store_true")

    p_add = sub.add_parser("add")
    p_add.add_argument("--sheet", default="Shortlist", choices=SHEETS)
    p_add.add_argument("--company", default="")
    p_add.add_argument("--role", default="")
    p_add.add_argument("--location", default="")
    p_add.add_argument("--work-mode", default="")
    p_add.add_argument("--fit", default="")
    p_add.add_argument("--ats", default="")
    p_add.add_argument("--status", default="")
    p_add.add_argument("--url", default="")
    p_add.add_argument("--jd-file", default="")
    p_add.add_argument("--cv-file", default="")
    p_add.add_argument("--cover-file", default="")
    p_add.add_argument("--next-action", default="")
    p_add.add_argument("--deadline", default="")
    p_add.add_argument("--notes", default="")

    p_imp = sub.add_parser("import-scores")
    p_imp.add_argument("scores")
    p_imp.add_argument("--sheet", default="Shortlist", choices=SHEETS)
    p_imp.add_argument("--min", type=float, default=0)

    p_move = sub.add_parser("move")
    p_move.add_argument("--url", required=True)
    p_move.add_argument("--to", required=True, choices=SHEETS)
    p_move.add_argument("--status")

    p_list = sub.add_parser("list")
    p_list.add_argument("--sheet", default="Shortlist", choices=SHEETS)

    args = ap.parse_args(argv)
    if args.cmd == "init":
        init_workbook(args.workspace, force=args.force)
    elif args.cmd == "add":
        add_row(args.workspace, args.sheet, vars(args))
    elif args.cmd == "import-scores":
        import_scores(args.workspace, args.scores, args.sheet, args.min)
    elif args.cmd == "move":
        move_row(args.workspace, args.url, args.to, args.status)
    elif args.cmd == "list":
        list_rows(args.workspace, args.sheet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
