"""Shared search keywords and title rules for the NZ job sync.

One list feeds every board (SEEK, Trade Me, LinkedIn, NZ Government) so the
same roles are searched everywhere, and one set of title rules decides what
lands in the gold "analyst roles" sheet.

The scope targets the three families that match the profile:
  * data, analytics, BI and reporting
  * business analysis and systems analysis
  * application specialist, application support and implementation consulting
"""

from __future__ import annotations

import re

# ----- keyword lists sent to each job board --------------------------------

SEARCH_KEYWORDS = [
    # core data + analytics
    "data analyst",
    "business intelligence analyst",
    "reporting analyst",
    "analytics analyst",
    "data insights analyst",
    "data specialist",
    "data engineer",
    "analytics engineer",
    "data scientist",
    "bi developer",
    "power bi developer",
    "reporting developer",
    # business analysis and systems
    "business analyst",
    "technical business analyst",
    "business systems analyst",
    "systems analyst",
    "process analyst",
    "functional consultant",
    # application specialist / IT consulting / implementation
    "application specialist",
    "application support analyst",
    "application analyst",
    "implementation consultant",
    "implementation specialist",
]

# ----- exclude titles ------------------------------------------------------

EXCLUDE_TITLE_PATTERNS = [
    r"\btest analyst\b",
    r"\btest lead\b",
    r"\btest engineer\b",
    r"\bqa\b",
    r"\bquality assurance\b",
    r"\bpayroll\b",
    r"\bmortgage\b",
    r"\bcredit analyst\b",
    r"\bfinance analyst\b",
    r"\bfinancial analyst\b",
    r"\baccountant\b",
    r"\bactuarial\b",
    r"\bunderwriter\b",
    r"\bnurse\b",
    r"\blaboratory\b",
    r"\bdata entry\b",
    r"\bcustomer service\b",
    r"\breceptionist\b",
    r"\breferral specialist\b",
]

EXCLUDE_RE = re.compile("|".join(EXCLUDE_TITLE_PATTERNS), re.IGNORECASE)

# ----- job group labels (checked in order; most specific wins) -------------

JOB_GROUP_PATTERNS = [
    # application family
    ("Application Support", r"application support|application specialist|applications? analyst|app support"),
    ("Implementation", r"implementation (consultant|specialist|analyst)|implementation consultant|implementation specialist"),
    # business analysis family
    ("Business Analysis", r"business analyst|business analysis|technical business analyst|functional consultant|process analyst"),
    ("Systems Analysis", r"systems? analyst|business systems analyst"),
    # intelligence families
    ("Business Intelligence", r"business intelligence|\bbi\b"),
    ("Data Engineering", r"data engineer|analytics engineer|\betl\b|data pipeline|data architect"),
    ("Data Science", r"data scien|machine learning|ml engineer"),
    ("Analytics", r"analytics?"),
    # reporting families
    ("Reporting", r"reporting"),
    ("Insights", r"insights?"),
    ("Pricing", r"\bpricing\b"),
    ("Forecasting", r"forecast(ing)?"),
    # catch-all: true analyst
    ("Analyst", r"\banalyst\b"),
]

# ----- helpers -------------------------------------------------------------


def classify_job_group(title: str) -> str:
    """Return the Job Group label for a title, or empty string when off-target."""
    text = str(title or "").strip().lower()
    if not text or EXCLUDE_RE.search(text):
        return ""
    for label, pattern in JOB_GROUP_PATTERNS:
        if re.search(pattern, text):
            return label
    return ""


def is_relevant_title(title: str) -> bool:
    return bool(classify_job_group(title))
