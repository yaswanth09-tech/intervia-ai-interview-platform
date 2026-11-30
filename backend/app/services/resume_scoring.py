"""Rule-based resume score out of 100. No AI. Same resume + same JD = same score.

Points (resume + JD mode):
  sections 20 | skills 15 | projects 20 | experience 10 | education 5
  certifications 5 | quantified achievements 10 | length/structure 5 | JD match 10
Resume-only mode has no JD match, so the other items (90) are scaled to 100.
"""

import re

from app.services.skills_db import build_skill_entries, lookup

FRESHER_ORDER = ["header", "summary", "education", "skills", "projects", "certifications"]
EXPERIENCED_ORDER = ["header", "summary", "skills", "experience", "projects", "education", "certifications"]
TITLES = {
    "header": "Header (name and contact)", "summary": "Summary", "education": "Education",
    "skills": "Skills", "projects": "Projects", "experience": "Experience",
    "certifications": "Certifications",
}
SECTION_FIX_TEXT = {
    "summary": "Add a 2-3 line Summary right below your contact details: your field, 2-3 key skills and the role you want.",
    "education": "Add an Education section with your institution, degree and years.",
    "skills": "Add a Skills section that lists the skills you really have.",
    "projects": "Add a Projects section with 2-3 projects.",
    "certifications": "Add a Certifications section for courses or certificates you completed.",
}
NUMBER_PATTERN = re.compile(
    r"\d+(?:\.\d+)?\s*%|\d+\s*\+|[$₹]\s?\d|\d{1,3}(?:,\d{3})+"
    r"|\b\d+\s*(?:x|k|ms|users|customers|reviews|records|requests|projects|hours)\b",
    re.IGNORECASE,
)


def _fix(section, problem, fix, gain):
    return {"section": section, "problem": problem, "fix": fix, "gain": gain}


def _part(key, label, score, max_points, detail, fixes):
    return {"key": key, "label": label, "score": score, "max": max_points, "detail": detail, "fixes": fixes}


def _key(name: str) -> str:
    entry = lookup(name)
    return (entry["name"] if entry else name).lower()


def _sections(p):
    present = {
        "summary": bool(p.get("summary")),
        "education": bool(p.get("education")),
        "skills": bool(p.get("skills")),
        "projects": bool(p.get("project_details") or p.get("projects")),
        "certifications": bool(p.get("certifications")),
    }
    fixes = [
        _fix(TITLES[k], f"No {TITLES[k]} section found", SECTION_FIX_TEXT[k] + " Only add what is true.", 4)
        for k, ok in present.items() if not ok
    ]
    count = sum(present.values())
    return _part("sections", "Sections present", count * 4, 20,
                 f"4 points for each of 5 core sections (Summary, Education, Skills, Projects, Certifications): {count}/5 found.", fixes)


def _skills(p):
    entries = build_skill_entries(p.get("skills", []))
    n = len(entries)
    count_pts = min(n, 10) / 10 * 9
    kinds = len({e["type"] for e in entries})
    variety_pts = 2 * min(kinds, 3)
    fixes = []
    if count_pts < 9:
        fixes.append(_fix("Skills", f"Only {n} skills listed",
                          "In the Skills section, list at least 10 skills you really have.", 9 - count_pts))
    if variety_pts < 6:
        fixes.append(_fix("Skills", "Skills are of too few kinds",
                          "In the Skills section, add real skills of another kind: tools, concepts, soft skills, or programming languages if they fit your field.",
                          6 - variety_pts))
    return _part("skills", "Skills", count_pts + variety_pts, 15,
                 f"Count: 9 points x (skills up to 10)/10. Variety: 2 points per kind (up to 3 of programming, tool, concept, soft skill). Found {n} skills, {kinds} kinds.", fixes)


