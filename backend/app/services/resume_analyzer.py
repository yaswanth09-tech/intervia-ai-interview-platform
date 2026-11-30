"""Resume analysis: detect the candidate's domain and tag each skill with a type.

Safety rules in this file:
- Only 4 skill types are allowed. Anything else becomes "concept".
- Code questions are allowed ONLY for type "programming".
- Skills that are not in the resume text are dropped (no invented facts).
"""
import re
import logging

from app.core.config import settings
from app.services.gemini_service import generate_json

logger = logging.getLogger("intervia.analyzer")

ALLOWED_TYPES = {"programming", "tool", "concept", "soft_skill"}
DEFAULT_TYPE = "concept"  # safe default, never "programming"
# Markup / data formats are not programming languages -> never get code questions
MARKUP_SKILLS = {"html", "html5", "css", "css3", "xml", "json", "yaml", "markdown"}

ALLOWED_DOMAINS = {
    # Software and IT
    "software", "web_development", "mobile_development", "data_science",
    "data_analytics", "machine_learning_ai", "cybersecurity", "cloud_devops",
    "database_admin", "networking", "embedded_systems", "game_development",
    "qa_testing", "blockchain", "ui_ux_design", "it_support",
    # Core engineering
    "mechanical", "electrical", "electronics", "civil", "chemical", "aerospace",
    "automobile", "mechatronics_robotics", "industrial_production",
    "biomedical_engineering", "environmental_engineering", "mining_petroleum",
    "marine_naval", "materials_metallurgy", "structural_engineering",
    "architecture", "telecommunications", "instrumentation", "power_energy",
    "renewable_energy", "manufacturing", "quality_control", "construction",
    # Business and finance
    "commerce", "accounting", "finance", "banking", "insurance",
    "investment_trading", "taxation_audit", "management", "human_resources",
    "marketing", "digital_marketing", "sales", "business_development",
    "operations", "supply_chain_logistics", "project_management",
    "entrepreneurship", "real_estate", "retail", "e_commerce",
    "customer_support", "business_analysis", "consulting",
    # Healthcare and science
    "healthcare", "medicine", "nursing", "pharmacy", "dentistry",
    "physiotherapy", "public_health", "biotechnology", "microbiology",
    "biology", "chemistry", "physics", "mathematics_statistics",
    "agriculture", "food_technology", "veterinary", "research_science",
    # Humanities, media and others
    "education_teaching", "law", "journalism_media", "content_writing",
    "graphic_design", "fashion_design", "interior_design", "animation_vfx",
    "film_video_production", "music_arts", "psychology", "social_work",
    "public_administration", "government_defence", "hospitality",
    "tourism_travel", "aviation_pilot", "sports_fitness", "event_management",
    "translation_languages", "library_science", "ngo_nonprofit",
    "electrician_trades", "beauty_wellness", "data_entry_admin",
    "culinary_arts",
    # Safe fallback
    "other",
}
MAX_SKILLS = 25
MAX_RESUME_CHARS = 8000  # keeps the prompt small


def build_prompt(resume_text: str) -> str:
    return f"""You analyze a resume. Return ONLY JSON, no extra text.

Format:
{{"domain": "<one of: {', '.join(sorted(ALLOWED_DOMAINS))}>",
  "skills": [{{"name": "<skill>", "type": "<programming|tool|concept|soft_skill>"}}]}}

Rules:
- Use ONLY skills that are written in the resume. Never invent skills.
- "programming" = a programming or query language (Python, Java, SQL, C++).
- "tool" = software or equipment (AutoCAD, Excel, Tally, Git, SolidWorks).
- "concept" = a subject or knowledge area (Thermodynamics, Accounting, OOP).
- "soft_skill" = communication, teamwork, leadership and similar.
- If you are not sure about the type, use "concept".
- At most {MAX_SKILLS} skills.

RESUME:
{resume_text[:MAX_RESUME_CHARS]}
"""


