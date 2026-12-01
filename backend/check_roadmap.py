from app.services.roadmap_service import build_roadmap

rows = [
    {"skill": "Python", "type": "programming", "resume_status": "in_resume", "score": 70.0, "status": "green"},
    {"skill": "Docker", "type": "tool", "resume_status": "missing", "score": 10.0, "status": "red"},
    {"skill": "SQL", "type": "programming", "resume_status": "in_resume", "score": 55.0, "status": "amber"},
    {"skill": "Communication", "type": "soft_skill", "resume_status": "in_resume", "score": None, "status": "not_assessed"},
    {"skill": "Kubernetes", "type": "tool", "resume_status": "missing", "score": None, "status": "not_evidenced"},
]
for t in build_roadmap(rows):
    print(t["topic"], t["status"], "|", t["reason"], "|", len(t["subtopics"]), "subtopics")