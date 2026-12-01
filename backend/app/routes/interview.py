import json
import logging
import os
import tempfile
import uuid
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, UploadFile, status

from app.core.deps import get_current_user
from app.db import resumes_collection, sessions_collection
from app.models.answer import (
    AnswerType,
    DescriptiveAnswerOut,
    SkipQuestionRequest,
    SubmitTextAnswerRequest,
)
from app.models.interview import (
    DIFFICULTY_CONFIG,
    GenerateQuestionsRequest,
    GenerateQuestionsResponse,
    InterviewMode,
    StartInterviewRequest,
    StartInterviewResponse,
)
from app.models.mcq import MCQAnswer, MCQRoundResults, MCQScore, SubmitMCQAnswersRequest
from app.models.user import UserOut
from app.services.gemini_service import GeminiError, generate_json
from app.services.stt_service import transcribe_audio
from app.models.mcq import AdaptiveAnswerRequest
from app.services.adaptive_service import estimate_total, find_next


from app.models.evaluation import (
    EvaluateSessionRequest,
    EvaluateSessionResponse,
    EvaluationScores,
    QuestionEvaluation,
)
from app.models.feedback import FeedbackSection, FullInterviewReport, RoadmapItem
from app.services.evaluation_service import evaluate_answer, keyword_overlap_ratio
from app.services.feedback_service import generate_feedback_and_roadmap
from app.services.resume_analyzer import add_status, analyze_jd, analyze_resume
from app.services.blueprint_service import make_blueprint
from app.services.descriptive_service import make_project_items, assemble_descriptive
from app.services.scoring_service import build_results, score_descriptive
from app.services.roadmap_service import build_roadmap
from app.services.integrity_service import (
    ALLOWED_EVENTS, MAX_EVENTS, IntegrityBatch, summarize as summarize_integrity,
)
from app.services.pool_service import generate_pools, summarize
from app.routes.jd import get_owned_jd
from app.services.skills_db import build_skill_entries

router = APIRouter(prefix="/interview", tags=["interview"])
logger = logging.getLogger("intervia.interview")

MAX_AUDIO_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB


