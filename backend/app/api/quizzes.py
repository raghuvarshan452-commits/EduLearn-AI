from datetime import datetime, timedelta
from app.core.time_utils import utc_now_naive
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.rate_limiter import enforce_ai_rate_limit
from app.core.security import get_current_user
from app.models.models import (
    User, Subject, Topic, Quiz, QuizQuestion, QuizAttempt,
    QuizResponse as QuizResponseModel, StudyMaterial
)
from app.schemas.quiz import (
    QuizGenerateRequest, QuizSchemaResponse, QuizAttemptSubmit,
    QuizAttemptResponse
)
from app.services.document_parser import DocumentParserService
from app.services.quiz_engine import QuizEngine, is_legacy_broken_quiz_question
from app.services.flashcard_engine import clean_topic_label
from app.services.adaptive_engine import AdaptiveEngineService

router = APIRouter(prefix="/quizzes", tags=["Adaptive Quiz Engine"])


def _quiz_has_legacy_broken_questions(quiz: Quiz) -> bool:
    for q in quiz.questions or []:
        if is_legacy_broken_quiz_question(q.question_text, q.options or []):
            return True
    return False


def _is_answer_correct(
    q_type: str,
    user_ans: str,
    correct_ans: str,
    options: Optional[List[str]] = None,
) -> bool:
    """
    Evaluate student answers against stable exact option text (shuffle-safe).
    Supports single-choice, true/false, and ' || '-delimited multiple-correct.
    """
    u_clean = (user_ans or "").strip()
    c_clean = (correct_ans or "").strip()
    if not u_clean or not c_clean:
        return False

    if q_type == "multiple_correct":
        u_set = {p.strip().lower() for p in u_clean.split("||") if p.strip()}
        c_set = {p.strip().lower() for p in c_clean.split("||") if p.strip()}
        return bool(c_set) and u_set == c_set

    if u_clean.lower() == c_clean.lower():
        return True

    # Fallback: if a legacy client submitted an option letter (A-D) or index (0-3),
    # resolve against the stored option list without breaking shuffle-safe text matching.
    if options:
        letter_map = {"a": 0, "b": 1, "c": 2, "d": 3}
        idx = letter_map.get(u_clean.lower())
        if idx is None and u_clean.isdigit():
            idx = int(u_clean)
        if idx is not None and 0 <= idx < len(options):
            return str(options[idx]).strip().lower() == c_clean.lower()

    return False


