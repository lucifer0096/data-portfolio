#!/usr/bin/env python3
"""GitHub Portfolio Issues Analyzer and Fixer.

Analyzes all portfolio repositories, identifies issues, and applies auto-fixes
where possible. Provides a comprehensive report of what needs attention.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote


REPOS = [
    "BA-portfolio",
    "data-portfolio",
    "FPL-Analytics",
    "NBA-Analytics",
    "IPL-Analytics",
    "nz-job-hunt-toolkit",
]


def run_cmd(cmd, cwd=None, timeout=30):
    """Run a shell command and return output."""
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, cwd=cwd, timeout=timeout
        )
        return result.stdout, result.returncode
    except Exception as e:
        return str(e), 1


def _projects_section(content: str):
    """Return the (start, end) character span of the '## Projects' section."""
    match = re.search(r"^## Projects\s*$", content, re.MULTILINE)
    if not match:
        return None
    start = match.end()
    nxt = re.search(r"^## ", content[start:], re.MULTILINE)
    return start, (start + nxt.start() if nxt else len(content))


def _markdown_tables(text: str):
    """Split text into markdown tables (blocks of consecutive '|' lines)."""
    tables, current = [], []
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            current.append(line)
        elif current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)
    return tables


def _split_row(line: str):
    """Split a markdown table row into stripped cells."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _project_target(cell: str):
    """Return the link target of a '| [Name](target)' cell, unescaped."""
    match = re.search(r"\]\(([^)]+)\)", cell)
    return unquote(match.group(1)) if match else None


def analyse_project_table(repo_path: Path) -> dict:
    """Validate the README project table without modifying anything.

    Checks that the Projects section holds exactly one table, that every
    project folder is listed, that no row points at a missing folder, and
    that no cell is empty. Validation only: the table stays hand-written so
    the tool, dataset and deliverable text stays accurate.
    """
    result = {"ok": False, "problems": []}
    readme = repo_path / "README.md"
    if not readme.exists():
        result["problems"].append("README.md is missing")
        return result

    content = readme.read_text(encoding="utf-8")
    span = _projects_section(content)
    if span is None:
        result["problems"].append("no '## Projects' section")
        return result

    tables = _markdown_tables(content[span[0]:span[1]])
    if not tables:
        result["problems"].append("Projects section has no table")
        return result
    if len(tables) > 1:
        result["problems"].append(
            f"{len(tables)} tables in the Projects section (expected exactly 1)"
        )

    table = tables[0]
    body = [
        row
        for row in table[1:]
        if not re.fullmatch(r"\|[\s\-:|]+\|?", row.strip())
    ]

    folders = {
        p.name for p in repo_path.iterdir() if p.is_dir() and (p / "README.md").exists()
    }
    listed = set()
    for row in body:
        cells = _split_row(row)
        if len(cells) != 4:
            result["problems"].append(
                f"row has {len(cells)} cells (expected 4): {row[:60]}"
            )
            continue
        if any(not cell for cell in cells):
            result["problems"].append(f"empty cell on row: {cells[0] or row[:40]}")
        target = _project_target(cells[0])
        if target is None:
            result["problems"].append(f"no project link on row: {cells[0] or row[:40]}")
            continue
        listed.add(target)
        if target not in folders:
            result["problems"].append(f"link points at a missing folder: {target}")

    if len(body) != len(folders):
        result["problems"].append(
            f"{len(body)} table rows vs {len(folders)} project folders"
        )
    missing = folders - listed
    if missing:
        result["problems"].append("folders not listed: " + ", ".join(sorted(missing)))

    result["ok"] = not result["problems"]
    return result


