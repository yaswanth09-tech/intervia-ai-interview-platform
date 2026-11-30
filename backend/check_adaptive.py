"""Tests the staircase rules. Run: python check_adaptive.py"""

from app.services.adaptive_service import (
    QUESTIONS_PER_SKILL, estimate_total, find_next, next_for_skill, next_level,
)


def make_pool(skill, levels=("easy", "easy", "medium", "medium", "hard", "hard")):
    mcq = [{"id": f"{skill}-{lv}-{i}", "level": lv} for i, lv in enumerate(levels)]
    return {"skill": skill, "status": "ready", "mcq": mcq}


def play(pool, answers):
    """Answer a skill with the given True/False list. Returns the levels asked."""
    history = []
    for correct in answers:
        q = next_for_skill(pool["mcq"], history)
        history.append({"question_id": q["id"], "level": q["level"], "correct": correct})
    assert next_for_skill(pool["mcq"], history) is None
    assert len({h["question_id"] for h in history}) == QUESTIONS_PER_SKILL  # no repeats
    return [h["level"] for h in history]


assert QUESTIONS_PER_SKILL == 3

# 1. Level steps and limits
assert next_level("medium", True) == "hard"
assert next_level("medium", False) == "easy"
assert next_level("hard", True) == "hard"
assert next_level("easy", False) == "easy"

# 2. Paths
pool = make_pool("Python")
print("all right  :", play(pool, [True, True, True]))
print("all wrong  :", play(pool, [False, False, False]))
print("right,wrong:", play(pool, [True, False, True]))
assert play(pool, [True, True, True]) == ["medium", "hard", "hard"]
assert play(pool, [False, False, False]) == ["medium", "easy", "easy"]
assert play(pool, [True, False, True]) == ["medium", "hard", "medium"]

# 3. Fallback: no hard questions -> nearest level is used
no_hard = make_pool("Git", levels=("easy", "medium", "medium"))
levels = play(no_hard, [True, True, True])
print("no hard    :", levels)
assert levels[0] == "medium" and "hard" not in levels

# 4. Skill order, failed pools skipped, total
pools = [make_pool("A"), {"skill": "B", "status": "failed", "mcq": []}, make_pool("C")]
assert estimate_total(pools) == 6
log, order = [], []
while True:
    found = find_next(pools, log)
    if not found:
        break
    p, q = found
    order.append(p["skill"])
    log.append({"skill": p["skill"], "question_id": q["id"], "level": q["level"], "correct": True})
print("skill order:", order)
assert order == ["A", "A", "A", "C", "C", "C"]

print("ALL CHECKS PASSED")