@router.post("/generate", response_model=QuizSchemaResponse)
def generate_quiz(
    req: QuizGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    subject = db.query(Subject).filter(
        Subject.id == req.subject_id,
        Subject.user_id == current_user.id
    ).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found.")
    enforce_ai_rate_limit(current_user.id, "quizzes_generate")

    topic = None
    if req.topic_id is not None:
        topic = db.query(Topic).filter(
            Topic.id == req.topic_id,
            Topic.subject_id == subject.id,
            Topic.user_id == current_user.id,
        ).first()
        if not topic:
            raise HTTPException(status_code=404, detail="Topic not found for this subject.")

    topic_label = clean_topic_label(topic.name) if topic else (req.unit_name or req.topic_name or "All Topics")
    difficulty = (req.difficulty or "medium").lower()
    if difficulty not in ("easy", "medium", "hard"):
        difficulty = "medium"
    q_format = (req.question_format or "mixed").lower()
    if q_format not in ("mixed", "mcq", "true_false", "multiple_correct"):
        q_format = "mixed"
    num_q = max(1, min(20, req.num_questions or 5))

    # 1. Reuse existing unattempted quiz only if healthy and matching parameters
    if not req.force_regenerate:
        existing_unattempted = db.query(Quiz).filter(
            Quiz.user_id == current_user.id,
            Quiz.subject_id == subject.id,
            Quiz.topic_id == (topic.id if topic else None),
            Quiz.difficulty == difficulty,
            Quiz.total_questions == num_q
        ).order_by(Quiz.created_at.desc()).first()

        if existing_unattempted and not existing_unattempted.attempts and existing_unattempted.questions:
            if _quiz_has_legacy_broken_questions(existing_unattempted):
                db.delete(existing_unattempted)
                db.commit()
            else:
                return existing_unattempted

    # 2. Require user's uploaded materials
    materials = db.query(StudyMaterial).filter(
        StudyMaterial.subject_id == subject.id,
        StudyMaterial.user_id == current_user.id
    ).all()

    if not any(m.processed_doc and m.processed_doc.extracted_text for m in materials):
        raise HTTPException(
            status_code=400,
            detail="No study materials uploaded for this subject yet. Please upload course notes or lecture slides first."
        )

    # 3. Topic-bounded or unit-bounded chunk retrieval
    chunks: List[Dict[str, Any]] = []
    if topic:
        chunks = DocumentParserService.retrieve_topic_chunks(
            materials=materials,
            topic_name=topic.name,
            subtopics=topic.subtopics or [],
            unit_name=topic.unit_name
        )
    elif req.unit_name:
        unit_topics = db.query(Topic).filter(
            Topic.subject_id == subject.id,
            Topic.unit_name == req.unit_name
        ).all()
        for ut in unit_topics[:5]:
            ut_chunks = DocumentParserService.retrieve_topic_chunks(
                materials=materials,
                topic_name=ut.name,
                subtopics=ut.subtopics or [],
                unit_name=ut.unit_name
            )
            for ch in ut_chunks:
                ch["topic_name"] = clean_topic_label(ut.name)
            chunks.extend(ut_chunks)
    else:
        all_topics = db.query(Topic).filter(Topic.subject_id == subject.id).limit(8).all()
        for st in all_topics:
            st_chunks = DocumentParserService.retrieve_topic_chunks(
                materials=materials,
                topic_name=st.name,
                subtopics=st.subtopics or [],
                unit_name=st.unit_name
            )
            for ch in st_chunks:
                ch["topic_name"] = clean_topic_label(st.name)
            chunks.extend(st_chunks)
        if not chunks:
            for m in materials:
                if m.processed_doc and m.processed_doc.extracted_text:
                    chunks.append({
                        "text": m.processed_doc.extracted_text[:6000],
                        "page": 1,
                        "file_name": m.file_name,
                    })

    if not chunks:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient source material found for '{topic_label}'. Please upload notes covering this topic."
        )

    # Collect sibling facts from other topics in the same subject for realistic distractors
    sibling_facts: List[str] = []
    other_topics = db.query(Topic).filter(Topic.subject_id == subject.id).limit(10).all()
    for ot in other_topics:
        if topic and ot.id == topic.id:
            continue
        if ot.description and len(ot.description.split()) >= 5:
            sibling_facts.append(ot.description)

    raw_questions = QuizEngine.generate_quiz(
        subject_name=subject.name,
        topic_name=topic.name if topic else topic_label,
        chunks=chunks,
        num_questions=num_q,
        difficulty=difficulty,
        question_format=q_format,
        sibling_facts=sibling_facts,
    )

    if not raw_questions:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient academic content in the uploaded materials to generate quality questions for '{topic_label}'."
        )

    quiz = Quiz(
        user_id=current_user.id,
        subject_id=subject.id,
        topic_id=topic.id if topic else None,
        title=f"{subject.name}: {topic_label}",
        description=f"{difficulty.capitalize()} assessment ({q_format.replace('_', ' ')}) grounded in uploaded notes.",
        difficulty=difficulty,
        total_questions=len(raw_questions),
        time_limit_minutes=max(5, len(raw_questions) * 2)
    )
    db.add(quiz)
    db.flush()

    for q_data in raw_questions:
        q = QuizQuestion(
            quiz_id=quiz.id,
            question_text=q_data["question_text"],
            question_type=q_data.get("question_type", "mcq"),
            options=q_data["options"],
            correct_answer=q_data["correct_answer"],
            explanation=q_data["explanation"],
            cognitive_level=q_data.get("cognitive_level", "understanding"),
            difficulty=q_data.get("difficulty", difficulty),
            topic_name=q_data.get("topic_name") or topic_label,
            source_reference=q_data.get("source_reference", f"{subject.name} Notes")
        )
        db.add(q)

    db.commit()
    return db.query(Quiz).filter(Quiz.id == quiz.id).first()


