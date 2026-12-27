from datetime import datetime
from typing import List
from collections import defaultdict
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import (
    User, Subject, Topic, Quiz, QuizQuestion, QuizAttempt, QuizResponse,
    Flashcard, FlashcardReview, StudyTask, YouTubeStudyRecord, QuestionBankItem,
)
from app.schemas.analytics import AnalyticsOverviewResponse, TopicAccuracyItem, SubjectProgressItem
from app.services.learning_metrics_service import (
    compute_flashcard_performance,
    compute_standardized_mastery,
    compute_study_streak,
    compute_study_time_breakdown,
)

router = APIRouter(prefix="/analytics", tags=["Learning Analytics"])

@router.get("/overview", response_model=AnalyticsOverviewResponse)
def get_analytics_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    topics = db.query(Topic).filter(Topic.user_id == current_user.id).all()
    subjects = db.query(Subject).filter(Subject.user_id == current_user.id).all()
    quizzes = db.query(Quiz).filter(Quiz.user_id == current_user.id).all()
    attempts = db.query(QuizAttempt).filter(QuizAttempt.user_id == current_user.id).order_by(QuizAttempt.completed_at.asc()).all()
    flashcards = db.query(Flashcard).filter(Flashcard.user_id == current_user.id).all()
    flashcard_reviews = db.query(FlashcardReview).filter(FlashcardReview.user_id == current_user.id).all()
    completed_tasks = db.query(StudyTask).filter(
        StudyTask.user_id == current_user.id,
        StudyTask.status == "Completed"
    ).all()

    subject_map = {s.id: s for s in subjects}
    quiz_map = {q.id: q for q in quizzes}

    # Standardized Quiz-based Mastery (identical calculation to dashboard.py)
    mastery_stats = compute_standardized_mastery(topics)
    overall_quiz_mastery_pct = mastery_stats["overall_quiz_mastery_pct"]
    overall_mastery = overall_quiz_mastery_pct if overall_quiz_mastery_pct is not None else 0.0

    # Standardized Study Time Breakdown (actual recorded vs estimated task duration)
    time_breakdown = compute_study_time_breakdown(completed_tasks, attempts, flashcard_reviews)
    total_study_minutes = time_breakdown["total_study_minutes"]
    total_hours = time_breakdown["total_hours_studied"]

    avg_score = round(sum(a.score_pct for a in attempts) / len(attempts), 1) if attempts else 0.0
    mastered_cards = sum(1 for f in flashcards if f.is_known)

    weak_items = []
    developing_items = []
    strong_items = []
    not_assessed_items = []

    for t in topics:
        sub_obj = subject_map.get(t.subject_id)
        sub_name = sub_obj.name if sub_obj else "Subject"
        item = TopicAccuracyItem(
            topic_id=t.id,
            topic_name=t.name,
            subject_id=t.subject_id,
            subject_name=sub_name,
            accuracy_pct=t.current_mastery_pct,
            total_attempts=t.total_questions_attempted or 0,
            status=t.status or "Not Assessed"
        )
        if t.status == "Strong" or (t.current_mastery_pct is not None and t.current_mastery_pct >= 75.0):
            strong_items.append(item)
        elif t.status == "Developing" or (t.current_mastery_pct is not None and 50.0 <= t.current_mastery_pct < 75.0):
            developing_items.append(item)
        elif t.status == "Weak" or (t.current_mastery_pct is not None and t.current_mastery_pct < 50.0):
            weak_items.append(item)
        else:
            not_assessed_items.append(item)

    from app.utils.date_utils import calculate_days_remaining, get_now
    now = get_now()
    sub_progress = []
    for s in subjects:
        s_topics = [t for t in topics if t.subject_id == s.id]
        s_assessed = [t for t in s_topics if t.current_mastery_pct is not None and (t.total_questions_attempted or 0) >= 3]
        s_mastery = round(sum(t.current_mastery_pct for t in s_assessed) / len(s_assessed), 1) if s_assessed else 0.0
        ex = s.exams[0] if s.exams else None
        days_left = calculate_days_remaining(ex.exam_date) if ex else None

        sub_progress.append(SubjectProgressItem(
            subject_id=s.id,
            subject_name=s.name,
            subject_color=s.color,
            exam_date=ex.exam_date if ex else None,
            has_exam=ex is not None,
            days_remaining=days_left,
            progress_pct=s_mastery,
            assessed_topics_count=len(s_assessed),
            weak_topics_count=sum(1 for t in s_topics if t.status == "Weak"),
            developing_topics_count=sum(1 for t in s_topics if t.status == "Developing"),
            strong_topics_count=sum(1 for t in s_topics if t.status == "Strong"),
            total_topics_count=len(s_topics)
        ))

    score_history = []
    for a in attempts:
        qz = quiz_map.get(a.quiz_id)
        sub = subject_map.get(qz.subject_id) if qz else None
        score_history.append({
            "attempt_id": a.id,
            "quiz_id": a.quiz_id,
            "quiz_title": qz.title if qz else f"Quiz #{a.quiz_id}",
            "subject_name": sub.name if sub else "General",
            "score_pct": a.score_pct,
            "date": a.completed_at.strftime("%b %d") if a.completed_at else "",
            "completed_at": a.completed_at.isoformat() if a.completed_at else "",
        })

    # Study activity grouped by date from actual completed study tasks
    daily_minutes = defaultdict(int)
    for t in completed_tasks:
        dt = t.completed_at.date() if t.completed_at else None
        if dt is None and t.scheduled_date:
            try:
                dt = datetime.strptime(t.scheduled_date, "%Y-%m-%d").date()
            except ValueError:
                dt = None
        if dt is not None:
            daily_minutes[dt] += (t.estimated_duration_min or 0)

    study_activity_history = [
        {
            "date": dt.isoformat(),
            "label": dt.strftime("%b %d"),
            "minutes": mins,
            "hours": round(mins / 60.0, 2),
        }
        for dt, mins in sorted(daily_minutes.items())
    ]

    # Recent learning activity from actual records
    recent_events = []
    for a in attempts:
        if not a.completed_at:
            continue
        qz = quiz_map.get(a.quiz_id)
        sub = subject_map.get(qz.subject_id) if qz else None
        recent_events.append({
            "id": f"quiz-{a.id}",
            "type": "quiz",
            "title": qz.title if qz else f"Quiz #{a.quiz_id}",
            "subject_name": sub.name if sub else "General",
            "detail": f"Scored {a.score_pct}% ({a.correct_count}/{a.total_questions})",
            "score_pct": a.score_pct,
            "date": a.completed_at.strftime("%b %d, %Y"),
            "timestamp": a.completed_at.isoformat(),
        })

    for t in completed_tasks:
        dt = t.completed_at
        if not dt:
            continue
        sub = subject_map.get(t.subject_id) if t.subject_id else None
        recent_events.append({
            "id": f"task-{t.id}",
            "type": "study_session",
            "title": t.title,
            "subject_name": sub.name if sub else "General",
            "detail": f"Completed {t.estimated_duration_min} min study session",
            "score_pct": None,
            "date": dt.strftime("%b %d, %Y"),
            "timestamp": dt.isoformat(),
        })

    for f in flashcards:
        if not f.last_reviewed_at:
            continue
        sub = subject_map.get(f.subject_id) if f.subject_id else None
        recent_events.append({
            "id": f"card-{f.id}",
            "type": "flashcard",
            "title": "Flashcard Practice",
            "subject_name": sub.name if sub else "General",
            "detail": f"Reviewed card ({'Known' if f.is_known else 'Practicing'})",
            "score_pct": None,
            "date": f.last_reviewed_at.strftime("%b %d, %Y"),
            "timestamp": f.last_reviewed_at.isoformat(),
        })

    recent_events.sort(key=lambda x: x["timestamp"], reverse=True)
    recent_activity = recent_events[:10]

    # Standardized Study Streak (completed tasks + quiz attempts + flashcard reviews, deduplicated per day)
    streak = compute_study_streak(
        completed_tasks=completed_tasks,
        quiz_attempts=attempts,
        flashcard_reviews=flashcard_reviews,
        flashcards=flashcards,
        today_date=now.date(),
    )

    # Separate Flashcard Review Performance (never overwrites Quiz-based Topic mastery)
    fc_stats = compute_flashcard_performance(flashcards, flashcard_reviews, subjects, topics, now=now)

    yt_records = db.query(YouTubeStudyRecord).filter(YouTubeStudyRecord.user_id == current_user.id).all()
    yt_flashcards = [f for f in flashcards if f.source_type == "youtube"]
    yt_quiz_ids = {q.id for q in quizzes if q.source_type == "youtube"}
    yt_attempts = [a for a in attempts if a.quiz_id in yt_quiz_ids]
    youtube_stats = {
        "videos_processed": len(yt_records),
        "youtube_flashcards_count": len(yt_flashcards),
        "youtube_flashcards_mastered": sum(1 for f in yt_flashcards if f.is_known),
        "youtube_quizzes_completed": len(yt_attempts),
        "youtube_avg_quiz_score": round(sum(a.score_pct for a in yt_attempts) / len(yt_attempts), 1) if yt_attempts else 0.0,
        "document_flashcards_count": len(flashcards) - len(yt_flashcards),
        "document_quizzes_completed": len(attempts) - len(yt_attempts),
    }

    # Question Bank Analytics (Phase 2E.5 — strictly from actual stored records, never fabricated)
    qb_items = db.query(QuestionBankItem).filter(QuestionBankItem.user_id == current_user.id).all()
    topic_map = {t.id: t for t in topics}
    qb_by_subject_counts = defaultdict(int)
    qb_by_topic_counts = defaultdict(int)
    qb_by_marks = defaultdict(int)
    qb_by_source_cls = {"SOURCE_VERIFIED": 0, "AI_ENRICHED": 0, "UNKNOWN": 0}
    for qb in qb_items:
        qb_by_subject_counts[qb.subject_id] += 1
        if qb.topic_id is not None:
            qb_by_topic_counts[qb.topic_id] += 1
        qb_by_marks[qb.mark_allocation or "Unspecified"] += 1
        cls_key = qb.source_classification if qb.source_classification in qb_by_source_cls else "UNKNOWN"
        qb_by_source_cls[cls_key] += 1

    qb_quiz_ids = {q.id for q in quizzes if q.source_type == "question_bank"}
    if quizzes:
        linked_qq_quiz_ids = {
            row[0]
            for row in db.query(QuizQuestion.quiz_id).filter(
                QuizQuestion.quiz_id.in_([q.id for q in quizzes]),
                QuizQuestion.source_question_id.isnot(None),
            ).distinct().all()
        }
        qb_quiz_ids |= linked_qq_quiz_ids

    qb_attempts = [a for a in attempts if a.quiz_id in qb_quiz_ids]
    qb_attempt_ids = [a.id for a in qb_attempts]
    qb_responses_count = (
        db.query(QuizResponse).filter(QuizResponse.attempt_id.in_(qb_attempt_ids)).count()
        if qb_attempt_ids
        else 0
    )

    question_bank_stats = {
        "total_questions": len(qb_items),
        "by_subject": [
            {
                "subject_id": sid,
                "subject_name": subject_map[sid].name if sid in subject_map else f"Subject #{sid}",
                "count": cnt,
            }
            for sid, cnt in sorted(qb_by_subject_counts.items())
        ],
        "by_topic": [
            {
                "topic_id": tid,
                "topic_name": topic_map[tid].name if tid in topic_map else f"Topic #{tid}",
                "subject_id": topic_map[tid].subject_id if tid in topic_map else None,
                "count": cnt,
            }
            for tid, cnt in sorted(qb_by_topic_counts.items())
        ],
        "by_mark_allocation": dict(qb_by_marks),
        "by_source_classification": qb_by_source_cls,
        "linked_flashcards_count": sum(1 for f in flashcards if f.source_question_id is not None),
        "question_bank_quiz_attempts": len(qb_attempts),
        "question_bank_responses_count": qb_responses_count,
    }

    return AnalyticsOverviewResponse(
        overall_mastery_pct=overall_mastery,
        overall_quiz_mastery_pct=overall_quiz_mastery_pct,
        topics_strong_count=mastery_stats["topics_strong_count"],
        topics_strong_pct=mastery_stats["topics_strong_pct"],
        assessed_topics_count=mastery_stats["assessed_topics_count"],
        study_streak_days=streak,
        total_hours_studied=total_hours,
        total_study_minutes=total_study_minutes,
        study_time_breakdown=time_breakdown,
        quizzes_completed=len(attempts),
        average_quiz_score=avg_score,
        flashcards_mastered=mastered_cards,
        flashcard_stats=fc_stats,
        weak_topics=weak_items,
        developing_topics=developing_items,
        strong_topics=strong_items,
        not_assessed_topics=not_assessed_items,
        subject_progress=sub_progress,
        quiz_score_history=score_history,
        study_activity_history=study_activity_history,
        recent_activity=recent_activity,
        youtube_stats=youtube_stats,
        question_bank_stats=question_bank_stats,
    )
