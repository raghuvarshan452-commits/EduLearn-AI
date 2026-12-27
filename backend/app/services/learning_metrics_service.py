"""
Shared Learning Metrics, Flashcard Due-Date Aggregation & Calendar Sync Service (Phase 2E.2).

Single source of truth for Dashboard, Analytics, and Calendar so that:
  - Study streaks consistently include completed tasks, quiz attempts, and persisted
    flashcard reviews (deduplicated per calendar day, never counting future dates).
  - Quiz-based examination mastery (Topic.current_mastery_pct) remains strictly
    separate from Flashcard Review Accuracy.
  - Study time clearly distinguishes actual recorded duration (QuizAttempt + recorded
    FlashcardReview durations) from estimated StudyTask durations without fabricating data.
  - Due SM-2 flashcards are aggregated per (subject_id, topic_id) and synced to
    StudyCalendar without duplicates or exceeding weekday/weekend daily capacity.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.time_utils import utc_now_naive
from app.models.models import (
    Flashcard,
    FlashcardReview,
    QuizAttempt,
    StudyCalendar,
    StudyTask,
    Subject,
    Topic,
    User,
)


def compute_study_streak(
    completed_tasks: List[StudyTask],
    quiz_attempts: List[QuizAttempt],
    flashcard_reviews: List[FlashcardReview],
    flashcards: List[Flashcard],
    today_date: date,
) -> int:
    """
    Compute consecutive active study days ending today (or yesterday if no activity yet today).

    Rules:
      - Includes completed StudyTasks, QuizAttempts, FlashcardReviews, and historical
        Flashcard.last_reviewed_at timestamps.
      - Each calendar day is counted at most once regardless of how many activities occurred.
      - Future-dated timestamps (> today_date) are ignored so they can never inflate streaks.
    """
    activity_dates = set()

    for t in completed_tasks or []:
        dt = t.completed_at.date() if t.completed_at else None
        if dt is None and t.scheduled_date:
            try:
                dt = datetime.strptime(t.scheduled_date, "%Y-%m-%d").date()
            except ValueError:
                dt = None
        if dt is not None and dt <= today_date:
            activity_dates.add(dt)

    for a in quiz_attempts or []:
        if a.completed_at:
            d = a.completed_at.date()
            if d <= today_date:
                activity_dates.add(d)

    for r in flashcard_reviews or []:
        if r.reviewed_at:
            d = r.reviewed_at.date()
            if d <= today_date:
                activity_dates.add(d)

    # Preserve historical flashcard review dates recorded prior to FlashcardReview table
    for f in flashcards or []:
        if f.last_reviewed_at:
            d = f.last_reviewed_at.date()
            if d <= today_date:
                activity_dates.add(d)

    if not activity_dates:
        return 0

    cursor = today_date
    if cursor not in activity_dates:
        yesterday = today_date - timedelta(days=1)
        if yesterday in activity_dates:
            cursor = yesterday
        else:
            return 0

    streak = 0
    while cursor in activity_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def compute_standardized_mastery(topics: List[Topic]) -> Dict[str, Any]:
    """
    Compute standardized, clearly separated examination mastery metrics from Topic records.
    Never conflates flashcard review accuracy with quiz-based examination mastery.
    """
    assessed = [
        t
        for t in (topics or [])
        if t.current_mastery_pct is not None and (t.total_questions_attempted or 0) >= 3
    ]
    assessed_count = len(assessed)
    overall_quiz_mastery_pct: Optional[float] = (
        round(sum(float(t.current_mastery_pct) for t in assessed) / assessed_count, 1)
        if assessed_count > 0
        else None
    )
    strong_count = sum(
        1
        for t in assessed
        if t.status == "Strong" or (t.current_mastery_pct or 0.0) >= 75.0
    )
    topics_strong_pct: Optional[float] = (
        round((strong_count / assessed_count) * 100.0, 1)
        if assessed_count > 0
        else None
    )
    return {
        "assessed_topics_count": assessed_count,
        "overall_quiz_mastery_pct": overall_quiz_mastery_pct,
        "topics_strong_count": strong_count,
        "topics_strong_pct": topics_strong_pct,
    }


def compute_due_flashcard_groups(
    flashcards: List[Flashcard],
    subjects: List[Subject],
    topics: List[Topic],
    now: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """
    Identify flashcards due for SM-2 review (next_review_at <= now or unreviewed)
    and aggregate them by (subject_id, topic_id).
    """
    now = now or utc_now_naive()
    today_start = datetime(now.year, now.month, now.day)
    subject_map = {s.id: s for s in (subjects or [])}
    topic_map = {t.id: t for t in (topics or [])}

    grouped: Dict[Tuple[int, Optional[int]], Dict[str, Any]] = {}
    for f in flashcards or []:
        is_due = f.next_review_at is None or f.next_review_at <= now
        if not is_due:
            continue
        is_sm2_scheduled_due = f.next_review_at is not None and f.next_review_at <= now
        is_overdue = f.next_review_at is not None and f.next_review_at < today_start

        key = (f.subject_id, f.topic_id)
        if key not in grouped:
            sub = subject_map.get(f.subject_id)
            top = topic_map.get(f.topic_id) if f.topic_id else None
            grouped[key] = {
                "subject_id": f.subject_id,
                "subject_name": sub.name if sub else "Subject",
                "topic_id": f.topic_id,
                "topic_name": top.name if top else None,
                "due_count": 0,
                "sm2_due_count": 0,
                "overdue_count": 0,
                "earliest_due_at": None,
            }
        entry = grouped[key]
        entry["due_count"] += 1
        if is_sm2_scheduled_due:
            entry["sm2_due_count"] += 1
        if is_overdue:
            entry["overdue_count"] += 1
        if f.next_review_at is not None:
            if entry["earliest_due_at"] is None or f.next_review_at < entry["earliest_due_at"]:
                entry["earliest_due_at"] = f.next_review_at

    result = []
    for entry in grouped.values():
        earliest = entry["earliest_due_at"]
        result.append({
            **entry,
            "earliest_due_at": earliest.isoformat() if earliest else None,
        })
    result.sort(key=lambda x: (-x["overdue_count"], -x["due_count"], x["subject_name"]))
    return result


def compute_flashcard_performance(
    flashcards: List[Flashcard],
    flashcard_reviews: List[FlashcardReview],
    subjects: List[Subject],
    topics: List[Topic],
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Compute Flashcard Review Performance strictly separate from Quiz-based Mastery.
    """
    now = now or utc_now_naive()
    due_groups = compute_due_flashcard_groups(flashcards, subjects, topics, now=now)
    due_total = sum(g["due_count"] for g in due_groups)
    overdue_total = sum(g["overdue_count"] for g in due_groups)

    total_reviews = len(flashcard_reviews or [])
    correct_reviews = sum(1 for r in (flashcard_reviews or []) if r.is_correct)
    incorrect_reviews = total_reviews - correct_reviews
    accuracy_pct: Optional[float] = (
        round((correct_reviews / total_reviews) * 100.0, 1) if total_reviews > 0 else None
    )

    # Per-topic flashcard review summary (strictly separate from Topic.current_mastery_pct)
    topic_map = {t.id: t for t in (topics or [])}
    subject_map = {s.id: s for s in (subjects or [])}
    cards_by_topic: Dict[int, List[Flashcard]] = defaultdict(list)
    reviews_by_topic: Dict[int, List[FlashcardReview]] = defaultdict(list)

    for f in flashcards or []:
        if f.topic_id is not None:
            cards_by_topic[f.topic_id].append(f)
    for r in flashcard_reviews or []:
        if r.topic_id is not None:
            reviews_by_topic[r.topic_id].append(r)

    topic_ids = sorted(set(cards_by_topic.keys()) | set(reviews_by_topic.keys()))
    topic_progress = []
    for tid in topic_ids:
        t_obj = topic_map.get(tid)
        t_cards = cards_by_topic.get(tid, [])
        t_revs = reviews_by_topic.get(tid, [])
        t_corr = sum(1 for r in t_revs if r.is_correct)
        t_due = sum(1 for c in t_cards if c.next_review_at is None or c.next_review_at <= now)
        sub_id = t_obj.subject_id if t_obj else (t_cards[0].subject_id if t_cards else t_revs[0].subject_id)
        sub_obj = subject_map.get(sub_id)
        topic_progress.append({
            "topic_id": tid,
            "topic_name": t_obj.name if t_obj else f"Topic #{tid}",
            "subject_id": sub_id,
            "subject_name": sub_obj.name if sub_obj else "Subject",
            "total_cards": len(t_cards),
            "mastered_cards": sum(1 for c in t_cards if c.is_known),
            "due_cards": t_due,
            "total_reviews": len(t_revs),
            "correct_reviews": t_corr,
            "incorrect_reviews": len(t_revs) - t_corr,
            "review_accuracy_pct": round((t_corr / len(t_revs)) * 100.0, 1) if t_revs else None,
        })

    return {
        "total_cards": len(flashcards or []),
        "mastered_cards": sum(1 for f in (flashcards or []) if f.is_known),
        "due_cards_count": due_total,
        "overdue_cards_count": overdue_total,
        "total_reviews": total_reviews,
        "correct_reviews": correct_reviews,
        "incorrect_reviews": incorrect_reviews,
        "flashcard_review_accuracy_pct": accuracy_pct,
        "due_groups": due_groups,
        "topic_flashcard_progress": topic_progress,
    }