@router.get("/list", response_model=List[QuizSchemaResponse])
def list_quizzes(
    subject_id: Optional[int] = None,
    source_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Quiz).filter(Quiz.user_id == current_user.id)
    if subject_id:
        query = query.filter(Quiz.subject_id == subject_id)
    if source_type and source_type != "all":
        if source_type == "document":
            query = query.filter((Quiz.source_type == "document") | (Quiz.source_type == None))
        else:
            query = query.filter(Quiz.source_type == source_type)
    quizzes = query.order_by(Quiz.created_at.desc()).all()

    # Keep GET strictly read-only: exclude unattempted legacy broken quizzes without mutating DB
    return [qz for qz in quizzes if qz.attempts or not _quiz_has_legacy_broken_questions(qz)]


@router.get("/{quiz_id}", response_model=QuizSchemaResponse)
def get_quiz(
    quiz_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    quiz = db.query(Quiz).filter(
        Quiz.id == quiz_id,
        Quiz.user_id == current_user.id
    ).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    return quiz


@router.post("/submit", response_model=QuizAttemptResponse)
def submit_quiz_attempt(
    attempt_in: QuizAttemptSubmit,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    quiz = db.query(Quiz).filter(
        Quiz.id == attempt_in.quiz_id,
        Quiz.user_id == current_user.id
    ).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")

    # Clamp duration_seconds server-side to a safe non-negative bound
    max_allowed_sec = max(60, int((quiz.time_limit_minutes or 10) * 60) + 60)
    safe_duration = max(0, min(int(attempt_in.duration_seconds or 0), max_allowed_sec))

    # Guard against accidental duplicate submissions (e.g., rapid double-click, timer expiry race, or network retry)
    recent_cutoff = utc_now_naive() - timedelta(seconds=10)
    recent_attempts = db.query(QuizAttempt).filter(
        QuizAttempt.user_id == current_user.id,
        QuizAttempt.quiz_id == quiz.id,
        QuizAttempt.completed_at >= recent_cutoff,
    ).order_by(QuizAttempt.id.desc()).all()
    existing_attempt = next(
        (a for a in recent_attempts if abs((a.duration_seconds or 0) - safe_duration) <= 2),
        None,
    )

    if existing_attempt:
        saved_resps = {
            r.question_id: r
            for r in db.query(QuizResponseModel).filter(QuizResponseModel.attempt_id == existing_attempt.id).all()
        }
        dup_results = []
        dup_strong = set()
        dup_weak = set()
        dup_answered = 0
        for question in quiz.questions:
            qr = saved_resps.get(question.id)
            sel = (qr.selected_answer if qr else "") or ""
            if sel.strip():
                dup_answered += 1
            is_corr = bool(qr.is_correct) if qr else False
            if question.topic_name:
                (dup_strong if is_corr else dup_weak).add(question.topic_name)
            dup_results.append({
                "question_id": question.id,
                "question_text": question.question_text,
                "question_type": question.question_type,
                "selected_answer": sel or "Unanswered",
                "correct_answer": question.correct_answer,
                "is_correct": is_corr,
                "explanation": question.explanation or "Concept grounded in uploaded study materials.",
                "topic_name": question.topic_name,
                "source_reference": question.source_reference or f"{quiz.title} Notes",
                "timestamp_start": question.timestamp_start,
                "timestamp_label": question.timestamp_label,
            })
        return QuizAttemptResponse(
            id=existing_attempt.id,
            quiz_id=existing_attempt.quiz_id,
            score_pct=existing_attempt.score_pct,
            total_questions=existing_attempt.total_questions,
            correct_count=existing_attempt.correct_count,
            duration_seconds=existing_attempt.duration_seconds,
            completed_at=existing_attempt.completed_at,
            question_results=dup_results,
            topic_mastery_updates={"new_status": "Recorded", "score": existing_attempt.score_pct},
            adaptive_recommendation="Assessment already recorded.",
            learning_insights={
                "strong_topics": sorted(dup_strong - dup_weak),
                "weak_topics": sorted(dup_weak),
                "answered_count": dup_answered,
                "unanswered_count": max(0, existing_attempt.total_questions - dup_answered),
                "suggested_action": (
                    "Great mastery! Move to Rapid Revision or advance to the next unit."
                    if existing_attempt.score_pct >= 75
                    else "Review Smart Summaries and practice Flashcards for missed concepts, then retake."
                ),
            },
        )

    total_questions = max(len(quiz.questions), len(attempt_in.responses))
    correct_count = 0
    answered_count = 0
    question_results = []
    strong_topics = set()
    weak_topics = set()

    attempt = QuizAttempt(
        user_id=current_user.id,
        quiz_id=quiz.id,
        score_pct=0.0,
        total_questions=total_questions,
        correct_count=0,
        duration_seconds=safe_duration,
        completed_at=utc_now_naive()
    )
    db.add(attempt)
    db.flush()

    resp_map = {r.question_id: r for r in attempt_in.responses}

    for idx, question in enumerate(quiz.questions):
        resp_item = resp_map.get(question.id)
        if not resp_item and idx < len(attempt_in.responses):
            resp_item = attempt_in.responses[idx]

        selected = (resp_item.selected_answer if resp_item else "") or ""
        if selected.strip():
            answered_count += 1

        is_correct = _is_answer_correct(question.question_type, selected, question.correct_answer, options=question.options)
        if is_correct:
            correct_count += 1
            if question.topic_name:
                strong_topics.add(question.topic_name)
        else:
            if question.topic_name:
                weak_topics.add(question.topic_name)

        qr = QuizResponseModel(
            attempt_id=attempt.id,
            question_id=question.id,
            selected_answer=selected,
            is_correct=is_correct,
            time_spent_seconds=(resp_item.time_spent_seconds if resp_item else 0) or 0
        )
        db.add(qr)

        question_results.append({
            "question_id": question.id,
            "question_text": question.question_text,
            "question_type": question.question_type,
            "selected_answer": selected or "Unanswered",
            "correct_answer": question.correct_answer,
            "is_correct": is_correct,
            "explanation": question.explanation or "Concept grounded in uploaded study materials.",
            "topic_name": question.topic_name,
            "source_reference": question.source_reference or f"{quiz.title} Notes",
            "timestamp_start": question.timestamp_start,
            "timestamp_label": question.timestamp_label,
        })

    score_pct = round((correct_count / max(1, total_questions)) * 100.0, 1)
    attempt.score_pct = score_pct
    attempt.correct_count = correct_count
    db.flush()

    # Only update mastery if the student actually answered at least 1 question
    adapt_result = {"new_classification": "Not Assessed", "message": "Quiz submitted with no answered questions; mastery unchanged."}
    if answered_count > 0:
        adapt_result = AdaptiveEngineService.adapt_calendar_on_quiz_performance(
            user=current_user,
            quiz_attempt=attempt,
            db=db
        )

    db.commit()
    db.refresh(attempt)

    suggested_action = (
        "Great mastery! Move to Rapid Revision or advance to the next unit."
        if score_pct >= 75
        else "Review Smart Summaries and practice Flashcards for missed concepts, then retake."
    )

    return QuizAttemptResponse(
        id=attempt.id,
        quiz_id=attempt.quiz_id,
        score_pct=attempt.score_pct,
        total_questions=attempt.total_questions,
        correct_count=attempt.correct_count,
        duration_seconds=attempt.duration_seconds,
        completed_at=attempt.completed_at,
        question_results=question_results,
        topic_mastery_updates={"new_status": adapt_result["new_classification"], "score": score_pct},
        adaptive_recommendation=adapt_result.get("message"),
        learning_insights={
            "strong_topics": sorted(strong_topics - weak_topics),
            "weak_topics": sorted(weak_topics),
            "answered_count": answered_count,
            "unanswered_count": max(0, total_questions - answered_count),
            "suggested_action": suggested_action,
        },
    )
