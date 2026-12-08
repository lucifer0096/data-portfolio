"""Shared helpers for the NZ job-hunt scripts: profile loading, text matching,
skill vocabularies, and light JD parsing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# ---------------------------------------------------------------------------
# Vocabularies
# ---------------------------------------------------------------------------

SOFT_SKILLS = [
    "communication", "teamwork", "collaboration", "stakeholder engagement",
    "stakeholder management", "problem solving", "attention to detail",
    "time management", "ownership", "initiative", "leadership",
    "critical thinking", "adaptability", "interpersonal", "presentation",
    "written communication", "verbal communication", "customer service",
]

FIELD_SKILLS = {
    "data": [
        "sql", "python", "excel", "power bi", "tableau", "r", "snowflake",
        "databricks", "dbt", "azure", "aws", "gcp", "etl", "elt",
        "data warehouse", "data modelling", "data modeling", "dax",
        "power query", "git", "airflow", "spark", "kafka", "statistics",
        "machine learning", "pandas", "numpy", "looker", "qlik", "sas",
        "spss", "vba", "alteryx", "power automate", "sharepoint", "jira",
        "agile", "scrum", "data governance", "data quality", "forecasting",
        "a/b testing", "regression", "dashboard", "visualisation",
        "visualization", "reporting", "data analysis", "data cleaning",
        "predictive modelling", "predictive modeling", "bigquery",
        "redshift", "postgresql", "mysql", "sql server", "ssis", "ssrs",
        "power pivot", "google analytics", "streamlit", "plotly",
    ],
    "software": [
        "python", "java", "javascript", "typescript", "react", "node",
        "c#", ".net", "go", "rust", "sql", "docker", "kubernetes", "aws",
        "azure", "gcp", "git", "ci/cd", "rest", "graphql", "api",
        "microservices", "testing", "unit testing", "agile", "scrum",
        "terraform", "linux", "html", "css", "django", "flask", "fastapi",
        "spring", "angular", "vue", "postgresql", "mongodb", "redis",
        "kafka", "rabbitmq", "devops", "security", "oauth",
    ],
    "nursing": [
        "patient assessment", "medication administration", "wound care",
        "infection control", "clinical documentation", "care planning",
        "vital signs", "iv therapy", "catheter", "manual handling",
        "falls prevention", "pressure injury", "restraint", "triage",
        "post-operative", "aged care", "mental health", "palliative",
        "first aid", "cpr", "hcai", "medication safety", "person-centred care",
        "patient education", "discharge planning", "epic", "medchart",
    ],
    "general": [],
}

SENIORITY_ORDER = [
    "intern", "graduate", "junior", "intermediate", "senior",
    "lead", "principal", "manager", "head", "director",
]

# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

def normalize(text: str) -> str:
    text = (text or "").lower().replace("\u2019", "'").replace("\u2013", "-")
    text = text.replace("\u2014", "-").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def term_in(term: str, text: str) -> bool:
    """Whole-word-ish match that also handles phrases and symbols like C#/.NET."""
    term = normalize(term)
    if not term:
        return False
    text = normalize(text)
    # escape, allow flexible whitespace inside multiword terms
    body = re.escape(term).replace(r"\ ", r"\s+")
    # avoid matching inside longer alphanumerics for plain words
    left = r"(?<![a-z0-9])" if term[0].isalnum() else ""
    right = r"(?![a-z0-9])" if term[-1].isalnum() else ""
    return re.search(left + body + right, text) is not None


def unique(seq):
    seen, out = set(), []
    for item in seq:
        key = normalize(item)
        if key and key not in seen:
            seen.add(key)
            out.append(item)
    return out


def detect_seniority(text: str) -> str:
    t = normalize(text)
    for level in reversed(SENIORITY_ORDER):
        if re.search(rf"\b{re.escape(level)}\b", t):
            return level
    return "intermediate"


WORD_NUMS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "fifteen": 15, "twenty": 20,
}


def extract_years(text: str) -> int | None:
    t = normalize(text)
    t = re.sub(
        r"\b(" + "|".join(WORD_NUMS) + r")\b(?=\s*\+?\s*(?:-|to)?\s*(?:\d+\s*)?years?)",
        lambda m: str(WORD_NUMS[m.group(1)]),
        t,
    )
    matches = re.findall(r"(\d{1,2})\s*\+?\s*(?:-|to)?\s*(\d{1,2})?\s*years?", t)
    values = []
    for low, high in matches:
        values.append(int(low))
        if high:
            values.append(int(high))
    return min(values) if values else None


