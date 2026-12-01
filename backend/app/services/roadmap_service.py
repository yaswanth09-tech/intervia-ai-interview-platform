"""Step 7: roadmap tree from weak and missing skills. Python rules only."""

# Subtopics by skill type (used when a skill has no curated list)
BY_TYPE = {
    "programming": [
        "Syntax and core concepts", "Data structures", "Functions and modules",
        "Error handling and debugging", "Testing", "Small practice projects",
    ],
    "tool": [
        "What the tool is for", "Installation and setup", "Core commands and workflow",
        "Configuration", "Troubleshooting common problems", "Use it in a small project",
    ],
    "concept": [
        "Core definitions and terms", "Main ideas and how they connect",
        "Worked examples", "Common mistakes and trade-offs", "Apply it in a small project",
    ],
}

# Optional curated lists (lowercase skill name). Add more any time.
CURATED = {
    "python": ["Data types and control flow", "Lists, dicts and sets", "Functions and classes",
               "File handling and exceptions", "Modules and virtual environments", "Testing with pytest"],
    "sql": ["SELECT, WHERE and ORDER BY", "Joins", "GROUP BY and aggregates",
            "Subqueries", "Indexes and query plans", "Schema design"],
    "docker": ["Images and containers", "Dockerfile basics", "Volumes and networks",
               "Docker Compose", "Image size and security"],
    "git": ["Commits and branches", "Merging and rebasing", "Resolving conflicts",
            "Pull requests", "Undoing changes safely"],
    "machine learning": ["Supervised vs unsupervised learning", "Train/test split and overfitting",
                         "Evaluation metrics", "Common algorithms", "Feature engineering"],
}


def _reason(row):
    parts = []
    if row.get("score") is not None:
        parts.append(f"Score {row['score']} out of 100.")
    else:
        parts.append("Not tested.")
    if row.get("resume_status") == "missing":
        parts.append("Not found in your resume.")
    return " ".join(parts)


def _priority(row):
    # red first (lowest score first), then not evidenced, then amber
    rank = {"red": 0, "not_evidenced": 1, "amber": 2}[row["status"]]
    return (rank, row["score"] if row.get("score") is not None else 101)


def build_roadmap(skill_rows):
    """One main topic per weak or missing skill. Green and not-assessed skills are skipped."""
    weak = [r for r in skill_rows if r["status"] in ("red", "amber", "not_evidenced")]
    tree = []
    for r in sorted(weak, key=_priority):
        subs = CURATED.get(r["skill"].lower()) or BY_TYPE.get(r.get("type"), BY_TYPE["concept"])
        tree.append({
            "topic": r["skill"],
            "status": r["status"],
            "reason": _reason(r),
            "subtopics": list(subs),
        })
    return tree