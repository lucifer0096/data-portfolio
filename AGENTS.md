# data-portfolio — agent instructions

Rahul Bhaskaran's data-analyst portfolio: a monorepo of independent subprojects (Excel, Power BI, Tableau, SQL, R, Python, Streamlit). Each subfolder is self-contained with its own README/tools — there is no repo-wide build or test suite.

## Structure (highlights)

- Root `README.md` — featured live apps and project showcase (keep in sync with subfolders)
- Ten project folders: Airbnb Listing Analysis, British Airways Reviews, Cookie Company Data Analysis, Global Holocene Volcano Explorer (Shiny/R), Health-and-Lifestyle-Analysis, Hiring Pipeline & Applicant Insights Dashboard (Tableau), NBA 2k24-25 Analysis, NZ Retail Sales Dashboard, Online Retail Sales Analysis, Telco Customer Churn Explorer
- `github_portfolio_assister.py` — cross-repo portfolio audit (structure, README tables, links, requirements, deployment paths); run with `python3 github_portfolio_assister.py --all`
- `.opencode/agents/github-portfolio-assister.md` — agent definition for that audit
- `issues_report.json` — generated audit output, git-ignored, never commit

The NZ Jobs Dashboard and the whole job-hunt toolkit moved to the separate `nz-job-hunt-toolkit` repository on 13 Dec 2026. Job-hunt code, personal profile data and trackers do not belong in this repository.

## Commands (per subproject — check its README/requirements first)

```bash
streamlit run app.py                              # inside Health-and-Lifestyle-Analysis
python3 github_portfolio_assister.py --all        # audit all six portfolio repos
```

## Rules

- Edit only the subproject Rahul named; mirror showcase changes in the root README.
- Root README featured links must be real URLs — flag TODO placeholders (e.g. `TODO-add-streamlit-cloud-url-here`), never invent a URL.
- The root README project table is hand-written: one table, one row per project folder, no empty cells. The assister validates it and reports problems; it must never generate or append tables.
- Binary deliverables (`.twb`, `.xlsx`, `.parquet`, datasets) are native-tool artifacts — don't hand-edit as text.
- Never commit personal data (profile, CVs, trackers, contact details). `profile.json` is local-only and git-ignored.
- No repo-wide tests: verify by listing folders, re-reading READMEs, and checking links (`/readme-check`).

## OpenCode setup in this repo

- `.opencode/agents/portfolio-curator.md` — README/link/structure curator
- `.opencode/agents/github-portfolio-assister.md` — GitHub portfolio assister (this repo plus the other five)
- `.opencode/commands/readme-check.md` — `/readme-check` audits READMEs in the background
- Global agents also apply: `scout`, `reviewer`, and `job-hunter` (use `job-hunter` in the `nz-job-hunt-toolkit` repository, not here)
