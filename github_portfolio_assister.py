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


def check_repo_structure(repo_name: str) -> dict:
    """Check a repository for issues."""
    repo_path = Path(f"/home/rahul/repos/{repo_name}")
    issues = {
        "repo": repo_name,
        "table_ok": False,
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
        # Check project table
        readme = repo_path / "README.md"
        if readme.exists():
            content = readme.read_text(encoding="utf-8")
            table_start = content.find("| Project")
            if table_start >= 0:
                table_end = content.find("| Skills Demonstrated")
                if table_end < 0:
                    table_end = len(content)
                table = content[table_start:table_end]
                rows = [l for l in table.split("\n") if l.startswith("|") and "Project" not in l and "---" not in l]
                folders = {p.name for p in repo_path.iterdir() if p.is_dir() and (p / "README.md").exists()}
                issues["table_ok"] = len(rows) == len(folders)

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

            workflows_dir = nz_jds / ".github" / "workflows"
            if workflows_dir.exists():
                issues["warnings"].append(f"✓ {len(list(workflows_dir.glob('*.yml')))} GitHub Actions workflows")
            else:
                issues["critical"].append("✗ No .github/workflows directory")

    return issues


def fix_data_portfolio_table():
    """Fix data-portfolio project table if needed."""
    repo_path = Path("/home/rahul/repos/data-portfolio")
    print(f"\n{'='*60}")
    print("FIXING: data-portfolio project table")
    print(f"{'='*60}")

    folders = None
    try:
        folders = get_subfolders_with_readme(repo_path)
    except:
        pass

    if folders:
        # Table already fixed from earlier - just verify
        readme = repo_path / "README.md"
        if readme.exists():
            content = readme.read_text(encoding="utf-8")
            table_start = content.find("| Project")
            if table_start >= 0:
                table_end = content.find("| Skills Demonstrated")
                if table_end < 0:
                    table_end = len(content)
                table = content[table_start:table_end]
                rows = [l for l in table.split("\n") if l.startswith("|") and "Project" not in l and "---" not in l]
                folder_names = {f.name for f in folders}
                print(f"  Project table rows: {len(rows)}")
                print(f"  Folders: {len(folder_names)}")
                if len(rows) == len(folder_names):
                    print("  ✓ Table already aligned")
                else:
                    print("  ✗ Table misaligned - would fix")
    else:
        print("  Could not read folders")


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


def main():
    parser = argparse.ArgumentParser(
        description="GitHub Portfolio Issues Analyzer and Fixer"
    )
    parser.add_argument("--all", action="store_true", help="Analyze and fix all repositories")
    parser.add_argument("--fix", action="store_true", help="Apply auto-fixes")
    args = parser.parse_args()

    results = []

    if args.all or args.fix:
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
                elif repo_name == "ipl-analytics":
                    fix_ipl_requirements()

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