"""
Phase 4: Tamil Nadu Class 10 School Mode API Router (/api/v1/school).
- Uses SchoolCorpusService (read-only shared corpus DB) for curriculum & question bank.
- Stores student-specific profile, progress, exams, and study sessions strictly scoped to current_user.id.
- Completely isolated from College Mode tables and endpoints.
"""
from datetime import datetime, timedelta
from app.core.time_utils import utc_now_naive
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import User
from app.models.school_models import (
    SchoolChapterProgress,
    SchoolExamSchedule,
    SchoolGeneratedAnswer,
    SchoolProfile,
    SchoolQuestionProgress,
    SchoolStudySession,
)
from app.schemas.school import (
    ChapterProgressUpdate,
    QuestionPracticeUpdate,
    SchoolExamCreate,
    SchoolPlanGenerateRequest,
    SchoolProfileResponse,
    SchoolProfileUpsert,
    SchoolSessionCreate,
    SchoolSessionUpdate,
)
from app.services.school_answer_intelligence_service import (
    SchoolAnswerIntelligenceService,
    classify_answer_case,
)
from app.services.school_corpus_service import SchoolCorpusService
from app.services.school_grounding_service import SchoolGroundingService

router = APIRouter(prefix="/school", tags=["TN Class 10 School Mode"])

DAY_ABBR = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _serialize_profile(p: SchoolProfile) -> Dict[str, Any]:
    return {
        "id": p.id,
        "user_id": p.user_id,
        "board": p.board,
        "class_level": p.class_level,
        "medium": p.medium,
        "academic_year": p.academic_year,
        "student_name": p.student_name,
        "preferred_study_days": p.preferred_study_days or ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
        "preferred_subjects": p.preferred_subjects or ["Mathematics", "Science", "Social Science", "English", "Tamil"],
        "daily_study_minutes": p.daily_study_minutes,
    }


# ---------------------------------------------------------------------------
# 1. School Academic Profile
# ---------------------------------------------------------------------------
@router.get("/profile")
def get_school_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(SchoolProfile).filter(SchoolProfile.user_id == current_user.id).first()
    if not profile:
        return {"exists": False, "profile": None}
    return {"exists": True, "profile": _serialize_profile(profile)}


