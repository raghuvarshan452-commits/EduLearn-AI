"""
Independent Question Bank Service (Phase 2E.5).

Handles:
  - Deterministic question normalization and duplicate prevention.
  - Strict provenance separation between question provenance and answer provenance
    (SOURCE_VERIFIED vs AI_ENRICHED — never silently marking AI explanations as verified).
  - Extraction of questions from Smart Summaries and YouTube Study Records.
  - Safe reuse of Question Bank items in Flashcards and Quizzes without destroying
    SM-2 scheduling, FlashcardReview history, or QuizAttempt history.
"""
import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.time_utils import utc_now_naive
from app.models.models import (
    Flashcard,
    QuestionBankItem,
    Quiz,
    QuizQuestion,
    Subject,
    Summary,
    Topic,
    User,
    YouTubeStudyRecord,
)
from app.services.flashcard_engine import is_duplicate_question

VALID_CLASSIFICATIONS = {"SOURCE_VERIFIED", "AI_ENRICHED", "UNKNOWN"}
VALID_DIFFICULTIES = {"easy", "medium", "hard"}


def normalize_question_text(text: str) -> str:
    """Canonicalize question text for deterministic deduplication."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    cleaned = re.sub(r"[^\w\s]", "", cleaned)
    return cleaned.strip()


def compute_question_hash(
    user_id: int,
    subject_id: int,
    topic_id: Optional[int],
    question_text: str,
) -> str:
    norm = normalize_question_text(question_text)
    payload = f"{user_id}:{subject_id}:{topic_id or 0}:{norm}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize_classification(value: Optional[str], default: str = "UNKNOWN") -> str:
    if not value:
        return default
    up = str(value).strip().upper()
    if up in VALID_CLASSIFICATIONS:
        return up
    if up in ("UNVERIFIED", "LEGACY", "NONE"):
        return "UNKNOWN"
    if "AI" in up or "ENRICHED" in up:
        return "AI_ENRICHED"
    if "VERIFIED" in up:
        return "SOURCE_VERIFIED"
    return default


def compute_overall_classification(q_cls: str, a_cls: str) -> str:
    """
    Conservative overall provenance:
      - AI_ENRICHED if either question or answer is AI_ENRICHED (mixed is never SOURCE_VERIFIED).
      - UNKNOWN if either is UNKNOWN (never fabricate SOURCE_VERIFIED).
      - SOURCE_VERIFIED only when BOTH question and answer are SOURCE_VERIFIED.
    """
    q_norm = normalize_classification(q_cls, "UNKNOWN")
    a_norm = normalize_classification(a_cls, "UNKNOWN")
    if q_norm == "AI_ENRICHED" or a_norm == "AI_ENRICHED":
        return "AI_ENRICHED"
    if q_norm == "UNKNOWN" or a_norm == "UNKNOWN":
        return "UNKNOWN"
    return "SOURCE_VERIFIED"


def normalize_mark_allocation(
    mark_allocation: Optional[str],
    marks_numeric: Optional[int] = None,
) -> Tuple[Optional[str], Optional[int]]:
    """
    Normalize standard academic mark brackets while preserving custom formats
    (do not force unrelated formats into standard brackets).
    """
    raw = (mark_allocation or "").strip()
    low = raw.lower().replace("–", "-").replace("—", "-")

    if low in ("2", "2m", "2 mark", "2 marks", "two mark", "two marks"):
        return ("2 Marks", 2)
    if low in ("3-5", "3-5m", "3-5 mark", "3-5 marks", "3 to 5 marks", "5", "5m", "5 marks", "3 marks", "4 marks"):
        num = marks_numeric
        if num is None:
            m = re.search(r"(\d+)", low)
            num = int(m.group(1)) if m else 5
        return ("3-5 Marks", num)
    if low in ("10+", "10+m", "10+ marks", "10-15", "10-15 marks", "10 marks", "12 marks", "15 marks", "16 marks", "essay"):
        num = marks_numeric
        if num is None:
            m = re.search(r"(\d+)", low)
            num = int(m.group(1)) if m else 10
        return ("10+ Marks", num)

    if not raw and marks_numeric is not None:
        if marks_numeric == 2:
            return ("2 Marks", 2)
        if 3 <= marks_numeric <= 5:
            return ("3-5 Marks", marks_numeric)
        if marks_numeric >= 10:
            return ("10+ Marks", marks_numeric)
        return (f"{marks_numeric} Mark{'s' if marks_numeric != 1 else ''}", marks_numeric)

    if raw:
        num = marks_numeric
        if num is None:
            m = re.search(r"(\d+)", raw)
            num = int(m.group(1)) if m else None
        return (raw, num)

    return (None, marks_numeric)


def _derive_item_provenance(
    item: Dict[str, Any],
    summary_classification: str,
    summary_has_ai_enrichment: bool,
) -> Tuple[str, str]:
    """
    Determine (question_source_classification, answer_source_classification)
    conservatively from structured Smart Summary question metadata and parent
    summary provenance. Never fabricates SOURCE_VERIFIED for UNKNOWN/legacy summaries.
    """
    raw_status = str(item.get("source_status") or item.get("sourceStatus") or "").strip().upper()
    ai_points = item.get("ai_enriched_points") or item.get("aiEnrichedPoints") or []
    src_points = item.get("source_based_points") or item.get("sourceBasedPoints") or []
    summary_cls = normalize_classification(summary_classification, "UNKNOWN")

    if raw_status == "AI_ENRICHED":
        q_cls = "AI_ENRICHED"
    elif raw_status == "SOURCE_VERIFIED":
        q_cls = "SOURCE_VERIFIED"
    elif summary_cls == "UNKNOWN":
        q_cls = "UNKNOWN"
    else:
        q_cls = "SOURCE_VERIFIED"

    # Answer provenance is strictly separate from question provenance
    if ai_points or raw_status == "AI_ENRICHED":
        a_cls = "AI_ENRICHED"
    elif summary_cls == "UNKNOWN" and not src_points:
        a_cls = "UNKNOWN"
    elif src_points and not summary_has_ai_enrichment:
        a_cls = "SOURCE_VERIFIED"
    elif summary_has_ai_enrichment:
        a_cls = "AI_ENRICHED"
    elif summary_cls == "SOURCE_VERIFIED":
        a_cls = "SOURCE_VERIFIED"
    else:
        a_cls = "UNKNOWN"

    return (q_cls, a_cls)


class QuestionBankService:
    @staticmethod
    def find_duplicate(
        db: Session,
        user_id: int,
        subject_id: int,
        topic_id: Optional[int],
        question_text: str,
    ) -> Optional[QuestionBankItem]:
        """
        Detect exact normalized duplicates (case/punctuation/whitespace-insensitive)
        within the same (user, subject, topic) without fuzzy-collapsing distinct
        academic questions that differ by a single key term (e.g. partial vs transitive).
        """
        q_hash = compute_question_hash(user_id, subject_id, topic_id, question_text)
        return db.query(QuestionBankItem).filter(
            QuestionBankItem.user_id == user_id,
            QuestionBankItem.normalized_hash == q_hash,
        ).first()

    @staticmethod
    def create_question(
        db: Session,
        user_id: int,
        subject_id: int,
        question_text: str,
        topic_id: Optional[int] = None,
        source_material_id: Optional[int] = None,
        source_summary_id: Optional[int] = None,
        source_youtube_record_id: Optional[int] = None,
        question_type: str = "short_answer",
        mark_allocation: Optional[str] = None,
        marks_numeric: Optional[int] = None,
        difficulty: str = "medium",
        options: Optional[List[str]] = None,
        correct_answer: Optional[str] = None,
        explanation: Optional[str] = None,
        source_reference: Optional[str] = None,
        question_source_classification: str = "SOURCE_VERIFIED",
        answer_source_classification: str = "AI_ENRICHED",
    ) -> Tuple[QuestionBankItem, bool]:
        """
        Idempotently create a QuestionBankItem.
        Returns (item, created_bool). If a duplicate exists, returns (existing, False).
        """
        q_clean = (question_text or "").strip()
        existing = QuestionBankService.find_duplicate(
            db=db,
            user_id=user_id,
            subject_id=subject_id,
            topic_id=topic_id,
            question_text=q_clean,
        )
        if existing:
            return (existing, False)

        norm_marks, num_marks = normalize_mark_allocation(mark_allocation, marks_numeric)
        diff = (difficulty or "medium").strip().lower()
        if diff not in VALID_DIFFICULTIES:
            diff = "medium"

        q_cls = normalize_classification(question_source_classification, "SOURCE_VERIFIED")
        a_cls = normalize_classification(answer_source_classification, "AI_ENRICHED")
        overall_cls = compute_overall_classification(q_cls, a_cls)

        clean_options = [str(o).strip() for o in (options or []) if str(o).strip()]
        item = QuestionBankItem(
            user_id=user_id,
            subject_id=subject_id,
            topic_id=topic_id,
            source_material_id=source_material_id,
            source_summary_id=source_summary_id,
            source_youtube_record_id=source_youtube_record_id,
            question_text=q_clean,
            normalized_hash=compute_question_hash(user_id, subject_id, topic_id, q_clean),
            question_type=(question_type or "short_answer").strip().lower(),
            mark_allocation=norm_marks,
            marks_numeric=num_marks,
            difficulty=diff,
            options=clean_options,
            correct_answer=(correct_answer or "").strip() or None,
            explanation=(explanation or "").strip() or None,
            source_reference=(source_reference or "").strip() or None,
            question_source_classification=q_cls,
            answer_source_classification=a_cls,
            source_classification=overall_cls,
            created_at=utc_now_naive(),
            updated_at=utc_now_naive(),
        )
        db.add(item)
        db.flush()
        return (item, True)

    @staticmethod
    def extract_questions_from_summary(
        db: Session,
        summary: Summary,
    ) -> Tuple[List[QuestionBankItem], int]:
        """
        Extract 2-mark, 3-5 mark, and 10+ mark questions from a persisted Summary's
        structured_data into the independent Question Bank without duplicating existing items.
        Returns (created_items, skipped_duplicate_count).
        """
        sdata = summary.structured_data if isinstance(summary.structured_data, dict) else {}
        if not sdata:
            return ([], 0)

        summary_cls = normalize_classification(getattr(summary, "source_classification", None), "UNKNOWN")
        has_ai = bool(sdata.get("has_ai_enrichment", False)) or summary_cls == "AI_ENRICHED"
        created: List[QuestionBankItem] = []
        skipped = 0

        def _extract_ref(item: Dict[str, Any]) -> str:
            refs = item.get("source_references") or item.get("sourceReferences") or []
            if isinstance(refs, list) and refs:
                first = refs[0]
                if isinstance(first, dict):
                    fn = first.get("file_name") or first.get("section") or summary.title
                    pg = first.get("page")
                    return f"{fn} (p.{pg})" if pg else str(fn)
            return summary.title

        # 1. Two-mark questions
        for q in (sdata.get("two_mark_questions") or []):
            if not isinstance(q, dict) or not (q.get("question") or "").strip():
                continue
            q_cls, a_cls = _derive_item_provenance(q, summary_cls, has_ai)
            item, is_new = QuestionBankService.create_question(
                db=db,
                user_id=summary.user_id,
                subject_id=summary.subject_id,
                topic_id=summary.topic_id,
                source_material_id=summary.source_material_id,
                source_summary_id=summary.id,
                question_text=str(q.get("question")),
                question_type="two_mark",
                mark_allocation="2 Marks",
                marks_numeric=2,
                difficulty="easy",
                correct_answer=str(q.get("answer") or ""),
                explanation=str(q.get("answer") or ""),
                source_reference=_extract_ref(q),
                question_source_classification=q_cls,
                answer_source_classification=a_cls,
            )
            if is_new:
                created.append(item)
            else:
                skipped += 1

        # 2. Short-answer (3-5 mark) questions
        for sa in (sdata.get("short_answers") or []):
            if not isinstance(sa, dict) or not (sa.get("question") or "").strip():
                continue
            q_cls, a_cls = _derive_item_provenance(sa, summary_cls, has_ai)
            ans_text = sa.get("answer") or ""
            if not ans_text:
                kp = sa.get("key_points") or sa.get("keyPoints") or []
                if isinstance(kp, list) and kp:
                    ans_text = "\n".join(f"- {p}" for p in kp if str(p).strip())
            item, is_new = QuestionBankService.create_question(
                db=db,
                user_id=summary.user_id,
                subject_id=summary.subject_id,
                topic_id=summary.topic_id,
                source_material_id=summary.source_material_id,
                source_summary_id=summary.id,
                question_text=str(sa.get("question")),
                question_type="short_answer",
                mark_allocation=str(sa.get("marks") or "3-5 Marks"),
                marks_numeric=5,
                difficulty="medium",
                correct_answer=str(ans_text),
                explanation=str(ans_text),
                source_reference=_extract_ref(sa),
                question_source_classification=q_cls,
                answer_source_classification=a_cls,
            )
            if is_new:
                created.append(item)
            else:
                skipped += 1

        # 3. Long-answer (10+ mark) questions
        for la in (sdata.get("long_answers") or []):
            if not isinstance(la, dict) or not (la.get("question") or "").strip():
                continue
            q_cls, a_cls = _derive_item_provenance(la, summary_cls, has_ai)
            ans_text = la.get("full_answer_markdown") or la.get("answer") or la.get("core_concept") or ""
            item, is_new = QuestionBankService.create_question(
                db=db,
                user_id=summary.user_id,
                subject_id=summary.subject_id,
                topic_id=summary.topic_id,
                source_material_id=summary.source_material_id,
                source_summary_id=summary.id,
                question_text=str(la.get("question")),
                question_type="long_answer",
                mark_allocation=str(la.get("marks") or "10+ Marks"),
                marks_numeric=10,
                difficulty="hard",
                correct_answer=str(ans_text),
                explanation=str(ans_text),
                source_reference=_extract_ref(la),
                question_source_classification=q_cls,
                answer_source_classification=a_cls,
            )
            if is_new:
                created.append(item)
            else:
                skipped += 1

        return (created, skipped)

    @staticmethod
    def create_flashcard_from_question(
        db: Session,
        user: User,
        question: QuestionBankItem,
    ) -> Tuple[Flashcard, bool]:
        """
        Reuse a QuestionBankItem to create a Flashcard without duplicates.
        Preserves subject_id, topic_id, source_question_id, and initializes SM-2 defaults safely.
        """
        answer_text = (question.correct_answer or question.explanation or "").strip()
        if not answer_text:
            raise ValueError("Cannot create a flashcard from a question without an answer or explanation.")

        # Check existing flashcard linked to this question or duplicate question text
        existing_linked = db.query(Flashcard).filter(
            Flashcard.user_id == user.id,
            Flashcard.source_question_id == question.id,
        ).first()
        if existing_linked:
            return (existing_linked, False)

        existing_scope = db.query(Flashcard).filter(
            Flashcard.user_id == user.id,
            Flashcard.subject_id == question.subject_id,
        )
        if question.topic_id is not None:
            existing_scope = existing_scope.filter(Flashcard.topic_id == question.topic_id)
        for fc in existing_scope.all():
            if is_duplicate_question(question.question_text, fc.question):
                return (fc, False)

        card_type = "qa"
        if question.question_type == "true_false":
            card_type = "true_false"
        elif question.question_type == "two_mark":
            card_type = "definition"

        fc = Flashcard(
            user_id=user.id,
            subject_id=question.subject_id,
            topic_id=question.topic_id,
            question=question.question_text,
            answer=answer_text,
            card_type=card_type,
            cognitive_level="understanding",
            difficulty=question.difficulty or "medium",
            ease_factor=2.5,
            interval_days=1,
            repetitions=0,
            is_known=False,
            is_difficult=False,
            source_reference=question.source_reference or f"Question Bank #{question.id}",
            source_type="question_bank",
            source_question_id=question.id,
        )
        db.add(fc)
        db.commit()
        db.refresh(fc)
        return (fc, True)

    @staticmethod
    def build_quiz_from_questions(
        db: Session,
        user: User,
        subject: Subject,
        questions: List[QuestionBankItem],
        topic: Optional[Topic] = None,
        title: Optional[str] = None,
    ) -> Quiz:
        """
        Build a Quiz reusing suitable QuestionBankItems without duplicate questions
        and without fabricating fake distractor text.

        Rules:
          - Objective items with >=2 stored options and a matching correct_answer are used directly.
          - True/False items use ["True", "False"].
          - Short-answer / 2-mark items with a correct_answer reuse real answers from other
            QuestionBankItems in the same subject as distractors (minimum 2 total distinct choices).
          - Items that cannot form a valid objective question without fabrication are skipped.
        """
        # Pool of real answers from the same subject for honest distractors
        subject_pool_items = db.query(QuestionBankItem).filter(
            QuestionBankItem.user_id == user.id,
            QuestionBankItem.subject_id == subject.id,
            QuestionBankItem.correct_answer.isnot(None),
        ).all()
        real_answer_pool: List[str] = []
        for item in subject_pool_items:
            ans = (item.correct_answer or "").strip()
            if ans and len(ans) <= 240 and ans not in real_answer_pool:
                real_answer_pool.append(ans)

        topic_name_map: Dict[int, str] = {}
        topic_ids = {q.topic_id for q in questions if q.topic_id is not None}
        if topic_ids:
            for t in db.query(Topic).filter(Topic.id.in_(topic_ids), Topic.user_id == user.id).all():
                topic_name_map[t.id] = t.name

        prepared: List[Dict[str, Any]] = []
        seen_hashes = set()

        for q in questions:
            if q.normalized_hash in seen_hashes:
                continue
            seen_hashes.add(q.normalized_hash)

            ans = (q.correct_answer or "").strip()
            if not ans:
                continue

            opts: List[str] = []
            q_type = q.question_type or "mcq"

            stored_opts = [str(o).strip() for o in (q.options or []) if str(o).strip()]
            if len(stored_opts) >= 2 and any(o.lower() == ans.lower() for o in stored_opts):
                opts = stored_opts
                q_type = "true_false" if set(o.lower() for o in opts) == {"true", "false"} else "mcq"
            elif q_type == "true_false" and ans.lower() in ("true", "false"):
                opts = ["True", "False"]
                ans = "True" if ans.lower() == "true" else "False"
            else:
                # Build options strictly from real answers in the student's own subject Question Bank
                distractors = [
                    cand for cand in real_answer_pool
                    if cand.lower() != ans.lower()
                ][:3]
                if len(distractors) >= 1:
                    opts = [ans] + distractors
                    q_type = "mcq"
                else:
                    continue

            t_label = topic_name_map.get(q.topic_id) if q.topic_id else (topic.name if topic else subject.name)
            prepared.append({
                "source_question_id": q.id,
                "question_text": q.question_text,
                "question_type": q_type,
                "options": opts,
                "correct_answer": ans,
                "explanation": (q.explanation or ans),
                "difficulty": q.difficulty or "medium",
                "topic_name": t_label,
                "source_reference": q.source_reference or f"Question Bank #{q.id}",
            })

        if not prepared:
            raise ValueError(
                "No suitable Question Bank items available to build a quiz without fabricating options. "
                "Add MCQ/True-False options or at least 2 answered questions in this subject."
            )

        quiz_title = (title or "").strip() or (
            f"{subject.name}: {topic.name} (Question Bank)" if topic else f"{subject.name} Question Bank Practice"
        )
        quiz = Quiz(
            user_id=user.id,
            subject_id=subject.id,
            topic_id=topic.id if topic else (questions[0].topic_id if len({q.topic_id for q in questions}) == 1 else None),
            title=quiz_title,
            description=f"Practice quiz assembled from {len(prepared)} Question Bank item(s).",
            difficulty=prepared[0]["difficulty"],
            total_questions=len(prepared),
            time_limit_minutes=max(5, len(prepared) * 2),
            source_type="question_bank",
        )
        db.add(quiz)
        db.flush()

        for pq in prepared:
            qq = QuizQuestion(
                quiz_id=quiz.id,
                question_text=pq["question_text"],
                question_type=pq["question_type"],
                options=pq["options"],
                correct_answer=pq["correct_answer"],
                explanation=pq["explanation"],
                cognitive_level="understanding",
                difficulty=pq["difficulty"],
                topic_name=pq["topic_name"],
                source_reference=pq["source_reference"],
                source_question_id=pq["source_question_id"],
            )
            db.add(qq)

        db.commit()
        return db.query(Quiz).filter(Quiz.id == quiz.id).first()
