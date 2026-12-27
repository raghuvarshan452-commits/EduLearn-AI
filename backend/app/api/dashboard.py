import logging
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import (
    Exam,
    Flashcard,
    FlashcardReview,
    Quiz,
    QuizAttempt,
    StudyMaterial,
    StudyTask,
    Subject,
    Summary,
    Topic,
    User,
)
from app.services.learning_metrics_service import (
    compute_flashcard_performance,
    compute_standardized_mastery,
    compute_study_streak,
    compute_study_time_breakdown,
)
from app.schemas.dashboard import (
    ActivityDayItem,
    DashboardRecentActivity,
    DashboardSummaryResponse,
    DashboardUpcomingExam,
    StudyCapacityData,
)
from app.services.adaptive_engine import AdaptiveEngineService
from app.utils.date_utils import calculate_days_remaining, get_now

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

CORE_TASK_TYPES = {"learn", "summarize"}


def _format_hours(val: float) -> str:
    rounded = round(val, 1)
    if rounded == int(rounded):
        return f"{int(rounded)}h"
    return f"{rounded}h"


def _compute_streak_days(activity_dates: set, today_date) -> int:
    if not activity_dates:
        return 0
    streak = 0
    cursor = today_date
    if cursor not in activity_dates:
        yesterday = today_date - timedelta(days=1)
        if yesterday in activity_dates:
            cursor = yesterday
        else:
            return 0
    while cursor in activity_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = get_now()
    today = now.date()
    today_str = today.strftime("%Y-%m-%d")
    is_weekend = today.weekday() >= 5

    # Fetch strictly user-scoped records
    subjects = db.query(Subject).filter(Subject.user_id == current_user.id).all()
    subject_map = {s.id: s for s in subjects}

    exams = (
        db.query(Exam)
        .filter(Exam.user_id == current_user.id)
        .order_by(Exam.exam_date.asc())
        .all()
    )
    topics = db.query(Topic).filter(Topic.user_id == current_user.id).all()
    tasks = db.query(StudyTask).filter(StudyTask.user_id == current_user.id).all()
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.completed_at.desc())
        .all()
    )
    quizzes = db.query(Quiz).filter(Quiz.user_id == current_user.id).all()
    quiz_map = {q.id: q for q in quizzes}

    total_materials = (
        db.query(StudyMaterial)
        .filter(StudyMaterial.user_id == current_user.id)
        .count()
    )
    total_summaries = (
        db.query(Summary)
        .filter(Summary.user_id == current_user.id)
        .count()
    )
    flashcards = (
        db.query(Flashcard)
        .filter(Flashcard.user_id == current_user.id)
        .all()
    )
    flashcard_reviews = (
        db.query(FlashcardReview)
        .filter(FlashcardReview.user_id == current_user.id)
        .all()
    )
    total_flashcards = len(flashcards)

    # 1. Study Capacity for today
    max_hours = (
        float(current_user.daily_hours_weekend)
        if is_weekend
        else float(current_user.daily_hours_weekday)
    )
    today_tasks = [t for t in tasks if t.scheduled_date == today_str]
    today_scheduled_min = sum((t.estimated_duration_min or 0) for t in today_tasks)
    today_active_hours = round(today_scheduled_min / 60.0, 1)
    active_tasks_today = sum(1 for t in today_tasks if t.status != "Completed")

    study_capacity = StudyCapacityData(
        today_active_hours=today_active_hours,
        max_active_hours=round(max_hours, 1),
        display_capacity=f"{_format_hours(today_active_hours)} / {_format_hours(max_hours)}",
        is_weekend=is_weekend,
    )

    # 2. Standardized Topic Mastery (identical calculation to analytics.py)
    mastery_stats = compute_standardized_mastery(topics)
    topics_assessed_count = mastery_stats["assessed_topics_count"]
    topics_mastered_count = mastery_stats["topics_strong_count"]
    topics_mastered_pct = mastery_stats["topics_strong_pct"]
    overall_quiz_mastery_pct = mastery_stats["overall_quiz_mastery_pct"]

    # 2b. Flashcard Review Performance & Due Cards (strictly separate from quiz mastery)
    fc_stats = compute_flashcard_performance(flashcards, flashcard_reviews, subjects, topics, now=now)

    # 3. Quizzes completed & average score
    quizzes_completed = len(attempts)
    average_quiz_score: Optional[float] = (
        round(sum(a.score_pct for a in attempts) / quizzes_completed, 1)
        if quizzes_completed > 0
        else None
    )

    # 4. 7-day study activity & week-over-week comparison
    completed_tasks = [t for t in tasks if t.status == "Completed"]
    core_by_day: Dict[Any, int] = defaultdict(int)
    rev_by_day: Dict[Any, int] = defaultdict(int)
    active_dates = set()

    for t in completed_tasks:
        dt = t.completed_at.date() if t.completed_at else None
        if dt is None and t.scheduled_date:
            try:
                dt = datetime.strptime(t.scheduled_date, "%Y-%m-%d").date()
            except ValueError:
                dt = None
        if dt is None:
            continue
        active_dates.add(dt)
        mins = t.estimated_duration_min or 0
        if (t.task_type or "").lower() in CORE_TASK_TYPES:
            core_by_day[dt] += mins
        else:
            rev_by_day[dt] += mins

    for a in attempts:
        if a.completed_at:
            active_dates.add(a.completed_at.date())

    study_streak_days = compute_study_streak(
        completed_tasks=completed_tasks,
        quiz_attempts=attempts,
        flashcard_reviews=flashcard_reviews,
        flashcards=flashcards,
        today_date=today,
    )
    study_time_breakdown = compute_study_time_breakdown(completed_tasks, attempts, flashcard_reviews)

    hours_activity_days: List[ActivityDayItem] = []
    this_week_min = 0
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        c_min = core_by_day.get(d, 0)
        r_min = rev_by_day.get(d, 0)
        this_week_min += c_min + r_min
        c_h = round(c_min / 60.0, 2)
        r_h = round(r_min / 60.0, 2)
        hours_activity_days.append(
            ActivityDayItem(
                date=d.strftime("%Y-%m-%d"),
                day_label=d.strftime("%d"),
                weekday=d.strftime("%a"),
                core_hours=c_h,
                revision_hours=r_h,
                total_hours=round(c_h + r_h, 2),
            )
        )

    prev_week_min = 0
    for offset in range(13, 6, -1):
        d = today - timedelta(days=offset)
        prev_week_min += core_by_day.get(d, 0) + rev_by_day.get(d, 0)

    total_hours_this_week = round(this_week_min / 60.0, 1)
    if this_week_min == 0 and prev_week_min == 0:
        week_comparison_text = "No study activity recorded this week yet"
        week_trend_text = "No data"
        week_trend_direction = "neutral"
    elif prev_week_min == 0:
        week_comparison_text = f"{total_hours_this_week}h logged this week"
        week_trend_text = "+100%"
        week_trend_direction = "up"
    else:
        pct_diff = round(((this_week_min - prev_week_min) / prev_week_min) * 100.0)
        if pct_diff > 0:
            week_comparison_text = f"+{pct_diff}% more study time than last week"
            week_trend_text = f"+{pct_diff}%"
            week_trend_direction = "up"
        elif pct_diff < 0:
            week_comparison_text = f"{pct_diff}% vs last week"
            week_trend_text = f"{pct_diff}%"
            week_trend_direction = "down"
        else:
            week_comparison_text = "Same study pace as last week"
            week_trend_text = "0%"
            week_trend_direction = "neutral"

    # 5. Upcoming exams
    upcoming_exams: List[DashboardUpcomingExam] = []
    for ex in exams:
        days_left = calculate_days_remaining(ex.exam_date)
        if days_left < 0:
            continue
        sub = subject_map.get(ex.subject_id)
        urgency = (
            "critical" if days_left <= 3 else ("soon" if days_left <= 7 else "upcoming")
        )
        upcoming_exams.append(
            DashboardUpcomingExam(
                id=ex.id,
                subject_id=ex.subject_id,
                subject_name=sub.name if sub else "Subject",
                exam_date=ex.exam_date.isoformat() if ex.exam_date else "",
                days_remaining=days_left,
                urgency_status=urgency,
            )
        )

    # 6. Next best action (gracefully handles empty accounts)
    next_action: Optional[Dict[str, Any]] = None
    if subjects:
        try:
            rec = AdaptiveEngineService.get_what_to_study_next(user=current_user, db=db)
            if rec is not None:
                next_action = rec.model_dump() if hasattr(rec, "model_dump") else dict(rec)
        except Exception as exc:
            logger.warning("Failed to compute dashboard next_action for user %s: %s", current_user.id, exc)

    # 7. Recent activities (latest 5 across completed tasks and quiz attempts)
    recent_pool: List[tuple] = []
    for a in attempts[:5]:
        qz = quiz_map.get(a.quiz_id)
        sub = subject_map.get(qz.subject_id) if qz else None
        ts = a.completed_at or now
        recent_pool.append(
            (
                ts,
                DashboardRecentActivity(
                    id=f"quiz-{a.id}",
                    type="quiz",
                    title=qz.title if qz else f"Quiz #{a.quiz_id}",
                    subject_name=sub.name if sub else "General",
                    detail=f"Scored {round(a.score_pct)}% ({a.correct_count}/{a.total_questions})",
                    timestamp=ts.isoformat(),
                ),
            )
        )

    sorted_completed = sorted(
        completed_tasks,
        key=lambda t: t.completed_at or t.created_at or now,
        reverse=True,
    )
    for t in sorted_completed[:5]:
        sub = subject_map.get(t.subject_id)
        ts = t.completed_at or t.created_at or now
        recent_pool.append(
            (
                ts,
                DashboardRecentActivity(
                    id=f"task-{t.id}",
                    type="study_session",
                    title=t.title,
                    subject_name=sub.name if sub else "General",
                    detail=f"Completed {t.estimated_duration_min}m session",
                    timestamp=ts.isoformat(),
                ),
            )
        )

    recent_pool.sort(key=lambda pair: pair[0], reverse=True)
    recent_activities = [item for _, item in recent_pool[:5]]

    return DashboardSummaryResponse(
        user_name=current_user.full_name,
        today_date=today_str,
        study_streak_days=study_streak_days,
        study_capacity=study_capacity,
        topics_mastered_pct=topics_mastered_pct,
        topics_mastered_count=topics_mastered_count,
        topics_assessed_count=topics_assessed_count,
        overall_quiz_mastery_pct=overall_quiz_mastery_pct,
        quizzes_completed=quizzes_completed,
        average_quiz_score=average_quiz_score,
        active_tasks_count_today=active_tasks_today,
        total_hours_this_week=total_hours_this_week,
        week_comparison_text=week_comparison_text,
        week_trend_text=week_trend_text,
        week_trend_direction=week_trend_direction,
        hours_activity_days=hours_activity_days,
        upcoming_exams=upcoming_exams,
        next_action=next_action,
        total_materials=total_materials,
        total_summaries=total_summaries,
        total_flashcards=total_flashcards,
        due_flashcards_count=fc_stats["due_cards_count"],
        overdue_flashcards_count=fc_stats["overdue_cards_count"],
        flashcard_review_accuracy_pct=fc_stats["flashcard_review_accuracy_pct"],
        due_flashcard_groups=fc_stats["due_groups"],
        study_time_breakdown=study_time_breakdown,
        recent_activities=recent_activities,
    )
