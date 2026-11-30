from app.services.scoring_service import build_results


def mcq(skill, level, correct):
    return {"skill": skill, "level": level, "correct": correct, "seconds": 10.0}


def row(kind, label, score):
    return {"kind": kind, "label": label, "score": score, "skipped": score == 0}


session = {
    "skills": [
        {"name": "Python", "type": "programming", "status": "in_resume"},
        {"name": "Docker", "type": "tool", "status": "missing"},
        {"name": "SQL", "type": "programming", "status": "in_resume"},
        {"name": "Communication", "type": "soft_skill", "status": "in_resume"},
        {"name": "Kubernetes", "type": "tool", "status": "missing"},
    ],
    "mcq_log": [
        mcq("Python", "easy", True), mcq("Python", "medium", True), mcq("Python", "hard", False),
        mcq("SQL", "easy", True), mcq("SQL", "medium", True), mcq("SQL", "hard", True),
        mcq("Docker", "easy", False), mcq("Docker", "medium", False), mcq("Docker", "hard", False),
    ],
}
desc = [
    row("project", "Deploy Tool", 80), row("project", "Blog App", 0),
    row("skill", "Docker", 40), row("skill", "SQL", 60),
    row("skill", "Python", 90), row("skill", "Docker", 0),
]

r = build_results(session, desc)
print("OVERALL", r["overall"])
for s in r["skills"]:
    print(s["skill"], s["mcq_score"], s["descriptive_score"], s["score"], s["status"])