@router.put("/profile", response_model=SchoolProfileResponse)
def upsert_school_profile(
    payload: SchoolProfileUpsert,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(SchoolProfile).filter(SchoolProfile.user_id == current_user.id).first()
    if profile:
        profile.board = payload.board
        profile.class_level = payload.class_level
        profile.medium = payload.medium
        profile.academic_year = payload.academic_year.strip()
        profile.student_name = payload.student_name.strip()
        profile.preferred_study_days = payload.preferred_study_days
        profile.preferred_subjects = payload.preferred_subjects
        profile.daily_study_minutes = payload.daily_study_minutes
        profile.updated_at = utc_now_naive()
    else:
        profile = SchoolProfile(
            user_id=current_user.id,
            board=payload.board,
            class_level=payload.class_level,
            medium=payload.medium,
            academic_year=payload.academic_year.strip(),
            student_name=payload.student_name.strip(),
            preferred_study_days=payload.preferred_study_days,
            preferred_subjects=payload.preferred_subjects,
            daily_study_minutes=payload.daily_study_minutes,
        )
        db.add(profile)
    db.commit()
    db.refresh(profile)
    return _serialize_profile(profile)


# ---------------------------------------------------------------------------
# 2. School Mode Dashboard (Real Corpus + Real Student Progress)
# ---------------------------------------------------------------------------
@router.get("/dashboard")
def get_school_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(SchoolProfile).filter(SchoolProfile.user_id == current_user.id).first()
    medium = profile.medium if profile else "English"
    subjects = SchoolCorpusService.get_subjects_overview(medium=medium)

    ch_prog = db.query(SchoolChapterProgress).filter(SchoolChapterProgress.user_id == current_user.id).all()
    q_prog = db.query(SchoolQuestionProgress).filter(SchoolQuestionProgress.user_id == current_user.id).all()
    exams = (
        db.query(SchoolExamSchedule)
        .filter(SchoolExamSchedule.user_id == current_user.id)
        .order_by(SchoolExamSchedule.exam_date.asc())
        .all()
    )
    sessions = (
        db.query(SchoolStudySession)
        .filter(SchoolStudySession.user_id == current_user.id)
        .order_by(SchoolStudySession.scheduled_date.asc())
        .all()
    )

    completed_ch_ids = {c.chapter_id for c in ch_prog if c.status == "completed"}
    in_prog_ch_ids = {c.chapter_id for c in ch_prog if c.status == "in_progress"}

    total_available_chapters = sum(s["chapters_count"] for s in subjects)
    total_available_book_back = sum(s["book_back_count"] for s in subjects)
    total_high_priority = sum(s["high_priority_count"] for s in subjects)

    # Per-subject real completion counts
    ch_done_by_subj: Dict[str, int] = {}
    for c in ch_prog:
        if c.status == "completed":
            ch_done_by_subj[c.subject] = ch_done_by_subj.get(c.subject, 0) + 1

    bb_done_by_subj: Dict[str, int] = {}
    for qp in q_prog:
        if qp.question_source == "book_back" and qp.status == "completed":
            bb_done_by_subj[qp.subject] = bb_done_by_subj.get(qp.subject, 0) + 1

    for s in subjects:
        s["chapters_completed"] = ch_done_by_subj.get(s["subject"], 0)
        s["book_back_completed"] = bb_done_by_subj.get(s["subject"], 0)

    bb_completed = sum(1 for q in q_prog if q.question_source == "book_back" and q.status == "completed")
    bb_incorrect = sum(1 for q in q_prog if q.question_source == "book_back" and q.status == "incorrect")
    rev_sessions_done = sum(1 for s in sessions if s.status == "completed" and s.session_type in ("revision", "important_questions"))
    total_sessions_done = sum(1 for s in sessions if s.status == "completed")

    today_str = utc_now_naive().strftime("%Y-%m-%d")
    today_sessions = [
        {
            "id": s.id,
            "scheduled_date": s.scheduled_date,
            "subject": s.subject,
            "title": s.title,
            "session_type": s.session_type,
            "duration_minutes": s.duration_minutes,
            "status": s.status,
        }
        for s in sessions
        if s.scheduled_date == today_str
    ]

    upcoming_exams = [
        {
            "id": ex.id,
            "subject": ex.subject,
            "exam_name": ex.exam_name,
            "exam_date": ex.exam_date,
            "notes": ex.notes,
        }
        for ex in exams
        if ex.exam_date >= today_str
    ][:5]

    recent_activity = []
    for qp in sorted(q_prog, key=lambda x: x.last_practiced_at or datetime.min, reverse=True)[:5]:
        recent_activity.append({
            "type": "question_practice",
            "subject": qp.subject,
            "detail": f"Practiced {qp.question_source.replace('_', ' ')} question ({qp.status})",
            "timestamp": qp.last_practiced_at.isoformat() if qp.last_practiced_at else "",
        })
    for s in sorted([x for x in sessions if x.status == "completed"], key=lambda x: x.completed_at or datetime.min, reverse=True)[:5]:
        recent_activity.append({
            "type": "study_session",
            "subject": s.subject,
            "detail": f"Completed {s.title} ({s.duration_minutes}m)",
            "timestamp": s.completed_at.isoformat() if s.completed_at else "",
        })
    recent_activity.sort(key=lambda x: x["timestamp"], reverse=True)

    return {
        "profile": _serialize_profile(profile) if profile else None,
        "medium": medium,
        "subjects": subjects,
        "summary": {
            "chapters_completed": len(completed_ch_ids),
            "chapters_in_progress": len(in_prog_ch_ids),
            "chapters_available": total_available_chapters,
            "chapter_completion_pct": round((len(completed_ch_ids) / total_available_chapters) * 100, 1) if total_available_chapters > 0 else None,
            "book_back_completed": bb_completed,
            "book_back_incorrect": bb_incorrect,
            "book_back_available": total_available_book_back,
            "high_priority_questions_available": total_high_priority,
            "sessions_completed": total_sessions_done,
            "revision_sessions_completed": rev_sessions_done,
            "total_planned_sessions": len(sessions),
        },
        "upcoming_exams": upcoming_exams,
        "today_sessions": today_sessions,
        "recent_activity": recent_activity[:6],
        "medium_availability_notice": (
            f"Tamil-medium textbook chapters are available ({total_available_chapters} chapters extracted from OCR; "
            f"{sum(s.get('review_chapters_count', 0) for s in subjects)} formula/OCR-flagged chapter(s) marked for review)."
            if medium == "Tamil" and total_available_chapters > 0
            else (
                "Tamil-medium textbook chapters are currently awaiting OCR validation."
                if medium == "Tamil"
                else None
            )
        ),
    }


# ---------------------------------------------------------------------------
# 3. Subjects & Chapters Explorer
# ---------------------------------------------------------------------------
@router.get("/subjects")
def list_school_subjects(
    medium: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(SchoolProfile).filter(SchoolProfile.user_id == current_user.id).first()
    eff_med = medium or (profile.medium if profile else "English")
    return {"medium": eff_med, "subjects": SchoolCorpusService.get_subjects_overview(medium=eff_med)}


@router.get("/chapters")
def list_school_chapters(
    subject: str = Query(...),
    medium: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(SchoolProfile).filter(SchoolProfile.user_id == current_user.id).first()
    eff_med = medium or (profile.medium if profile else "English")
    data = SchoolCorpusService.get_chapters(subject=subject, medium=eff_med)

    prog_rows = (
        db.query(SchoolChapterProgress)
        .filter(SchoolChapterProgress.user_id == current_user.id, SchoolChapterProgress.subject == subject)
        .all()
    )
    prog_map = {p.chapter_id: p for p in prog_rows}
    for ch in data["chapters"]:
        p = prog_map.get(ch["chapter_id"])
        ch["student_status"] = p.status if p else "not_started"
        ch["target_date"] = p.target_date if p else None
    return data


@router.get("/chapters/{chapter_id}")
def get_school_chapter_detail(
    chapter_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    detail = SchoolCorpusService.get_chapter_detail(chapter_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Chapter not found in verified corpus.")
    p = (
        db.query(SchoolChapterProgress)
        .filter(SchoolChapterProgress.user_id == current_user.id, SchoolChapterProgress.chapter_id == chapter_id)
        .first()
    )
    detail["student_status"] = p.status if p else "not_started"
    detail["target_date"] = p.target_date if p else None
    return detail


@router.post("/chapters/{chapter_id}/study-pack")
def generate_school_chapter_study_pack(
    chapter_id: str,
    current_user: User = Depends(get_current_user),
):
    """Generate a strictly textbook-grounded study pack with SOURCE_VERIFIED / NEEDS_REVIEW provenance."""
    from app.core.rate_limiter import enforce_ai_rate_limit
    enforce_ai_rate_limit(current_user.id, "school_study_pack")
    pack = SchoolGroundingService.generate_chapter_study_pack(chapter_id)
    if pack.get("status") == "NOT_FOUND":
        raise HTTPException(status_code=404, detail=pack["message"])
    return pack


@router.put("/chapters/{chapter_id}/progress")
def update_chapter_progress(
    chapter_id: str,
    payload: ChapterProgressUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(SchoolChapterProgress)
        .filter(SchoolChapterProgress.user_id == current_user.id, SchoolChapterProgress.chapter_id == chapter_id)
        .first()
    )
    now = utc_now_naive()
    if row:
        row.status = payload.status
        row.target_date = payload.target_date
        row.completed_at = now if payload.status == "completed" else None
        row.updated_at = now
    else:
        row = SchoolChapterProgress(
            user_id=current_user.id,
            chapter_id=chapter_id,
            subject=payload.subject,
            medium=payload.medium,
            status=payload.status,
            target_date=payload.target_date,
            completed_at=now if payload.status == "completed" else None,
        )
        db.add(row)
    db.commit()
    return {"chapter_id": chapter_id, "status": row.status, "target_date": row.target_date}


# ---------------------------------------------------------------------------
# 4. Book-Back Practice
# ---------------------------------------------------------------------------
@router.get("/book-back")
def list_book_back_questions(
    subject: Optional[str] = None,
    medium: Optional[str] = None,
    chapter_id: Optional[str] = None,
    question_type: Optional[str] = None,
    marks: Optional[int] = None,
    only_incorrect: bool = False,
    unanswered_only: bool = False,
    for_revision: bool = False,
    limit: int = Query(default=40, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(SchoolProfile).filter(SchoolProfile.user_id == current_user.id).first()
    eff_med = medium or (profile.medium if profile else "English")

    prog_rows = (
        db.query(SchoolQuestionProgress)
        .filter(SchoolQuestionProgress.user_id == current_user.id, SchoolQuestionProgress.question_source == "book_back")
        .all()
    )
    prog_map = {p.question_id: p for p in prog_rows}

    res = SchoolCorpusService.get_book_back_questions(
        subject=subject, medium=eff_med, chapter_id=chapter_id,
        question_type=question_type, marks=marks, limit=limit, offset=offset,
    )
    q_ids = [it["question_id"] for it in res["items"]]
    cached_rows = (
        db.query(SchoolGeneratedAnswer)
        .filter(SchoolGeneratedAnswer.question_id.in_(q_ids))
        .order_by(SchoolGeneratedAnswer.updated_at.desc())
        .all()
        if q_ids
        else []
    )
    cached_map: Dict[str, SchoolGeneratedAnswer] = {}
    for cr in cached_rows:
        if cr.question_id not in cached_map and cr.provenance != "ANSWER_UNAVAILABLE":
            cached_map[cr.question_id] = cr

    enriched = []
    for item in res["items"]:
        p = prog_map.get(item["question_id"])
        item["student_status"] = p.status if p else "unattempted"
        item["attempts_count"] = p.attempts_count if p else 0
        item["answer_case"] = classify_answer_case(item)
        c_ans = cached_map.get(item["question_id"])
        item["has_cached_ai_answer"] = c_ans is not None
        if c_ans is not None and item["answer_case"] in ("GUIDE_PARTIAL", "GUIDE_MISSING"):
            item["cached_provenance"] = c_ans.provenance
        if only_incorrect and item["student_status"] != "incorrect":
            continue
        if unanswered_only and item["student_status"] != "unattempted":
            continue
        if for_revision and item["student_status"] not in ("revision", "incorrect"):
            continue
        enriched.append(item)

    filtered = only_incorrect or unanswered_only or for_revision
    return {"total": len(enriched) if filtered else res["total"], "items": enriched}


@router.post("/book-back/{question_id}/answer")
def resolve_book_back_answer(
    question_id: str,
    force_regenerate: bool = Query(default=False),
    improve_verified: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Intelligent Answer Engine endpoint for Class 10 Book-Back Practice.
    Handles Verified Guide (Case 1), Partial Guide Completion (Case 2), and
    Missing Guide Generation (Case 3) with caching, validation, and rate limiting.
    """
    try:
        return SchoolAnswerIntelligenceService.get_or_generate_answer(
            db=db,
            question_id=question_id,
            user_id=current_user.id,
            force_regenerate=force_regenerate,
            improve_verified=improve_verified,
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(pe))


@router.post("/book-back/{question_id}/practice")
def record_question_practice(
    question_id: str,
    payload: QuestionPracticeUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(SchoolQuestionProgress)
        .filter(SchoolQuestionProgress.user_id == current_user.id, SchoolQuestionProgress.question_id == question_id)
        .first()
    )
    now = utc_now_naive()
    if row:
        row.status = payload.status
        row.attempts_count = (row.attempts_count or 0) + 1
        row.last_practiced_at = now
    else:
        row = SchoolQuestionProgress(
            user_id=current_user.id,
            question_id=question_id,
            question_source=payload.question_source,
            subject=payload.subject,
            chapter_id=payload.chapter_id,
            status=payload.status,
            attempts_count=1,
            last_practiced_at=now,
        )
        db.add(row)
    db.commit()
    return {"question_id": question_id, "status": row.status, "attempts_count": row.attempts_count}


# ---------------------------------------------------------------------------
# 5. Important Question Centre (Phase 3 Exam Intelligence)
# ---------------------------------------------------------------------------
@router.get("/important-questions")
def list_important_questions(
    subject: Optional[str] = None,
    medium: Optional[str] = None,
    chapter_id: Optional[str] = None,
    priority_category: Optional[str] = None,
    marks: Optional[int] = None,
    question_type: Optional[str] = None,
    limit: int = Query(default=40, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(SchoolProfile).filter(SchoolProfile.user_id == current_user.id).first()
    eff_med = medium or (profile.medium if profile else "English")
    return SchoolCorpusService.get_important_questions(
        subject=subject, medium=eff_med, chapter_id=chapter_id,
        priority_category=priority_category, marks=marks, question_type=question_type,
        limit=limit, offset=offset,
    )


# ---------------------------------------------------------------------------
# 6. School Mode Exam Timetable & Personalized Study Planner
# ---------------------------------------------------------------------------
@router.get("/exams")
def list_school_exams(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(SchoolExamSchedule)
        .filter(SchoolExamSchedule.user_id == current_user.id)
        .order_by(SchoolExamSchedule.exam_date.asc())
        .all()
    )
    return [
        {"id": r.id, "subject": r.subject, "exam_name": r.exam_name, "exam_date": r.exam_date, "notes": r.notes}
        for r in rows
    ]


@router.post("/exams")
def create_school_exam(
    payload: SchoolExamCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = SchoolExamSchedule(
        user_id=current_user.id,
        subject=payload.subject.strip(),
        exam_name=payload.exam_name.strip(),
        exam_date=payload.exam_date,
        notes=payload.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "subject": row.subject, "exam_name": row.exam_name, "exam_date": row.exam_date, "notes": row.notes}


@router.delete("/exams/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_school_exam(
    exam_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(SchoolExamSchedule)
        .filter(SchoolExamSchedule.id == exam_id, SchoolExamSchedule.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="School exam not found.")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/planner")
def get_school_planner(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(SchoolStudySession)
        .filter(SchoolStudySession.user_id == current_user.id)
        .order_by(SchoolStudySession.scheduled_date.asc(), SchoolStudySession.id.asc())
        .all()
    )
    return [
        {
            "id": s.id,
            "scheduled_date": s.scheduled_date,
            "day_name": s.day_name,
            "subject": s.subject,
            "chapter_id": s.chapter_id,
            "chapter_title": s.chapter_title,
            "title": s.title,
            "session_type": s.session_type,
            "duration_minutes": s.duration_minutes,
            "status": s.status,
            "completed_at": s.completed_at.isoformat() if s.completed_at else None,
        }
        for s in sessions
    ]


@router.post("/planner/generate")
def generate_school_study_plan(
    payload: SchoolPlanGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(SchoolProfile).filter(SchoolProfile.user_id == current_user.id).first()
    medium = profile.medium if profile else "English"
    pref_days = set(payload.preferred_days or (profile.preferred_study_days if profile else ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]))
    pref_subjects = payload.preferred_subjects or (profile.preferred_subjects if profile else ["Mathematics", "Science", "Social Science", "English"])
    daily_min = payload.daily_study_minutes or (profile.daily_study_minutes if profile else 120)

    if payload.replace_planned:
        db.query(SchoolStudySession).filter(
            SchoolStudySession.user_id == current_user.id,
            SchoolStudySession.status == "planned",
        ).delete()

    # Order subjects by closest upcoming exam first
    exams = (
        db.query(SchoolExamSchedule)
        .filter(SchoolExamSchedule.user_id == current_user.id)
        .order_by(SchoolExamSchedule.exam_date.asc())
        .all()
    )
    exam_order = {ex.subject: idx for idx, ex in enumerate(exams)}
    ordered_subjects = sorted(pref_subjects, key=lambda s: exam_order.get(s, 999))
    if not ordered_subjects:
        ordered_subjects = ["Mathematics", "Science"]

    # Find remaining uncompleted chapters per subject from verified corpus
    completed_ids = {
        c.chapter_id
        for c in db.query(SchoolChapterProgress)
        .filter(SchoolChapterProgress.user_id == current_user.id, SchoolChapterProgress.status == "completed")
        .all()
    }
    remaining_by_subj: Dict[str, List[Dict[str, Any]]] = {}
    for subj in ordered_subjects:
        ch_data = SchoolCorpusService.get_chapters(subject=subj, medium=medium)
        remaining_by_subj[subj] = [c for c in ch_data["chapters"] if c["chapter_id"] not in completed_ids]

    today = utc_now_naive().date()
    created: List[SchoolStudySession] = []
    subj_cursor = 0
    ch_cursor: Dict[str, int] = {s: 0 for s in ordered_subjects}

    for offset in range(payload.horizon_days):
        d = today + timedelta(days=offset)
        day_abbr = DAY_ABBR[d.weekday()]
        if day_abbr not in pref_days:
            continue
        date_str = d.strftime("%Y-%m-%d")
        rem_min = daily_min
        slot_idx = 0
        while rem_min >= 30 and slot_idx < 4:
            subj = ordered_subjects[subj_cursor % len(ordered_subjects)]
            subj_cursor += 1
            dur = min(45, rem_min)
            rem_min -= dur
            slot_idx += 1

            ch_list = remaining_by_subj.get(subj, [])
            if ch_list:
                ch = ch_list[ch_cursor[subj] % len(ch_list)]
                ch_cursor[subj] += 1
                s_type = "chapter_study" if slot_idx == 1 else ("book_back_practice" if slot_idx == 2 else "important_questions")
                title = (
                    f"{subj}: {ch['chapter_title']}"
                    if s_type == "chapter_study"
                    else f"{subj} Book-Back Practice — {ch['chapter_title']}"
                    if s_type == "book_back_practice"
                    else f"{subj} Priority Questions — {ch['chapter_title']}"
                )
                ch_id, ch_title = ch["chapter_id"], ch["chapter_title"]
            else:
                s_type = "revision"
                title = f"{subj}: Textbook Revision & Concept Review"
                ch_id, ch_title = None, None

            sess = SchoolStudySession(
                user_id=current_user.id,
                scheduled_date=date_str,
                day_name=day_abbr,
                subject=subj,
                chapter_id=ch_id,
                chapter_title=ch_title,
                title=title,
                session_type=s_type,
                duration_minutes=dur,
                status="planned",
            )
            db.add(sess)
            created.append(sess)

    db.commit()
    return {"sessions_created": len(created), "horizon_days": payload.horizon_days}


@router.post("/planner/sessions")
def create_school_session(
    payload: SchoolSessionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dt = datetime.strptime(payload.scheduled_date, "%Y-%m-%d")
    sess = SchoolStudySession(
        user_id=current_user.id,
        scheduled_date=payload.scheduled_date,
        day_name=DAY_ABBR[dt.weekday()],
        subject=payload.subject,
        chapter_id=payload.chapter_id,
        chapter_title=payload.chapter_title,
        title=payload.title.strip(),
        session_type=payload.session_type,
        duration_minutes=payload.duration_minutes,
        status="planned",
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return {"id": sess.id, "scheduled_date": sess.scheduled_date, "title": sess.title, "status": sess.status}


@router.put("/planner/sessions/{session_id}")
def update_school_session(
    session_id: int,
    payload: SchoolSessionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sess = (
        db.query(SchoolStudySession)
        .filter(SchoolStudySession.id == session_id, SchoolStudySession.user_id == current_user.id)
        .first()
    )
    if not sess:
        raise HTTPException(status_code=404, detail="Study session not found.")
    if payload.scheduled_date is not None:
        dt = datetime.strptime(payload.scheduled_date, "%Y-%m-%d")
        sess.scheduled_date = payload.scheduled_date
        sess.day_name = DAY_ABBR[dt.weekday()]
    if payload.subject is not None:
        sess.subject = payload.subject
    if payload.title is not None:
        sess.title = payload.title.strip()
    if payload.duration_minutes is not None:
        sess.duration_minutes = payload.duration_minutes
    if payload.status is not None:
        sess.status = payload.status
        sess.completed_at = utc_now_naive() if payload.status == "completed" else None
    db.commit()
    return {"id": sess.id, "status": sess.status, "title": sess.title, "scheduled_date": sess.scheduled_date}


@router.delete("/planner/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_school_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sess = (
        db.query(SchoolStudySession)
        .filter(SchoolStudySession.id == session_id, SchoolStudySession.user_id == current_user.id)
        .first()
    )
    if not sess:
        raise HTTPException(status_code=404, detail="Study session not found.")
    db.delete(sess)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
