from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.deps import get_current_user
from app.db import jds_collection
from app.models.jd import JDOut, JDParsed, JDParseRequest, JDUpdate
from app.models.user import UserOut
from app.services.jd_parser import parse_jd
from app.services.resume_analyzer import ALLOWED_DOMAINS
from app.services.skills_db import clean_names

router = APIRouter(prefix="/jd", tags=["jd"])

MIN_JD_CHARS = 50
MAX_JD_CHARS = 6000


async def get_owned_jd(jd_id: str, user_id: str) -> dict:
    """A JD owned by someone else gives the same 404 as a missing one."""
    try:
        object_id = ObjectId(jd_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job description not found")
    doc = await jds_collection.find_one({"_id": object_id, "user_id": user_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job description not found")
    return doc


def _to_out(doc: dict) -> JDOut:
    return JDOut(id=str(doc["_id"]), user_id=doc["user_id"], parsed=JDParsed(**doc["parsed"]), created_at=doc["created_at"])


@router.post("/parse", response_model=JDOut, status_code=status.HTTP_201_CREATED)
async def parse_job_description(payload: JDParseRequest, current_user: UserOut = Depends(get_current_user)):
    text = payload.jd_text.strip()
    if len(text) < MIN_JD_CHARS:
        raise HTTPException(status_code=400, detail=f"Please paste a job description (at least {MIN_JD_CHARS} characters).")
    if len(text) > MAX_JD_CHARS:
        raise HTTPException(status_code=400, detail=f"Job description is too long (max {MAX_JD_CHARS} characters).")

    doc = {"user_id": current_user.id, "jd_text": text, "parsed": parse_jd(text), "created_at": datetime.now(timezone.utc)}
    result = await jds_collection.insert_one(doc)
    doc["_id"] = result.inserted_id
    return _to_out(doc)


@router.get("/{jd_id}", response_model=JDOut)
async def get_jd(jd_id: str, current_user: UserOut = Depends(get_current_user)):
    return _to_out(await get_owned_jd(jd_id, current_user.id))


@router.patch("/{jd_id}", response_model=JDOut)
async def update_jd(jd_id: str, payload: JDUpdate, current_user: UserOut = Depends(get_current_user)):
    """Save the user's edits to the parsed job description."""
    doc = await get_owned_jd(jd_id, current_user.id)
    parsed = doc["parsed"]

    if payload.required_skills is not None:
        parsed["required_skills"] = clean_names(payload.required_skills)
    if payload.preferred_skills is not None:
        parsed["preferred_skills"] = clean_names(payload.preferred_skills)
    # required wins if a skill is in both lists
    required_keys = {s.lower() for s in parsed["required_skills"]}
    parsed["preferred_skills"] = [s for s in parsed["preferred_skills"] if s.lower() not in required_keys]

    if payload.role_title is not None:
        parsed["role_title"] = payload.role_title.strip()[:100] or None
    if payload.domain is not None:
        if payload.domain not in ALLOWED_DOMAINS:
            raise HTTPException(status_code=400, detail="Unknown domain.")
        parsed["domain"] = payload.domain

    await jds_collection.update_one({"_id": doc["_id"]}, {"$set": {"parsed": parsed}})
    doc["parsed"] = parsed
    return _to_out(doc)