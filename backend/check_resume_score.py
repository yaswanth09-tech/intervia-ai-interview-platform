"""Tests contact, projects, scoring and determinism. Run: python check_resume_score.py"""

from app.services.resume_parser import extract_contact, parse_projects
from app.services.resume_scoring import score_resume
from app.services.skills_db import detect_domain, lookup, make_analysis, _load
from app.services.resume_analyzer import ALLOWED_DOMAINS

# 1. skills.json is consistent
for entry in {id(e): e for e in _load()[0].values()}.values():
    assert entry["domain"] in ALLOWED_DOMAINS, entry
    assert entry["type"] in {"programming", "tool", "concept", "soft_skill"}, entry
assert lookup("Natural Language Processing (NLP)")["name"] == "Natural Language Processing"
assert lookup("HTML")["type"] == "concept"
a = make_analysis(["Python", "Welding", "HTML"])
assert {s["name"]: s["type"] for s in a["skills"]} == {"Python": "programming", "Welding": "concept", "HTML": "concept"}

# 2. contact
head = "Nara Yaswanth\nyaswanth@example.com | +91 98765 43210 | github.com/yaswanth09-tech\nSummary\nHello"
c = extract_contact(head)
print(c)
assert c["email"] == "yaswanth@example.com" and c["phone"] == "+91 98765 43210"
assert c["links"] == ["github.com/yaswanth09-tech"]

# 3. projects
text = """TextIQ - AI Chat Assistant
GitHub: https://github.com/x/TextIQ
Tech Stack : Python, Streamlit, Google Gemini API
Developed an AI-powered web app with a clean interface.
Implemented secure API key management.
ReviewInsight - Text Analytics
GitHub: https://github.com/x/ReviewInsight
Tech Stack : Python, Pandas, NLTK
Built an automated text analytics system for customer reviews."""
projects = parse_projects(text)
print([(p["name"], p["tech"]) for p in projects])
assert len(projects) == 2 and projects[0]["tech"] == ["Python", "Streamlit", "Google Gemini API"]
assert projects[1]["link"] == "https://github.com/x/ReviewInsight"

# 4. a perfect resume scores 100 in both modes
desc = "Built a tool used by 5,000 people and improved speed by 40% in 3+ releases."
perfect = {
    "summary": "Student of ML.", "education": [{"raw_text": "x", "institution": "NRI", "date_range": "2023-2027"}],
    "skills": ["Python", "Java", "Git", "Docker", "Pandas", "NumPy", "Machine Learning", "Statistics", "Teamwork", "Communication"],
    "project_details": [{"name": f"P{i}", "tech": ["Python", "Pandas"], "description": desc} for i in range(3)],
    "projects": ["x"], "certifications": ["A", "B"],
    "experience": [{"organization": "Acme", "details": ["a", "b", "c"]}],
    "raw_text_length": 3000, "contact": {"email": "a@b.co", "phone": "9876543210", "links": []},
    "section_order_found": ["header", "summary", "skills", "experience", "projects", "education", "certifications"],
}
jd = {"required_skills": ["Python", "SQL"], "preferred_skills": []}
r = score_resume(perfect)
print("perfect resume mode:", r["total"], "| fixes:", len(r["fix_list"]))
assert r["total"] == 100.0 and r["fix_list"] == []
perfect_jd = score_resume(perfect, {"required_skills": ["Python", "Git"], "preferred_skills": []})
assert perfect_jd["total"] == 100.0

# 5. same input = same score, JD match lowers it, fixes explain themselves
assert score_resume(perfect, jd) == score_resume(perfect, jd)
partial = score_resume(perfect, jd)
print("half JD match:", partial["total"])
assert partial["total"] == 95.0                    # 5 of 10 JD points lost
assert partial["fix_list"][0]["points_gain"] == 5.0 and partial["fix_list"][0]["section"] == "Skills"

# 6. section order check (fresher)
fresher = {**perfect, "experience": [], "section_order_found": ["header", "skills", "projects", "education", "summary"]}
r = score_resume(fresher)
order_fix = [f for f in r["fix_list"] if f["section"] == "Section order"]
print(order_fix)
assert order_fix and r["recommended_order"][0] == "header" and "education" in r["recommended_order"]
assert r["current_order"] == ["header", "skills", "projects", "education", "summary"]

print("ALL CHECKS PASSED")