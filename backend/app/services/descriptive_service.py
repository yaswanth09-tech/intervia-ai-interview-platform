"""Descriptive round: 4 skill questions + 2 project questions (fixed)."""
import re
from app.services.gemini_service import generate_json, GeminiError

TOTAL = 6
MAX_PROJECTS = 2


def _words(text):
    return set(re.findall(r"[a-z0-9+#.]{2,}", str(text).lower()))


def _project_text(p):
    tech = p.get("tech") or []
    tech = " ".join(tech) if isinstance(tech, list) else str(tech)
    return f'{p.get("name", "")} {tech} {p.get("description", "")}'


def pick_projects(projects, jd_skills=None, n=MAX_PROJECTS):
    """Resume mode: first n projects. JD mode: most word overlap with JD skills."""
    projects = [p for p in (projects or []) if p.get("name")]
    if jd_skills:
        jd_words = _words(" ".join(jd_skills))
        projects = sorted(
            projects, key=lambda p: len(_words(_project_text(p)) & jd_words), reverse=True
        )
    return projects[:n]


def _fallback_question(project):
    # Safe template: states no facts beyond the project name.
    return f'Walk me through how you built "{project["name"]}" and what the hardest part was.'


async def make_project_questions(projects):
    """One Gemini call. Returns one open question per project (same order)."""
    if not projects:
        return []
    blocks = "\n\n".join(
        f'PROJECT {i + 1}: {p["name"]}\n{_project_text(p)}' for i, p in enumerate(projects)
    )
    prompt = (
        "You are an interviewer. For each project below, write ONE open-ended "
        "interview question (e.g. 'walk me through how you built X', 'what was the "
        "hardest part', 'what would you change').\n"
        "Rules: use only the project text given; do NOT state any fact that is not in it; "
        "do NOT assume results, numbers or the candidate's role.\n"
        f"Return JSON only: {{\"questions\": [\"...\"]}} with exactly {len(projects)} strings.\n\n"
        + blocks
    )
    try:
        data = await generate_json(
            prompt, task="project_questions", required_keys=["questions"], temperature=0.3
        )
        qs = [q.strip() for q in data["questions"] if isinstance(q, str) and q.strip()]
        if len(qs) != len(projects):
            raise GeminiError("wrong number of project questions")
    except Exception:
        qs = [_fallback_question(p) for p in projects]
    return qs


def _accuracy(mcq_log):
    stats = {}
    for e in mcq_log or []:
        s = stats.setdefault(e["skill"], [0, 0])
        s[1] += 1
        s[0] += 1 if e.get("correct") else 0
    return stats


def rank_skills(session):
    """Weakest first. In resume_jd mode, missing skills come first. No AI call."""
    stats = _accuracy(session.get("mcq_log"))
    missing = {s["name"] for s in session.get("skills", []) if s.get("status") == "missing"}
    pools = [
        p for p in session.get("pools", [])
        if p.get("status") == "ready" and p.get("descriptive")
    ]

    def key(p):
        right, total = stats.get(p["skill"], (0, 0))
        acc = right / total if total else 0.5  # untested: neutral
        return (p["skill"] not in missing, acc)

    return sorted(pools, key=key)


def pick_skill_questions(session, n):
    """Round-robin over ranked skills: 1st question of each, then 2nd, ..."""
    ranked, out, round_no = rank_skills(session), [], 0
    while len(out) < n and ranked:
        added = False
        for p in ranked:
            if round_no < len(p["descriptive"]) and len(out) < n:
                q = p["descriptive"][round_no]
                out.append({"kind": "skill", "skill": p["skill"], "question": q["question"]})
                added = True
        if not added:
            break
        round_no += 1
    return out


async def make_project_items(session, parsed_resume):
    """Gemini part (runs at prepare). Returns up to 2 project items."""
    jd_skills = None
    if session.get("mode") == "resume_jd":
        jd_skills = [s["name"] for s in session.get("skills", [])]
    projects = pick_projects(parsed_resume.get("project_details"), jd_skills)
    questions = await make_project_questions(projects)
    return [
        {"kind": "project", "project": p["name"], "question": q}
        for p, q in zip(projects, questions)
    ]


def assemble_descriptive(session, project_items):
    """Python part (runs after the MCQ round). Fills the rest with skill questions."""
    items = list(project_items) + pick_skill_questions(session, TOTAL - len(project_items))
    for i, it in enumerate(items, 1):
        it["id"] = f"d{i}"
    return items


async def build_descriptive(session, parsed_resume):
    """Both parts together (used by check_descriptive.py)."""
    return assemble_descriptive(session, await make_project_items(session, parsed_resume))