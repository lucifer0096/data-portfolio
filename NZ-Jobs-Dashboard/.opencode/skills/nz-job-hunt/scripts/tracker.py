"""Application tracker (.xlsx) for the NZ job hunt.

Master log: "Applications" sheet. Columns: Date, Company, Job Title, Source, Job
URL, Location, Work Mode, Match Score, Resume Used, Cover Letter, Status, Notes,
ATS Score (column M).

Per-status group sheets are generated from the master: Submitted, Needs User
Input, Ready (Not Submitted), Skipped, Interviews & Outcomes, plus a Summary
sheet. This mirrors the aussie-job-hunt source workflow (group_tracker.py).

    python tracker.py init
    python tracker.py import-scores ../scores.json
    python tracker.py move --url https://... --to Submitted --status Applied
    python tracker.py list --sheet Submitted
"""

from __future__ import annotations

import argparse
import json
import sys
from copy import copy
from datetime import date, datetime
from pathlib import Path

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "openpyxl is required for the tracker. Install it with:\n  pip install openpyxl"
    ) from exc

MASTER_SHEET = "Applications"
GROUPS = [
    ("Submitted", ["Submitted"], "2E7D32"),
    ("Needs User Input", ["Needs user input"], "E65100"),
    ("Ready (Not Submitted)", ["Ready (not submitted)"], "F9A825"),
    ("Skipped", ["Skipped"], "757575"),
    ("Interviews & Outcomes", ["Interview", "Offer", "Rejected", "Unconfirmed"], "1565C0"),
]
STATUS_COL = 11  # K - Status in the master sheet (1-based)
ATS_COL = 13  # M - ATS Score in the master sheet (1-based)
LAST = 2000

MASTER_COLUMNS = [
    ("Date", 12),
    ("Company", 22),
    ("Job Title", 30),
    ("Source", 14),
    ("Job URL", 46),
    ("Location", 18),
    ("Work Mode", 14),
    ("Match Score", 12),
    ("Resume Used", 18),
    ("Cover Letter", 18),
    ("Status", 18),
    ("Notes", 40),
    ("ATS Score", 12),
]

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def tracker_path(workspace: str | Path) -> Path:
    return Path(workspace) / "applications.xlsx"


def datekey(v):
    """Dates appear as datetime, Excel serial numbers or 'YYYY-MM-DD' text; normalise to ISO text."""
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, (int, float)):
        from datetime import timedelta

        return (date(1899, 12, 30) + timedelta(days=int(v))).isoformat()
    return str(v or "")[:10]


def known(status) -> bool:
    s = str(status or "").strip()
    return any(s in statuses for _, statuses, _ in GROUPS)


def rebuild_workbook(wb, path) -> dict:
    """Rebuild the per-status group sheets from the master Applications sheet."""
    src = wb[MASTER_SHEET]
    header = [c for c in src[1]]
    widths = {k: v.width for k, v in src.column_dimensions.items()}
    rows = [r for r in src.iter_rows(min_row=2) if any(c.value not in (None, "") for c in r)]

    src.freeze_panes = "A2"
    src.auto_filter.ref = f"A1:{get_column_letter(len(MASTER_COLUMNS))}{src.max_row}"

    for name, statuses, colour in GROUPS:
        if name in wb.sheetnames:
            del wb[name]
        ws = wb.create_sheet(name)
        ws.sheet_properties.tabColor = colour
        for i, h in enumerate(header, 1):
            cell = ws.cell(1, i, h.value)
            scell = src.cell(1, i, h.value)
            cell.font = copy(scell.font)
            cell.fill = copy(scell.fill)
            cell.alignment = copy(scell.alignment)
            cell.border = copy(scell.border)
        picked = [r for r in rows if str(r[STATUS_COL - 1].value or "").strip() in statuses]
        if name == "Needs User Input":
            picked += [r for r in rows if not known(r[STATUS_COL - 1].value)]
        picked.sort(key=lambda r: datekey(r[0].value), reverse=True)
        for ri, r in enumerate(picked, 2):
            for ci, c in enumerate(r, 1):
                n = ws.cell(ri, ci, datekey(c.value) if ci == 1 else c.value)
                if c.has_style:
                    n.font = c.font
                    n.alignment = c.alignment
                    n.number_format = c.number_format
                tgt = c.hyperlink.target if c.hyperlink else None
                if tgt and not any(ch.isspace() for ch in tgt):
                    n.hyperlink = tgt
                elif ci == 5 and isinstance(c.value, str) and str(c.value).startswith("http") and not any(ch.isspace() for ch in str(c.value).strip()):
                    n.hyperlink = c.value
                    n.font = Font(color="0563C1", underline="single")
        for k, w in widths.items():
            ws.column_dimensions[k].width = w
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(MASTER_COLUMNS))}{max(2, len(picked) + 1)}"

    s = wb["Summary"]
    s.sheet_properties.tabColor = "6A1B9A"
    s.cell(11, 1, "By sheet").font = Font(bold=True)
    for i, (name, statuses, _) in enumerate(GROUPS, start=12):
        f = "+".join(f'COUNTIF({MASTER_SHEET}!K2:K{LAST},"{st}")' for st in statuses)
        s.cell(i, 1, name)
        s.cell(i, 2, "=" + f)

    order = ["Summary", MASTER_SHEET] + [g[0] for g in GROUPS]
    wb._sheets = [wb[n] for n in order] + [x for x in wb._sheets if x.title not in order]
    wb.active = 0
    wb.save(path)
    counts = {g[0]: sum(1 for r in rows if str(r[STATUS_COL - 1].value or "").strip() in g[1]) for g in GROUPS}
    return counts, len(rows)


