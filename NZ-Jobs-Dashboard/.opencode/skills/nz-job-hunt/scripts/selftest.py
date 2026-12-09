"""End-to-end smoke test. Uses only the example profile and a fake job ad.

    python selftest.py

It exercises scoring, document building, the ATS check and the tracker in a
temporary folder, then prints PASS/FAIL. It never touches your real workspace.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
EXAMPLE_PROFILE = SKILL.parents[2] / "nz-job-hunt" / "profile.example.json"

JD = """Title: Data Analyst
Company: Acme Analytics
Location: Auckland, New Zealand
Salary: $85,000 - $100,000 per annum
URL: https://example.com/jobs/123
------------------------------------------------------------------------
We are looking for a Data Analyst in Auckland. This is a hybrid role.

You will write SQL, build Power BI dashboards, use Python and Pandas, and work
with stakeholders. You need 3+ years of experience, strong Excel, DAX,
communication and attention to detail.

Nice to have: Snowflake or dbt.
"""


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def main() -> int:
    if not EXAMPLE_PROFILE.exists():
        print(f"FAIL: example profile not found at {EXAMPLE_PROFILE}")
        return 1

    with tempfile.TemporaryDirectory(prefix="nz-job-hunt-") as tmp:
        root = Path(tmp)
        (root / "jds").mkdir()
        (root / "out").mkdir()
        shutil.copy(EXAMPLE_PROFILE, root / "profile.json")
        jd = root / "jds" / "acme.txt"
        jd.write_text(JD, encoding="utf-8")

        steps = [
            (["score.py", "--profile", "profile.json", "--jd", "jds", "--out", "scores.json"], "score"),
            (["build_docs.py", "--profile", "profile.json", "--jd", str(jd),
              "--score", "scores.json", "--type", "both", "--out", "out", "--prefix", "Acme"], "build"),
            (["ats_score.py", "--resume", "out/Acme_CV.docx", "--jd", str(jd),
              "--title", "Data Analyst", "--profile", "profile.json"], "ats"),
            (["tracker.py", "--workspace", ".", "init"], "tracker-init"),
            (["tracker.py", "--workspace", ".", "import-scores", "scores.json"], "tracker-import"),
        ]

        failures = []
        for args, label in steps:
            result = run([sys.executable, str(HERE / args[0]), *args[1:]], root)
            if result.returncode != 0:
                failures.append(label)
                print(f"FAIL {label}\n{result.stdout}\n{result.stderr}")
            else:
                print(f"ok   {label}")

        checks = {
            "scores.json": (root / "scores.json").exists(),
            "CV docx": (root / "out" / "Acme_CV.docx").exists(),
            "cover letter docx": (root / "out" / "Acme_CoverLetter.docx").exists(),
            "tracker xlsx": (root / "applications.xlsx").exists(),
        }
        for name, ok in checks.items():
            print(("ok   " if ok else "FAIL ") + name)
            if not ok:
                failures.append(name)

        if failures:
            print(f"\n{len(failures)} failure(s): {', '.join(failures)}")
            return 1
        print("\nPASS - all checks succeeded")
        return 0


if __name__ == "__main__":
    sys.exit(main())
