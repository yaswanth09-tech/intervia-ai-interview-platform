"""Step 6: integrity events. Rule-based summary, fixed thresholds."""
from pydantic import BaseModel

# Events that count toward the flag
COUNTED = [
    "tab_switch", "window_blur", "fullscreen_exit",
    "paste_blocked", "copy_blocked", "cut_blocked",
    "contextmenu_blocked", "drop_blocked",
]
# "monitor_start" and "returned" are bookkeeping and are never counted
ALLOWED_EVENTS = set(COUNTED) | {"monitor_start", "returned"}

MEDIUM_MIN = 3
HIGH_MIN = 7
HIGH_AWAY_SECONDS = 60
MAX_EVENTS = 500
ROUND_ORDER = {"mcq": 0, "descriptive": 1}

RULE = "low: 0-2 events, medium: 3-6 events, high: 7 or more events or more than 60 seconds away"


class IntegrityEvent(BaseModel):
    type: str
    round: str
    question_no: int | None = None
    at: str | None = None
    away_seconds: float | None = None


class IntegrityBatch(BaseModel):
    events: list[IntegrityEvent]


def flag_level(total, away_seconds):
    if total >= HIGH_MIN or away_seconds > HIGH_AWAY_SECONDS:
        return "high"
    return "medium" if total >= MEDIUM_MIN else "low"


def summarize(events):
    counts = {t: 0 for t in COUNTED}
    by_question = {}
    away = 0.0
    timeline = []

    for e in events or []:
        t = e.get("type")
        if t == "returned":
            away += float(e.get("away_seconds") or 0)
        if t in counts:
            counts[t] += 1
            key = (e.get("round"), e.get("question_no"))
            by_question[key] = by_question.get(key, 0) + 1
        if t != "monitor_start":
            timeline.append({
                "type": t, "round": e.get("round"),
                "question_no": e.get("question_no"), "at": e.get("at"),
                "away_seconds": e.get("away_seconds"),
            })

    total = sum(counts.values())
    away = round(away, 1)
    per_question = [
        {"round": r, "question_no": n, "events": c}
        for (r, n), c in sorted(
            by_question.items(), key=lambda x: (ROUND_ORDER.get(x[0][0], 9), x[0][1] or 0)
        )
    ]
    return {
        "total": total,
        "counts": counts,
        "away_seconds": away,
        "flag": flag_level(total, away),
        "per_question": per_question,
        "timeline": timeline,
        "rule": RULE,
    }