def _build_question_prompt(resume: dict, difficulty: str, mcq_count: int, descriptive_count: int) -> str:
    skills_list = resume.get("skills", [])
    projects_list = resume.get("projects", [])

    # Numbered so the model treats each skill as an individually addressable item
    # rather than a single blob of text it can skim past in favor of the more
    # narrative project descriptions.
    skills = "\n".join(f"  {i+1}. {s}" for i, s in enumerate(skills_list)) or "  not specified"
    projects = "; ".join(projects_list) or "not specified"

    experience_summaries = []
    for exp in resume.get("experience", []):
        org = exp.get("organization") or "an organization"
        details = "; ".join(exp.get("details", [])[:3])
        experience_summaries.append(f"{org}: {details}")
    experience_text = " | ".join(experience_summaries) or "not specified"

    total_questions = mcq_count + descriptive_count
    # Aim for roughly half the question set testing skills directly, so a resume
    # with a long project write-up doesn't crowd out the skills list entirely.
    min_skill_questions = max(1, round(total_questions * 0.5))

    return f"""You are a senior engineer at a tech company, sitting across from a candidate in a
real technical interview. You ask sharp, specific questions because you actually want to know
how they think and what they've built — not because you're running through a checklist.

CANDIDATE BACKGROUND

Skills (each one is a distinct, individually testable topic):
{skills}

Experience: {experience_text}

Projects: {projects}

DIFFICULTY: {difficulty}

Generate exactly {mcq_count} multiple-choice questions and exactly {descriptive_count}
open-ended descriptive questions, for a total of {total_questions} questions.

QUESTION SOURCE BALANCE — this is important, follow it strictly:
- At least {min_skill_questions} of the {total_questions} questions must be SKILL questions:
  they test the candidate's understanding of a specific listed skill/technology/concept on
  its own merits (e.g. "How does X handle Y", "What's the difference between A and B",
  "When would you choose X over Z"). A skill question does NOT need to reference any
  specific project by name.
- Spread skill questions across DIFFERENT skills from the list above — do not write more
  than 1-2 questions about the same skill. If there are more skills than questions allow,
  prioritize the skills most central to the candidate's apparent role.
- The remaining questions may be PROJECT or EXPERIENCE questions that dig into a specific
  project/role by name (e.g. "In your X project, why did you choose...").
- Do not let project-specific questions dominate the set. If projects are detailed but
  skills are sparse, still prioritize hitting distinct skills before writing a second
  question about the same project.
- If the resume gives little to work with, fall back to solid general questions for the
  candidate's apparent field, but prefer resume-specific questions whenever possible.

CODE QUESTIONS — do not skip this if any programming language is listed as a skill:
- If the skills list includes one or more programming languages (e.g. Python, JavaScript,
  Java, C++, SQL, etc.), a meaningful portion of the SKILL questions must involve actual
  code, not just talking about the language in the abstract.
- For MCQs based on a programming language: write a short, real code snippet (a few lines)
  directly inside the "question" text, and ask what it outputs, what's wrong with it, what it
  evaluates to, or which option correctly completes it. Format the snippet clearly on its own
  lines within the question string so it's readable.
- For descriptive questions based on a programming language: ask the candidate to write a
  short function/query, fix a bug in a given snippet, explain what a given piece of code does
  and why, or compare two ways of solving the same small problem in that language.
- Match difficulty to the requested level: {difficulty} should mean beginner-friendly syntax
  and common patterns for "easy", real-world edge cases and moderate algorithms for "medium",
  and non-trivial logic, performance tradeoffs, or subtle bugs for "hard".
- Don't let every code question be about the same language if multiple are listed — spread
  them across the different programming languages/technologies the candidate knows.
- Questions about non-language skills (frameworks, tools, concepts, cloud services, etc.) can
  stay conceptual as before — this section only applies when the skill itself is a language.

VOICE — write like a human interviewer, not a quiz generator:
- Sound like something a real person would actually say out loud in an interview room, not
  a textbook definition or an exam prompt. Read each question back to yourself and ask: would
  a senior engineer actually phrase it this way in conversation?
- Vary your sentence openers. Do NOT start every project question with the same template
  (e.g. "In your X project, how did you..."). Mix in phrasings like "Walk me through...",
  "Say your team asked you to...", "What made you choose...", "You mentioned X — what
  happened when...", "Suppose you had to...", "What would you do differently if...".
- Reference project names naturally, the way a person glancing at a resume would — not in
  a rigid "In your 'ProjectName' project" formula every single time. It's fine to just say
  the project name plainly, or describe what it does instead of naming it every time.
- Avoid stiff, generic interview-textbook phrasing like "Explain the concept of X" or
  "Describe the process of Y." Ask the way someone curious and specific would ask.
- For MCQs, write options that sound like plausible real answers a candidate might guess or
  reason toward — not a random grab-bag of unrelated terms. Wrong options should be
  believable enough to actually test understanding, not obviously fake.
- Keep it natural, not padded — no throat-clearing like "As you may know" or "It is
  important to understand that" before getting to the actual question.

Respond with ONLY valid JSON matching this exact shape, no markdown fences, no commentary:
{{
  "mcqs": [
    {{"question": "...", "options": ["...", "...", "...", "..."], "correct_answer": "..."}}
  ],
  "descriptive": [
    {{"question": "...", "topic": "..."}}
  ]
}}

Rules:
- Each MCQ must have exactly 4 options, and correct_answer must exactly match one of them.
- Descriptive questions should be answerable in 2-5 sentences, not one-word answers.
- Do not repeat the same concept across multiple questions.
- Do not reuse the same sentence opener or question template more than twice across the
  whole set.
- If a "question" value contains a code snippet, it must still be a single valid JSON string
  (use \\n for line breaks within the snippet, no unescaped quotes) — do not break the JSON
  structure to make code "look nicer"."""