def init_workbook(workspace: str | Path, force: bool = False) -> Path:
    path = tracker_path(workspace)
    if path.exists() and not force:
        print(f"Tracker already exists: {path}")
        return path
    wb = Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet(MASTER_SHEET)
    for i, (name, width) in enumerate(MASTER_COLUMNS, start=1):
        cell = ws.cell(1, i, name)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(MASTER_COLUMNS))}{max(ws.max_row, 1)}"
    s = wb.create_sheet("Summary")
    s.sheet_properties.tabColor = "6A1B9A"
    s.cell(11, 1, "By sheet").font = Font(bold=True)
    for i, (name, statuses, _) in enumerate(GROUPS, start=12):
        s.cell(i, 1, name)
        s.cell(i, 2, "=" + "+".join(f'COUNTIF({MASTER_SHEET}!K2:K{LAST},"{st}")' for st in statuses))
    rebuild_workbook(wb, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    print(f"Created {path}")
    return path


def _open(workspace: str | Path):
    path = tracker_path(workspace)
    if not path.exists():
        init_workbook(workspace)
    return load_workbook(path), path


def _find_master_row(ws, url: str):
    for row in ws.iter_rows(min_row=2):
        if row[4].value and str(row[4].value).strip() == url.strip():
            return row[0].row
    return None


def add_row(workspace: str | Path, sheet: str, values: dict) -> bool:
    wb, path = _open(workspace)
    ws = wb[MASTER_SHEET]
    url = str(values.get("url", "") or "").strip()
    if url and _find_master_row(ws, url):
        print(f"Already in {MASTER_SHEET}: {url}")
        return False
    row = [
        values.get("date_added") or date.today().isoformat(),
        values.get("company", ""),
        values.get("role", ""),
        values.get("source", ""),
        values.get("url", ""),
        values.get("location", ""),
        values.get("work_mode", ""),
        values.get("fit", ""),
        values.get("cv_file", ""),
        values.get("cover_file", ""),
        values.get("status", ""),
        values.get("notes", ""),
        values.get("ats", ""),
    ]
    ws.append(row)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(MASTER_COLUMNS))}{max(ws.max_row, 1)}"
    wb.save(path)
    rebuild_workbook(wb, path)
    print(f"Added to {MASTER_SHEET}: {values.get('role', '')} @ {values.get('company', '')}")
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
    print(f"Imported {added} new row(s) into {MASTER_SHEET}.")


def move_row(workspace: str | Path, url: str, to_sheet: str, status: str | None = None) -> None:
    wb, path = _open(workspace)
    ws = wb[MASTER_SHEET]
    row_idx = _find_master_row(ws, url)
    if not row_idx:
        raise SystemExit(f"URL not found in {MASTER_SHEET}: {url}")
    values = [c.value for c in ws[row_idx]]
    ws.delete_rows(row_idx, 1)
    if status:
        values[STATUS_COL - 1] = status
    ws.append(values)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(MASTER_COLUMNS))}{max(ws.max_row, 1)}"
    wb.save(path)
    rebuild_workbook(wb, path)
    print(f"Moved {url} -> status {status or '(unchanged)'}")


def list_rows(workspace: str | Path, sheet: str) -> None:
    wb, _ = _open(workspace)
    if sheet not in wb.sheetnames:
        raise SystemExit(f"Unknown sheet {sheet!r}. Choose from {', '.join([g[0] for g in GROUPS])}")
    ws = wb[sheet]
    print(f"{sheet}: {max(ws.max_row - 1, 0)} row(s)")
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not any(row):
            continue
        print(f"  {row[7] or '-':>5}  {row[1] or ''}  {row[2] or ''}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="NZ job application tracker.")
    ap.add_argument("--workspace", default=".", help="folder holding applications.xlsx")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--force", action="store_true")

    p_add = sub.add_parser("add")
    p_add.add_argument("--sheet", default="Shortlist")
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
    p_imp.add_argument("--sheet", default="Shortlist")
    p_imp.add_argument("--min", type=float, default=0)

    p_move = sub.add_parser("move")
    p_move.add_argument("--url", required=True)
    p_move.add_argument("--to", required=True)
    p_move.add_argument("--status")

    p_list = sub.add_parser("list")
    p_list.add_argument("--sheet", default="Submitted")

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
