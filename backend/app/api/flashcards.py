from typing import List, Optional
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.rate_limiter import enforce_ai_rate_limit
from app.core.security import get_current_user
from app.models.models import User, Subject, Topic, Flashcard, FlashcardReview, StudyMaterial
from app.core.time_utils import utc_now_naive
from app.schemas.flashcard import FlashcardCreate, FlashcardGenerateRequest, FlashcardUpdate, FlashcardResponse
from app.services.document_parser import DocumentParserService
from app.services.flashcard_engine import (
    FlashcardEngine,
    is_duplicate_question,
    is_legacy_broken_card,
    clean_topic_label,
)
from app.utils.date_utils import get_now

router = APIRouter(prefix="/flashcards", tags=["AI Flashcard Builder"])


def _purge_legacy_broken_cards(db: Session, cards: List[Flashcard]) -> List[Flashcard]:
    """Removes legacy broken sentence-truncation cards so users never see them again."""
    healthy = []
    removed = False
    for c in cards:
        if is_legacy_broken_card(c.question, c.answer):
            db.delete(c)
            removed = True
        else:
            healthy.append(c)
    if removed:
        db.commit()
    return healthy


@router.post("/generate", response_model=List[FlashcardResponse])
def generate_flashcards(
    req: FlashcardGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    subject = db.query(Subject).filter(
        Subject.id == req.subject_id,
        Subject.user_id == current_user.id
    ).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found.")
    enforce_ai_rate_limit(current_user.id, "flashcards_generate")

    topic = None
    if req.topic_id is not None:
        topic = db.query(Topic).filter(
            Topic.id == req.topic_id,
            Topic.subject_id == subject.id,
            Topic.user_id == current_user.id,
        ).first()
        if not topic:
            raise HTTPException(status_code=404, detail="Topic not found for this subject.")

    target_count = req.count or 8

    # 1. Check existing cards (and purge any legacy broken cards first)
    existing_query = db.query(Flashcard).filter(
        Flashcard.user_id == current_user.id,
        Flashcard.subject_id == subject.id
    )
    if topic:
        existing_query = existing_query.filter(Flashcard.topic_id == topic.id)

    existing_cards = _purge_legacy_broken_cards(db, existing_query.all())

    if not req.regenerate and existing_cards:
        return existing_cards

    # 2. Strictly fetch user's uploaded materials
    materials = db.query(StudyMaterial).filter(
        StudyMaterial.subject_id == subject.id,
        StudyMaterial.user_id == current_user.id
    ).all()

    # 3. Topic-bounded retrieval (never leak unrelated units or pages)
    if topic:
        chunks = DocumentParserService.retrieve_topic_chunks(
            materials=materials,
            topic_name=topic.name,
            subtopics=topic.subtopics or [],
            unit_name=topic.unit_name
        )
    else:
        chunks = []
        for m in materials:
            if m.processed_doc and m.processed_doc.extracted_text:
                chunks.extend(
                    DocumentParserService.retrieve_topic_chunks(
                        materials=[m],
                        topic_name=subject.name,
                        subtopics=[]
                    )
                )

    if not chunks:
        has_any_doc = any(m.processed_doc and m.processed_doc.extracted_text for m in materials)
        if not has_any_doc:
            raise HTTPException(
                status_code=400,
                detail="No study materials uploaded for this subject yet. Please upload course notes or lecture slides first."
            )
        else:
            topic_name_str = clean_topic_label(topic.name) if topic else subject.name
            raise HTTPException(
                status_code=400,
                detail=f"No relevant content found in the uploaded study materials for topic '{topic_name_str}'. Please ensure your uploaded notes cover this topic."
            )

    existing_questions = [f.question for f in existing_cards]

    # 4. Generate validated, source-grounded academic flashcards
    card_items = FlashcardEngine.generate_deck(
        subject=subject.name,
        topic=topic.name if topic else subject.name,
        unit=topic.unit_name if topic else None,
        chunks=chunks,
        count=target_count,
        existing_questions=existing_questions
    )

    created = []
    seen_in_batch: List[str] = list(existing_questions)

    for c in card_items:
        q_text = str(c.get("question", "")).strip()
        a_text = str(c.get("answer", "")).strip()
        if not q_text or not a_text:
            continue
        if any(is_duplicate_question(q_text, past_q) for past_q in seen_in_batch):
            continue

        fc = Flashcard(
            user_id=current_user.id,
            subject_id=subject.id,
            topic_id=topic.id if topic else None,
            question=q_text,
            answer=a_text,
            card_type=c.get("card_type", "concept"),
            cognitive_level=c.get("cognitive_level", "understanding"),
            difficulty=c.get("difficulty", "medium"),
            source_reference=c.get("source_reference", f"{subject.name} Notes")
        )
        db.add(fc)
        created.append(fc)
        seen_in_batch.append(q_text)

    db.commit()
    for fc in created:
        db.refresh(fc)

    # Return full deck for this topic
    final_query = db.query(Flashcard).filter(
        Flashcard.user_id == current_user.id,
        Flashcard.subject_id == subject.id
    )
    if topic:
        final_query = final_query.filter(Flashcard.topic_id == topic.id)
    return final_query.order_by(Flashcard.created_at.desc()).all()


@router.get("/list", response_model=List[FlashcardResponse])
def list_flashcards(
    subject_id: Optional[int] = None,
    topic_id: Optional[int] = None,
    due_only: Optional[bool] = False,
    source_type: Optional[str] = None,
    difficulty: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Flashcard).filter(Flashcard.user_id == current_user.id)
    if subject_id:
        query = query.filter(Flashcard.subject_id == subject_id)
    if topic_id:
        query = query.filter(Flashcard.topic_id == topic_id)
    if source_type and source_type != "all":
        if source_type == "document":
            query = query.filter((Flashcard.source_type == "document") | (Flashcard.source_type == None))
        else:
            query = query.filter(Flashcard.source_type == source_type)
    if difficulty and difficulty != "all":
        query = query.filter(Flashcard.difficulty == difficulty)
    if due_only:
        now = get_now()
        query = query.filter((Flashcard.next_review_at <= now) | (Flashcard.next_review_at == None))

    cards = query.order_by(Flashcard.created_at.asc()).all()
    # Keep GET strictly read-only: filter out legacy broken cards in memory without mutating DB
    return [c for c in cards if not is_legacy_broken_card(c.question, c.answer)]


@router.put("/{card_id}", response_model=FlashcardResponse)
def update_flashcard(
    card_id: int,
    req: FlashcardUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    card = db.query(Flashcard).filter(
        Flashcard.id == card_id,
        Flashcard.user_id == current_user.id
    ).first()
    if not card:
        raise HTTPException(status_code=404, detail="Flashcard not found.")

    if req.question is not None:
        card.question = req.question
    if req.answer is not None:
        card.answer = req.answer
    if req.is_known is not None:
        card.is_known = req.is_known
    if req.is_difficult is not None:
        card.is_difficult = req.is_difficult

    # SM-2 Spaced Repetition calculation (preserving existing SM-2 algorithm + persisting review history)
    if req.rating:
        rating_norm = req.rating.strip().lower()
        if rating_norm not in ("again", "hard", "good", "easy"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid rating. Expected one of: again, hard, good, easy.",
            )

        now = utc_now_naive()
        prev_interval = int(card.interval_days or 1)
        prev_ease = float(card.ease_factor or 2.5)

        # Duplicate-click guard: skip creating a duplicate review row if identical rating occurred within 5 seconds
        recent_cutoff = now - timedelta(seconds=5)
        recent_dup = db.query(FlashcardReview).filter(
            FlashcardReview.user_id == current_user.id,
            FlashcardReview.flashcard_id == card.id,
            FlashcardReview.rating == rating_norm,
            FlashcardReview.reviewed_at >= recent_cutoff,
        ).first()

        if not recent_dup:
            card.last_reviewed_at = now
            card.repetitions = (card.repetitions or 0) + 1

            if rating_norm == "again":
                card.repetitions = 0
                card.interval_days = 1
                card.ease_factor = max(1.3, prev_ease - 0.2)
                card.is_known = False
                card.next_review_at = now + timedelta(days=1)
            elif rating_norm == "hard":
                card.interval_days = max(1, int(prev_interval * 1.2))
                card.ease_factor = max(1.3, prev_ease - 0.15)
                card.next_review_at = now + timedelta(days=card.interval_days)
            elif rating_norm == "good":
                card.interval_days = max(2, int(prev_interval * prev_ease))
                card.is_known = True
                card.next_review_at = now + timedelta(days=card.interval_days)
            elif rating_norm == "easy":
                card.interval_days = max(4, int(prev_interval * prev_ease * 1.3))
                card.ease_factor = prev_ease + 0.15
                card.is_known = True
                card.next_review_at = now + timedelta(days=card.interval_days)

            safe_duration = None
            if req.duration_seconds is not None:
                safe_duration = max(1, min(int(req.duration_seconds), 600))

            review_row = FlashcardReview(
                user_id=current_user.id,
                flashcard_id=card.id,
                subject_id=card.subject_id,
                topic_id=card.topic_id,
                rating=rating_norm,
                is_correct=(rating_norm in ("good", "easy")),
                previous_interval_days=prev_interval,
                new_interval_days=int(card.interval_days),
                previous_ease_factor=prev_ease,
                new_ease_factor=float(card.ease_factor),
                next_review_at=card.next_review_at,
                duration_seconds=safe_duration,
                reviewed_at=now,
            )
            db.add(review_row)

    db.commit()
    db.refresh(card)
    return card


@router.post("", response_model=FlashcardResponse, status_code=status.HTTP_201_CREATED)
def create_flashcard(
    req: FlashcardCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Manually create a single student-owned flashcard with safe initial SM-2 parameters."""
    q_clean = (req.question or "").strip()
    a_clean = (req.answer or "").strip()
    if len(q_clean) < 3 or len(a_clean) < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both question (min 3 characters) and answer are required.",
        )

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

    fc = Flashcard(
        user_id=current_user.id,
        subject_id=subject.id,
        topic_id=topic.id if topic else None,
        question=q_clean,
        answer=a_clean,
        card_type=(req.card_type or "qa").strip(),
        cognitive_level=(req.cognitive_level or "understanding").strip(),
        difficulty=(req.difficulty or "medium").strip().lower(),
        ease_factor=2.5,
        interval_days=1,
        repetitions=0,
        is_known=False,
        is_difficult=False,
        source_reference=(req.source_reference or f"{subject.name} (Manual)").strip(),
        source_type="document",
    )
    db.add(fc)
    db.commit()
    db.refresh(fc)
    return fc


@router.delete("/deck", status_code=status.HTTP_204_NO_CONTENT)
def delete_deck(
    subject_id: int,
    topic_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Allows resetting cards for a specific topic or subject while preserving review history."""
    q = db.query(Flashcard).filter(
        Flashcard.user_id == current_user.id,
        Flashcard.subject_id == subject_id
    )
    if topic_id:
        q = q.filter(Flashcard.topic_id == topic_id)
    card_ids = [c.id for c in q.all()]
    if card_ids:
        db.query(FlashcardReview).filter(
            FlashcardReview.user_id == current_user.id,
            FlashcardReview.flashcard_id.in_(card_ids),
        ).update({FlashcardReview.flashcard_id: None}, synchronize_session=False)
        q.delete(synchronize_session=False)
        db.commit()


@router.delete("/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_flashcard(
    card_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Delete a single student-owned flashcard while preserving its FlashcardReview
    history (setting flashcard_id=NULL) so historical analytics and streaks stay intact.
    """
    card = db.query(Flashcard).filter(
        Flashcard.id == card_id,
        Flashcard.user_id == current_user.id,
    ).first()
    if not card:
        raise HTTPException(status_code=404, detail="Flashcard not found.")

    db.query(FlashcardReview).filter(
        FlashcardReview.user_id == current_user.id,
        FlashcardReview.flashcard_id == card.id,
    ).update({FlashcardReview.flashcard_id: None}, synchronize_session=False)

    db.delete(card)
    db.commit()
