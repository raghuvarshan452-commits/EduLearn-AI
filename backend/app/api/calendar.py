import logging
from datetime import datetime, timedelta
from app.core.time_utils import utc_now_naive
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import User, Subject, Exam, Topic, Flashcard, StudyCalendar, StudyTask, CalendarAudit
from app.schemas.calendar import (
    StudyCalendarResponse, StudyTaskResponse, StudyTaskCreate, StudyTaskUpdate,
    CalendarGenerateRequest, AdaptCalendarRequest, RescheduleMissedRequest,
    FlashcardSyncResponse,
)
from app.services.adaptive_engine import AdaptiveEngineService
from app.services.learning_metrics_service import (
    compute_due_flashcard_groups,
    sync_due_flashcard_calendar_tasks,
)
from app.utils.date_utils import get_now

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/calendar", tags=["Adaptive Study Calendar"])

@router.get("/active", response_model=StudyCalendarResponse)
def get_active_calendar(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    calendar = db.query(StudyCalendar).filter(
        StudyCalendar.user_id == current_user.id,
        StudyCalendar.is_active == True
    ).first()

    exams = db.query(Exam).filter(Exam.user_id == current_user.id).all()
    if not calendar or (len(calendar.tasks or []) == 0 and len(exams) > 0):
        subjects = db.query(Subject).filter(Subject.user_id == current_user.id).all()
        topics_map = {s.id: db.query(Topic).filter(Topic.subject_id == s.id).all() for s in subjects}
        logger.info(
            "[Calendar] Auto-generating calendar for user_id=%s (exams=%s, subjects=%s)",
            current_user.id, len(exams), len(subjects)
        )
        calendar = AdaptiveEngineService.generate_initial_calendar(
            user=current_user,
            subjects=subjects,
            exams=exams,
            topics_map=topics_map,
            start_date=get_now(),
            db=db
        )
    # Read-only due flashcard summary (Phase 2E.3: NEVER mutate DB during GET requests)
    subjects_all = db.query(Subject).filter(Subject.user_id == current_user.id).all()
    topics_all = db.query(Topic).filter(Topic.user_id == current_user.id).all()
    flashcards_all = db.query(Flashcard).filter(Flashcard.user_id == current_user.id).all()
    due_groups = compute_due_flashcard_groups(flashcards_all, subjects_all, topics_all)

    today_str = utc_now_naive().strftime("%Y-%m-%d")
    scheduled_fc_keys = {
        (t.subject_id, t.topic_id)
        for t in (calendar.tasks or [])
        if t.task_type == "flashcards"
        and t.status not in ("Completed", "Missed")
        and t.scheduled_date >= today_str
    }
    pending_unscheduled = sum(
        g["sm2_due_count"]
        for g in due_groups
        if g["sm2_due_count"] > 0 and (g["subject_id"], g["topic_id"]) not in scheduled_fc_keys
    )

    resp = StudyCalendarResponse.model_validate(calendar)
    resp.due_flashcards_count = sum(g["due_count"] for g in due_groups)
    resp.pending_unscheduled_due_flashcards = pending_unscheduled
    resp.due_flashcard_groups = due_groups

    logger.info(
        "[Calendar] Returning active calendar_id=%s for user_id=%s with tasks=%s (due_fc=%s)",
        calendar.id, current_user.id, len(resp.tasks or []), resp.due_flashcards_count
    )
    return resp


@router.post("/sync-flashcard-reviews", response_model=FlashcardSyncResponse)
def sync_flashcard_reviews_to_calendar(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Explicit, idempotent write endpoint to schedule aggregated SM-2 due flashcard
    review tasks onto the student's active StudyCalendar within daily study capacity.
    """
    calendar = db.query(StudyCalendar).filter(
        StudyCalendar.user_id == current_user.id,
        StudyCalendar.is_active == True,
    ).first()
    if not calendar:
        raise HTTPException(
            status_code=404,
            detail="No active study calendar found. Generate a study calendar first.",
        )

    subjects_all = db.query(Subject).filter(Subject.user_id == current_user.id).all()
    topics_all = db.query(Topic).filter(Topic.user_id == current_user.id).all()
    flashcards_all = db.query(Flashcard).filter(Flashcard.user_id == current_user.id).all()

    result = sync_due_flashcard_calendar_tasks(
        user=current_user,
        active_cal=calendar,
        flashcards=flashcards_all,
        subjects=subjects_all,
        topics=topics_all,
        db=db,
    )
    due_total = sum(g["due_count"] for g in result["due_groups"])
    sched = result["scheduled_count"]
    pending = result["pending_unscheduled_due_cards"]
    if sched > 0:
        msg = f"Scheduled {sched} aggregated flashcard review task(s) within your daily study capacity."
    elif pending > 0:
        msg = f"{pending} due flashcard(s) remain pending because upcoming days are at full study capacity."
    else:
        msg = "All due flashcard reviews are already synchronized with your calendar."

    return FlashcardSyncResponse(
        scheduled_count=sched,
        due_flashcards_count=due_total,
        pending_unscheduled_due_flashcards=pending,
        due_flashcard_groups=result["due_groups"],
        message=msg,
    )

@router.post("/generate", response_model=StudyCalendarResponse)
def generate_calendar(
    req: CalendarGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    start_dt = datetime.strptime(req.start_date, "%Y-%m-%d") if req.start_date else utc_now_naive()
    subjects = db.query(Subject).filter(Subject.user_id == current_user.id).all()
    exams = db.query(Exam).filter(Exam.user_id == current_user.id).all()
    topics_map = {s.id: db.query(Topic).filter(Topic.subject_id == s.id).all() for s in subjects}

    if req.daily_hours_weekday:
        current_user.daily_hours_weekday = req.daily_hours_weekday
    if req.daily_hours_weekend:
        current_user.daily_hours_weekend = req.daily_hours_weekend
    db.commit()

    calendar = AdaptiveEngineService.generate_initial_calendar(
        user=current_user,
        subjects=subjects,
        exams=exams,
        topics_map=topics_map,
        start_date=start_dt,
        db=db
    )
    return calendar

@router.get("/reschedule-preview")
@router.post("/reschedule-preview")
def get_reschedule_preview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    preview = AdaptiveEngineService.get_reschedule_preview(user=current_user, db=db)
    preview.pop("allocated_sessions_raw", None)
    return preview

@router.post("/reschedule-missed")
def reschedule_missed(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return AdaptiveEngineService.reschedule_missed_tasks(user=current_user, db=db)

@router.post("/tasks", response_model=StudyTaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    task_in: StudyTaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a user-scoped study task with ownership, date, duration, priority, and daily capacity validation."""
    subject = db.query(Subject).filter(
        Subject.id == task_in.subject_id,
        Subject.user_id == current_user.id,
    ).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found.")

    topic = None
    if task_in.topic_id is not None:
        topic = db.query(Topic).filter(
            Topic.id == task_in.topic_id,
            Topic.user_id == current_user.id,
            Topic.subject_id == subject.id,
        ).first()
        if not topic:
            raise HTTPException(status_code=404, detail="Topic not found for this subject.")

    title_clean = (task_in.title or "").strip()
    if not title_clean:
        raise HTTPException(status_code=400, detail="Task title cannot be empty.")

    try:
        sched_dt = datetime.strptime(task_in.scheduled_date.strip(), "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid scheduled_date format. Expected YYYY-MM-DD.")

    duration = int(task_in.estimated_duration_min or 0)
    if duration < 5 or duration > 360:
        raise HTTPException(status_code=400, detail="estimated_duration_min must be between 5 and 360 minutes.")

    allowed_priorities = {"High", "Medium", "Low"}
    if task_in.priority not in allowed_priorities:
        raise HTTPException(status_code=400, detail="Invalid priority. Expected High, Medium, or Low.")

    calendar = db.query(StudyCalendar).filter(
        StudyCalendar.user_id == current_user.id,
        StudyCalendar.is_active == True,
    ).first()
    if not calendar:
        now = utc_now_naive()
        calendar = StudyCalendar(
            user_id=current_user.id,
            name="Primary Study Calendar",
            start_date=now,
            end_date=now + timedelta(days=30),
            is_active=True,
        )
        db.add(calendar)
        db.flush()

    # Enforce daily study capacity (weekday vs weekend)
    is_weekend = sched_dt.weekday() >= 5
    daily_limit_min = int((current_user.daily_hours_weekend if is_weekend else current_user.daily_hours_weekday) * 60)
    existing_day_tasks = db.query(StudyTask).filter(
        StudyTask.user_id == current_user.id,
        StudyTask.calendar_id == calendar.id,
        StudyTask.scheduled_date == task_in.scheduled_date.strip(),
        StudyTask.status.notin_(["Completed", "Missed"]),
    ).all()
    used_min = sum(int(t.estimated_duration_min or 0) for t in existing_day_tasks)
    if used_min + duration > daily_limit_min:
        remaining = max(0, daily_limit_min - used_min)
        raise HTTPException(
            status_code=400,
            detail=(
                f"Adding a {duration}-minute task exceeds your daily study capacity "
                f"({daily_limit_min} min; {remaining} min remaining on {task_in.scheduled_date})."
            ),
        )

    new_task = StudyTask(
        calendar_id=calendar.id,
        user_id=current_user.id,
        subject_id=subject.id,
        topic_id=topic.id if topic else None,
        scheduled_date=task_in.scheduled_date.strip(),
        day_name=sched_dt.strftime("%A"),
        title=title_clean,
        task_type=(task_in.task_type or "learn").strip(),
        estimated_duration_min=duration,
        priority=task_in.priority,
        status="Upcoming",
        adaptive_reason=task_in.adaptive_reason or "Manually added by student.",
    )
    db.add(new_task)
    db.add(CalendarAudit(
        user_id=current_user.id,
        event_type="user_edit",
        trigger_description=f"Manually created study task '{title_clean}' on {task_in.scheduled_date}.",
        changes_summary={"action": "create_task", "scheduled_date": task_in.scheduled_date, "duration_min": duration},
    ))
    db.commit()
    db.refresh(new_task)
    return new_task


@router.put("/tasks/{task_id}", response_model=StudyTaskResponse)
def update_task(
    task_id: int,
    task_update: StudyTaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    task = db.query(StudyTask).filter(
        StudyTask.id == task_id,
        StudyTask.user_id == current_user.id
    ).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    if task_update.status is not None:
        task.status = task_update.status
        if task_update.status == "Completed":
            task.completed_at = utc_now_naive()
        elif task_update.status in ("Upcoming", "Postponed", "InProgress", "Missed", "NeedsRevision"):
            task.completed_at = None
    if task_update.scheduled_date is not None:
        task.scheduled_date = task_update.scheduled_date
    if task_update.title is not None:
        task.title = task_update.title
    if task_update.estimated_duration_min is not None:
        task.estimated_duration_min = task_update.estimated_duration_min
    if task_update.priority is not None:
        task.priority = task_update.priority
    if task_update.task_type is not None:
        task.task_type = task_update.task_type

    db.commit()
    db.refresh(task)
    return task


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a student-owned study task without affecting quiz/flashcard learning history."""
    task = db.query(StudyTask).filter(
        StudyTask.id == task_id,
        StudyTask.user_id == current_user.id,
    ).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    task_title = task.title
    sched_date = task.scheduled_date
    db.delete(task)
    db.add(CalendarAudit(
        user_id=current_user.id,
        event_type="user_edit",
        trigger_description=f"Deleted study task '{task_title}' ({sched_date}).",
        changes_summary={"action": "delete_task", "task_id": task_id, "scheduled_date": sched_date},
    ))
    db.commit()

@router.get("/audits")
def get_calendar_audits(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return db.query(CalendarAudit).filter(
        CalendarAudit.user_id == current_user.id
    ).order_by(CalendarAudit.created_at.desc()).limit(15).all()
