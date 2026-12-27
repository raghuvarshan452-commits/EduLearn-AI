"""
Authenticated Independent Question Bank API (Phase 2E.5).

All routes strictly enforce authenticated user ownership and never expose
another student's questions. Deleting a question preserves all Flashcard,
FlashcardReview, Quiz, and QuizAttempt history via ON DELETE SET NULL.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.time_utils import utc_now_naive
from app.models.models import (
    Flashcard,
    QuestionBankItem,
    QuizQuestion,
    StudyMaterial,
    Subject,
    Summary,
    Topic,
    User,
    YouTubeStudyRecord,
)
from app.schemas.flashcard import FlashcardResponse
from app.schemas.question_bank import (
    QuestionBankCreate,
    QuestionBankResponse,
    QuestionBankSyncResponse,
    QuestionBankToQuizRequest,
    QuestionBankUpdate,
)
from app.schemas.quiz import QuizSchemaResponse
from app.services.question_bank_service import (
    QuestionBankService,
    compute_overall_classification,
    compute_question_hash,
    normalize_classification,
    normalize_mark_allocation,
)

router = APIRouter(prefix="/question-bank", tags=["Question Bank"])


@router.get("", response_model=List[QuestionBankResponse])
def list_questions(
    subject_id: Optional[int] = None,
    topic_id: Optional[int] = None,
    question_type: Optional[str] = None,
    mark_allocation: Optional[str] = None,
    source_classification: Optional[str] = None,
    difficulty: Optional[str] = None,
    search: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List student-owned Question Bank items with optional filters (strictly read-only)."""
    query = db.query(QuestionBankItem).filter(QuestionBankItem.user_id == current_user.id)

    if subject_id is not None:
        query = query.filter(QuestionBankItem.subject_id == subject_id)
    if topic_id is not None:
        query = query.filter(QuestionBankItem.topic_id == topic_id)
    if question_type and question_type != "all":
        query = query.filter(QuestionBankItem.question_type == question_type.strip().lower())
    if mark_allocation and mark_allocation != "all":
        norm_marks, _ = normalize_mark_allocation(mark_allocation)
        if norm_marks:
            query = query.filter(QuestionBankItem.mark_allocation == norm_marks)
    if source_classification and source_classification != "all":
        query = query.filter(
            QuestionBankItem.source_classification == source_classification.strip().upper()
        )
    if difficulty and difficulty != "all":
        query = query.filter(QuestionBankItem.difficulty == difficulty.strip().lower())
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(QuestionBankItem.question_text.ilike(pattern))

    return query.order_by(QuestionBankItem.created_at.desc(), QuestionBankItem.id.desc()).all()