def compute_study_time_breakdown(
    completed_tasks: List[StudyTask],
    quiz_attempts: List[QuizAttempt],
    flashcard_reviews: List[FlashcardReview],
) -> Dict[str, Any]:
    """
    Distinguish actual recorded study duration from estimated task duration.
    Never fabricates flashcard duration when duration_seconds is None.
    """
    estimated_task_minutes = sum(max(0, int(t.estimated_duration_min or 0)) for t in (completed_tasks or []))
    recorded_quiz_seconds = sum(max(0, int(a.duration_seconds or 0)) for a in (quiz_attempts or []))
    recorded_flashcard_seconds = sum(
        max(0, int(r.duration_seconds))
        for r in (flashcard_reviews or [])
        if r.duration_seconds is not None and r.duration_seconds > 0
    )
    recorded_quiz_minutes = round(recorded_quiz_seconds / 60.0, 1)
    recorded_flashcard_minutes = round(recorded_flashcard_seconds / 60.0, 1)
    actual_recorded_minutes = round((recorded_quiz_seconds + recorded_flashcard_seconds) / 60.0, 1)
    combined_minutes = int(round(estimated_task_minutes + actual_recorded_minutes))

    return {
        "estimated_task_minutes": estimated_task_minutes,
        "recorded_quiz_minutes": recorded_quiz_minutes,
        "recorded_flashcard_minutes": recorded_flashcard_minutes,
        "actual_recorded_minutes": actual_recorded_minutes,
        "total_study_minutes": combined_minutes,
        "total_hours_studied": round(combined_minutes / 60.0, 1),
    }


