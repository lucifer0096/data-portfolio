"""ATS-style keyword score for a CV against a job ad.

Mirrors what recruiter systems do: turn the CV into text and measure keyword
coverage against the ad, then check basic parsing hygiene. It is an estimate,
not any employer's real score.

    python ats_score.py --resume ../out/CV.docx --jd ../jds/role.txt \
        --title "Data Analyst" --profile ../profile.json
    python ats_score.py --resume CV.docx --jd role.txt --title "Data Analyst" --json
    python ats_score.py --resume CV.docx --jd role.txt --title "Data Analyst" --json --out ats_result.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

from common import (
    SOFT_SKILLS,
    extract_years,
    field_for,
    jd_skill_terms,
    load_jd,
    load_profile,
    normalize,
    profile_skills,
    required_section,
    term_in,
)
from docx_writer import docx_to_text

HEADINGS = ["summary", "profile", "experience", "employment", "education",
            "skills", "projects", "certification", "referee"]

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+?64|0)\s?\d{1,2}[\s-]?\d{3,4}[\s-]?\d{3,4}")
DATE_RE = re.compile(r"\b(?:19|20)\d{2}\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", re.I)


def read_resume(path: Path) -> tuple[str, dict]:
    meta = {"tables": False, "images": False}
    if path.suffix.lower() == ".docx":
        text = docx_to_text(str(path))
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
        meta["tables"] = "<w:tbl" in xml
        meta["images"] = "<w:drawing" in xml or "<w:pict" in xml
        return text, meta
    return path.read_text(encoding="utf-8", errors="replace"), meta


def _title_hit(title: str, text: str) -> bool:
    if not title:
        return False
    t = normalize(title)
    text_n = normalize(text)
    if t in text_n:
        return True
    tokens = [w for w in t.replace("-", " ").split() if len(w) > 2]
    return bool(tokens) and all(re.search(rf"\b{re.escape(w)}\b", text_n) for w in tokens)


def ats_score(resume_text: str, jd_text: str, title: str, profile: dict | None = None) -> dict:
    profile = profile or {}
    field = field_for(profile, jd_text) if profile else "general"
    demanded = jd_skill_terms(profile, jd_text) if profile else []
    if not demanded:
        # fall back to the field vocabulary detected from the ad
        from common import FIELD_SKILLS
        demanded = [s for s in FIELD_SKILLS.get(field, []) if term_in(s, jd_text)]

    required = required_section(jd_text)
    never = {normalize(x) for x in profile.get("never_claim", [])}

    total_weight = 0.0
    got_weight = 0.0
    matched, missing, honest_gaps = [], [], []
    for skill in demanded:
        weight = 2.0 if term_in(skill, required) else 1.0
        total_weight += weight
        if term_in(skill, resume_text):
            got_weight += weight
            matched.append(skill)
        elif normalize(skill) in never:
            honest_gaps.append(skill)
        else:
            missing.append(skill)

    hard = 60 * (got_weight / total_weight) if total_weight else 0.0

    # job title (10)
    title_pts = 10.0 if _title_hit(title, resume_text) else 0.0

    # soft skills (10): no soft-skill asks in the ad means no penalty in this model
    soft_in_jd = [s for s in SOFT_SKILLS if term_in(s, jd_text)]
    soft_hit = [s for s in soft_in_jd if term_in(s, resume_text)]
    soft = 10 * (len(soft_hit) / len(soft_in_jd)) if soft_in_jd else 10.0

    # experience (10): required years must sit inside the recognition window
    jd_years = extract_years(jd_text)
    years_ok = jd_years is None or jd_years <= 10
    exp = 10.0 if years_ok else 5.0

    # format (10)
    issues = []
    fmt = 10.0
    if not EMAIL_RE.search(resume_text):
        fmt -= 2; issues.append("no email address")
    if not PHONE_RE.search(resume_text):
        fmt -= 2; issues.append("no phone number")
    low = normalize(resume_text)
    missing_headings = [h for h in ("experience", "education", "skills") if h not in low]
    if missing_headings:
        fmt -= 2; issues.append("missing headings: " + ", ".join(missing_headings))
    if not DATE_RE.search(resume_text):
        fmt -= 2; issues.append("no dates")
    fmt = max(0.0, fmt)

    # core skills (profile overrides, else the field's default core list) missing from the resume
    core_map: dict[str, str] = {}
    for k in (profile.get("ats") or {}).get("core_skills") or []:
        key = normalize(str(k))
        if key:
            core_map[key] = str(k)
    core_missing = [k for k, p in core_map.items() if p and not term_in(p, resume_text)]

    total = round(hard + title_pts + soft + exp + fmt, 1)
    band = "strong" if total >= 75 else "possible" if total >= 60 else "weak"

    return {
        "ats_score": total,
        "band": band,
        "field": field,
        "components": {
            "hard_skills": round(hard, 1),
            "job_title": round(title_pts, 1),
            "soft_skills": round(soft, 1),
            "experience": round(exp, 1),
            "format": round(fmt, 1),
        },
        "matched": matched,
        "missing_can_add": missing,
        "honest_gaps": honest_gaps,
        "soft_skills_missing": [s for s in soft_in_jd if s not in soft_hit],
        "format_issues": issues,
        "exact_title": _title_hit(title, resume_text),
        "jd_years": jd_years,
        "cv_years": extract_years(resume_text),
        "ad_keywords": list(demanded),
        "core_missing": core_missing,
        "required": required,
        "hard_weight_total": total_weight,
    }


def print_report(r: dict) -> None:
    c = r["components"]
    print(f"ATS score: {r['ats_score']:.0f}/100  (field: {r['field']}, band: {r['band']})")
    print(f"  hard skills (60)   {c['hard_skills']:.1f}")
    print(f"  job title (10)     {c['job_title']:.1f}")
    print(f"  soft skills (10)   {c['soft_skills']:.1f}")
    print(f"  experience (10)    {c['experience']:.1f}")
    print(f"  format (10)        {c['format']:.1f}")
    print("Matched: " + (", ".join(r["matched"]) or "-"))
    print("Missing, can add if true: " + (", ".join(r["missing_can_add"]) or "-"))
    print("Missing, honest gap (never claim): " + (", ".join(r["honest_gaps"]) or "-"))
    print("Soft skills missing: " + (", ".join(r["soft_skills_missing"]) or "-"))
    print("Format issues: " + (", ".join(r["format_issues"]) or "none"))
    print("Exact job title in resume: " + ("yes" if r["exact_title"] else "no"))
    print("Keywords taken from the ad: " + (", ".join(r.get("ad_keywords") or []) or "-"))
    print(f"Core {r['field']} skills missing: " + (", ".join(r.get("core_missing") or []) or "none"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ATS keyword score for a CV against a job ad.")
    ap.add_argument("--resume", required=True, help=".docx, .txt or .md CV")
    ap.add_argument("--jd", required=True, help="job ad .json or .txt")
    ap.add_argument("--title", default="", help="exact job title from the ad")
    ap.add_argument("--profile", help="profile.json (enables never_claim and skill lists)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a report")
    ap.add_argument("--out", help="write the result JSON to this file")
    args = ap.parse_args(argv)

    profile = load_profile(args.profile) if args.profile else {}
    jd = load_jd(args.jd)
    jd_text = jd.get("text", "")
    title = args.title or jd.get("title", "")

    resume_text, _ = read_resume(Path(args.resume))
    result = ats_score(resume_text, jd_text, title, profile)
    result["resume"] = str(args.resume)
    result["jd"] = str(jd.get("url") or "") or str(args.jd)

    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_report(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
