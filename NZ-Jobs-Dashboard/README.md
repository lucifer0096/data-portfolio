# NZ Jobs Toolkit

Automated NZ job hunt toolkit with live SEEK data, ATS scoring, and Streamlit dashboard.

**Repository:** [lucifer0096/nz-job-hunt-toolkit](https://github.com/lucifer0096/nz-job-hunt-toolkit)

This toolkit automates the process of fetching, scoring, and tracking data analyst and BI roles from New Zealand job portals. It consists of:

- **Live SEEK data** fetched and refreshed daily via GitHub Actions
- **ATS-style fit scoring** against your profile (target titles, salary, skills, seniority)
- **Streamlit dashboard** — a merged "Job Market + Applications" tab view
- **Excel tracker** — your personal application ledger with Match/ATS scores and Fit recommendations
- **Daily workflow** — 4× daily automatic runs (every 6 hours, timed for Auckland NZDT)

## Features

- ✅ Fetches jobs from SEEK, Trade Me, LinkedIn, and Govt Jobs portals
- ✅ Rules-based fit scoring (model-free, deterministic, reproducible)
- ✅ Auto-populated tracker Excel with Match Score, ATS Score, and Apply/Consider/Skip recommendations
- ✅ Daily GitHub Actions workflow (4× daily, guaranteed exit 0)
- ✅ Profile-driven scoring (11 target titles, $80–100k NZD, 5 years experience, 17 skills)
- ✅ Dark themed Streamlit dashboard with KPI cards, freshness pill, and horizontal bar charts
- ✅ All four NZ job portals covered (SEEK primary, Trade Me/LinkedIn/Govt via browser adapters)
- ✅ Source tagging on all job data (seek, linkedin, trademe, govt)

## Quick Start

```bash
# Clone the repo
git clone https://github.com/lucifer0096/nz-job-hunt-toolkit.git

# Run daily sync + score + tracker update
python3 scripts/daily_job_hunt.py --limit 5 --min-fit 60

# Launch the Streamlit dashboard
streamlit run app/app.py
```

## Workflow

The GitHub Actions workflow runs **4× daily** at 6-hour intervals (UTC), converted for Auckland NZDT:
- 6:00 PM NZDT, 12:00 AM NZDT, 6:00 AM NZDT, 12:00 PM NZDT

Each run:
1. Syncs job data from all four boards
2. Scores jobs against your profile
3. Updates the tracker Excel
4. Updates `scores.json` with fit/ats/band data
5. Uploads artefact — always exits 0

## Data Sources

- **Primary:** [SEEK NZ](https://www.seek.co.nz) — live API integration
- **Browser-rendered:** Trade Me (JS-gated), LinkedIn (Playwright), Govt Jobs (AJAX)
- **Fallback:** OpenJobData mirror (staleness guard >3 days)

## Profile

Your job preferences are stored in `nz-job-hunt/profile.json`:
- 11 target titles (Data Analyst, Business Intelligence Analyst, etc.)
- Salary: $80–100k NZD
- 5 years experience, senior seniority
- 17 skills (SQL, Python, R, Tableau, Power BI, Excel, Git, etc.)

## License

MIT
│   ├── app.py
│   └── build_info.py
├── data/
│   ├── gold/
│   │   └── analyst_roles.parquet
│   └── silver/
│       └── nz_master.parquet
├── scripts/
│   └── sync_nz_jobs.py
├── .opencode/skills/nz-job-hunt/
│   ├── SKILL.md
│   ├── scripts/          # fetch_jd, score, ats_score, build_docs, tracker
│   └── references/       # NZ market notes, scoring rubric, Ollama/WSL
├── nz-job-hunt/          # personal workspace (git-ignored)
│   ├── profile.example.json
│   └── README.md
├── requirements.txt
└── requirements-jobhunt.txt
```

## Deployment

Deployed on Streamlit Community Cloud:
- Repository: `lucifer0096/data-portfolio`
- Branch: `main`
- App file: `NZ-Jobs-Dashboard/app/app.py`

## Data Refresh

The GitHub Actions workflow (`.github/workflows/sync-nz-jobs.yml`):
1. Runs the sync script.
2. Refreshes the parquet outputs.
3. Updates the app build marker.
4. Verifies that the app can still start correctly.

It can also be triggered manually from the **Actions** tab (`workflow_dispatch`).

## Job-hunt toolkit (optional)

On top of the read-only explorer, `.opencode/skills/nz-job-hunt/` adds a local
job-hunt workflow that reuses this dataset:

- fetch full job ads from each `Application Link`
- score fit 0-100 against your profile (skills, title, seniority, location,
  salary, work rights)
- build an NZ-style CV and cover letter as `.docx`
- run an ATS keyword check on the tailored CV
- track applications in an Excel workbook

It runs as an OpenCode skill and needs no paid model: the scripts are
deterministic, and a model is only used for short narrative. Personal data lives
in `nz-job-hunt/`, which is git-ignored. See
`nz-job-hunt/README.md` and `.opencode/skills/nz-job-hunt/SKILL.md`.

```bash
pip install -r NZ-Jobs-Dashboard/requirements-jobhunt.txt
cp NZ-Jobs-Dashboard/nz-job-hunt/profile.example.json NZ-Jobs-Dashboard/nz-job-hunt/profile.json
```

## Timestamps in the App

- **Data file updated** — modified time of the deployed parquet file.
- **Workflow sync marker** — timestamp written by GitHub Actions after a successful sync.
- **Latest Job Posted** — newest posting date in the dataset (not the workflow runtime).

## How to Run Locally

```bash
pip install -r NZ-Jobs-Dashboard/requirements.txt
streamlit run NZ-Jobs-Dashboard/app/app.py
```

## Future Improvements

- Add role-level trend charts (postings over time by role category).
- Surface salary-band filtering if the source data supports it.

## Source Credit

Job-listing data from [OpenJobData](https://openjobdata.com). See the [documentation](https://openjobdata.com/documentation) for dataset setup details.
