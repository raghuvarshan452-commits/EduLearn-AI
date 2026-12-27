import os
import shutil
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limiter import enforce_ai_rate_limit
from app.core.security import get_current_user
from app.models.models import User, Subject, Exam, Topic, CalendarAudit
from app.schemas.exam import (
    TimetableUploadResponse, TimetableConfirmResponse, TimetableItem, ExamCreate, ExamUpdate,
    ExamResponse, SubjectResponse, SubjectPriorityScore
)
from app.services.document_parser import DocumentParserService
from app.services.ai_service import AIService
from app.services.adaptive_engine import AdaptiveEngineService
from app.utils.date_utils import parse_date, calculate_days_remaining, get_now
from app.utils.file_security import (
    build_safe_upload_path,
    safe_remove_file,
    save_upload_file_with_limit,
    validate_uploaded_file_content,
)

router = APIRouter(prefix="/exams", tags=["Exams & Timetable"])

@router.post("/upload-timetable", response_model=TimetableUploadResponse)
async def upload_timetable(
    file: Optional[UploadFile] = File(None),
    raw_text: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user)
):
    enforce_ai_rate_limit(current_user.id, "exams_upload_timetable")
    text_to_parse = raw_text or ""
    overall_confidence = 0.95

    if file:
        allowed_exts = {"pdf", "png", "jpg", "jpeg", "webp", "csv", "xlsx", "xls", "txt", "md"}
        file_path, _display_name, ext = build_safe_upload_path(
            upload_dir=settings.UPLOAD_DIR,
            prefix=f"user_{current_user.id}_timetable",
            original_filename=file.filename,
            allowed_exts=allowed_exts,
        )
        try:
            save_upload_file_with_limit(file, file_path)
            validate_uploaded_file_content(file_path, ext, file.content_type)
            try:
                extracted_text, headings, page_count, confidence = DocumentParserService.extract_text_from_file(file_path, ext)
            except Exception:
                raise HTTPException(
                    status_code=400,
                    detail="Unable to read the uploaded timetable file. Please ensure it is a valid, uncorrupted PDF or document."
                )
        finally:
            safe_remove_file(file_path)
        text_to_parse = extracted_text + ("\n" + text_to_parse if text_to_parse else "")
        overall_confidence = confidence

    if not text_to_parse.strip():
        raise HTTPException(
            status_code=400,
            detail="No timetable text or file provided. Please upload a timetable file (PDF, Image, CSV, XLSX) or enter your schedule."
        )

    parsed_items = AIService.parse_timetable(text_to_parse)
    if not parsed_items:
        return TimetableUploadResponse(
            extracted_exams=[],
            confidence_score=0.0,
            message="No upcoming examinations could be extracted. Please check the timetable format or enter your exams manually."
        )

    formatted = []
    for idx, item in enumerate(parsed_items):
        conf = float(item.get("confidence", overall_confidence))
        formatted.append(
            TimetableItem(
                subject_name=item.get("subject_name", "Unknown Subject"),
                subject_code=item.get("subject_code"),
                exam_date=item.get("exam_date", datetime.now().strftime("%Y-%m-%d")),
                day=item.get("day"),
                start_time=item.get("start_time"),
                end_time=item.get("end_time"),
                session=item.get("session"),
                exam_order=int(item.get("exam_order", idx + 1)),
                notes=item.get("notes"),
                syllabus_workload=float(item.get("syllabus_workload", 12.0)),
                confidence=conf,
                is_uncertain=conf < 0.85
            )
        )

    avg_conf = sum(it.confidence or 0.9 for it in formatted) / len(formatted) if formatted else overall_confidence

    return TimetableUploadResponse(
        extracted_exams=formatted,
        confidence_score=round(avg_conf, 2),
        message=f"Extracted {len(formatted)} exams from your timetable. Please review and confirm below."
    )

