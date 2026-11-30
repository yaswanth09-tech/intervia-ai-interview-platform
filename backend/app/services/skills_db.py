"""Skill lookup from skills.json. Pure Python, same input = same output.

Unknown skills get the safe type "concept", never "programming".
"""

import json
import re
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "skills.json"
TYPE_ORDER = ["programming", "tool", "concept", "soft_skill"]
NEVER_SCAN = {"C", "R"}                            # too ambiguous inside free text
CASE_SENSITIVE = {"Go", "Excel", "React", "Swift"}  # common English words


@lru_cache(maxsize=1)
def _load():
    """Read the json once. Returns (lookup by lowercase key, list of scanners)."""
    rows = json.loads(DATA_FILE.read_text(encoding="utf-8"))["skills"]
    by_key, scanners = {}, []
    for name, skill_type, domain, aliases in rows:
        entry = {"name": name, "type": skill_type, "domain": domain}
        for key in [name] + aliases:
            by_key[key.lower()] = entry
            if name in NEVER_SCAN:
                continue
            flags = 0 if (name in CASE_SENSITIVE and key == name) else re.IGNORECASE
            pattern = re.compile(r"(?<![A-Za-z0-9+#])" + re.escape(key) + r"(?![A-Za-z0-9+#])", flags)
            scanners.append((entry, pattern))
    return by_key, scanners


def lookup(name: str):
    """Find the entry for a skill name, or None. Handles 'Name (ALIAS)'."""
    by_key, _ = _load()
    text = name.strip()
    tries = [text, re.sub(r"\s*\([^)]*\)", "", text).strip()] + re.findall(r"\(([^)]*)\)", text)
    for t in tries:
        entry = by_key.get(t.lower().strip(" .:-"))
        if entry:
            return entry
    return None


def find_skills_in_text(text: str) -> list[str]:
    """Known skills written in the text, in order of first appearance."""
    _, scanners = _load()
    found = {}
    for entry, pattern in scanners:
        m = pattern.search(text)
        if m and (entry["name"] not in found or m.start() < found[entry["name"]]):
            found[entry["name"]] = m.start()
    return [n for n, _ in sorted(found.items(), key=lambda kv: kv[1])]


def clean_names(names: list[str]) -> list[str]:
    """Trim, drop empty/long, use the official spelling, remove duplicates."""
    result, seen = [], set()
    for raw in names:
        raw = str(raw).strip()
        if not raw or len(raw) >= 60:
            continue
        entry = lookup(raw)
        name = entry["name"] if entry else raw
        if name.lower() not in seen:
            seen.add(name.lower())
            result.append(name)
    return result


def build_skill_entries(names: list[str]) -> list[dict]:
    """[{name, type, can_have_code}]. Only type 'programming' may have code."""
    entries = []
    for name in clean_names(names):
        found = lookup(name)
        skill_type = found["type"] if found else "concept"
        entries.append({"name": name, "type": skill_type, "can_have_code": skill_type == "programming"})
    return entries


def group_by_type(names: list[str]) -> dict:
    groups = {t: [] for t in TYPE_ORDER}
    for e in build_skill_entries(names):
        groups[e["type"]].append(e["name"])
    return groups


def detect_domain(names: list[str]) -> str:
    """Each known skill votes for its domain. 'software' is the generic
    fallback, so its votes count half. Ties are broken the same way every time."""
    votes = {}
    for n in names:
        e = lookup(n)
        if e and e["domain"] != "other":
            votes[e["domain"]] = votes.get(e["domain"], 0) + (1 if e["domain"] == "software" else 2)
    if not votes:
        return "other"
    return max(votes, key=lambda d: (votes[d], d != "software", d))


def make_analysis(names: list[str], domain: str | None = None) -> dict:
    """The same shape the interview start endpoint already reads."""
    skills = build_skill_entries(names)
    detected = detect_domain([s["name"] for s in skills])
    chosen = domain or detected
    return {
        "detected_domain": detected,
        "domain": chosen,
        "domain_overridden": chosen != detected,
        "skills": skills,
    }