def check_repo_structure(repo_name: str) -> dict:
    """Check a repository for issues."""
    repo_path = Path(f"/home/rahul/repos/{repo_name}")
    issues = {
        "repo": repo_name,
        "table_ok": None,
        "requirements_in": False,
        "uncommitted": [],
        "untracked": [],
        "critical": [],
        "warnings": [],
    }

    if not repo_path.exists():
        issues["critical"].append(f"Repository not found at {repo_path}")
        return issues

    # Check git status
    stdout, rc = run_cmd(["git", "status", "--short"], cwd=repo_path)
    if rc == 0:
        if stdout.strip():
            for line in stdout.strip().split("\n"):
                issues["uncommitted"].append(line)
        else:
            issues["warnings"].append("No uncommitted changes")

    # Check for untracked files
    stdout2, rc2 = run_cmd(["git", "ls-files", "--others", "--exclude-standard"], cwd=repo_path)
    if rc2 == 0 and stdout2.strip():
        for line in stdout2.strip().split("\n"):
            issues["untracked"].append(line)

    # repo-specific checks
    if repo_name == "data-portfolio":
        table = analyse_project_table(repo_path)
        issues["table_ok"] = table["ok"]
        for problem in table["problems"]:
            issues["warnings"].append(f"README project table: {problem}")

        # Check NZ-Jobs-Dashboard compliance
        nz_jds = repo_path / "NZ-Jobs-Dashboard"
        if nz_jds.exists():
            app_py = nz_jds / "app" / "app.py"
            if app_py.exists():
                issues["warnings"].append("✓ NZ-Jobs-Dashboard/app/app.py exists")
            else:
                issues["critical"].append("✗ NZ-Jobs-Dashboard/app/app.py MISSING")

    elif repo_name == "IPL-Analytics":
        # Check requirements.in
        issues["requirements_in"] = (repo_path / "requirements.in").exists()

    elif repo_name == "nz-job-hunt-toolkit":
        # Check critical paths
        nz_jds = repo_path / "NZ-Jobs-Dashboard"
        if nz_jds.exists():
            app_py = nz_jds / "app" / "app.py"
            if app_py.exists():
                issues["warnings"].append("✓ NZ-Jobs-Dashboard/app/app.py exists (critical)")
            else:
                issues["critical"].append("✗ NZ-Jobs-Dashboard/app/app.py MISSING")

            # GitHub only runs workflows from the repo root; older layouts kept
            # them under NZ-Jobs-Dashboard/, so accept either location.
            workflow_dirs = (
                repo_path / ".github" / "workflows",
                nz_jds / ".github" / "workflows",
            )
            for workflows_dir in workflow_dirs:
                if workflows_dir.exists():
                    count = len(list(workflows_dir.glob("*.yml")))
                    issues["warnings"].append(
                        f"✓ {count} GitHub Actions workflows ({workflows_dir.relative_to(repo_path)})"
                    )
                    break
            else:
                issues["critical"].append("✗ No .github/workflows directory")

    return issues


def fix_data_portfolio_table():
    """Report project-table problems. Never edits the README automatically.

    An earlier version appended a generated table whenever the existing one did
    not match the folder list, which is how duplicate tables with empty cells
    appeared. Tools, dataset and deliverable text is editorial, so this only
    validates and prints exactly what a person needs to fix.
    """
    repo_path = Path("/home/rahul/repos/data-portfolio")
    print(f"\n{'='*60}")
    print("CHECKING: data-portfolio project table")
    print(f"{'='*60}")

    result = analyse_project_table(repo_path)
    if result["ok"]:
        print("  \u2713 one table, every project folder listed, no empty cells")
        return

    print("  \u2717 project table needs a manual fix:")
    for problem in result["problems"]:
        print(f"    - {problem}")