@router.post("/generate-questions", response_model=GenerateQuestionsResponse, status_code=status.HTTP_201_CREATED)
async def generate_questions(
    payload: GenerateQuestionsRequest,
    current_user: UserOut = Depends(get_current_user),
):
    try:
        resume_object_id = ObjectId(payload.resume_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")

    resume_doc = await resumes_collection.find_one(
        {"_id": resume_object_id, "user_id": current_user.id}
    )
    if resume_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")

    config = DIFFICULTY_CONFIG[payload.difficulty]
    prompt = _build_question_prompt(
        resume_doc["parsed"], payload.difficulty.value, config["mcq_count"], config["descriptive_count"]
    )

    try:
        result = await generate_json(prompt)
    except GeminiError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Question generation failed: {e}",
        )

    mcqs_raw = result.get("mcqs", [])
    descriptive_raw = result.get("descriptive", [])

    if len(mcqs_raw) == 0 or len(descriptive_raw) == 0:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gemini returned an incomplete question set. Please try again.",
        )

    mcqs = [
        {
            "id": str(uuid.uuid4()),
            "question": q["question"],
            "options": q["options"],
            "correct_answer": q["correct_answer"],
        }
        for q in mcqs_raw
    ]
    descriptive = [
        {"id": str(uuid.uuid4()), "question": q["question"], "topic": q.get("topic", "")}
        for q in descriptive_raw
    ]

    session_doc = {
        "user_id": current_user.id,
        "resume_id": payload.resume_id,
        "difficulty": payload.difficulty.value,
        "mcqs": mcqs,
        "descriptive": descriptive,
        "created_at": datetime.now(timezone.utc),
    }
    result_insert = await sessions_collection.insert_one(session_doc)

    return GenerateQuestionsResponse(
        session_id=str(result_insert.inserted_id),
        difficulty=payload.difficulty,
        mcq_count=len(mcqs),
        descriptive_count=len(descriptive),
        created_at=session_doc["created_at"],
    )


@router.get("/session/{session_id}")
async def get_session(
    session_id: str,
    current_user: UserOut = Depends(get_current_user),
):
    """Retrieve session details (MCQs and Descriptive questions) for the candidate."""
    session_doc = await _get_owned_session(session_id, current_user.id)
    mcqs_public = [
        {
            "id": q["id"],
            "question": q["question"],
            "options": q["options"],
        }
        for q in session_doc.get("mcqs", [])
    ]
    return {
        "session_id": str(session_doc["_id"]),
        "difficulty": session_doc.get("difficulty"),
        "mcqs": mcqs_public,
        "descriptive": session_doc.get("descriptive", []),
        "created_at": session_doc.get("created_at"),
    }


@router.post("/mcq/submit", response_model=MCQRoundResults)
async def submit_mcq_answers(
    payload: SubmitMCQAnswersRequest,
    current_user: UserOut = Depends(get_current_user),
):
    """Submit MCQ answers, score them, and store results in session document."""
    session_doc = await _get_owned_session(payload.session_id, current_user.id)
    mcqs = {q["id"]: q for q in session_doc.get("mcqs", [])}

    results = []
    correct_count = 0

    for user_ans in payload.answers:
        q_id = user_ans.question_id
        q_obj = mcqs.get(q_id)
        if not q_obj:
            continue

        is_correct = (user_ans.selected_option == q_obj["correct_answer"])
        if is_correct:
            correct_count += 1

        results.append({
            "question_id": q_id,
            "selected": user_ans.selected_option,
            "correct_answer": q_obj["correct_answer"],
            "correct": is_correct,
        })

    total_questions = len(mcqs)
    pct = (correct_count / total_questions * 100) if total_questions > 0 else 0.0

    mcq_results_dict = {
        "score_percentage": pct,
        "correct_count": correct_count,
        "total_questions": total_questions,
        "question_results": results,
    }

    await sessions_collection.update_one(
        {"_id": ObjectId(payload.session_id)},
        {"$set": {"mcq_results": mcq_results_dict}},
    )

    return MCQRoundResults(**mcq_results_dict)


async def _get_owned_session(session_id: str, user_id: str) -> dict:
    try:
        session_object_id = ObjectId(session_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    session_doc = await sessions_collection.find_one(
        {"_id": session_object_id, "user_id": user_id}
    )
    if session_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return session_doc


def _validate_question_belongs_to_session(session_doc: dict, question_id: str) -> None:
    descriptive_ids = {q["id"] for q in session_doc.get("descriptive", [])}
    if question_id not in descriptive_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This question does not belong to the given session.",
        )
    if question_id in session_doc.get("descriptive_answers", {}):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This question was already answered.",
        )

async def _store_descriptive_answer(
    session_id: str, question_id: str, answer_type: AnswerType, answer_text: str | None
) -> DescriptiveAnswerOut:
    answered_at = datetime.now(timezone.utc)
    await sessions_collection.update_one(
        {"_id": ObjectId(session_id)},
        {
            "$set": {
                f"descriptive_answers.{question_id}": {
                    "answer_type": answer_type.value,
                    "answer_text": answer_text,
                    "answered_at": answered_at,
                }
            }
        },
    )
    return DescriptiveAnswerOut(
        question_id=question_id,
        answer_type=answer_type,
        answer_text=answer_text,
        answered_at=answered_at,
    )


