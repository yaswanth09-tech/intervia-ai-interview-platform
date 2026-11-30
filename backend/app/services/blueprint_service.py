"""Blueprint: simple Python rules that decide WHAT to ask. No AI here.

Rules:
- At most MAX_TEST_SKILLS skills are tested.
- Skills are taken in turns from programming, concept and tool,
  so one type cannot crowd out the others.
- Soft skills are not tested with technical questions.
- Only type "programming" may have code questions.

Note: the pool holds POOL_PER_LEVEL questions per level. The test itself
asks only 3 questions per skill (see adaptive_service.py).
"""

MAX_TEST_SKILLS = 6
LEVELS = ["easy", "medium", "hard"]   # the ONE place levels are defined
POOL_PER_LEVEL = 2                    # MCQs generated per level (6 per skill)
DESCRIPTIVE_PER_SKILL = 1
TYPE_ORDER = ["programming", "concept", "tool"]  # testable types


def make_blueprint(skills: list[dict]) -> dict:
    """Return {"skills": [...to test...], "not_tested": [...with reason...]}."""
    groups = {t: [] for t in TYPE_ORDER}
    not_tested = []

    for skill in skills:
        if skill["type"] in groups:
            groups[skill["type"]].append(skill)
        else:
            not_tested.append({
                "name": skill["name"],
                "type": skill["type"],
                "reason": "soft skills are not tested with technical questions",
            })

    # Take one skill from each type in turn until we reach the limit
    chosen = []
    while len(chosen) < MAX_TEST_SKILLS and any(groups.values()):
        for skill_type in TYPE_ORDER:
            if groups[skill_type] and len(chosen) < MAX_TEST_SKILLS:
                chosen.append(groups[skill_type].pop(0))

    # Whatever is left is over the limit
    for skill_type in TYPE_ORDER:
        for skill in groups[skill_type]:
            not_tested.append({
                "name": skill["name"],
                "type": skill["type"],
                "reason": f"over the limit of {MAX_TEST_SKILLS} tested skills",
            })

    entries = [
        {
            "name": s["name"],
            "type": s["type"],
            "status": s.get("status", "in_resume"),
            "can_have_code": s["type"] == "programming",  # the key rule
            "pool_per_level": POOL_PER_LEVEL,
            "descriptive": DESCRIPTIVE_PER_SKILL,
        }
        for s in chosen
    ]
    return {"skills": entries, "not_tested": not_tested}