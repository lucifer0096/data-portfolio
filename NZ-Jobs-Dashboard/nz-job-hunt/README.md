# NZ Job Hunt workspace

This folder holds **your** personal job-hunt data. It is git-ignored on purpose.

```
nz-job-hunt/
├── profile.json          # copy of profile.example.json, filled in
├── jds/                  # fetched job descriptions (.json + .txt)
├── scores.json           # fit scores from score.py
├── out/                  # generated CVs and cover letters (.docx)
└── applications.xlsx     # tracker
```

## First run

```bash
cp profile.example.json profile.json
# edit profile.json with your real details

# fetch ads from the dashboard's gold parquet
python ../.opencode/skills/nz-job-hunt/scripts/fetch_jd.py \
  --from-csv ../data/gold/analyst_roles.parquet \
  --url-col "Application Link" --limit 25 --out-dir jds

# score them
python ../.opencode/skills/nz-job-hunt/scripts/score.py \
  --profile profile.json --jd jds --out scores.json --min 55

# shortlist
python ../.opencode/skills/nz-job-hunt/scripts/tracker.py \
  --workspace . import-scores scores.json --min 60

# build documents for one role
python ../.opencode/skills/nz-job-hunt/scripts/build_docs.py \
  --profile profile.json --jd jds/<job>.txt --score scores.json \
  --type both --out out --prefix Acme_DataAnalyst

# check the CV
python ../.opencode/skills/nz-job-hunt/scripts/ats_score.py \
  --resume out/Acme_DataAnalyst_CV.docx --jd jds/<job>.txt \
  --title "Data Analyst" --profile profile.json
```

In OpenCode, just ask: *"find me NZ data analyst jobs and tailor my CV"* and the
`nz-job-hunt` skill will walk through these steps.

## Privacy

`profile.json`, `jds/`, `out/`, `scores.json` and `applications.xlsx` contain
personal data. Keep this folder out of any public repository.
