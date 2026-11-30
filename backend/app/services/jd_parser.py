"""Rule-based job description parser (no AI). Uses skills.json."""

import re

from app.services.skills_db import detect_domain, find_skills_in_text

PREFERRED = re.compile(r"good to have|nice to have|preferred|\bplus\b|bonus|desirable|added advantage|an advantage", re.I)
REQUIRED = re.compile(r"must[- ]have|required|mandatory|essential|requirements?|qualifications?|what you.?ll need|you should have|you have", re.I)
STRONG_REQUIRED = re.compile(r"must[- ]have|mandatory|required", re.I)
RESPONSIBILITY = re.compile(r"responsibilit|what you.?ll do|what you will do|duties|key tasks|the role", re.I)
OTHER = re.compile(r"about (us|the company)|benefits|perks|what we offer|why join|equal opportunity", re.I)
TITLE_WORDS = re.compile(r"engineer|developer|analyst|intern|manager|designer|scientist|executive|associate|consultant|architect|specialist|officer|administrator|trainee|accountant|technician", re.I)
LABEL = re.compile(r"^(?:job\s*title|role|position|designation)\s*[:\-]\s*(.+)$", re.I)
YEARS = re.compile(r"(\d{1,2})(?:\s*(?:-|–|to)\s*(\d{1,2}))?\s*\+?\s*(?:years?|yrs?)\b", re.I)
VERBS = re.compile(r"^(develop|design|build|create|maintain|write|work|collaborate|analy[sz]e|manage|prepare|perform|test|support|lead|coordinate|implement)", re.I)


def _clean(line: str) -> str:
    return line.strip().lstrip("•-*–▪● ").strip()


def _line_kind(line: str):
    for kind, pattern in (("preferred", PREFERRED), ("other", OTHER), ("resp", RESPONSIBILITY), ("required", REQUIRED)):
        if pattern.search(line):
            return kind
    return None


def _is_heading(line: str) -> bool:
    return _line_kind(line) is not None and (line.endswith(":") or len(line.split()) <= 5)


def _inline_kind(segment: str):
    if PREFERRED.search(segment):
        return "preferred"
    if STRONG_REQUIRED.search(segment):
        return "required"
    return None


def find_role_title(lines: list[str]):
    for line in lines[:8]:
        m = LABEL.match(line)
        if m:
            return m.group(1).strip()
    for line in lines[:8]:
        if TITLE_WORDS.search(line) and len(line) <= 80 and not PREFERRED.search(line):
            return line
    return None


def find_years(text: str):
    for m in YEARS.finditer(text):
        context = text[max(0, m.start() - 40): m.end() + 40].lower()
        if "experience" in context or "exp" in context:
            low = int(m.group(1))
            high = int(m.group(2)) if m.group(2) else None
            return {"min": low, "max": high}
    if re.search(r"fresher|entry[- ]level", text, re.I):
        return {"min": 0, "max": None}
    return None


def parse_jd(text: str) -> dict:
    lines = [_clean(l) for l in text.splitlines() if l.strip()]
    section = "required"  # default when no heading is found
    required, preferred, responsibilities = [], [], []

    for line in lines:
        heading = _is_heading(line)
        if heading:
            section = _line_kind(line)
        elif section == "resp" and 15 <= len(line) <= 220 and len(responsibilities) < 5:
            responsibilities.append(line)

        if section == "other":
            continue
        tier = "preferred" if section == "preferred" else "required"
        for segment in re.split(r"[;,]", line):  # "Must have: Python, SQL" keeps its tier
            tier = _inline_kind(segment) or tier
            target = preferred if tier == "preferred" else required
            for skill in find_skills_in_text(segment):
                if skill not in target:
                    target.append(skill)

    preferred = [s for s in preferred if s not in required]  # required wins

    if not responsibilities:  # fallback: sentences that start with an action verb
        for line in lines:
            if VERBS.match(line) and 15 <= len(line) <= 220 and len(responsibilities) < 5:
                responsibilities.append(line)

    return {
        "role_title": find_role_title(lines),
        "required_skills": required,
        "preferred_skills": preferred,
        "experience_years": find_years(text),
        "responsibilities": responsibilities,
        "domain": detect_domain(required or preferred),
    }