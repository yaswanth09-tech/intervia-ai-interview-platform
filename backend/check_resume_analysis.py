"""Tests the cleaning rules with fake Gemini output. Run: python check_resume_analysis.py"""

from app.services.resume_analyzer import clean_analysis

resume_text = "Skills: AutoCAD, Python, Thermodynamics, Teamwork, Welding"

fake_gemini_answer = {
    "domain": "Mechanical",                                # wrong case -> fixed
    "skills": [
        {"name": "Python", "type": "programming"},         # allowed, can have code
        {"name": "AutoCAD", "type": "tool"},               # tool, no code
        {"name": "Welding", "type": "banana"},             # bad type -> concept
        {"name": "Thermodynamics"},                        # missing type -> concept
        {"name": "python", "type": "programming"},         # duplicate -> dropped
        {"name": "Kubernetes", "type": "programming"},     # not in resume -> dropped
    ],
}

result = clean_analysis(fake_gemini_answer, resume_text)
print("domain:", result["domain"])
for skill in result["skills"]:
    print(skill)

# Automatic checks
types = {s["name"]: s["type"] for s in result["skills"]}
assert result["domain"] == "mechanical"
assert types["Welding"] == "concept"
assert types["Thermodynamics"] == "concept"
assert "Kubernetes" not in types
assert len(result["skills"]) == 4
assert [s["name"] for s in result["skills"] if s["can_have_code"]] == ["Python"]
print("ALL CHECKS PASSED")