"""Pools: ask Gemini for questions per skill, then validate with Python rules.

One Gemini call per skill. gemini_service already limits parallel calls to 2.
Questions are about the SKILL only, never about the candidate (no invented facts).
"""

import asyncio
import logging
import random
import uuid

from app.services.blueprint_service import DESCRIPTIVE_PER_SKILL, LEVELS, POOL_PER_LEVEL
from app.services.gemini_service import GeminiError, generate_json

logger = logging.getLogger("intervia.pools")

MIN_MCQ_PER_SKILL = 3  # a pool with fewer valid MCQs is marked "failed"

# Text that suggests a code snippet
CODE_MARKERS = ["```", "def ", "print(", "console.log", "public static", "#include", "System.out"]


def looks_like_code(text: str) -> bool:
    return any(marker in text for marker in CODE_MARKERS)


def build_pool_prompt(entry: dict, domain: str) -> str:
    if entry["can_have_code"]:
        code_rule = "You may put a short code snippet inside the question (use \\n for line breaks)."
    else:
        code_rule = "Do NOT include any code. Ask conceptual or scenario questions only."

    total_mcq = POOL_PER_LEVEL * len(LEVELS)

    return f"""You write interview questions about ONE skill. Return ONLY JSON, no extra text.

Skill: {entry['name']} (type: {entry['type']})
Candidate field: {domain}

Format:
{{"mcq": [{{"level": "easy", "question": "...", "options": ["...", "...", "...", "..."], "correct_answer": "..."}}],
  "descriptive": [{{"question": "..."}}]}}

Rules:
- Exactly {POOL_PER_LEVEL} mcq for each level ({', '.join(LEVELS)}), {total_mcq} in total.
- Exactly {DESCRIPTIVE_PER_SKILL} descriptive question, answerable in 2-5 sentences.
- Each mcq has exactly 4 different options. correct_answer must be exactly one of them.
- Ask only about the skill itself. Do NOT mention the candidate, their projects or experience.
- Harder levels need deeper understanding, not longer questions.
- {code_rule}
"""


def clean_mcq(item, can_have_code: bool):
    """Return a clean MCQ dict, or None if it breaks any rule."""
    if not isinstance(item, dict):
        return None
    level = str(item.get("level", "")).strip().lower()
    question = str(item.get("question", "")).strip()
    options = item.get("options")
    answer = str(item.get("correct_answer", "")).strip()

    if level not in LEVELS or not question or not isinstance(options, list):
        return None
    options = [str(o).strip() for o in options]
    if len(options) != 4 or len(set(options)) != 4 or answer not in options:
        return None
    if not can_have_code and looks_like_code(question):
        return None  # code is not allowed for this skill

    random.shuffle(options)  # so the right answer is not always in the same place
    return {
        "id": str(uuid.uuid4()),
        "level": level,
        "question": question,
        "options": options,
        "correct_answer": answer,
    }


def clean_descriptive(item, can_have_code: bool):
    if not isinstance(item, dict):
        return None
    question = str(item.get("question", "")).strip()
    if not question:
        return None
    if not can_have_code and looks_like_code(question):
        return None
    return {"id": str(uuid.uuid4()), "question": question}


def clean_pool(raw: dict, can_have_code: bool) -> dict:
    mcq = [clean_mcq(i, can_have_code) for i in raw.get("mcq", [])]
    descriptive = [clean_descriptive(i, can_have_code) for i in raw.get("descriptive", [])]
    return {
        "mcq": [q for q in mcq if q],
        "descriptive": [q for q in descriptive if q],
    }


async def generate_one(entry: dict, domain: str) -> dict:
    """Make the pool for one skill. Never raises: failures become status 'failed'."""
    name = entry["name"]
    try:
        raw = await generate_json(
            build_pool_prompt(entry, domain),
            task="question_pool",
            required_keys=["mcq", "descriptive"],
        )
    except GeminiError as e:
        logger.warning("pool FAILED skill=%s error=%s", name, e)
        return {"skill": name, "status": "failed", "mcq": [], "descriptive": []}

    pool = clean_pool(raw, entry["can_have_code"])
    status = "ready" if len(pool["mcq"]) >= MIN_MCQ_PER_SKILL else "failed"
    logger.info(
        "pool skill=%s status=%s mcq=%d/%d descriptive=%d",
        name, status, len(pool["mcq"]), len(raw.get("mcq", [])), len(pool["descriptive"]),
    )
    return {"skill": name, "status": status, **pool}


async def generate_pools(blueprint_skills: list[dict], domain: str) -> list[dict]:
    """One pool per skill. The semaphore in gemini_service keeps it to 2 at a time."""
    return await asyncio.gather(*[generate_one(e, domain) for e in blueprint_skills])


def summarize(blueprint: dict, pools: list[dict]) -> dict:
    """What the client may see: counts only. NEVER the questions or answers."""
    info = {e["name"]: e for e in blueprint["skills"]}
    return {
        "skills": [
            {
                "skill": p["skill"],
                "type": info[p["skill"]]["type"],
                "can_have_code": info[p["skill"]]["can_have_code"],
                "status": p["status"],
                "mcq_count": len(p["mcq"]),
                "descriptive_count": len(p["descriptive"]),
            }
            for p in pools
        ],
        "not_tested": blueprint["not_tested"],
    }