def _projects(p):
    projects = (p.get("project_details") or [])[:3]
    share = 20 / 3
    score, fixes = 0.0, []
    for pr in projects:
        has_tech = len(pr.get("tech", [])) >= 2
        has_desc = len(pr.get("description", "").split()) >= 8
        score += share * (0.2 + 0.4 * has_tech + 0.4 * has_desc)
        if not has_tech:
            fixes.append(_fix("Projects", f"'{pr['name']}' has no tech list",
                              f"Under the project '{pr['name']}', add a Tech Stack line with 2 or more tools you used.", share * 0.4))
        if not has_desc:
            fixes.append(_fix("Projects", f"'{pr['name']}' has no description",
                              f"Under the project '{pr['name']}', add a 1-2 line description of what you built (8 or more words).", share * 0.4))
    if len(projects) < 3:
        missing = 3 - len(projects)
        fixes.append(_fix("Projects", f"Only {len(projects)} project(s) found",
                          f"In the Projects section, add {missing} more real project(s) with a name, a Tech Stack line and a short description.", share * missing))
    return _part("projects", "Projects", score, 20,
                 f"Up to 3 projects, 6.7 points each: name 20%, tech list of 2+ items 40%, description of 8+ words 40%. Found {len(projects)} project(s).", fixes)


def _experience(p):
    entries = p.get("experience") or []
    if not entries:
        return _part("experience", "Experience", 0, 10, "No work experience found (normal for a fresher).",
                     [_fix("Experience", "No experience section",
                           "If you have an internship, training, freelance or volunteer work, add it as an Experience section. Freshers with none can skip this.", 10)])
    details = sum(len(e.get("details", [])) for e in entries)
    score = 5 + 5 * min(details, 3) / 3
    fixes = [] if score >= 10 else [_fix("Experience", "Experience has few details",
                                          "Under each Experience entry, add 3 or more bullet points about what you did.", 10 - score)]
    return _part("experience", "Experience", score, 10, f"5 points for having experience, plus up to 5 for 3+ bullet points. Found {details} bullets.", fixes)


def _education(p):
    entries = p.get("education") or []
    if not entries:
        return _part("education", "Education", 0, 5, "No education found.",
                     [_fix("Education", "No education found", SECTION_FIX_TEXT["education"], 5)])
    score = (3 if any(e.get("institution") for e in entries) else 0) + (2 if any(e.get("date_range") for e in entries) else 0)
    fixes = [] if score == 5 else [_fix("Education", "Institution or years missing",
                                         "In the Education section, write the institution name and the start-end years on each entry.", 5 - score)]
    return _part("education", "Education", score, 5, "3 points for an institution name, 2 for a date range.", fixes)


def _certs(p):
    n = len(p.get("certifications") or [])
    score = 0 if n == 0 else 3 if n == 1 else 5
    fixes = [] if score == 5 else [_fix("Certifications", f"{n} certification(s) found",
                                         "In the Certifications section, list 2 or more real courses or certificates.", 5 - score)]
    return _part("certifications", "Certifications", score, 5, "0 for none, 3 for one, 5 for two or more.", fixes)


def _quantified(p):
    text = " ".join([pr.get("description", "") for pr in p.get("project_details") or []]
                    + [d for e in p.get("experience") or [] for d in e.get("details", [])])
    hits = len(NUMBER_PATTERN.findall(text))
    score = 0 if hits == 0 else 4 if hits == 1 else 7 if hits == 2 else 10
    fixes = [] if score == 10 else [_fix("Projects / Experience", f"Only {hits} number(s) in your descriptions",
                                          "In your project and experience bullets, add real numbers (%, counts, users, time saved), for example 'Processed 5,000 reviews'. Use only true figures.", 10 - score)]
    return _part("quantified", "Quantified achievements", score, 10, "0 numbers = 0, 1 = 4, 2 = 7, 3 or more = 10 (percentages, counts, amounts).", fixes)


def order_fraction(current, recommended):
    """Share of section pairs that are in the recommended relative order."""
    present = [s for s in current if s in recommended]
    pairs = good = 0
    for i in range(len(present)):
        for j in range(i + 1, len(present)):
            pairs += 1
            good += recommended.index(present[i]) < recommended.index(present[j])
    return 1.0 if pairs == 0 else good / pairs