def fix_ipl_requirements():
    """Ensure IPL-Analytics has requirements.in."""
    repo_path = Path("/home/rahul/repos/IPL-Analytics")
    req_in = repo_path / "requirements.in"
    req_txt = repo_path / "requirements.txt"

    if req_txt.exists() and not req_in.exists():
        # Create requirements.in from requirements.txt
        deps = []
        with open(req_txt, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "==" in line:
                    pkg = line.split("==")[0].strip()
                    if pkg:
                        deps.append(pkg)
        if deps:
            with open(req_in, "w") as f:
                for dep in deps:
                    f.write(f"{dep}\n")
            print(f"  ✓ Created requirements.in with {len(deps)} dependencies")
        else:
            print("  ✗ Could not parse requirements.txt")
    elif req_in.exists():
        print("  ✓ requirements.in already exists")
    else:
        print("  ✗ requirements.txt missing")


def _parse_requirements_in(path: Path) -> dict:
    """Parse a requirements.in file into {lowercase_name: spec}."""
    parsed = {}
    if not path.exists():
        return parsed
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        name = line.split(">=")[0].split("==")[0].split(">")[0].strip().lower()
        if name:
            parsed[name] = line
    return parsed


def _parse_requirements_txt(path: Path) -> dict:
    """Parse a pinned requirements.txt into {lowercase_name: version}."""
    parsed = {}
    if not path.exists():
        return parsed
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        name, _, version = line.partition("==")
        parsed[name.strip().lower()] = version.strip()
    return parsed


def check_requirements_mirror():
    """Report (never overwrite) requirements.in/.txt consistency.

    FPL-Analytics is the source for the shared toolchain floors, but a
    byte-copy is WRONG: NBA-Analytics legitimately adds plotly (its app
    imports it directly; FPL's does not), and IPL-Analytics carries only
    the app subset. An earlier version copied FPL's requirements.in over
    NBA's, which would have dropped NBA's plotly/pyarrow floors. This
    check instead verifies: (1) every package present in both FPL and
    NBA requirements.in has the same floor, (2) every requirements.in
    package in each repo is pinned in that repo's requirements.txt, and
    (3) IPL's pinned pandas/plotly/streamlit match NBA's pins.
    """
    repos = Path("/home/rahul/repos")
    fpl_in = _parse_requirements_in(repos / "FPL-Analytics" / "requirements.in")
    nba_in = _parse_requirements_in(repos / "NBA-Analytics" / "requirements.in")
    problems = []

    for name in sorted(set(fpl_in) & set(nba_in)):
        if fpl_in[name] != nba_in[name]:
            problems.append(
                f"FPL/NBA requirements.in drift on {name}: "
                f"FPL={fpl_in[name]!r} NBA={nba_in[name]!r}"
            )
    for repo in ("FPL-Analytics", "NBA-Analytics", "IPL-Analytics"):
        req_in = _parse_requirements_in(repos / repo / "requirements.in")
        # IPL deliberately pins test tooling in requirements-dev.txt (its
        # requirements.txt header says so, so Streamlit Cloud deploys stay
        # lean); merge it in where present before judging coverage.
        req_txt = _parse_requirements_txt(repos / repo / "requirements.txt")
        req_txt.update(
            _parse_requirements_txt(repos / repo / "requirements-dev.txt")
        )
        for name in sorted(req_in):
            if name not in req_txt:
                problems.append(
                    f"{repo}: {name} is in requirements.in but not pinned "
                    f"in requirements.txt[.dev]"
                )
    nba_txt = _parse_requirements_txt(repos / "NBA-Analytics" / "requirements.txt")
    ipl_txt = _parse_requirements_txt(repos / "IPL-Analytics" / "requirements.txt")
    for name in ("pandas", "plotly", "streamlit"):
        if name in ipl_txt and name in nba_txt and ipl_txt[name] != nba_txt[name]:
            problems.append(
                f"IPL/NBA requirements.txt pin drift on {name}: "
                f"IPL={ipl_txt[name]} NBA={nba_txt[name]}"
            )

    print(f"\n{'='*60}")
    print("CHECKING: requirements.in/.txt consistency (FPL, NBA, IPL)")
    print(f"{'='*60}")
    if problems:
        print("  \u2717 drift found (fix by hand; this check never overwrites):")
        for problem in problems:
            print(f"    - {problem}")
    else:
        print("  \u2713 shared floors agree; every .in package is pinned; IPL pins match NBA")
    return not problems


def main():
    parser = argparse.ArgumentParser(
        description="GitHub Portfolio Issues Analyzer and Fixer"
    )
    parser.add_argument("--all", action="store_true", help="Analyze and fix all repositories")
    parser.add_argument("--fix", action="store_true", help="Apply auto-fixes")
    parser.add_argument(
        "--requirements",
        action="store_true",
        help="Check requirements.in/.txt consistency between FPL, NBA, and IPL (report only)",
    )
    args = parser.parse_args()

    results = []

    if args.all or args.fix or args.requirements:
        for repo_name in REPOS:
            print(f"\n{'#'*70}")
            print(f"Analyzing: {repo_name}")
            print(f"{'#'*70}\n")

            issues = check_repo_structure(repo_name)
            results.append(issues)

            # Apply auto-fixes
            if args.fix:
                if repo_name == "data-portfolio":
                    fix_data_portfolio_table()
                elif repo_name == "IPL-Analytics":
                    fix_ipl_requirements()

        if args.requirements:
            check_requirements_mirror()

        # Generate summary
        print(f"\n{'='*70}")
        print("SUMMARY REPORT")
        print(f"{'='*70}")

        total_critical = 0
        total_warnings = 0
        total_ok = 0

        for issues in results:
            repo = issues["repo"]
            print(f"\n{repo}:")
            for issue in issues["critical"]:
                total_critical += 1
                print(f"  🔴 {issue}")
            for issue in issues["warnings"]:
                total_warnings += 1
                print(f"  🟡 {issue}")
            for issue in issues["uncommitted"]:
                print(f"  ⚠ {issue}")
            for issue in issues["untracked"]:
                print(f"  ⬜ {issue}")

            # Count table ok
            if issues["table_ok"] is not None:
                if issues["table_ok"]:
                    total_ok += 1
                else:
                    total_warnings += 1  # table issues count as warnings

        print(f"\n{'='*70}")
        print(f"TOTAL: {total_ok} OK, {total_warnings} WARNINGS, {total_critical} CRITICAL")
        print(f"{'='*70}")

        # Save detailed report
        report_path = Path("/home/rahul/repos/data-portfolio/issues_report.json")
        with open(report_path, "w") as f:
            json.dump({"results": results, "summary": {
                "ok": total_ok,
                "warnings": total_warnings,
                "issues": total_critical
            }}, f, indent=2)
        print(f"\nReport saved to: {report_path}")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()