@router.post("/answer/text", response_model=DescriptiveAnswerOut)
async def submit_text_answer(
    payload: SubmitTextAnswerRequest,
    current_user: UserOut = Depends(get_current_user),
):
    session_doc = await _get_owned_session(payload.session_id, current_user.id)
    _validate_question_belongs_to_session(session_doc, payload.question_id)

    if not payload.answer_text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Answer cannot be empty.")

    # "voice" is allowed here because the text came from our own transcription
    answer_type = AnswerType.voice if payload.answer_type == AnswerType.voice else AnswerType.text
    return await _store_descriptive_answer(
        payload.session_id, payload.question_id, answer_type, payload.answer_text.strip()
    )


@router.post("/answer/voice", response_model=DescriptiveAnswerOut)
async def submit_voice_answer(
    session_id: str,
    question_id: str,
    file: UploadFile,
    current_user: UserOut = Depends(get_current_user),
):
    session_doc = await _get_owned_session(session_id, current_user.id)
    _validate_question_belongs_to_session(session_doc, question_id)

    audio_bytes = await file.read()
    if len(audio_bytes) > MAX_AUDIO_SIZE_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Audio file too large (max 15MB).")
    if len(audio_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty audio file.")

    suffix = os.path.splitext(file.filename or "")[1] or ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        transcript = transcribe_audio(tmp_path)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Transcription failed: {e}",
        )
    finally:
        os.unlink(tmp_path)

    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not transcribe any speech from that recording. Try again.",
        )

    return await _store_descriptive_answer(session_id, question_id, AnswerType.voice, transcript)


@router.post("/answer/skip", response_model=DescriptiveAnswerOut)
async def skip_question(
    payload: SkipQuestionRequest,
    current_user: UserOut = Depends(get_current_user),
):
    session_doc = await _get_owned_session(payload.session_id, current_user.id)
    _validate_question_belongs_to_session(session_doc, payload.question_id)

    return await _store_descriptive_answer(
        payload.session_id, payload.question_id, AnswerType.skip, None
    )  
@router.post("/evaluate", response_model=EvaluateSessionResponse)
async def evaluate_session(
    payload: EvaluateSessionRequest,
    current_user: UserOut = Depends(get_current_user),
):
    """Evaluate every answered (non-skipped) descriptive answer in a session."""
    session_doc = await _get_owned_session(payload.session_id, current_user.id)

    descriptive_questions = {q["id"]: q for q in session_doc.get("descriptive", [])}
    stored_answers = session_doc.get("descriptive_answers", {})

    evaluations: list[QuestionEvaluation] = []

    for question_id, question in descriptive_questions.items():
        answer_record = stored_answers.get(question_id)

        if answer_record is None:
            evaluations.append(QuestionEvaluation(
                question_id=question_id,
                question=question["question"],
                answer_text=None,
                was_skipped=True,
                scores=None,
                keyword_overlap_ratio=None,
            ))
            continue

        if answer_record.get("answer_type") == "skip":
            evaluations.append(QuestionEvaluation(
                question_id=question_id,
                question=question["question"],
                answer_text=None,
                was_skipped=True,
                scores=None,
                keyword_overlap_ratio=None,
            ))
            continue

        answer_text = answer_record.get("answer_text", "")
        overlap = keyword_overlap_ratio(question["question"], answer_text)

        try:
            score_dict = await evaluate_answer(question["question"], answer_text)
        except GeminiError as e:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Evaluation failed for a question: {e}",
            )

        evaluations.append(QuestionEvaluation(
            question_id=question_id,
            question=question["question"],
            answer_text=answer_text,
            was_skipped=False,
            scores=EvaluationScores(**score_dict),
            keyword_overlap_ratio=overlap,
        ))

    evaluated_at = datetime.now(timezone.utc)

    await sessions_collection.update_one(
        {"_id": ObjectId(payload.session_id)},
        {
            "$set": {
                "evaluations": [e.model_dump() for e in evaluations],
                "evaluated_at": evaluated_at,
            }
        },
    )

    return EvaluateSessionResponse(
        session_id=payload.session_id,
        evaluations=evaluations,
        evaluated_at=evaluated_at,
    )


