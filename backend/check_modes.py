"""Tests the in_resume / missing rule. Run: python check_modes.py"""

from app.services.resume_analyzer import add_status

resume_text = "Skills: Python, SQL, Teamwork. Built a C++ game engine."
resume_skills = [{"name": "Python", "type": "programming"}]

jd_skills = [
    {"name": "Python", "type": "programming"},   # in analyzed skills -> in_resume
    {"name": "SQL", "type": "programming"},      # only in text -> in_resume
    {"name": "C++", "type": "programming"},      # special characters -> in_resume
    {"name": "R", "type": "programming"},        # single letter must NOT match -> missing
    {"name": "Docker", "type": "tool"},          # not there -> missing
]

result = add_status(jd_skills, resume_skills, resume_text)
status = {s["name"]: s["status"] for s in result}
for s in result:
    print(s)

assert status["Python"] == "in_resume"
assert status["SQL"] == "in_resume"
assert status["C++"] == "in_resume"
assert status["R"] == "missing"
assert status["Docker"] == "missing"
print("ALL CHECKS PASSED")