def _structure(p, recommended, current):
    fixes, score = [], 0.0
    length = p.get("raw_text_length", 0)
    length_pts = 2 if 1500 <= length <= 6000 else 1 if 800 <= length < 1500 or 6000 < length <= 9000 else 0
    if length_pts < 2:
        what = "expand your project and skill details" if length < 1500 else "trim it to the most useful content (about 1-2 pages)"
        fixes.append(_fix("Length", f"Resume text is {length} characters", f"The resume length is off: {what}.", 2 - length_pts))
    score += length_pts

    contact = p.get("contact") or {}
    for field in ("email", "phone"):
        if contact.get(field):
            score += 0.5
        else:
            fixes.append(_fix("Header", f"No {field} found", f"At the top (Header), add your {field}.", 0.5))

    fraction = order_fraction(current, recommended)
    score += 2 * fraction
    if fraction < 1:
        wanted = " → ".join(TITLES[s] for s in recommended if s in current)
        have = " → ".join(TITLES.get(s, s) for s in current if s in recommended)
        fixes.append(_fix("Section order", f"Your order: {have}", f"Reorder your sections to: {wanted}.", 2 * (1 - fraction)))
    return _part("structure", "Length and structure", score, 5,
                 "Length 1,500-6,000 characters = 2; email 0.5 and phone 0.5; section order up to 2 (share of section pairs in the recommended order).", fixes)


def _jd_match(p, jd):
    wanted = jd.get("required_skills") or jd.get("preferred_skills") or []
    if not wanted:
        return _part("jd_match", "Job description match", 10, 10, "The job description lists no skills to compare.", [])
    have = {_key(n) for n in p.get("skills", [])}
    missing = [n for n in wanted if _key(n) not in have]
    score = 10 * (len(wanted) - len(missing)) / len(wanted)
    fixes = []
    if missing:
        fixes.append(_fix("Skills", f"The job asks for skills not in your resume: {', '.join(missing[:6])}",
                          "If you truly have these skills, add them to your Skills section and project tech lists. If not, learn them first. Do not add skills you do not have.",
                          10 - score))
    return _part("jd_match", "Job description match", score, 10,
                 f"10 points x (required JD skills found in your resume / required JD skills). {len(wanted) - len(missing)} of {len(wanted)} found.", fixes)


def score_resume(parsed: dict, jd: dict | None = None) -> dict:
    """Return the score, the breakdown with formulas, and the fix list."""
    has_experience = bool(parsed.get("experience"))
    recommended = EXPERIENCED_ORDER if has_experience else FRESHER_ORDER
    current = parsed.get("section_order_found") or []

    parts = [_sections(parsed), _skills(parsed), _projects(parsed), _experience(parsed),
             _education(parsed), _certs(parsed), _quantified(parsed), _structure(parsed, recommended, current)]
    if jd is not None:
        parts.append(_jd_match(parsed, jd))

    factor = 100 / sum(part["max"] for part in parts)  # 100/90 in resume-only mode
    breakdown, fixes = [], []
    for part in parts:
        breakdown.append({"key": part["key"], "label": part["label"],
                          "score": round(part["score"] * factor, 1), "max": round(part["max"] * factor, 1),
                          "detail": part["detail"]})
        fixes += [{"section": f["section"], "problem": f["problem"], "fix": f["fix"],
                   "points_gain": round(f["gain"] * factor, 1)} for f in part["fixes"] if f["gain"] > 0.05]
    fixes.sort(key=lambda f: -f["points_gain"])

    return {
        "mode": "resume_jd" if jd is not None else "resume",
        "total": round(min(100, sum(part["score"] for part in parts) * factor), 1),
        "breakdown": breakdown,
        "fix_list": fixes,
        "current_order": current,
        "recommended_order": recommended,
        "note": "Rule-based score with fixed formulas. It is a guide, not a hiring decision.",
    }