@router.post("/confirm-timetable", response_model=TimetableConfirmResponse)
def confirm_timetable(
    exams_data: List[TimetableItem],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not exams_data:
        raise HTTPException(status_code=400, detail="No exam items provided for confirmation.")

    colors = ["#2563eb", "#7c3aed", "#db2777", "#059669", "#d97706", "#4f46e5"]
    icons = ["book", "layers", "file-text", "cpu", "database", "code"]

    user_subjects = db.query(Subject).filter(Subject.user_id == current_user.id).all()
    created_exams = []
    seen_subject_ids = set()

    for idx, item in enumerate(exams_data):
        exam_dt = parse_date(item.exam_date)
        if not exam_dt:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid examination date '{item.exam_date}' for {item.subject_name}."
            )

        clean_name = item.subject_name.strip()
        clean_code = (item.subject_code or "").strip() or None

        # Match existing subject by code or case-insensitive name
        subject = None
        if clean_code:
            subject = next((s for s in user_subjects if (s.code or "").strip().lower() == clean_code.lower()), None)
        if not subject:
            subject = next((s for s in user_subjects if s.name.strip().lower() == clean_name.lower()), None)

        if not subject:
            subject = Subject(
                user_id=current_user.id,
                name=clean_name,
                code=clean_code or f"SUB{101+idx}",
                color=colors[idx % len(colors)],
                icon=icons[idx % len(icons)],
                syllabus_workload_estimate=item.syllabus_workload or 12.0,
                target_grade="A"
            )
            db.add(subject)
            db.flush()
            user_subjects.append(subject)

        if subject.id in seen_subject_ids:
            continue
        seen_subject_ids.add(subject.id)

        # Build clean exam note from time/session if available
        time_parts = []
        if item.start_time and item.end_time:
            time_parts.append(f"{item.start_time} - {item.end_time}")
        elif item.start_time:
            time_parts.append(item.start_time)
        if item.session and item.session not in " ".join(time_parts):
            time_parts.append(item.session)
        note_str = " | ".join(time_parts) if time_parts else item.notes

        exam = db.query(Exam).filter(
            Exam.user_id == current_user.id,
            Exam.subject_id == subject.id
        ).first()

        days_remaining = calculate_days_remaining(exam_dt)

        if not exam:
            exam = Exam(
                user_id=current_user.id,
                subject_id=subject.id,
                exam_date=exam_dt,
                exam_order=item.exam_order or (idx + 1),
                prep_days=days_remaining,
                priority_score=50.0,
                status="scheduled",
                notes=note_str
            )
            db.add(exam)
        else:
            exam.exam_date = exam_dt
            exam.exam_order = item.exam_order or exam.exam_order
            exam.prep_days = days_remaining
            if note_str:
                exam.notes = note_str

        db.flush()
        created_exams.append(exam)

    current_user.is_onboarded = True
    db.commit()

    # Automatically generate/update the personalized Study Calendar from the confirmed exams
    all_subjects = db.query(Subject).filter(Subject.user_id == current_user.id).all()
    all_exams = db.query(Exam).filter(Exam.user_id == current_user.id).all()
    topics_map = {s.id: db.query(Topic).filter(Topic.subject_id == s.id).all() for s in all_subjects}

    calendar = AdaptiveEngineService.generate_initial_calendar(
        user=current_user,
        subjects=all_subjects,
        exams=all_exams,
        topics_map=topics_map,
        start_date=get_now(),
        db=db
    )

    for ex in created_exams:
        db.refresh(ex)

    total_needed_hours = sum((s.syllabus_workload_estimate or 12.0) for s in all_subjects)
    capacity_warning = None
    if calendar.total_allocated_hours < total_needed_hours * 0.7:
        capacity_warning = (
            f"Time before exams is tight: {calendar.total_allocated_hours}h scheduled vs "
            f"{round(total_needed_hours, 1)}h estimated workload. High-priority subjects were prioritized."
        )

    return TimetableConfirmResponse(
        exams=created_exams,
        exams_count=len(created_exams),
        sessions_generated=len(calendar.tasks or []),
        capacity_warning=capacity_warning,
        message="Your examination timetable has been saved and your study schedule has been generated successfully."
    )

@router.get("/list", response_model=List[ExamResponse])
def list_exams(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    exams = db.query(Exam).filter(Exam.user_id == current_user.id).order_by(Exam.exam_date.asc()).all()
    return exams

@router.get("/subjects", response_model=List[SubjectResponse])
def list_subjects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return db.query(Subject).filter(Subject.user_id == current_user.id).all()

@router.get("/priorities", response_model=List[SubjectPriorityScore])
def get_priorities(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    subjects = db.query(Subject).filter(Subject.user_id == current_user.id).all()
    exams = db.query(Exam).filter(Exam.user_id == current_user.id).all()
    exam_map = {e.subject_id: e for e in exams}

    results = []
    for s in subjects:
        ex = exam_map.get(s.id)
        topics = db.query(Topic).filter(Topic.subject_id == s.id).all()
        p_data = AdaptiveEngineService.calculate_subject_priority(s, ex, topics, db)
        results.append(SubjectPriorityScore(**p_data))

    results.sort(key=lambda x: x.total_priority_score, reverse=True)
    return results


@router.put("/{exam_id}", response_model=ExamResponse)
def update_exam(
    exam_id: int,
    exam_update: ExamUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update a student-owned Exam record while preserving associated subjects and study tasks."""
    exam = db.query(Exam).filter(
        Exam.id == exam_id,
        Exam.user_id == current_user.id,
    ).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    if exam_update.exam_date is not None:
        exam.exam_date = exam_update.exam_date
        exam.prep_days = calculate_days_remaining(exam_update.exam_date)
    if exam_update.exam_order is not None:
        if exam_update.exam_order < 1:
            raise HTTPException(status_code=400, detail="exam_order must be >= 1.")
        exam.exam_order = exam_update.exam_order
    if exam_update.status is not None:
        allowed = {"scheduled", "completed", "missed"}
        if exam_update.status not in allowed:
            raise HTTPException(status_code=400, detail="Invalid exam status. Expected scheduled, completed, or missed.")
        exam.status = exam_update.status
    if exam_update.notes is not None:
        exam.notes = exam_update.notes

    db.commit()
    db.refresh(exam)
    return exam


@router.delete("/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exam(
    exam_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Delete a student-owned Exam record WITHOUT silently deleting the student's
    Subject, StudyCalendar, or StudyTask learning history.
    """
    exam = db.query(Exam).filter(
        Exam.id == exam_id,
        Exam.user_id == current_user.id,
    ).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    sub_name = exam.subject.name if exam.subject else f"Subject #{exam.subject_id}"
    db.delete(exam)
    db.add(CalendarAudit(
        user_id=current_user.id,
        event_type="user_edit",
        trigger_description=f"Deleted exam schedule for '{sub_name}'. Existing study tasks were preserved.",
        changes_summary={"action": "delete_exam", "exam_id": exam_id, "subject": sub_name},
    ))
    db.commit()
