# Fit scoring rubric

`score.py` is deterministic and offline. Same profile + same ad = same number.

## Components

| Part | Points | What it measures |
| --- | --- | --- |
| Skills | 40 | Share of the ad's demanded skills that appear in your profile |
| Title | 15 | Overlap between the ad title and your `target_titles` |
| Seniority | 15 | Distance between the ad's level and your `seniority` |
| Location | 15 | Match to your `locations` and `work_modes` |
| Salary | 10 | Advertised pay vs your `salary_min` |
| Rights | 5 | Eligibility check |

## Skills (40)

Demanded skills come from three places:

1. Your `skills` list, for any skill the ad mentions.
2. The built-in vocabulary for the detected field (`data`, `software`,
   `nursing`, `general`).
3. `ats.hard_skills` from your profile.

Coverage = matched / demanded. If the ad names no recognised skills, the
component is neutral (0.5) rather than zero, so a vague ad is not punished.

`missing_skills` are demanded skills absent from your profile.
`required_missing` are the subset named before any "nice to have" / "desirable"
marker, so they are the ones that actually matter.

## Title (15)

Exact phrase match to any `target_titles` = full points. Otherwise a token
overlap ratio is used. Seniority words are ignored in the comparison.

## Seniority (15)

Levels: intern, graduate, junior, intermediate, senior, lead, principal,
manager, head, director. Same level = full, one step = 0.7, two = 0.35, more = 0.1.

## Location (15)

- City match (with regional aliases) = full.
- Remote and you accept remote = full.
- Hybrid and you accept hybrid = 0.8.
- Unknown = 0.5.
- Otherwise 0.3.

## Salary (10)

- Advertised low >= your minimum = full.
- Band straddles your minimum = 0.6.
- Band entirely below = 0.
- No salary stated = neutral 0.5.

## Rights (5) and the eligibility gate

`_eligibility()` looks for "NZ citizen/resident", "no sponsorship", and "valid
work visa" language.

- `pass`: your `work_rights` satisfies the ad.
- `unknown`: no requirement stated.
- `check`: requirement present but ambiguous.
- `fail`: you need sponsorship and the ad refuses it, or requires citizen/resident.

A `fail` caps the total at **45** regardless of skills. That is deliberate: a
great keyword match is useless if you cannot be hired.

## Bands

| Score | Band | Action |
| --- | --- | --- |
| 75-100 | strong | Tailor and apply |
| 60-74 | possible | Add true keywords, then decide |
| < 60 | skip | Only apply with a specific reason |

## Reading the flags

- `eligibility: ...` - read this first; it can override the number.
- `N required skill(s) missing` - the real gaps to address or accept.
- `advertised salary below your target` - decide whether to negotiate.
- `seniority mismatch` - you may be over- or under-levelled.
- `location/work-mode mismatch` - check commute and hybrid expectations.
- `ad asks ~N years` - compare honestly with `years_experience`.

## Honesty

Never add a `never_claim` skill to close a gap. Use the cover letter to name the
gap and describe how you would close it. Employers in NZ check claims.