@router.get("/results-full/{session_id}", response_model=FullInterviewReport)
async def get_full_interview_report(
    session_id: str,
    current_user: UserOut = Depends(get_current_user),
):
    """Retrieve or generate the complete interview report including overall score, feedback, and learning roadmap."""
    session_doc = await _get_owned_session(session_id, current_user.id)

    # Check if report is already generated and cached
    if "full_report" in session_doc:
        rep = session_doc["full_report"]
        return FullInterviewReport(
            session_id=session_id,
            user_id=current_user.id,
            difficulty=session_doc.get("difficulty", "medium"),
            feedback=FeedbackSection(**rep["feedback"]),
            roadmap=[RoadmapItem(**r) for r in rep["roadmap"]],
            generated_at=rep.get("generated_at", datetime.now(timezone.utc)),
        )

    # If evaluations don't exist yet, evaluate descriptive session now
    evaluations = session_doc.get("evaluations")
    if not evaluations:
        eval_resp = await evaluate_session(
            EvaluateSessionRequest(session_id=session_id), current_user=current_user
        )
        evaluations = [e.model_dump() for e in eval_resp.evaluations]

    mcq_results = session_doc.get("mcq_results")
    difficulty = session_doc.get("difficulty", "medium")

    feedback_data = await generate_feedback_and_roadmap(
        difficulty=difficulty,
        mcq_results=mcq_results,
        evaluations=evaluations,
        mcq_questions=session_doc.get("mcqs", []),
    )

    feedback_section = FeedbackSection(
        overall_score=feedback_data["overall_score"],
        mcq_score_percentage=feedback_data["mcq_score_percentage"],
        descriptive_score_percentage=feedback_data["descriptive_score_percentage"],
        strengths=feedback_data["strengths"],
        weak_topics=feedback_data["weak_topics"],
        skipped_topics=feedback_data["skipped_topics"],
        suggestions=feedback_data["suggestions"],
    )

    roadmap_items = [RoadmapItem(**r) for r in feedback_data["roadmap"]]

    generated_at = datetime.now(timezone.utc)
    report_dict = {
        "feedback": feedback_section.model_dump(),
        "roadmap": [r.model_dump() for r in roadmap_items],
        "generated_at": generated_at,
    }

    # Save cached report to MongoDB session doc
    await sessions_collection.update_one(
        {"_id": ObjectId(session_id)},
        {"$set": {"full_report": report_dict}},
    )

    return FullInterviewReport(
        session_id=session_id,
        user_id=current_user.id,
        difficulty=difficulty,
        feedback=feedback_section,
        roadmap=roadmap_items,
        generated_at=generated_at,
    )


@router.get("/history")
async def get_interview_history(
    current_user: UserOut = Depends(get_current_user),
):
    """List recent interview sessions for the logged-in candidate."""
    cursor = sessions_collection.find({"user_id": current_user.id}).sort("created_at", -1).limit(10)
    docs = await cursor.to_list(length=10)

    history = []
    for d in docs:
        full_rep = d.get("full_report", {})
        overall_score = full_rep.get("feedback", {}).get("overall_score")
        history.append({
            "session_id": str(d["_id"]),
            "difficulty": d.get("difficulty", "medium"),
            "created_at": d.get("created_at"),
            "overall_score": overall_score,
            "status": "Completed" if full_rep else "In Progress",
        })

    return history