def clean_domain(value) -> str:
    """Return a known domain, otherwise 'other'."""
    domain = str(value).strip().lower()
    return domain if domain in ALLOWED_DOMAINS else "other"


def clean_skill_type(value) -> str:
    """Return a known type, otherwise the safe default 'concept'."""
    skill_type = str(value).strip().lower()
    return skill_type if skill_type in ALLOWED_TYPES else DEFAULT_TYPE


def clean_analysis(raw: dict, resume_text: str, check_grounding: bool = True) -> dict:
    """Apply our Python rules to whatever Gemini returned."""
    skills = []
    seen = set()
    text_lower = resume_text.lower()

    for item in raw.get("skills", []):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        key = name.lower()
        if not name or key in seen:
            continue  # empty or duplicate

        # Drop skills that do not appear in the resume text
        if check_grounding and key not in text_lower:
            logger.warning("Dropped skill not found in resume: %s", name)
            continue

        skill_type = clean_skill_type(item.get("type"))
        if key in MARKUP_SKILLS and skill_type == "programming":
            skill_type = "concept"
        seen.add(key)
        skills.append({
            "name": name,
            "type": skill_type,
            "can_have_code": skill_type == "programming",  # the key rule
        })

    return {"domain": clean_domain(raw.get("domain")), "skills": skills[:MAX_SKILLS]}


async def analyze_resume(resume_text: str) -> dict:
    """Ask Gemini, then clean the answer with our rules."""
    raw = await generate_json(
        build_prompt(resume_text),
        task="resume_analysis",
        required_keys=["domain", "skills"],
    )
    # In mock mode the saved skills are not from the real resume, so skip the check
    result = clean_analysis(raw, resume_text, check_grounding=not settings.dev_mock_gemini)
    logger.info(
        "domain=%s skills=%s",
        result["domain"],
        [(s["name"], s["type"]) for s in result["skills"]],
    )
    return result


def build_jd_prompt(jd_text: str) -> str:
    return f"""You read a job description. Return ONLY JSON, no extra text.

Format:
{{"skills": [{{"name": "<skill>", "type": "<programming|tool|concept|soft_skill>"}}]}}

Rules:
- List ONLY skills that are written in the job description. Never invent skills.
- "programming" = a programming or query language (Python, Java, SQL).
- "tool" = software or equipment. "concept" = a subject or knowledge area.
- "soft_skill" = communication, teamwork, leadership and similar.
- If you are not sure about the type, use "concept".
- At most {MAX_SKILLS} skills.

JOB DESCRIPTION:
{jd_text[:MAX_RESUME_CHARS]}
"""


async def analyze_jd(jd_text: str) -> list[dict]:
    """Ask Gemini for the JD skills, then clean them with the same Step 2 rules."""
    raw = await generate_json(
        build_jd_prompt(jd_text),
        task="jd_analysis",
        required_keys=["skills"],
    )
    result = clean_analysis(raw, jd_text, check_grounding=not settings.dev_mock_gemini)
    logger.info("JD skills=%s", [(s["name"], s["type"]) for s in result["skills"]])
    return result["skills"]


def skill_in_resume(name: str, resume_skill_names: set, resume_text: str) -> bool:
    """True if the skill is in the analyzed resume skills or appears as a whole word in the text."""
    key = name.lower()
    if key in resume_skill_names:
        return True
    pattern = r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])"
    return re.search(pattern, resume_text.lower()) is not None


def add_status(jd_skills: list[dict], resume_skills: list[dict], resume_text: str) -> list[dict]:
    """Python (not Gemini) marks each JD skill as in_resume or missing."""
    names = {s["name"].lower() for s in resume_skills}
    result = []
    for skill in jd_skills:
        found = skill_in_resume(skill["name"], names, resume_text)
        result.append({**skill, "status": "in_resume" if found else "missing"})
    return result