def sync_due_flashcard_calendar_tasks(
    user: User,
    active_cal: Optional[StudyCalendar],
    flashcards: List[Flashcard],
    subjects: List[Subject],
    topics: List[Topic],
    db: Session,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Schedule at most ONE aggregated flashcard review task per due (subject_id, topic_id)
    group (for cards whose SM-2 ``next_review_at <= now``).

    Safety guarantees:
      - Never creates a separate task per individual card.
      - Never duplicates an existing uncompleted flashcard task for the same subject/topic.
      - Strictly respects weekday/weekend daily capacity; if full, preserves the due
        cards as ``pending_unscheduled_due_cards`` instead of exceeding capacity.
      - Never modifies completed tasks.
    """
    now = now or utc_now_naive()
    due_groups = compute_due_flashcard_groups(flashcards, subjects, topics, now=now)
    sm2_due_groups = [g for g in due_groups if g["sm2_due_count"] > 0]

    scheduled_tasks: List[StudyTask] = []
    pending_unscheduled_due_cards = 0

    if not active_cal or not sm2_due_groups:
        return {
            "scheduled_count": 0,
            "pending_unscheduled_due_cards": sum(g["sm2_due_count"] for g in sm2_due_groups),
            "due_groups": due_groups,
        }

    today_dt = datetime(now.year, now.month, now.day)
    today_str = today_dt.strftime("%Y-%m-%d")

    existing_uncompleted = db.query(StudyTask).filter(
        StudyTask.user_id == user.id,
        StudyTask.calendar_id == active_cal.id,
        StudyTask.status.notin_(["Completed", "Missed"]),
    ).all()

    # Track already-scheduled flashcard tasks by (subject_id, topic_id)
    existing_fc_keys = {
        (t.subject_id, t.topic_id)
        for t in existing_uncompleted
        if t.task_type == "flashcards" and t.scheduled_date >= today_str
    }

    # Track daily used minutes across the next 3 days
    used_by_date: Dict[str, int] = defaultdict(int)
    for t in existing_uncompleted:
        used_by_date[t.scheduled_date] += int(t.estimated_duration_min or 0)

    for grp in sm2_due_groups:
        key = (grp["subject_id"], grp["topic_id"])
        if key in existing_fc_keys:
            continue

        due_cnt = grp["sm2_due_count"]
        duration_min = min(30, max(15, due_cnt * 2))

        placed = False
        for offset in range(3):
            cand_dt = today_dt + timedelta(days=offset)
            cand_str = cand_dt.strftime("%Y-%m-%d")
            is_wknd = cand_dt.weekday() >= 5
            daily_limit = int((user.daily_hours_weekend if is_wknd else user.daily_hours_weekday) * 60)

            if used_by_date[cand_str] + duration_min <= daily_limit:
                label = grp["topic_name"] or "Due Flashcards"
                task = StudyTask(
                    calendar_id=active_cal.id,
                    user_id=user.id,
                    subject_id=grp["subject_id"],
                    topic_id=grp["topic_id"],
                    scheduled_date=cand_str,
                    day_name=cand_dt.strftime("%A"),
                    title=f"{grp['subject_name']}: {label} Flashcard Review ({due_cnt} due)",
                    task_type="flashcards",
                    estimated_duration_min=duration_min,
                    priority="High" if grp["overdue_count"] > 0 else "Medium",
                    status="Upcoming",
                    adaptive_reason=f"SM-2 spaced repetition: {due_cnt} flashcard(s) due for review.",
                )
                db.add(task)
                scheduled_tasks.append(task)
                used_by_date[cand_str] += duration_min
                existing_fc_keys.add(key)
                placed = True
                break

        if not placed:
            pending_unscheduled_due_cards += due_cnt

    if scheduled_tasks:
        db.commit()

    return {
        "scheduled_count": len(scheduled_tasks),
        "pending_unscheduled_due_cards": pending_unscheduled_due_cards,
        "due_groups": due_groups,
    }