@router.post("/start", response_model=StartInterviewResponse, status_code=status.HTTP_201_CREATED)
async def start_interview(
    payload: StartInterviewRequest,
    current_user: UserOut = Depends(get_current_user),
):
    """Create a session with a mode and the list of skills to test."""
    # 1. In resume_jd mode a parsed JD is required
    jd_doc = None
    if payload.mode == InterviewMode.resume_jd:
        if not payload.jd_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please add a job description first.",
            )
        jd_doc = await get_owned_jd(payload.jd_id, current_user.id)

    # 2. Load the resume
    try:
        resume_object_id = ObjectId(payload.resume_id)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found",
        )

    resume_doc = await resumes_collection.find_one(
        {"_id": resume_object_id, "user_id": current_user.id}
    )
    if resume_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found",
        )

    raw_text = resume_doc.get("raw_text")
    if not raw_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload your resume again.",
        )

    # 3. Resume analysis (saved at upload; the user's edits are already in it)
    try:
        analysis = resume_doc.get("analysis")
        if not analysis:
            analysis = await analyze_resume(raw_text)
            await resumes_collection.update_one(
                {"_id": resume_object_id},
                {"$set": {"analysis": analysis}},
            )
    except GeminiError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e),
        )

    # 4. Which skills will be tested
    if jd_doc:
        wanted = (
            jd_doc["parsed"]["required_skills"]
            + jd_doc["parsed"]["preferred_skills"]
        )
        skills = add_status(
            build_skill_entries(wanted),
            analysis["skills"],
            raw_text,
        )
    else:
        skills = [{**s, "status": "in_resume"} for s in analysis["skills"]]

    if not skills:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No skills were found to build the test.",
        )

    # 5. Save the session
    session_doc = {
        "user_id": current_user.id,
        "resume_id": payload.resume_id,
        "mode": payload.mode.value,
        "jd_id": payload.jd_id if jd_doc else None,
        "jd_text": jd_doc["jd_text"] if jd_doc else "",
        "domain": analysis["domain"],
        "skills": skills,
        "stage": "setup",
        "created_at": datetime.now(timezone.utc),
    }
    inserted = await sessions_collection.insert_one(session_doc)
    logger.info(
        "session started mode=%s domain=%s skills=%d",
        payload.mode.value,
        analysis["domain"],
        len(skills),
    )

    return StartInterviewResponse(
        session_id=str(inserted.inserted_id),
        mode=payload.mode,
        domain=analysis["domain"],
        skills=skills,
        created_at=session_doc["created_at"],
    )


@router.post("/prepare/{session_id}")
async def prepare_test(
    session_id: str,
    current_user: UserOut = Depends(get_current_user),
):
    """Blueprint (rules) -> pools (Gemini). Saves everything on the server."""
    session_doc = await _get_owned_session(session_id, current_user.id)

    # Already prepared: return the saved summary, no new Gemini calls
    if session_doc.get("stage") == "pools_ready":
        return {
            "session_id": session_id,
            "stage": "pools_ready",
            **summarize(session_doc["blueprint"], session_doc["pools"]),
        }

    skills = session_doc.get("skills")
    if not skills:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This session has no skills. Start the interview again.",
        )

    blueprint = make_blueprint(skills)
    if not blueprint["skills"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="None of the skills can be tested with technical questions.",
        )

    pools = await generate_pools(blueprint["skills"], session_doc.get("domain", "other"))
    ready = [p for p in pools if p["status"] == "ready"]
    if not ready:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Question generation failed for every skill. Please try again.",
        )

    # Project questions: one Gemini call, from the resume's project text only
    resume_doc = await resumes_collection.find_one({"_id": ObjectId(session_doc["resume_id"])})
    parsed = (resume_doc or {}).get("parsed", {})
    project_items = await make_project_items(session_doc, parsed)

    await sessions_collection.update_one(
        {"_id": ObjectId(session_id)},
        {"$set": {
            "blueprint": blueprint,
            "pools": pools,
            "project_items": project_items,
            "stage": "pools_ready",
        }},
    )
    logger.info("pools ready session=%s ready=%d/%d", session_id, len(ready), len(pools))

    return {
        "session_id": session_id,
        "stage": "pools_ready",
        **summarize(blueprint, pools),
    }
async def _serve_next_mcq(session_doc: dict) -> dict:
    """Pick the next question (Python rules) and save it as the current one."""
    pools = session_doc["pools"]
    log = session_doc.get("mcq_log", [])
    total = estimate_total(pools)
    found = find_next(pools, log)

    if found is None:
        await sessions_collection.update_one(
            {"_id": session_doc["_id"]},
            {"$set": {"mcq_done": True, "mcq_current": None}},
        )
        return {"done": True, "answered": len(log), "total": total, "question": None}

    pool, q = found
    await sessions_collection.update_one(
        {"_id": session_doc["_id"]},
        {"$set": {"mcq_current": {
            "skill": pool["skill"],
            "question_id": q["id"],
            "shown_at": datetime.now(timezone.utc),
        }}},
    )
    # The client gets NO correct_answer and NO level
    return {
        "done": False,
        "answered": len(log),
        "total": total,
        "question": {
            "id": q["id"],
            "skill": pool["skill"],
            "question": q["question"],
            "options": q["options"],
        },
    }


