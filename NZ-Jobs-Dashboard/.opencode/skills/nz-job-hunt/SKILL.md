---
name: NZ Job Hunt
description: Search, score, tailor and track New Zealand job applications. Use for NZ job hunting, SEEK/Trade Me Jobs/Indeed/LinkedIn/ZEIL NZ roles, fit scoring, NZ CV and cover letter .docx, ATS keyword checks, and an Excel application tracker.
---

# NZ Job Hunt

A local, model-optional job-hunt workflow for New Zealand. The Python scripts do
the deterministic work; you (the agent) do judgement and writing. Nothing here
needs a paid model, and the scripts work even when no model is available.

Base directory: the folder containing this `SKILL.md`. Paths below are relative
to it. User data lives in `../../../nz-job-hunt/` inside the `NZ-Jobs-Dashboard`
project (profile, fetched ads, scores, documents, tracker).

## Ground rules

- **Never invent** skills, employers, dates, metrics or qualifications. Use only
  what is in `profile.json`.
- **Never use** anything in `never_claim`, in a CV, letter, form or keyword list.
  Report it as an honest gap instead.
- **Never type** passwords, one-time codes (SMS/email OTP), IRD numbers or ID
  numbers. Stop and ask the user to do it.
- **Ask before** submitting an application, accepting terms, or sending a message.
- **NZ spelling** (organise, analyse, programme, licence). No photo, date of birth
  or marital status. 2-3 pages. Include a right-to-work line and referees.
- Personal data is covered by the Privacy Act 2020. Keep `profile.json`, `jds/`,
  `out/` and `applications.xlsx` out of git.

## Setup (once)

1. Copy the template and fill it in with the user (only if `profile.json` does not
   exist yet):
   ```bash
   cp ../../../nz-job-hunt/profile.example.json ../../../nz-job-hunt/profile.json
   ```
2. Your real profile lives at `../../../nz-job-hunt/profile.json`. The human-edited
   master version lives at
   `C:\Users\rahul\OneDrive\Desktop\Resumes\Master CVs\RAHUL-MASTER-PROFILE.md`
   and is the source of truth for CV/cover-letter content - sync anything that
   matters into `profile.json`.
3. Set `work_rights` to one of `citizen`, `resident`, `open_work_visa`,
   `needs_sponsorship`, `student_visa`. This drives the eligibility gate.
4. Put real gaps in `never_claim`. The scorer and ATS check both respect it.
5. Verify the toolkit (uses only the example profile, touches nothing real):
   ```bash
   python scripts/selftest.py
   ```

## Workflow

### 1. Get candidate jobs

The daily GitHub Action (`.github/workflows/sync-nz-jobs.yml`) runs
`NZ-Jobs-Dashboard/scripts/sync_nz_jobs.py`, which pulls live New Zealand job ads
from the public SEEK job-search API and writes:

- `../../../data/gold/analyst_roles.parquet` - analyst/BI/data roles only
- `../../../data/silver/nz_master.parquet` - all NZ roles in the feed

Covered boards for sourcing: SEEK NZ, Trade Me Jobs, Indeed, LinkedIn NZ, ZEIL,
and NZ Government roles, plus company career pages. The live feed today is SEEK
NZ; the rest are reached via job apply links. If the SEEK endpoint is
unreachable, the script falls back to the cached OpenJobData change files (which
stopped updating in late September 2026). The workflow also fails the run if the
newest `Date Posted` is more than ~3 days old, so a stale feed cannot sail through
silently.

Read the `Application Link` column. To widen beyond analyst roles, pull from the
silver file and filter titles yourself.

### 2. Fetch full job descriptions

`apply_url` is where the real ad text lives. Fetch and clean it:

```bash
python scripts/fetch_jd.py --from-csv ../../../data/gold/analyst_roles.parquet \
  --url-col "Application Link" --limit 25 --out-dir ../../../nz-job-hunt/jds
```

- Tries schema.org `JobPosting` JSON-LD first, then static HTML.
- Add `--render` for JS-heavy portals (SnapHire, PageUp, Workday, BambooHR).
  That needs `pip install playwright && playwright install chromium`.
- Failures are reported per URL; some pages will need the ad pasted manually.

### 3. Score fit (offline, reproducible)

```bash
python scripts/score.py --profile ../../../nz-job-hunt/profile.json \
  --jd ../../../nz-job-hunt/jds --out ../../../nz-job-hunt/scores.json --min 55
```

Score = skills 40, title 15, seniority 15, location 15, salary 10, rights 5.
Eligibility failures cap the score at 45 and are flagged, never hidden.
Bands: `strong` >= 75, `possible` 60-74, `skip` < 60.

Read the top results and add a short narrative only where the numbers need
context (e.g. a genuine career change). Do not change the number.

### 4. Shortlist into the tracker

```bash
python scripts/tracker.py --workspace ../../../nz-job-hunt \
  import-scores ../../../nz-job-hunt/scores.json --min 60
```

Rows land in the master `Applications` sheet (Date, Company, Job Title, Source, Job
URL, Location, Work Mode, Match Score, Resume Used, Cover Letter, Status, Notes,
ATS Score). The per-status group sheets (Submitted, Needs User Input, Ready
(Not Submitted), Skipped, Interviews & Outcomes) plus the Summary sheet are
rebuilt from it automatically.

### 5. Build the CV and cover letter

```bash
python scripts/build_docs.py --profile ../../../nz-job-hunt/profile.json \
  --jd ../../../nz-job-hunt/jds/<job>.txt --score ../../../nz-job-hunt/scores.json \
  --type both --out ../../../nz-job-hunt/out --prefix Acme_DataAnalyst
```

- `--variant bi` uses `profile.variants.bi` for a different angle.
- The letter uses matched skills and states real gaps plainly. Keep that honesty.
- Files are real `.docx`, no third-party packages needed.

### 6. Check the CV against the ad (ATS)

```bash
python scripts/ats_score.py --resume ../../../nz-job-hunt/out/Acme_DataAnalyst_CV.docx \
  --jd ../../../nz-job-hunt/jds/<job>.txt --title "Data Analyst" \
  --profile ../../../nz-job-hunt/profile.json
```

Target 75+. Add true missing keywords only. Never add `never_claim` items.
Rebuild and re-check after edits.

### 7. Apply

Open the `Application Link` in a browser (Playwright MCP or the user's browser).
Fill only what the profile answers. Stop for logins, declarations, visa questions
the profile does not answer, and final submission unless the user has explicitly
authorised it.

### 8. Track

```bash
python scripts/tracker.py --workspace ../../../nz-job-hunt \
  move --url "<apply url>" --to Submitted --status Applied
```

`move` edits the master `Applications` row (Status) and rebuilds the group sheets.

Sheets: master `Applications`, then groups `Submitted`, `Needs User Input`,
`Ready (Not Submitted)`, `Skipped`, `Interviews & Outcomes`, plus `Summary`.

## References

- `references/nz-market.md` - boards, visa rules, CV norms, ATS systems.
- `references/scoring-rubric.md` - how the fit score is computed and how to read it.
- `references/ollama-wsl.md` - using a local Ollama model from WSL.

## What is model-free

Fetching, scoring, ATS checks, `.docx` building, and tracking all run without a
model. Use the model for the summary narrative, cover-letter prose, and deciding
which roles are worth tailoring. That keeps the workflow usable on a free or
local model.
