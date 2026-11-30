"""Tests the JD parser with 2 sample JDs (mine, not yours). Run: python check_jd_parser.py"""

from app.services.jd_parser import parse_jd

SAMPLE_1 = """Python Developer Intern
About us: We build data tools.
Responsibilities:
- Build and maintain data pipelines in Python
- Write SQL queries to analyse customer data
- Work with the team to review code and fix bugs
Requirements (must have):
- 1-2 years of experience with Python and SQL
- Knowledge of Git and Data Structures
Good to have:
- Experience with Docker or AWS
- Knowledge of Machine Learning
"""

SAMPLE_2 = """Job Title: Design Engineer (Mechanical)
Location: Pune
Key Responsibilities
• Prepare 3D models and drawings using SolidWorks
• Perform thermal and stress checks with ANSYS
• Coordinate with the manufacturing team
Required Skills
Strong knowledge of Thermodynamics, Machine Design and AutoCAD
Preferred Skills
Knowledge of CATIA is a plus. Good communication skills.
3+ years of experience in product design
"""

r1 = parse_jd(SAMPLE_1)
print(r1)
assert r1["role_title"] == "Python Developer Intern"
assert set(r1["required_skills"]) == {"Python", "SQL", "Git", "Data Structures"}
assert set(r1["preferred_skills"]) == {"Docker", "AWS", "Machine Learning"}
assert r1["experience_years"] == {"min": 1, "max": 2}
assert len(r1["responsibilities"]) == 3
assert r1["domain"] == "software"

r2 = parse_jd(SAMPLE_2)
print(r2)
assert r2["role_title"] == "Design Engineer (Mechanical)"
assert set(r2["required_skills"]) == {"SolidWorks", "ANSYS", "Thermodynamics", "Machine Design", "AutoCAD"}
assert set(r2["preferred_skills"]) == {"CATIA", "Communication"}
assert r2["experience_years"] == {"min": 3, "max": None}
assert len(r2["responsibilities"]) == 3
assert r2["domain"] == "mechanical"

assert parse_jd(SAMPLE_1) == r1  # same input, same output
print("ALL CHECKS PASSED")