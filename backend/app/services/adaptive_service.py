"""Adaptive picking rules (staircase method). Pure Python, NO AI call.

Rules for each skill:
- 1st question: medium.
- Right answer -> next question one level harder. Wrong -> one level easier.
- Levels stop at easy and hard.
- 4 questions per skill. A question is never asked twice.
- If a level has no unused question left, the nearest level is used.
"""

from app.services.blueprint_service import LEVELS  # single source of the levels
START_LEVEL = "medium"
QUESTIONS_PER_SKILL = 3


def next_level(level: str, was_correct: bool) -> str:
    """One step up if correct, one step down if wrong."""
    i = LEVELS.index(level)
    i = min(i + 1, len(LEVELS) - 1) if was_correct else max(i - 1, 0)
    return LEVELS[i]


def pick_question(mcq_list: list[dict], used_ids: set, wanted_level: str):
    """First unused question of the wanted level, else the nearest level."""
    wanted_index = LEVELS.index(wanted_level)
    levels_by_distance = sorted(LEVELS, key=lambda lv: abs(LEVELS.index(lv) - wanted_index))
    for level in levels_by_distance:
        for q in mcq_list:
            if q["level"] == level and q["id"] not in used_ids:
                return q
    return None


def next_for_skill(mcq_list: list[dict], history: list[dict]):
    """Next question for one skill, or None when the skill is finished.

    history = this skill's answered entries, each with "question_id", "level", "correct".
    """
    if len(history) >= QUESTIONS_PER_SKILL:
        return None
    if history:
        wanted = next_level(history[-1]["level"], history[-1]["correct"])
    else:
        wanted = START_LEVEL
    used_ids = {h["question_id"] for h in history}
    return pick_question(mcq_list, used_ids, wanted)


def find_next(pools: list[dict], log: list[dict]):
    """Finish one skill, then move to the next. Returns (pool, question) or None."""
    for pool in pools:
        if pool["status"] != "ready":
            continue
        history = [e for e in log if e["skill"] == pool["skill"]]
        question = next_for_skill(pool["mcq"], history)
        if question:
            return pool, question
    return None


def estimate_total(pools: list[dict]) -> int:
    """Most questions the candidate can get (used for the progress bar)."""
    return sum(min(QUESTIONS_PER_SKILL, len(p["mcq"])) for p in pools if p["status"] == "ready")