def _seconds_since(moment) -> float:
    if moment.tzinfo is None:  # MongoDB returns times without a timezone
        moment = moment.replace(tzinfo=timezone.utc)
    return round((datetime.now(timezone.utc) - moment).total_seconds(), 1)


@router.post("/mcq/begin/{session_id}")
async def begin_adaptive_mcq(session_id: str, current_user: UserOut = Depends(get_current_user)):
    """Start (or resume after a refresh) the adaptive MCQ round."""
    session_doc = await _get_owned_session(session_id, current_user.id)
    if session_doc.get("stage") != "pools_ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Prepare the questions first.",
        )
    return await _serve_next_mcq(session_doc)


@router.post("/mcq/answer")
async def answer_adaptive_mcq(
    payload: AdaptiveAnswerRequest,
    current_user: UserOut = Depends(get_current_user),
):
    """Score one answer on the server, then return the next question."""
    session_doc = await _get_owned_session(payload.session_id, current_user.id)
    current = session_doc.get("mcq_current")

    # Only the question that was just shown can be answered, and only once
    if not current or current["question_id"] != payload.question_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This is not the current question.",
        )

    pool = next(p for p in session_doc["pools"] if p["skill"] == current["skill"])
    q = next(x for x in pool["mcq"] if x["id"] == payload.question_id)
    if payload.selected_option not in q["options"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That option does not belong to this question.",
        )

    is_correct = payload.selected_option == q["correct_answer"]
    entry = {
        "skill": current["skill"],
        "question_id": q["id"],
        "level": q["level"],
        "selected": payload.selected_option,
        "correct": is_correct,
        "seconds": _seconds_since(current["shown_at"]),
        "answered_at": datetime.now(timezone.utc),
    }
    await sessions_collection.update_one(
        {"_id": session_doc["_id"]},
        {"$push": {"mcq_log": entry}, "$set": {"mcq_current": None}},
    )
    logger.info(
        "mcq answer session=%s skill=%s level=%s correct=%s seconds=%s",
        payload.session_id, entry["skill"], entry["level"], is_correct, entry["seconds"],
    )

    session_doc["mcq_log"] = session_doc.get("mcq_log", []) + [entry]
    return await _serve_next_mcq(session_doc)

def _public_descriptive(items: list) -> list:
    return [
        {
            "id": d["id"],
            "kind": d["kind"],
            "label": d.get("skill") or d.get("project"),
            "question": d["question"],
        }
        for d in items
    ]


@router.post("/descriptive/begin/{session_id}")
async def begin_descriptive(session_id: str, current_user: UserOut = Depends(get_current_user)):
    """Build (once) and return the 6 descriptive questions. Safe to call after a refresh."""
    session_doc = await _get_owned_session(session_id, current_user.id)
    if not session_doc.get("mcq_done"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Finish the MCQ round first.",
        )

    items = session_doc.get("descriptive")
    if not items or not items[0].get("kind"):  # not built yet (or old-format data)
        items = assemble_descriptive(session_doc, session_doc.get("project_items", []))
        if not items:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No descriptive questions could be built.",
            )
        await sessions_collection.update_one(
            {"_id": session_doc["_id"]},
            {"$set": {"descriptive": items, "descriptive_started_at": datetime.now(timezone.utc)}},
        )
        logger.info("descriptive built session=%s items=%d", session_id, len(items))

    return {
        "questions": _public_descriptive(items),
        "answered_ids": list(session_doc.get("descriptive_answers", {}).keys()),
    }


@router.post("/descriptive/finish/{session_id}")
async def finish_descriptive(session_id: str, current_user: UserOut = Depends(get_current_user)):
    """Mark the round done once every question is answered or skipped. No scores here."""
    session_doc = await _get_owned_session(session_id, current_user.id)
    items = session_doc.get("descriptive") or []
    answers = session_doc.get("descriptive_answers", {})
    if not items or any(d["id"] not in answers for d in items):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Answer or skip every question first.",
        )
    skipped = sum(1 for a in answers.values() if a.get("answer_type") == "skip")
    await sessions_collection.update_one(
        {"_id": session_doc["_id"]},
        {"$set": {"descriptive_done": True, "descriptive_done_at": datetime.now(timezone.utc)}},
    )
    logger.info("descriptive done session=%s skipped=%d/%d", session_id, skipped, len(items))
    return {"done": True, "total": len(items), "skipped": skipped}

