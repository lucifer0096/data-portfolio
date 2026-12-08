# data-portfolio — agent instructions

Rahul Bhaskaran's data-analyst portfolio: a monorepo of independent subprojects (Excel, Power BI, Tableau, SQL, R, Python, Streamlit). Each subfolder is self-contained with its own README/tools — there is no repo-wide build or test suite.

## Structure (highlights)
- Root `README.md` — featured live apps and project showcase (keep in sync with subfolders)
- `NZ-Jobs-Dashboard/` — LIVE Streamlit app (`app/app.py`) + GitHub Actions data sync (`.github/workflows/sync-nz-jobs.yml`) + OpenCode skill `.opencode/skills/nz-job-hunt/` (scripts: fetch_jd, score, ats_score, build_docs, tracker)
- `NZ-Jobs-Dashboard/nz-job-hunt/` — PERSONAL, git-ignored workspace (profile/tracker/tailored docs). Never commit, never edit from portfolio tasks — that belongs to the global `job-hunter` agent
- Other subprojects: Airbnb, British Airways Reviews, Cookie Company, Holocene Volcano (Shiny/R), Health & Lifestyle, Hiring Pipeline (Tableau), NBA 2k24-25, NZ Retail Sales, Online Retail, Telco Churn

## Commands (per subproject — check its README/requirements first)
```bash
streamlit run NZ-Jobs-Dashboard/app/app.py     # live app; path is deployment-critical, do not rename
```

## Rules
- Edit only the subproject Rahul named; mirror showcase changes in the root README.
- Root README featured links must be real URLs — flag TODO placeholders (e.g. `TODO-add-streamlit-cloud-url-here`), never invent a URL.
- Binary deliverables (`.twb`, `.xlsx`, `.parquet`, datasets) are native-tool artifacts — don't hand-edit as text.
- Never rename/move `NZ-Jobs-Dashboard/app/app.py` or break its Actions sync workflow.
- No repo-wide tests: verify by listing folders, re-reading READMEs, and checking links (`/readme-check`).

## OpenCode setup in this repo
- `.opencode/agents/portfolio-curator.md` — README/link/structure curator
- `.opencode/commands/readme-check.md` — `/readme-check` audits READMEs in the background
- Global agents also apply: `scout`, `reviewer`, and `job-hunter` (use job-hunter for anything in `NZ-Jobs-Dashboard/nz-job-hunt/`)
