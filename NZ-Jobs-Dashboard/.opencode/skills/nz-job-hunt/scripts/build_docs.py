"""Build an NZ-style CV and cover letter as .docx from profile.json.

No third-party packages: documents are written by docx_writer.py.

    python build_docs.py --profile ../profile.json --type both \
        --jd ../jds/role.txt --score scores.json --out ../out

Design choices that matter for NZ and for ATS parsers:
  * no photo, no date of birth, no marital status
  * 2-3 pages, plain headings, no tables or text boxes
  * an explicit right-to-work line
  * a referee section (or "available on request")
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from common import load_jd, load_profile, normalize
from docx_writer import Docx, GREY, NAVY

RIGHTS_LABELS = {
    "citizen": "New Zealand citizen",
    "resident": "New Zealand permanent resident",
    "open_work_visa": "Open work visa - no sponsorship required",
    "needs_sponsorship": "Requires visa sponsorship",
    "student_visa": "Student visa - work rights apply",
}


def _contact_line(p: dict) -> str:
    bits = [p.get("email", ""), p.get("phone", ""), p.get("location", "")]
    if p.get("linkedin"):
        bits.append(str(p["linkedin"]).replace("https://", ""))
    if p.get("portfolio"):
        bits.append(str(p["portfolio"]).replace("https://", ""))
    return "  |  ".join(b for b in bits if b)


def _rights_line(p: dict) -> str:
    if p.get("work_rights_line"):
        return p["work_rights_line"]
    return RIGHTS_LABELS.get(str(p.get("work_rights", "")).lower(), "")


def _variant_profile(profile: dict, variant: str | None) -> dict:
    if not variant:
        return profile
    overrides = (profile.get("variants") or {}).get(variant, {})
    merged = dict(profile)
    merged.update(overrides)
    return merged


def _skill_rows(skills: list[str], per_row: int = 6) -> list[str]:
    skills = [s for s in skills if str(s).strip()]
    return [", ".join(skills[i:i + per_row]) for i in range(0, len(skills), per_row)]


def build_resume(profile: dict, variant: str | None = None, score: dict | None = None) -> Docx:
    p = _variant_profile(profile, variant)
    doc = Docx(title=f"{p.get('name','CV')} - CV", author=p.get("name", ""))

    doc.name(p.get("name", ""))
    if p.get("headline"):
        doc.tagline(p["headline"])
    contact = _contact_line(p)
    if contact:
        doc.paragraph(contact, size=19, color=GREY, align="center", space_after=20)
    rights = _rights_line(p)
    if rights:
        doc.paragraph(rights, size=18, color=GREY, align="center", space_after=60)

    summary = p.get("summary", "")
    if summary:
        doc.heading("Professional Summary")
        doc.paragraph(summary)

    skills = list(p.get("skills", []))
    if skills:
        doc.heading("Key Skills")
        for row in _skill_rows(skills):
            doc.bullet(row)

    experience = p.get("experience", [])
    if experience:
        doc.heading("Professional Experience")
        for job in experience:
            header = job.get("title", "")
            if job.get("company"):
                header += f" - {job['company']}"
            doc.runs(
                [(header, {"bold": True, "size": 21}),
                 (f"   {job.get('start','')} - {job.get('end','')}", {"size": 18, "color": GREY})],
                space_before=80, space_after=20,
            )
            meta = ", ".join(x for x in [job.get("location", ""), job.get("work_mode", "")] if x)
            if meta:
                doc.paragraph(meta, size=18, color=GREY, italic=True, space_after=30)
            for bullet in job.get("bullets", []):
                doc.bullet(str(bullet))

    projects = p.get("projects", [])
    if projects:
        doc.heading("Projects")
        for proj in projects:
            title = proj.get("name", "")
            tech = ", ".join(proj.get("tech", []))
            doc.runs(
                [(title, {"bold": True}),
                 (f"  ({tech})" if tech else "", {"size": 18, "color": GREY})],
                space_before=60, space_after=20,
            )
            if proj.get("description"):
                doc.paragraph(proj["description"], space_after=30)
            for bullet in proj.get("bullets", []):
                doc.bullet(str(bullet))

    education = p.get("education", [])
    if education:
        doc.heading("Education")
        for ed in education:
            doc.runs(
                [(ed.get("qualification", ""), {"bold": True}),
                 (f"  -  {ed.get('institution','')}" if ed.get("institution") else "", {}),
                 (f"   {ed.get('year','')}", {"size": 18, "color": GREY})],
                space_after=20,
            )
            if ed.get("details"):
                doc.paragraph(ed["details"], size=19, space_after=40)

    certs = p.get("certifications", [])
    if certs:
        doc.heading("Certifications")
        for cert in certs:
            doc.bullet(str(cert))

    doc.heading("Referees")
    doc.paragraph(p.get("referees", "Available on request"))
    return doc


def _gap_sentence(score: dict | None) -> str:
    if not score:
        return ""
    gaps = score.get("required_missing") or score.get("honest_gaps") or []
    if not gaps:
        return ""
    gaps = [g for g in gaps if g][:3]
    if not gaps:
        return ""
    return (
        "I am also actively building experience with "
        + ", ".join(gaps)
        + ", and I would welcome the chance to develop that further in this role."
    )


def build_cover_letter(profile: dict, jd: dict, score: dict | None = None,
                       variant: str | None = None) -> Docx:
    p = _variant_profile(profile, variant)
    doc = Docx(title=f"{p.get('name','Cover Letter')} - Cover Letter", author=p.get("name", ""))

    doc.name(p.get("name", ""))
    contact = _contact_line(p)
    if contact:
        doc.paragraph(contact, size=19, color=GREY, align="center", space_after=20)
    rights = _rights_line(p)
    if rights:
        doc.paragraph(rights, size=18, color=GREY, align="center", space_after=60)

    doc.paragraph(date.today().strftime("%d %B %Y"), space_before=120)

    company = jd.get("company", "")
    doc.paragraph("Hiring Manager" + (f"\n{company}" if company else ""), space_before=80)

    role = jd.get("title", "") or "the advertised role"
    doc.runs([("Re: ", {"bold": True}), (role, {"bold": True})], space_before=120, space_after=120)

    matched = (score or {}).get("matched_skills", [])[:5]
    summary = p.get("summary", "").strip()
    intro = f"I am writing to apply for the {role} role"
    if company:
        intro += f" at {company}"
    intro += "."
    doc.paragraph(intro)

    doc.paragraph(summary or (
        f"I am a {p.get('headline', 'professional')} based in {p.get('location', 'New Zealand')} "
        "with a track record of delivering practical, measurable results."
    ))

    if matched:
        doc.paragraph(
            "The role calls for " + ", ".join(matched) + ", which map directly to my recent work. "
            "I focus on clear outcomes, careful analysis, and communication that non-technical "
            "stakeholders can act on."
        )
    else:
        doc.paragraph(
            "My background aligns closely with the responsibilities in the ad, and I work best where "
            "analysis has to turn into a decision someone can use."
        )

    gap = _gap_sentence(score)
    if gap:
        doc.paragraph(gap)

    doc.paragraph(
        "I would welcome the opportunity to discuss how I can contribute to your team. "
        "Thank you for your time and consideration."
    )

    doc.paragraph("Yours sincerely,", space_before=160, space_after=200)
    doc.paragraph(p.get("name", ""), bold=True)
    return doc


def safe_name(value: str) -> str:
    keep = [c if (c.isalnum() or c in " -_") else "_" for c in value]
    return "".join(keep).strip().replace(" ", "_") or "document"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build NZ-style CV and cover letter .docx files.")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--type", choices=["resume", "cover", "both"], default="both")
    ap.add_argument("--jd", help="job ad .json/.txt (needed for a cover letter)")
    ap.add_argument("--score", help="score JSON from score.py (tailors the letter)")
    ap.add_argument("--variant", help="variant key from profile.variants")
    ap.add_argument("--out", default="out", help="output directory")
    ap.add_argument("--prefix", default="", help="filename prefix, e.g. Acme_DataAnalyst")
    args = ap.parse_args(argv)

    profile = load_profile(args.profile)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    score = None
    if args.score:
        score = json.loads(Path(args.score).read_text(encoding="utf-8"))
        if isinstance(score, list):
            score = score[0] if score else None

    base = args.prefix or safe_name(profile.get("name", "CV"))
    written = []

    if args.type in {"resume", "both"}:
        path = out_dir / f"{base}_CV.docx"
        build_resume(profile, args.variant, score).save(str(path))
        written.append(path)

    if args.type in {"cover", "both"}:
        if not args.jd:
            ap.error("--jd is required when building a cover letter")
        jd = load_jd(args.jd)
        path = out_dir / f"{base}_CoverLetter.docx"
        build_cover_letter(profile, jd, score, args.variant).save(str(path))
        written.append(path)

    for path in written:
        print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