SALARY_RE = re.compile(
    r"(?:nzd|nz\$|\$)?\s*(?P<low>\d{2,3})(?:,(?P<low_k>\d{3}))?(?P<low_k2>k)?"
    r"(?:\s*(?:-|to)\s*(?:nzd|nz\$|\$)?\s*(?P<high>\d{2,3})(?:,(?P<high_k>\d{3}))?(?P<high_k2>k)?)?",
    re.I,
)


def _amount(num: str, thousands: str | None, k: str | None) -> int:
    if thousands:
        return int(num + thousands)
    value = int(num)
    if k or len(num) == 2:
        return value * 1000
    return value


def extract_salary(text: str) -> tuple[int | None, int | None]:
    """Return (low, high) annual NZD values if a plausible salary is found."""
    t = normalize(text)
    if not re.search(r"\b(salary|remuneration|pay|package|per annum|p\.a\.|nzd|rate)\b", t):
        return None, None
    candidates = []
    for m in SALARY_RE.finditer(t):
        low = _amount(m.group("low"), m.group("low_k"), m.group("low_k2"))
        high = None
        if m.group("high"):
            high = _amount(m.group("high"), m.group("high_k"), m.group("high_k2"))
        if 30_000 <= low <= 400_000:
            candidates.append((low, high))
    if not candidates:
        return None, None
    low = min(c[0] for c in candidates)
    highs = [c[1] for c in candidates if c[1]]
    return low, (max(highs) if highs else None)


# ---------------------------------------------------------------------------
# File loading
# ---------------------------------------------------------------------------

def load_profile(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    data.setdefault("skills", [])
    data.setdefault("target_titles", data.get("roles", []))
    data.setdefault("locations", [])
    data.setdefault("never_claim", [])
    data.setdefault("work_rights", "unknown")
    data.setdefault("seniority", "intermediate")
    data.setdefault("ats", {})
    return data


def load_jd(path: str | Path) -> dict:
    path = Path(path)
    if path.suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    text = path.read_text(encoding="utf-8", errors="replace")
    meta = {"title": "", "company": "", "location": "", "salary": "", "url": ""}
    body_lines = []
    for line in text.splitlines():
        m = re.match(r"^(Title|Company|Location|Salary|Employment|URL):\s*(.*)$", line)
        if m and not body_lines:
            meta[m.group(1).lower()] = m.group(2).strip()
        elif line.strip() == "-" * 72:
            continue
        else:
            body_lines.append(line)
    meta["text"] = "\n".join(body_lines).strip()
    return meta


def profile_skills(profile: dict) -> list[str]:
    return unique([str(s) for s in profile.get("skills", []) if str(s).strip()])


def field_for(profile: dict, jd_text: str) -> str:
    field = str(profile.get("ats", {}).get("field", "auto")).lower()
    if field and field != "auto":
        return field if field in FIELD_SKILLS else "general"
    t = normalize(jd_text)
    if any(term_in(k, t) for k in ["registered nurse", "patient", "clinical", "wound", "medication"]):
        return "nursing"
    if any(term_in(k, t) for k in ["developer", "software engineer", "react", "api", "backend", "frontend"]):
        return "software"
    if any(term_in(k, t) for k in ["data", "analyst", "analytics", "bi", "sql", "dashboard"]):
        return "data"
    return "general"


def jd_skill_terms(profile: dict, jd_text: str) -> list[str]:
    """Skills the ad appears to demand: profile skills + field vocabulary found in the ad."""
    terms = []
    for skill in profile_skills(profile):
        if term_in(skill, jd_text):
            terms.append(skill)
    field = field_for(profile, jd_text)
    for skill in FIELD_SKILLS.get(field, []):
        if term_in(skill, jd_text):
            terms.append(skill)
    extra = profile.get("ats", {}).get("hard_skills", [])
    if isinstance(extra, dict):
        extra = list(extra.keys())
    for skill in extra:
        if term_in(skill, jd_text):
            terms.append(skill)
    ignore = {normalize(x) for x in profile.get("ats", {}).get("ignore_keywords", [])}
    return [t for t in unique(terms) if normalize(t) not in ignore]


def required_section(jd_text: str) -> str:
    """Text before a 'nice to have' / 'desirable' marker counts as required."""
    t = jd_text
    m = re.search(
        r"\b(nice to have|desirable|desired|bonus|advantageous|preferred)\b",
        t, re.I,
    )
    return t[: m.start()] if m else t


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if p.strip()]
