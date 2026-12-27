"""
End-to-end tests for Timetable Extraction, Confirmation, Persistence,
and Automatic Exam-Based Study Calendar Scheduling.
"""
import io
from datetime import datetime, timedelta
import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.models import User, Subject, Exam, StudyCalendar, StudyTask, Flashcard
from app.api.exams import upload_timetable, confirm_timetable, list_exams
from app.api.calendar import get_active_calendar
from app.schemas.exam import TimetableItem
from app.services.ai_service import AIService


def _make_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def test_timetable_extraction_table_and_confirm_creates_schedule():
    db = _make_db()
    try:
        user = User(email="new_student@edu.ai", full_name="New Student", hashed_password="x", daily_hours_weekday=3.0, daily_hours_weekend=5.0)
        db.add(user)
        db.commit()
        db.refresh(user)

        today = datetime.utcnow().date()
        d1 = (today + timedelta(days=5)).strftime("%d-%m-%Y")
        d2 = (today + timedelta(days=7)).strftime("%d-%m-%Y")
        d3 = (today + timedelta(days=9)).strftime("%d-%m-%Y")
        d4 = (today + timedelta(days=12)).strftime("%d-%m-%Y")

        raw_table = (
            "Subject Subject Code Exam Date Day Time\n"
            f"Mathematics MA2301 {d1} Tuesday 10 AM - 1 PM\n"
            f"Artificial Intelligence CS2304 {d2} Thursday 10 AM - 1 PM\n"
            f"OOPS CS2302 {d3} Saturday 10 AM - 1 PM\n"
            f"ESS ES2301 {d4} Tuesday 10 AM - 1 PM\n"
        )
        parsed = AIService.parse_timetable(raw_table)
        assert len(parsed) == 4
        assert parsed[0]["subject_code"] in {"MA2301", "CS2304", "CS2302", "ES2301"}

        items = [
            TimetableItem(
                subject_name=p["subject_name"],
                subject_code=p.get("subject_code"),
                exam_date=p["exam_date"],
                day=p.get("day"),
                start_time=p.get("start_time"),
                end_time=p.get("end_time"),
                notes=p.get("notes"),
            )
            for p in parsed
        ]

        res = confirm_timetable(exams_data=items, current_user=user, db=db)
        assert res.exams_count == 4
        assert res.sessions_generated > 0
        assert "saved" in res.message.lower()

        persisted_exams = list_exams(current_user=user, db=db)
        assert len(persisted_exams) == 4

        cal = get_active_calendar(current_user=user, db=db)
        assert cal is not None
        assert len(cal.tasks) == res.sessions_generated

        # Scheduling constraint: no study task scheduled after its subject's exam date
        exam_by_sub = {e.subject_id: e.exam_date.date() for e in persisted_exams}
        for t in cal.tasks:
            t_date = datetime.strptime(t.scheduled_date, "%Y-%m-%d").date()
            assert t_date <= exam_by_sub[t.subject_id]
    finally:
        db.close()


def test_existing_user_update_preserves_completed_sessions_and_data():
    db = _make_db()
    try:
        user = User(email="existing@edu.ai", full_name="Existing User", hashed_password="x", is_onboarded=True)
        db.add(user)
        db.flush()

        sub = Subject(user_id=user.id, name="Artificial Intelligence", code="CS2304")
        db.add(sub)
        db.flush()

        fc = Flashcard(user_id=user.id, subject_id=sub.id, question="What is AI?", answer="Simulation of intelligence.")
        db.add(fc)

        old_cal = StudyCalendar(user_id=user.id, name="Old Plan", start_date=datetime.utcnow(), end_date=datetime.utcnow() + timedelta(days=10), is_active=True)
        db.add(old_cal)
        db.flush()

        completed_task = StudyTask(
            calendar_id=old_cal.id,
            user_id=user.id,
            subject_id=sub.id,
            scheduled_date=datetime.utcnow().strftime("%Y-%m-%d"),
            day_name="Today",
            title="Completed AI Session",
            task_type="learn",
            estimated_duration_min=45,
            status="Completed",
            completed_at=datetime.utcnow(),
        )
        db.add(completed_task)
        db.commit()

        new_date = (datetime.utcnow().date() + timedelta(days=8)).strftime("%Y-%m-%d")
        res = confirm_timetable(
            exams_data=[
                TimetableItem(subject_name="Artificial Intelligence", subject_code="CS2304", exam_date=new_date, notes="10 AM - 1 PM"),
                TimetableItem(subject_name="DBMS", subject_code="CS2305", exam_date=(datetime.utcnow().date() + timedelta(days=11)).strftime("%Y-%m-%d")),
            ],
            current_user=user,
            db=db,
        )
        assert res.exams_count == 2
        assert res.sessions_generated > 0

        # Completed session & flashcard must be preserved
        active_cal = get_active_calendar(current_user=user, db=db)
        assert any(t.id == completed_task.id and t.status == "Completed" for t in active_cal.tasks)
        assert db.query(Flashcard).filter(Flashcard.user_id == user.id).count() == 1
    finally:
        db.close()


@pytest.mark.anyio
async def test_invalid_pdf_upload_rejected_cleanly():
    db = _make_db()
    try:
        user = User(email="badpdf@edu.ai", full_name="Bad PDF", hashed_password="x")
        db.add(user)
        db.commit()
        db.refresh(user)

        corrupt_file = UploadFile(filename="corrupt.pdf", file=io.BytesIO(b"not a valid pdf binary"))
        with pytest.raises(HTTPException) as exc_info:
            await upload_timetable(file=corrupt_file, raw_text=None, current_user=user)
        assert exc_info.value.status_code == 400
        assert db.query(Exam).filter(Exam.user_id == user.id).count() == 0
    finally:
        db.close()
