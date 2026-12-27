from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import User, Subject, Topic, StudyTask, AIRecommendation, Quiz, QuizQuestion
from app.schemas.coach import AIRecommendationResponse, WhatToStudyNextResponse
from app.services.adaptive_engine import AdaptiveEngineService
from app.services.explainable_ai import ExplainableAIService

router = APIRouter(prefix="/coach", tags=["AI Study Coach & Explainability"])

@router.get("/what-to-study-next", response_model=WhatToStudyNextResponse)
def what_to_study_next(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return AdaptiveEngineService.get_what_to_study_next(user=current_user, db=db)

@router.get("/recommendations", response_model=List[AIRecommendationResponse])
def list_recommendations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return db.query(AIRecommendation).filter(
        AIRecommendation.user_id == current_user.id,
        AIRecommendation.is_active == True
    ).order_by(AIRecommendation.created_at.desc()).all()

@router.get("/explain-task/{task_id}")
def explain_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    task = db.query(StudyTask).filter(
        StudyTask.id == task_id,
        StudyTask.user_id == current_user.id
    ).first()
    if not task:
        raise HTTPException(status_code=404, detail="Study task not found.")

    sub = task.subject
    ex = sub.exams[0] if sub and sub.exams else None
    days = ex.prep_days if ex else None
    top = task.topic
    mastery = top.current_mastery_pct if top else None

    return ExplainableAIService.explain_task_schedule(
        subject_name=sub.name if sub else "Subject",
        topic_name=task.title,
        days_to_exam=days,
        mastery_pct=mastery,
        daily_capacity_hours=current_user.daily_hours_weekday
    )

@router.get("/explain-question/{question_id}")
def explain_question(
    question_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    q = (
        db.query(QuizQuestion)
        .join(Quiz, QuizQuestion.quiz_id == Quiz.id)
        .filter(
            QuizQuestion.id == question_id,
            Quiz.user_id == current_user.id,
        )
        .first()
    )
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")

    return ExplainableAIService.explain_quiz_grounding(
        question_text=q.question_text,
        source_reference=q.source_reference,
        topic_name=q.topic_name
    )
