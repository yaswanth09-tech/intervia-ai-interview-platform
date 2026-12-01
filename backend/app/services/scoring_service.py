"""Step 5: rule-based scoring. Every formula is fixed and saved with the results."""
import asyncio
from datetime import timezone
from app.services.evaluation_service import evaluate_answer, keyword_overlap_ratio

LEVEL_WEIGHT = {"easy": 1, "medium": 2, "hard": 3}
MCQ_SHARE = 0.5
DESC_SHARE = 0.5
GREEN_MIN = 70
AMBER_MIN = 40
DIMENSIONS = ("correctness", "relevance", "completeness", "communication")

FORMULAS = {
    "mcq_score": "weight of correct answers / weight of all answers x 100 (easy 1, medium 2, hard 3)",
    "descriptive_score": "(correctness + relevance + completeness + communication) / 40 x 100; skipped = 0",
    "skill_score": "50% MCQ + 50% descriptive (only one is used if the other does not exist)",
    "overall_score": "50% MCQ overall + 50% descriptive overall",
    "traffic_light": "green >= 70, amber 40-69.9, red < 40",
}


# ---------- small pure functions (no AI, easy to test) ----------

def mcq_score(entries):
    """Weighted % for a list of mcq_log entries. None if there are none."""
    total = sum(LEVEL_WEIGHT.get(e["level"], 1) for e in entries)
    if not total:
        return None
    got = sum(LEVEL_WEIGHT.get(e["level"], 1) for e in entries if e["correct"])
    return round(got / total * 100, 1)


def answer_score(scores):
    return round(sum(scores[d] for d in DIMENSIONS) / (len(DIMENSIONS) * 10) * 100, 1)


def combine(mcq, desc):
    """50/50 when both exist, otherwise whichever exists, else None."""
    if mcq is not None and desc is not None:
        return round(mcq * MCQ_SHARE + desc * DESC_SHARE, 1)
    return mcq if mcq is not None else desc


def light(score):
    if score >= GREEN_MIN:
        return "green"
    return "amber" if score >= AMBER_MIN else "red"


def mcq_breakdown(mcq_log):
    """Per skill: score, counts per level, average seconds."""
    by_skill = {}
    for e in mcq_log:
        by_skill.setdefault(e["skill"], []).append(e)

    rows = []
    for name, entries in by_skill.items():
        levels = {}
        for lv in LEVEL_WEIGHT:
            at = [e for e in entries if e["level"] == lv]
            levels[lv] = {"asked": len(at), "correct": sum(1 for e in at if e["correct"])}
        rows.append({
            "skill": name,
            "answered": len(entries),
            "correct": sum(1 for e in entries if e["correct"]),
            "score": mcq_score(entries),
            "levels": levels,
            "avg_seconds": round(sum(e["seconds"] for e in entries) / len(entries), 1),
        })
    return rows


def skill_table(skills, mcq_rows, desc_rows):
    """One row per session skill, with a traffic-light status."""
    mcq_by = {r["skill"]: r["score"] for r in mcq_rows}
    desc_by = {}
    for d in desc_rows:
        if d["kind"] == "skill":
            desc_by.setdefault(d["label"], []).append(d["score"])

    table = []
    for s in skills:
        name = s["name"]
        m = mcq_by.get(name)
        d_list = desc_by.get(name)
        d = round(sum(d_list) / len(d_list), 1) if d_list else None
        combined = combine(m, d)

        if combined is None:  # never tested: do not claim anything
            status = "not_evidenced" if s.get("status") == "missing" else "not_assessed"
        else:
            status = light(combined)

        table.append({
            "skill": name,
            "type": s.get("type"),
            "resume_status": s.get("status"),
            "mcq_score": m,
            "descriptive_score": d,
            "score": combined,
            "status": status,
        })
    return table

def _as_utc(t):
    if t is not None and t.tzinfo is None:  # MongoDB returns times without a timezone
        return t.replace(tzinfo=timezone.utc)
    return t


def mcq_questions(session):
    """Every MCQ answered: level, your choice, right or wrong, seconds. No answer key."""
    pools = {p["skill"]: {q["id"]: q for q in p.get("mcq", [])} for p in session.get("pools", [])}
    rows = []
    for i, e in enumerate(session.get("mcq_log", []), 1):
        q = pools.get(e["skill"], {}).get(e.get("question_id"), {})
        rows.append({
            "n": i, "skill": e["skill"], "level": e["level"],
            "question": q.get("question", ""), "selected": e.get("selected"),
            "correct": e["correct"], "seconds": e["seconds"],
        })
    return rows


def add_descriptive_seconds(desc_rows, started_at):
    """Time between one saved answer and the one before it (the first starts at round start)."""
    prev = _as_utc(started_at)
    for d in desc_rows:
        now = _as_utc(d.get("answered_at"))
        d["seconds"] = round((now - prev).total_seconds(), 1) if now and prev else None
        if now:
            prev = now
    return desc_rows

def build_results(session, desc_rows):
    """Put everything together. No AI here."""
    desc_rows = add_descriptive_seconds(list(desc_rows), session.get("descriptive_started_at"))
    log = session.get("mcq_log", [])
    mcq_rows = mcq_breakdown(log)
    mcq_overall = mcq_score(log)
    desc_overall = (
        round(sum(d["score"] for d in desc_rows) / len(desc_rows), 1) if desc_rows else None
    )
    overall = combine(mcq_overall, desc_overall)
    if overall is None:
        overall = 0.0

    return {
        "formulas": FORMULAS,
        "overall": {
            "score": overall,
            "status": light(overall),
            "mcq_score": mcq_overall,
            "descriptive_score": desc_overall,
        },
        "mcq": {"per_skill": mcq_rows, "answered": len(log), "questions": mcq_questions(session)},
        "descriptive": {
            "answers": desc_rows,
            "total": len(desc_rows),
            "skipped": sum(1 for d in desc_rows if d["skipped"]),
        },
        "skills": skill_table(session.get("skills", []), mcq_rows, desc_rows),
    }


# ---------- Gemini part (marks each answer, max 2 calls at a time) ----------

async def score_descriptive(items, answers):
    """Mark every descriptive answer. Skipped answers are 0 and need no AI call."""

    async def one(item):
        a = answers.get(item["id"], {})
        text = a.get("answer_text") or ""
        base = {
            "id": item["id"],
            "kind": item["kind"],
            "label": item.get("skill") or item.get("project"),
            "question": item["question"],
            "answer_type": a.get("answer_type", "skip"),
            "answer_text": a.get("answer_text"),
            "answered_at": a.get("answered_at"),
        }
        if base["answer_type"] == "skip" or not text.strip():
            return {**base, "skipped": True, "scores": None, "score": 0.0, "keyword_overlap": None}

        scores = await evaluate_answer(item["question"], text, item["kind"])
        return {
            **base,
            "skipped": False,
            "scores": scores,
            "score": answer_score(scores),
            "keyword_overlap": keyword_overlap_ratio(item["question"], text),
        }

    # gemini_service already limits this to 2 calls at a time
    return await asyncio.gather(*(one(i) for i in items))