@router.post("/score/{session_id}")
async def score_session(session_id: str, current_user: UserOut = Depends(get_current_user)):
    """Score the whole interview once, save it as session.results, and return it."""
    session_doc = await _get_owned_session(session_id, current_user.id)
    if not session_doc.get("descriptive_done"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Finish the descriptive round first.",
        )

    # Already scored: return the saved results, no new Gemini calls
    if session_doc.get("results"):
        return session_doc["results"]

    try:
        desc_rows = await score_descriptive(
            session_doc["descriptive"], session_doc.get("descriptive_answers", {})
        )
    except GeminiError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Scoring failed. Please try again. ({e})",
        )

    results = build_results(session_doc, desc_rows)
    results["scored_at"] = datetime.now(timezone.utc)

    await sessions_collection.update_one(
        {"_id": session_doc["_id"]},
        {"$set": {"results": results, "stage": "scored"}},
    )
    logger.info(
        "scored session=%s overall=%s mcq=%s desc=%s",
        session_id,
        results["overall"]["score"],
        results["overall"]["mcq_score"],
        results["overall"]["descriptive_score"],
    )
    return results

INTEGRITY_NOTE = (
    "Intervia's integrity monitor helps keep the test fair. It blocks pasting, copying and "
    "right-click on the test pages, requires fullscreen, and records tab switches and time away "
    "with timestamps for every question. The flag is a review signal, not a verdict. "
    "Like any browser-based monitor, it cannot see screenshots, other devices or AI tools."
)


@router.get("/report/{session_id}")
async def get_report(session_id: str, current_user: UserOut = Depends(get_current_user)):
    """Everything the results page needs. Scoring must already be done."""
    session_doc = await _get_owned_session(session_id, current_user.id)
    results = session_doc.get("results")
    if not results:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Finish both rounds first.",
        )
    return {
        "session_id": session_id,
        "mode": session_doc.get("mode"),
        "domain": session_doc.get("domain"),
        "resume_id": session_doc.get("resume_id"),
        "jd_id": session_doc.get("jd_id"),
        "results": results,
        "roadmap": build_roadmap(results["skills"]),
        "integrity": {
            "monitored": bool(session_doc.get("integrity_monitored")),
            "summary": summarize_integrity(session_doc.get("integrity_events", [])),
            "note": INTEGRITY_NOTE,
        },
    }

@router.post("/integrity/{session_id}")
async def log_integrity(
    session_id: str,
    payload: IntegrityBatch,
    current_user: UserOut = Depends(get_current_user),
):
    """Save integrity events silently. Nothing is returned to show the student."""
    session_doc = await _get_owned_session(session_id, current_user.id)
    if len(session_doc.get("integrity_events", [])) >= MAX_EVENTS:
        return {"saved": 0}

    now = datetime.now(timezone.utc)
    events = []
    for e in payload.events[:50]:
        if e.type not in ALLOWED_EVENTS:
            continue
        item = e.model_dump()
        if item["away_seconds"] is not None:
            item["away_seconds"] = max(0.0, min(item["away_seconds"], 3600.0))
        item["received_at"] = now
        events.append(item)
    if not events:
        return {"saved": 0}

    await sessions_collection.update_one(
        {"_id": session_doc["_id"]},
        {"$push": {"integrity_events": {"$each": events}}, "$set": {"integrity_monitored": True}},
    )
    logger.info("integrity session=%s types=%s", session_id, [e["type"] for e in events])
    return {"saved": len(events)}

@router.post("/answer/transcribe")
async def transcribe_only(
    session_id: str,
    file: UploadFile,
    current_user: UserOut = Depends(get_current_user),
):
    """Turn a recording into text without saving an answer. Used for the preview."""
    await _get_owned_session(session_id, current_user.id)

    audio_bytes = await file.read()
    if len(audio_bytes) == 0 or len(audio_bytes) > MAX_AUDIO_SIZE_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid audio file.")

    suffix = os.path.splitext(file.filename or "")[1] or ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name
    try:
        transcript = transcribe_audio(tmp_path)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Transcription failed: {e}")
    finally:
        os.unlink(tmp_path)

    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not hear any speech. Please record again.",
        )
    return {"text": transcript}