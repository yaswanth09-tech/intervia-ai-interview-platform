import asyncio
from app.services.descriptive_service import build_descriptive

session = {
    "mode": "resume_jd",
    "skills": [
        {"name": "Python", "status": "in_resume"},
        {"name": "Docker", "status": "missing"},
        {"name": "SQL", "status": "in_resume"},
    ],
    "mcq_log": [
        {"skill": "Python", "correct": True}, {"skill": "Python", "correct": True},
        {"skill": "SQL", "correct": False}, {"skill": "SQL", "correct": True},
    ],
    "pools": [
        {"skill": s, "status": "ready",
         "descriptive": [{"id": f"{s}1", "question": f"{s} question A"},
                         {"id": f"{s}2", "question": f"{s} question B"}]}
        for s in ["Python", "Docker", "SQL"]
    ],
}
parsed = {"project_details": [
    {"name": "Blog App", "tech": ["React"], "description": "A blog"},
    {"name": "Deploy Tool", "tech": ["Docker", "Python"], "description": "Deploys apps"},
    {"name": "Todo", "tech": ["HTML"], "description": "A todo list"},
]}
for it in asyncio.run(build_descriptive(session, parsed)):
    print(it["id"], it["kind"], it.get("skill") or it.get("project"), "|", it["question"])