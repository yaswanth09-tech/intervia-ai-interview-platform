"""Tests blueprint, pool and link-to-Step-4 rules. Run: python check_blueprint.py"""

from app.services import adaptive_service, blueprint_service
from app.services.blueprint_service import make_blueprint
from app.services.pool_service import clean_pool
from app.services.resume_analyzer import clean_analysis

# 1. Blueprint
skills = [
    {"name": "Python", "type": "programming"},
    {"name": "Teamwork", "type": "soft_skill"},
    {"name": "Pandas", "type": "tool"},
    {"name": "Git", "type": "tool"},
    {"name": "Statistics", "type": "concept"},
    {"name": "OOP", "type": "concept"},
    {"name": "NLP", "type": "concept"},
    {"name": "Docker", "type": "tool"},
]
bp = make_blueprint(skills)
names = [s["name"] for s in bp["skills"]]
print("tested:", names)
print("not tested:", [(s["name"], s["reason"]) for s in bp["not_tested"]])
assert len(names) == 6
assert "Teamwork" not in names
assert names[:3] == ["Python", "Statistics", "Pandas"]
assert [s["name"] for s in bp["skills"] if s["can_have_code"]] == ["Python"]
assert len(bp["not_tested"]) == 2

# 2. Pool cleaning
good = {"level": "easy", "question": "What is X?", "options": ["a", "b", "c", "d"], "correct_answer": "a"}
raw = {
    "mcq": [
        good,
        {**good, "options": ["a", "b", "c"]},
        {**good, "correct_answer": "z"},
        {**good, "level": "expert"},
        {**good, "options": ["a", "a", "b", "c"]},
        {**good, "question": "What does print(x) do?"},
    ],
    "descriptive": [{"question": "Explain X."}, {"question": ""}],
}
no_code = clean_pool(raw, can_have_code=False)
with_code = clean_pool(raw, can_have_code=True)
print("no_code mcq:", len(no_code["mcq"]), "| with_code mcq:", len(with_code["mcq"]))
assert len(no_code["mcq"]) == 1
assert len(with_code["mcq"]) == 2
assert len(no_code["descriptive"]) == 1
assert no_code["mcq"][0]["correct_answer"] in no_code["mcq"][0]["options"]

# 3. HTML/CSS are not programming
result = clean_analysis(
    {"domain": "software", "skills": [
        {"name": "HTML", "type": "programming"},
        {"name": "Python", "type": "programming"},
    ]},
    "HTML Python",
)
types = {s["name"]: s["type"] for s in result["skills"]}
assert types["HTML"] == "concept" and types["Python"] == "programming"

# 4. Step 3 and Step 4 use the SAME levels
assert adaptive_service.LEVELS is blueprint_service.LEVELS

print("ALL CHECKS PASSED")