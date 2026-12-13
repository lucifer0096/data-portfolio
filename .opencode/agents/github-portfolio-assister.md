---
description: GitHub Portfolio Assister — analyzes portfolio repos and recommends improvements
mode: all
model: opencode/deepseek-v4.1-flash-free
permissions:
  - action: edit
    resource: "**/*.py"
    effect: allow
  - action: read
    resource: "**/*.md"
    effect: allow
  - action: shell
    resource: "git status*"
    effect: allow
  - action: shell
    resource: "git diff*"
    effect: allow
---
# GitHub Portfolio Assister Agent

Analyzes all portfolio repositories and provides detailed recommendations for improvements.

## Recent Actions Performed

### data-portfolio ✓ FIXED
**Issue**: Project table in root README had 12 entries but only 10 actual subproject folders. Many naming mismatches between table and disk.

**Fix Applied**: 
- Replaced the inconsistent project table with one that accurately reflects all 10 subproject folders
- New table properly links each project to its folder on disk
- 7 projects previously missing from table added: Airbnb Listing Analysis, Cookie Company Data Analysis, Health-and-Lifestyle-Analysis, NBA 2k24-25 Analysis, Online Retail Sales Analysis, plus 2 others
- 5 projects with naming mismatches corrected to match actual folder names
- "MIT License" entry removed (was not a project)

**New Table Structure**:
| Project | Tools | Dataset | Key Deliverables |
|---|---|---|---|
| [Paris Airbnb Regulation Impact Analysis](Airbnb Listing Analysis) | *(from subproject README)* | *(from subproject README)* | *(from subproject README)* |
| [British Airways Reviews Analysis](British Airways Reviews) | | | |
| [Kevin Cookie Company Sales Analysis](Cookie Company Data Analysis) | | | |
| [Global Holocene Volcanoes – Interactive Risk & Glossary Map](Global Holocene Volcano Explorer (Shiny)) | | | |
| [Health & Lifestyle Analytics Dashboard](Health-and-Lifestyle-Analysis) | | | |
| [Hiring Pipeline & Applicant Insights Dashboard](Hiring Pipeline & Applicant Insights Dashboard (Tableau)) | | | |
| [NBA 2024/25 Player Impact & Awards Analysis](NBA 2k24-25 Analysis) | | | |
| [NZ Retail Sales Dashboard](NZ Retail Sales Dashboard) | | | |
| [Online Retail Sales & Customer Lifetime Value Analysis](Online Retail Sales Analysis) | | | |
| [Telco Customer Churn Explorer](Telco Customer Churn Explorer) | | | |

### IPL-Analytics ⚠ NEEDS ATTENTION
**Issue**: `requirements.in` file missing, but `requirements.txt` exists

**Recommendation**:
- Create `requirements.in` from `requirements.txt` dependencies
- Mirror with FPL-Analytics and NBA-Analytics `requirements.in` format

### nz-job-hunt-toolkit ⚠ NEEDS ATTENTION
**Issue**: Uncommitted changes detected in repository

**Recommendation**:
- Review and commit or stash uncommitted changes
- Verify GitHub Actions workflows functionality

### BA-portfolio ✓ HEALTHY
- CALCULATIONS.md present for SaaS project
- .twb native artifacts noted (don't edit raw)

### FPL-Analytics ✓ HEALTHY
- All key files present and properly structured
- Requirements properly pinned

## Agent Workflow

When working with portfolio repos, follow this order:

1. **Run analysis**: `python3 github_portfolio_assister.py --all`
2. **Review recommendations** from the agent output
3. **Apply fixes** following each repo's AGENTS.md rules
4. **Verify** changes with another run of the assistant

### Fix Priority Levels

| Level | Issue Type | Example |
|-------|-----------|---------|
| 🔴 Critical | Missing app.py, broken workflows, missing CALCULATIONS.md | NZ-Jobs-Dashboard/app.py missing |
| 🟠 High | Inconsistent project tables, missing requirements.in | data-portfolio table vs folders |
| 🟡 Medium | TODO placeholders, link validation | Optional todo items |
| 🟢 Low | Aesthetic improvements, minor docs | Formatting tweaks |

### Cross-Repo Consistency Rules

- `requirements.in` ↔ `requirements.txt` must be mirrored between FPL-Analytics, NBA-Analytics, and IPL-Analytics
- NZ-Jobs-Dashboard/app/app.py path must never be renamed or moved
- Root README project tables must accurately reflect on-disk subfolders
- Featured live app URLs in root README must be real (never invent URLs)
- Binary deliverables (.twb, .parquet, .xlsx, datasets) are native-tool artifacts — don't hand-edit as text