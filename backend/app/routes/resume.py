from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, UploadFile, status

from app.core.deps import get_current_user
from app.db import resumes_collection
from app.models.resume import ParsedResume, ResumeOut, ResumeUpdate
from app.models.user import UserOut
from app.routes.jd import get_owned_jd
from app.services.gemini_service import GeminiError
from app.services.resume_analyzer import ALLOWED_DOMAINS, analyze_resume
from app.services.resume_parser import extract_text_from_pdf, parse_resume_pdf
from app.services.resume_scoring import score_resume
from app.services.skills_db import clean_names, group_by_type, make_analysis

router = APIRouter(prefix="/resume", tags=["resume"])

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_SKILLS = 40


def _to_out(doc: dict) -> ResumeOut:
    return ResumeOut(
        id=str(doc["_id"]),
        user_id=doc["user_id"],
        filename=doc["filename"],
        parsed=ParsedResume(**doc["parsed"]),
        analysis=doc.get("analysis"),
        created_at=doc["created_at"],
    )


async def _get_owned_resume(resume_id: str, user_id: str) -> dict:
    try:
        object_id = ObjectId(resume_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    doc = await resumes_collection.find_one({"_id": object_id, "user_id": user_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    return doc


@router.post("/upload", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
async def upload_resume(file: UploadFile, current_user: UserOut = Depends(get_current_user)):
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF files are supported.")

    file_bytes = await file.read()
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File is too large. Max size is 5MB.")

    try:
        parsed = parse_resume_pdf(file_bytes)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except Exception:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Failed to parse resume. Please try a different file.")

    resume_doc = {
        "user_id": current_user.id,
        "filename": file.filename,
        "parsed": parsed,
        "raw_text": extract_text_from_pdf(file_bytes)[:20000],
        "analysis": make_analysis(parsed["skills"]),  # rule-based domain + skill types
        "created_at": datetime.now(timezone.utc),
    }
    result = await resumes_collection.insert_one(resume_doc)
    resume_doc["_id"] = result.inserted_id
    return _to_out(resume_doc)


@router.get("/meta/domains")
async def list_domains(current_user: UserOut = Depends(get_current_user)):
    """Domains for the dropdown."""
    return sorted(ALLOWED_DOMAINS)


@router.get("/{resume_id}", response_model=ResumeOut)
async def get_resume(resume_id: str, current_user: UserOut = Depends(get_current_user)):
    return _to_out(await _get_owned_resume(resume_id, current_user.id))


@router.patch("/{resume_id}", response_model=ResumeOut)
async def update_resume(resume_id: str, payload: ResumeUpdate, current_user: UserOut = Depends(get_current_user)):
    """Save the user's corrections (skills, domain, certifications)."""
    doc = await _get_owned_resume(resume_id, current_user.id)
    parsed = doc["parsed"]
    previous = doc.get("analysis") or {}

    if payload.skills is not None:
        names = clean_names(payload.skills)[:MAX_SKILLS]
        if not names:
            raise HTTPException(status_code=400, detail="Please keep at least one skill.")
        parsed["skills"] = names
        parsed["skills_by_type"] = group_by_type(names)

    if payload.certifications is not None:
        parsed["certifications"] = [c.strip() for c in payload.certifications if c.strip()][:20]

    if payload.domain is not None and payload.domain not in ALLOWED_DOMAINS:
        raise HTTPException(status_code=400, detail="Unknown domain.")

    # An earlier override stays until the user changes it again
    chosen = payload.domain or (previous.get("domain") if previous.get("domain_overridden") else None)
    analysis = make_analysis(parsed["skills"], chosen)

    await resumes_collection.update_one({"_id": doc["_id"]}, {"$set": {"parsed": parsed, "analysis": analysis}})
    doc["parsed"], doc["analysis"] = parsed, analysis
    return _to_out(doc)


@router.get("/{resume_id}/score")
async def get_resume_score(resume_id: str, jd_id: str | None = None, current_user: UserOut = Depends(get_current_user)):
    """Rule-based score. With jd_id it also scores the job description match."""
    doc = await _get_owned_resume(resume_id, current_user.id)
    jd = None
    if jd_id:
        jd = (await get_owned_jd(jd_id, current_user.id))["parsed"]
    return score_resume(doc["parsed"], jd)


@router.post("/{resume_id}/analyze")
async def analyze_saved_resume(resume_id: str, current_user: UserOut = Depends(get_current_user)):
    """Old Gemini-based analysis. No longer used by the main flow."""
    doc = await _get_owned_resume(resume_id, current_user.id)
    raw_text = doc.get("raw_text")
    if not raw_text:
        raise HTTPException(status_code=400, detail="Please upload your resume again.")
    try:
        analysis = await analyze_resume(raw_text)
    except GeminiError as e:
        raise HTTPException(status_code=502, detail=str(e))
    await resumes_collection.update_one({"_id": doc["_id"]}, {"$set": {"analysis": analysis}})
    return {"resume_id": resume_id, "analysis": analysis}