"""Rules-based fit score for a job ad against your profile.

This is deliberately model-free: it runs offline, instantly, and gives the same
answer every time. The agent can add a short narrative on top, but the number
itself is reproducible.

    python score.py --profile ../profile.json --jd ../jds/role.txt
    python score.py --profile ../profile.json --jd ../jds --out scores.json

Score (0-100):
    skills 40 | title 15 | seniority 15 | location 15 | salary 10 | rights 5
Eligibility failures cap the score at 45 and are reported as a gate, not hidden.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from common import (
    detect_seniority,
    extract_salary,
    extract_years,
    jd_skill_terms,
    load_jd,
    load_profile,
    normalize,
    profile_skills,
    required_section,
    term_in,
    unique,
)

WEIGHTS = {"skills": 40, "title": 15, "seniority": 15, "location": 15, "salary": 10, "rights": 5}

LOCATION_ALIASES = {
    "auckland": ["auckland", "tamaki makaurau"],
    "wellington": ["wellington", "porirua", "lower hutt", "upper hutt"],
    "christchurch": ["christchurch", "canterbury", "otautahi"],
    "hamilton": ["hamilton", "waikato"],
    "tauranga": ["tauranga", "mount maunganui", "bay of plenty"],
    "dunedin": ["dunedin", "otago"],
    "palmerston north": ["palmerston north", "manawatu"],
    "napier": ["napier", "hastings", "hawke's bay", "hawkes bay"],
    "nelson": ["nelson", "tasman"],
    "queenstown": ["queenstown", "lakes district", "central otago"],
}

ELIGIBILITY_MARKERS = [
    ("citizen_or_resident", r"nz citizen|new zealand citizen|permanent resident|nz resident|right to work in new zealand|legally entitled to work in new zealand"),
    ("no_sponsorship", r"no (visa )?sponsorship|unable to sponsor|cannot sponsor|sponsorship is not available"),
    ("must_have_visa", r"valid (work )?visa|open work visa|work rights"),
]


def _profile_text(profile: dict) -> str:
    chunks = list(profile_skills(profile))
    chunks.append(profile.get("summary", ""))
    for exp in profile.get("experience", []):
        chunks.extend(str(b) for b in exp.get("bullets", []))
        chunks.append(str(exp.get("title", "")))
    for proj in profile.get("projects", []):
        chunks.append(str(proj.get("description", "")))
        chunks.extend(str(t) for t in proj.get("tech", []))
    return "\n".join(chunks)


def _title_match(jd_title: str, targets: list[str]) -> tuple[float, list[str]]:
    if not jd_title or not targets:
        return 0.5, []
    jd = normalize(jd_title)
    hits = [t for t in targets if term_in(t, jd)]
    if hits:
        return 1.0, hits
    # partial: share meaningful tokens
    stop = {"the", "and", "of", "a", "an", "for", "in", "with", "senior", "junior", "lead"}
    jd_tokens = {w for w in jd.replace("-", " ").split() if len(w) > 2 and w not in stop}
    best = 0.0
    for t in targets:
        t_tokens = {w for w in normalize(t).replace("-", " ").split() if len(w) > 2 and w not in stop}
        if jd_tokens and t_tokens:
            best = max(best, len(jd_tokens & t_tokens) / len(jd_tokens | t_tokens))
    return (0.6 if best >= 0.4 else 0.0), []


def _seniority_score(jd_level: str, profile_level: str) -> float:
    from common import SENIORITY_ORDER
    try:
        jd_i = SENIORITY_ORDER.index(jd_level)
        pr_i = SENIORITY_ORDER.index(profile_level)
    except ValueError:
        return 0.5
    gap = abs(jd_i - pr_i)
    return {0: 1.0, 1: 0.7, 2: 0.35}.get(gap, 0.1)


def _location_score(profile: dict, jd_text: str, jd_location: str) -> float:
    text = normalize(f"{jd_location} {jd_text}")
    prefs = [normalize(x) for x in profile.get("locations", [])]
    work_modes = [normalize(x) for x in profile.get("work_modes", [])]

    for pref in prefs:
        if pref in {"remote", "anywhere"}:
            continue
        aliases = LOCATION_ALIASES.get(pref, [pref])
        if any(term_in(a, text) for a in aliases):
            return 1.0

    is_remote = any(term_in(x, text) for x in ["remote", "work from home", "wfh", "anywhere in nz"])
    if is_remote:
        return 1.0 if ("remote" in work_modes or not work_modes) else 0.6

    if any(term_in(x, text) for x in ["hybrid"]):
        return 0.8 if ("hybrid" in work_modes or not work_modes) else 0.6

    if not jd_location and not prefs:
        return 0.5
    return 0.3


def _salary_score(profile: dict, jd_text: str) -> tuple[float, dict]:
    low, high = extract_salary(jd_text)
    target = profile.get("salary_min")
    info = {"jd_low": low, "jd_high": high, "target": target}
    if not target:
        return 0.5, info
    if low is None:
        return 0.5, info
    if low >= target:
        return 1.0, info
    if high and high >= target:
        return 0.6, info
    return 0.0, info


def _eligibility(profile: dict, jd_text: str) -> dict:
    t = normalize(jd_text)
    rights = normalize(str(profile.get("work_rights", "unknown")))
    found = [(name, re.search(pattern, t)) for name, pattern in ELIGIBILITY_MARKERS]
    active = [name for name, m in found if m]
    reasons = []

    needs_sponsorship = rights in {"needs_sponsorship", "student_visa", "unknown"}
    if "no_sponsorship" in active:
        reasons.append("Ad says no visa sponsorship")
        if needs_sponsorship:
            return {"status": "fail", "reasons": reasons}
    if "citizen_or_resident" in active:
        reasons.append("Ad asks for NZ citizen/resident or existing right to work")
        if rights in {"citizen", "resident", "open_work_visa"}:
            return {"status": "pass", "reasons": reasons}
        if needs_sponsorship:
            return {"status": "fail", "reasons": reasons}
    if "must_have_visa" in active and rights in {"citizen", "resident", "open_work_visa"}:
        return {"status": "pass", "reasons": reasons}
    if active:
        return {"status": "check", "reasons": reasons}
    return {"status": "unknown", "reasons": []}


def score_job(profile: dict, jd: dict) -> dict:
    jd_text = jd.get("text", "")
    jd_title = jd.get("title", "") or ""
    profile_text = _profile_text(profile)

    demanded = jd_skill_terms(profile, jd_text)
    required_text = required_section(jd_text)
    matched = [s for s in demanded if term_in(s, profile_text)]
    missing = [s for s in demanded if s not in matched]
    required_missing = [s for s in missing if term_in(s, required_text)]
    coverage = len(matched) / len(demanded) if demanded else 0.5

    title_ratio, title_hits = _title_match(jd_title, profile.get("target_titles", []))
    jd_level = detect_seniority(jd_title or jd_text)
    seniority_ratio = _seniority_score(jd_level, str(profile.get("seniority", "intermediate")))
    location_ratio = _location_score(profile, jd_text, jd.get("location", ""))
    salary_ratio, salary_info = _salary_score(profile, f"{jd.get('salary','')} {jd_text}")
    eligibility = _eligibility(profile, jd_text)
    rights_ratio = {"pass": 1.0, "unknown": 0.6, "check": 0.5, "fail": 0.0}[eligibility["status"]]

    components = {
        "skills": round(WEIGHTS["skills"] * coverage, 1),
        "title": round(WEIGHTS["title"] * title_ratio, 1),
        "seniority": round(WEIGHTS["seniority"] * seniority_ratio, 1),
        "location": round(WEIGHTS["location"] * location_ratio, 1),
        "salary": round(WEIGHTS["salary"] * salary_ratio, 1),
        "rights": round(WEIGHTS["rights"] * rights_ratio, 1),
    }
    total = round(sum(components.values()), 1)
    if eligibility["status"] == "fail":
        total = min(total, 45.0)

    band = "strong" if total >= 75 else "possible" if total >= 60 else "skip"

    flags = []
    if eligibility["status"] == "fail":
        flags.append("eligibility: " + "; ".join(eligibility["reasons"]))
    if required_missing:
        flags.append(f"{len(required_missing)} required skill(s) missing")
    if salary_ratio == 0.0:
        flags.append("advertised salary below your target")
    if seniority_ratio <= 0.35:
        flags.append(f"seniority mismatch (ad: {jd_level}, you: {profile.get('seniority')})")
    if location_ratio <= 0.3:
        flags.append("location/work-mode mismatch")
    years = extract_years(jd_text)
    if years and profile.get("years_experience") is not None:
        if int(profile["years_experience"]) + 1 < years:
            flags.append(f"ad asks ~{years} years; you list {profile['years_experience']}")

    return {
        "jd": jd.get("url") or jd.get("file", ""),
        "title": jd_title,
        "company": jd.get("company", ""),
        "fit_score": total,
        "band": band,
        "components": components,
        "matched_skills": matched,
        "missing_skills": missing,
        "required_missing": required_missing,
        "eligibility": eligibility,
        "salary": salary_info,
        "seniority": {"ad": jd_level, "you": profile.get("seniority")},
        "flags": flags,
        "summary": _summary(total, band, matched, missing, eligibility),
    }


def _summary(total, band, matched, missing, eligibility) -> str:
    bits = [f"{total}/100 ({band})."]
    if matched:
        bits.append("Strong on: " + ", ".join(matched[:6]) + ".")
    if missing:
        bits.append("Gaps: " + ", ".join(missing[:6]) + ".")
    if eligibility["status"] == "fail":
        bits.append("Eligibility risk: " + "; ".join(eligibility["reasons"]) + ".")
    return " ".join(bits)


def iter_jds(path: Path):
    if path.is_dir():
        for p in sorted(path.iterdir()):
            if p.suffix in {".json", ".txt"}:
                jd = load_jd(p)
                jd.setdefault("file", str(p))
                yield jd
    else:
        jd = load_jd(path)
        jd.setdefault("file", str(path))
        yield jd


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Score job ads against your profile.")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--jd", required=True, help="a .json/.txt file or a directory")
    ap.add_argument("--out", help="write results to this JSON file")
    ap.add_argument("--min", type=float, default=0, help="only print jobs at or above this score")
    args = ap.parse_args(argv)

    profile = load_profile(args.profile)
    results = []
    for jd in iter_jds(Path(args.jd)):
        result = score_job(profile, jd)
        results.append(result)
        if result["fit_score"] >= args.min:
            print(f"\n{result['fit_score']:>5.1f}  {result['band']:<8}  {result['title'] or '(untitled)'}")
            if result["company"]:
                print(f"        {result['company']}")
            print(f"        {result['summary']}")
            if result["flags"]:
                print("        flags: " + "; ".join(result["flags"]))

    results.sort(key=lambda r: r["fit_score"], reverse=True)
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"\nWrote {len(results)} result(s) to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