@router.get("/{question_id}", response_model=QuestionBankResponse)
def get_question(
    question_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(QuestionBankItem).filter(
        QuestionBankItem.id == question_id,
        QuestionBankItem.user_id == current_user.id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Question not found.")
    return item


@router.post("", response_model=QuestionBankResponse, status_code=status.HTTP_201_CREATED)
def create_question(
    req: QuestionBankCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q_clean = (req.question_text or "").strip()
    if len(q_clean) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question text must be at least 5 characters.",
        )

    subject = db.query(Subject).filter(
        Subject.id == req.subject_id,
        Subject.user_id == current_user.id,
    ).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found.")

    if req.topic_id is not None:
        topic = db.query(Topic).filter(
            Topic.id == req.topic_id,
            Topic.user_id == current_user.id,
            Topic.subject_id == subject.id,
        ).first()
        if not topic:
            raise HTTPException(status_code=404, detail="Topic not found for this subject.")

    if req.source_material_id is not None:
        mat = db.query(StudyMaterial).filter(
            StudyMaterial.id == req.source_material_id,
            StudyMaterial.user_id == current_user.id,
        ).first()
        if not mat:
            raise HTTPException(status_code=404, detail="Source material not found.")

    if req.source_summary_id is not None:
        sm = db.query(Summary).filter(
            Summary.id == req.source_summary_id,
            Summary.user_id == current_user.id,
        ).first()
        if not sm:
            raise HTTPException(status_code=404, detail="Source summary not found.")

    if req.source_youtube_record_id is not None:
        yt = db.query(YouTubeStudyRecord).filter(
            YouTubeStudyRecord.id == req.source_youtube_record_id,
            YouTubeStudyRecord.user_id == current_user.id,
        ).first()
        if not yt:
            raise HTTPException(status_code=404, detail="Source YouTube record not found.")

    item, created = QuestionBankService.create_question(
        db=db,
        user_id=current_user.id,
        subject_id=subject.id,
        topic_id=req.topic_id,
        source_material_id=req.source_material_id,
        source_summary_id=req.source_summary_id,
        source_youtube_record_id=req.source_youtube_record_id,
        question_text=q_clean,
        question_type=req.question_type,
        mark_allocation=req.mark_allocation,
        marks_numeric=req.marks_numeric,
        difficulty=req.difficulty,
        options=req.options,
        correct_answer=req.correct_answer,
        explanation=req.explanation,
        source_reference=req.source_reference,
        question_source_classification=req.question_source_classification,
        answer_source_classification=req.answer_source_classification,
    )
    if created:
        db.commit()
        db.refresh(item)
    return item


@router.put("/{question_id}", response_model=QuestionBankResponse)
def update_question(
    question_id: int,
    req: QuestionBankUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(QuestionBankItem).filter(
        QuestionBankItem.id == question_id,
        QuestionBankItem.user_id == current_user.id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Question not found.")

    if req.topic_id is not None:
        topic = db.query(Topic).filter(
            Topic.id == req.topic_id,
            Topic.user_id == current_user.id,
            Topic.subject_id == item.subject_id,
        ).first()
        if not topic:
            raise HTTPException(status_code=404, detail="Topic not found for this subject.")
        item.topic_id = topic.id

    if req.question_text is not None:
        q_clean = req.question_text.strip()
        if len(q_clean) < 5:
            raise HTTPException(status_code=400, detail="Question text must be at least 5 characters.")
        item.question_text = q_clean

    if req.question_type is not None:
        item.question_type = req.question_type.strip().lower()

    if req.mark_allocation is not None or req.marks_numeric is not None:
        norm_marks, num_marks = normalize_mark_allocation(
            req.mark_allocation if req.mark_allocation is not None else item.mark_allocation,
            req.marks_numeric if req.marks_numeric is not None else item.marks_numeric,
        )
        item.mark_allocation = norm_marks
        item.marks_numeric = num_marks

    if req.difficulty is not None:
        d = req.difficulty.strip().lower()
        if d in ("easy", "medium", "hard"):
            item.difficulty = d

    if req.options is not None:
        item.options = [str(o).strip() for o in req.options if str(o).strip()]

    if req.correct_answer is not None:
        item.correct_answer = req.correct_answer.strip() or None

    if req.explanation is not None:
        item.explanation = req.explanation.strip() or None

    if req.source_reference is not None:
        item.source_reference = req.source_reference.strip() or None

    if req.question_source_classification is not None:
        item.question_source_classification = normalize_classification(
            req.question_source_classification, item.question_source_classification
        )

    if req.answer_source_classification is not None:
        item.answer_source_classification = normalize_classification(
            req.answer_source_classification, item.answer_source_classification
        )

    item.source_classification = compute_overall_classification(
        item.question_source_classification, item.answer_source_classification
    )
    item.normalized_hash = compute_question_hash(
        item.user_id, item.subject_id, item.topic_id, item.question_text
    )
    item.updated_at = utc_now_naive()

    db.commit()
    db.refresh(item)
    return item


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(
    question_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Delete a student-owned question while preserving all Flashcards, FlashcardReviews,
    Quizzes, QuizQuestions, and QuizAttempts (sets source_question_id = NULL).
    """
    item = db.query(QuestionBankItem).filter(
        QuestionBankItem.id == question_id,
        QuestionBankItem.user_id == current_user.id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Question not found.")

    db.query(Flashcard).filter(
        Flashcard.user_id == current_user.id,
        Flashcard.source_question_id == item.id,
    ).update({Flashcard.source_question_id: None}, synchronize_session=False)

    db.query(QuizQuestion).filter(
        QuizQuestion.source_question_id == item.id,
    ).update({QuizQuestion.source_question_id: None}, synchronize_session=False)

    db.delete(item)
    db.commit()


@router.post("/sync-from-summary/{summary_id}", response_model=QuestionBankSyncResponse)
def sync_questions_from_summary(
    summary_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Idempotently extract persisted Smart Summary questions into the Question Bank (0 Gemini calls)."""
    summary = db.query(Summary).filter(
        Summary.id == summary_id,
        Summary.user_id == current_user.id,
    ).first()
    if not summary:
        raise HTTPException(status_code=404, detail="Summary not found.")

    created, skipped = QuestionBankService.extract_questions_from_summary(db=db, summary=summary)
    db.commit()
    for q in created:
        db.refresh(q)

    all_from_summary = db.query(QuestionBankItem).filter(
        QuestionBankItem.user_id == current_user.id,
        QuestionBankItem.source_summary_id == summary.id,
    ).order_by(QuestionBankItem.id.asc()).all()

    return QuestionBankSyncResponse(
        summary_id=summary.id,
        created_count=len(created),
        skipped_duplicates=skipped,
        questions=all_from_summary,
    )


@router.post("/{question_id}/to-flashcard", response_model=FlashcardResponse)
def create_flashcard_from_question(
    question_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Reuse an owned Question Bank item to create (or return existing) Flashcard."""
    item = db.query(QuestionBankItem).filter(
        QuestionBankItem.id == question_id,
        QuestionBankItem.user_id == current_user.id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Question not found.")

    try:
        card, _ = QuestionBankService.create_flashcard_from_question(
            db=db, user=current_user, question=item
        )
        return card
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/to-quiz", response_model=QuizSchemaResponse)
def create_quiz_from_question_bank(
    req: QuestionBankToQuizRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Assemble a practice Quiz reusing owned Question Bank items (no duplicates, no fabricated options)."""
    subject = db.query(Subject).filter(
        Subject.id == req.subject_id,
        Subject.user_id == current_user.id,
    ).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found.")

    topic = None
    if req.topic_id is not None:
        topic = db.query(Topic).filter(
            Topic.id == req.topic_id,
            Topic.user_id == current_user.id,
            Topic.subject_id == subject.id,
        ).first()
        if not topic:
            raise HTTPException(status_code=404, detail="Topic not found for this subject.")

    q_query = db.query(QuestionBankItem).filter(
        QuestionBankItem.user_id == current_user.id,
        QuestionBankItem.subject_id == subject.id,
    )
    if req.question_ids:
        q_query = q_query.filter(QuestionBankItem.id.in_(req.question_ids))
    else:
        if topic is not None:
            q_query = q_query.filter(QuestionBankItem.topic_id == topic.id)
        if req.question_type and req.question_type != "all":
            q_query = q_query.filter(QuestionBankItem.question_type == req.question_type.strip().lower())
        if req.mark_allocation and req.mark_allocation != "all":
            norm_m, _ = normalize_mark_allocation(req.mark_allocation)
            if norm_m:
                q_query = q_query.filter(QuestionBankItem.mark_allocation == norm_m)

    limit = max(1, min(20, req.num_questions or 5))
    selected_items = q_query.order_by(QuestionBankItem.created_at.desc()).limit(limit).all()

    if not selected_items:
        raise HTTPException(
            status_code=400,
            detail="No matching Question Bank items found for the selected criteria.",
        )

    try:
        return QuestionBankService.build_quiz_from_questions(
            db=db,
            user=current_user,
            subject=subject,
            questions=selected_items,
            topic=topic,
            title=req.title,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
