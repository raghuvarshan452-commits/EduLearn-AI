"""
Data-Grounded College Mode Knowledge Map Service (Phase 2E.4).

Constructs a student's Knowledge Map strictly from actual stored database
records without making Gemini API calls, without inventing relationships,
and without fabricating mastery percentages.

Strict separation preserved:
  - Quiz-based examination mastery: Topic.current_mastery_pct (None if <3 questions)
  - Flashcard review accuracy: FlashcardReview correct / total (separate metric)
  - Verified relationships (DATABASE_VERIFIED) vs AI-suggested concepts (AI_SUGGESTED)
"""
from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.time_utils import utc_now_naive
from app.models.models import (
    Flashcard,
    FlashcardReview,
    QuestionBankItem,
    Quiz,
    QuizAttempt,
    StudyMaterial,
    Subject,
    Summary,
    Topic,
    User,
    YouTubeStudyRecord,
)


def _build_topic_node(
    topic: Topic,
    subject_name: str,
    summaries: List[Summary],
    questions: List[QuestionBankItem],
    flashcards: List[Flashcard],
    fc_reviews: List[FlashcardReview],
    quizzes: List[Quiz],
    quiz_attempts_by_quiz: Dict[int, List[QuizAttempt]],
    yt_records: List[YouTubeStudyRecord],
    materials: List[StudyMaterial],
    now,
) -> Dict[str, Any]:
    """Assemble a single data-grounded topic node with strict mastery separation."""
    # Quiz-based examination mastery (never fabricated)
    attempted_q = int(topic.total_questions_attempted or 0)
    quiz_mastery_pct = (
        float(topic.current_mastery_pct)
        if (topic.current_mastery_pct is not None and attempted_q >= 3)
        else None
    )
    mastery_status = topic.status or "Not Assessed"
    if quiz_mastery_pct is None:
        mastery_status = "Not Assessed"

    # Quiz attempts linked to this topic's quizzes
    topic_attempts: List[QuizAttempt] = []
    for qz in quizzes:
        topic_attempts.extend(quiz_attempts_by_quiz.get(qz.id, []))
    avg_quiz_score = (
        round(sum(a.score_pct for a in topic_attempts) / len(topic_attempts), 1)
        if topic_attempts
        else None
    )

    # Flashcard performance (strictly separate from quiz mastery)
    total_revs = len(fc_reviews)
    correct_revs = sum(1 for r in fc_reviews if r.is_correct)
    fc_accuracy_pct = round((correct_revs / total_revs) * 100.0, 1) if total_revs > 0 else None
    due_cards = sum(1 for c in flashcards if c.next_review_at is None or c.next_review_at <= now)

    # Match source materials covering this topic (strictly via actual detected topics or subject)
    topic_low = (topic.name or "").strip().lower()
    linked_materials = []
    for m in materials:
        detected = (m.processed_doc.topics_detected if m.processed_doc else None) or []
        matched_in_doc = any(
            isinstance(d, dict) and str(d.get("name", "")).strip().lower() == topic_low
            for d in detected
        )
        if matched_in_doc:
            linked_materials.append({
                "id": m.id,
                "file_name": m.file_name,
                "file_type": m.file_type,
            })

    questions_by_marks: Dict[str, int] = defaultdict(int)
    questions_by_type: Dict[str, int] = defaultdict(int)
    for qb in questions:
        m_label = qb.mark_allocation or "Unspecified"
        questions_by_marks[m_label] += 1
        questions_by_type[qb.question_type or "short_answer"] += 1

    return {
        "node_id": f"topic:{topic.id}",
        "topic_id": topic.id,
        "subject_id": topic.subject_id,
        "subject_name": subject_name,
        "unit_name": topic.unit_name or "General",
        "name": topic.name,
        "subtopics": list(topic.subtopics or []),
        "quiz_mastery_pct": quiz_mastery_pct,
        "mastery_status": mastery_status,
        "total_questions_attempted": attempted_q,
        "quiz_attempts_count": len(topic_attempts),
        "average_quiz_score_pct": avg_quiz_score,
        "flashcard_stats": {
            "total_cards": len(flashcards),
            "mastered_cards": sum(1 for c in flashcards if c.is_known),
            "due_cards": due_cards,
            "total_reviews": total_revs,
            "correct_reviews": correct_revs,
            "review_accuracy_pct": fc_accuracy_pct,
        },
        "resources": {
            "summaries_count": len(summaries),
            "summaries": [
                {
                    "id": s.id,
                    "title": s.title,
                    "mode": s.mode,
                    "source_classification": s.source_classification or "UNKNOWN",
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                }
                for s in summaries
            ],
            "questions_count": len(questions),
            "questions_by_marks": dict(questions_by_marks),
            "questions_by_type": dict(questions_by_type),
            "flashcards_count": len(flashcards),
            "quizzes_count": len(quizzes),
            "quizzes": [
                {
                    "id": qz.id,
                    "title": qz.title,
                    "total_questions": qz.total_questions,
                    "difficulty": qz.difficulty,
                }
                for qz in quizzes
            ],
            "youtube_count": len(yt_records),
            "materials_count": len(linked_materials),
            "materials": linked_materials,
            "youtube_records": [
                {
                    "id": y.id,
                    "title": y.title,
                    "video_id": y.video_id,
                    "video_url": y.video_url,
                }
                for y in yt_records
            ],
        },
    }


def build_student_knowledge_map(
    user: User,
    db: Session,
    subject_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Build a student-scoped, data-grounded Knowledge Map across all subjects
    (or filtered to a single owned subject_id). Zero Gemini calls; strictly read-only.
    """
    now = utc_now_naive()

    sub_q = db.query(Subject).filter(Subject.user_id == user.id)
    if subject_id is not None:
        sub_q = sub_q.filter(Subject.id == subject_id)
    subjects = sub_q.order_by(Subject.name.asc()).all()

    if subject_id is not None and not subjects:
        return None  # Caller converts to 404

    subject_ids = [s.id for s in subjects]
    if not subject_ids:
        return {
            "subjects": [],
            "nodes": [],
            "edges": [],
            "summary_stats": {
                "subjects_count": 0,
                "topics_count": 0,
                "assessed_topics_count": 0,
                "questions_count": 0,
                "unassigned_youtube_count": 0,
                "structural_edges_count": 0,
                "explicit_association_edges_count": 0,
                "verified_edges_count": 0,
                "ai_suggested_edges_count": 0,
            },
        }

    topics = db.query(Topic).filter(
        Topic.user_id == user.id,
        Topic.subject_id.in_(subject_ids),
    ).order_by(Topic.id.asc()).all()

    materials = db.query(StudyMaterial).filter(
        StudyMaterial.user_id == user.id,
        StudyMaterial.subject_id.in_(subject_ids),
    ).all()

    summaries = db.query(Summary).filter(
        Summary.user_id == user.id,
        Summary.subject_id.in_(subject_ids),
    ).all()

    question_bank_items = db.query(QuestionBankItem).filter(
        QuestionBankItem.user_id == user.id,
        QuestionBankItem.subject_id.in_(subject_ids),
    ).all()

    flashcards = db.query(Flashcard).filter(
        Flashcard.user_id == user.id,
        Flashcard.subject_id.in_(subject_ids),
    ).all()

    fc_reviews = db.query(FlashcardReview).filter(
        FlashcardReview.user_id == user.id,
        FlashcardReview.subject_id.in_(subject_ids),
    ).all()

    quizzes = db.query(Quiz).filter(
        Quiz.user_id == user.id,
        Quiz.subject_id.in_(subject_ids),
    ).all()

    quiz_ids = [q.id for q in quizzes]
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user.id, QuizAttempt.quiz_id.in_(quiz_ids))
        .all()
        if quiz_ids
        else []
    )

    yt_records = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.user_id == user.id,
        YouTubeStudyRecord.subject_id.in_(subject_ids),
    ).all()

    # Index records by subject / topic
    topics_by_subject: Dict[int, List[Topic]] = defaultdict(list)
    for t in topics:
        topics_by_subject[t.subject_id].append(t)

    materials_by_subject: Dict[int, List[StudyMaterial]] = defaultdict(list)
    for m in materials:
        materials_by_subject[m.subject_id].append(m)

    summaries_by_topic: Dict[int, List[Summary]] = defaultdict(list)
    for sm in summaries:
        if sm.topic_id is not None:
            summaries_by_topic[sm.topic_id].append(sm)

    questions_by_topic: Dict[int, List[QuestionBankItem]] = defaultdict(list)
    for qb in question_bank_items:
        if qb.topic_id is not None:
            questions_by_topic[qb.topic_id].append(qb)

    fc_by_topic: Dict[int, List[Flashcard]] = defaultdict(list)
    for fc in flashcards:
        if fc.topic_id is not None:
            fc_by_topic[fc.topic_id].append(fc)

    revs_by_topic: Dict[int, List[FlashcardReview]] = defaultdict(list)
    for r in fc_reviews:
        if r.topic_id is not None:
            revs_by_topic[r.topic_id].append(r)

    quizzes_by_topic: Dict[int, List[Quiz]] = defaultdict(list)
    for qz in quizzes:
        if qz.topic_id is not None:
            quizzes_by_topic[qz.topic_id].append(qz)

    attempts_by_quiz: Dict[int, List[QuizAttempt]] = defaultdict(list)
    for a in attempts:
        attempts_by_quiz[a.quiz_id].append(a)

    yt_by_topic: Dict[int, List[YouTubeStudyRecord]] = defaultdict(list)
    unassigned_yt_by_subject: Dict[int, List[YouTubeStudyRecord]] = defaultdict(list)
    for y in yt_records:
        if y.topic_id is not None:
            yt_by_topic[y.topic_id].append(y)
        elif y.subject_id is not None:
            unassigned_yt_by_subject[y.subject_id].append(y)

    subject_groups: List[Dict[str, Any]] = []
    all_nodes: List[Dict[str, Any]] = []
    all_edges: List[Dict[str, Any]] = []

    for sub in subjects:
        sub_topics = topics_by_subject.get(sub.id, [])
        sub_materials = materials_by_subject.get(sub.id, [])
        units_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        sub_topic_nodes: List[Dict[str, Any]] = []

        for t in sub_topics:
            node = _build_topic_node(
                topic=t,
                subject_name=sub.name,
                summaries=summaries_by_topic.get(t.id, []),
                questions=questions_by_topic.get(t.id, []),
                flashcards=fc_by_topic.get(t.id, []),
                fc_reviews=revs_by_topic.get(t.id, []),
                quizzes=quizzes_by_topic.get(t.id, []),
                quiz_attempts_by_quiz=attempts_by_quiz,
                yt_records=yt_by_topic.get(t.id, []),
                materials=sub_materials,
                now=now,
            )
            sub_topic_nodes.append(node)
            all_nodes.append(node)
            units_map[node["unit_name"]].append(node)

            # Structural hierarchy edge: Subject -> Topic (verified DB hierarchy, not a prerequisite)
            all_edges.append({
                "source": f"subject:{sub.id}",
                "target": f"topic:{t.id}",
                "relationship": "contains_topic",
                "label": f"Subject hierarchy: {sub.name}",
                "verified": True,
                "is_prerequisite": False,
                "relationship_source": "STRUCTURAL_VERIFIED",
            })

            # Explicit resource association: Topic -> linked YouTube lecture (stored association, NOT semantic verification)
            for y in yt_by_topic.get(t.id, []):
                all_edges.append({
                    "source": f"topic:{t.id}",
                    "target": f"youtube:{y.id}",
                    "relationship": "linked_youtube_lecture",
                    "label": y.title,
                    "verified": False,
                    "is_prerequisite": False,
                    "relationship_source": "EXPLICIT_ASSOCIATION",
                })
                km_topics = (y.knowledge_map or {}).get("topics") or []
                for idx, km_t in enumerate(km_topics[:4], 1):
                    if isinstance(km_t, dict) and km_t.get("title"):
                        all_edges.append({
                            "source": f"topic:{t.id}",
                            "target": f"ai_concept:yt{y.id}:{idx}",
                            "relationship": "ai_suggested_concept",
                            "label": str(km_t["title"]),
                            "verified": False,
                            "is_prerequisite": False,
                            "relationship_source": "AI_SUGGESTED",
                        })

        # Structural unit grouping edge: topics sharing the exact same syllabus unit (grouping only, NEVER a prerequisite)
        for unit_name, u_nodes in units_map.items():
            for i in range(len(u_nodes) - 1):
                all_edges.append({
                    "source": u_nodes[i]["node_id"],
                    "target": u_nodes[i + 1]["node_id"],
                    "relationship": "shared_unit_grouping",
                    "label": f"Same unit: {unit_name} (grouping only)",
                    "verified": True,
                    "is_prerequisite": False,
                    "relationship_source": "STRUCTURAL_VERIFIED",
                })

        unassigned_yt = [
            {
                "id": y.id,
                "title": y.title,
                "video_id": y.video_id,
                "video_url": y.video_url,
                "topic_id": None,
            }
            for y in unassigned_yt_by_subject.get(sub.id, [])
        ]

        subject_groups.append({
            "subject_id": sub.id,
            "subject_name": sub.name,
            "subject_color": sub.color,
            "materials_count": len(sub_materials),
            "topics_count": len(sub_topic_nodes),
            "units": [
                {"unit_name": u_name, "topics": u_nodes}
                for u_name, u_nodes in units_map.items()
            ],
            "unassigned_youtube_records": unassigned_yt,
        })

    assessed_count = sum(1 for n in all_nodes if n["quiz_mastery_pct"] is not None)
    structural_edges = sum(1 for e in all_edges if e["relationship_source"] == "STRUCTURAL_VERIFIED")
    explicit_assoc_edges = sum(1 for e in all_edges if e["relationship_source"] == "EXPLICIT_ASSOCIATION")
    ai_edges = sum(1 for e in all_edges if e["relationship_source"] == "AI_SUGGESTED")
    unassigned_yt_total = sum(len(g["unassigned_youtube_records"]) for g in subject_groups)

    return {
        "subjects": subject_groups,
        "nodes": all_nodes,
        "edges": all_edges,
        "summary_stats": {
            "subjects_count": len(subject_groups),
            "topics_count": len(all_nodes),
            "assessed_topics_count": assessed_count,
            "questions_count": len(question_bank_items),
            "unassigned_youtube_count": unassigned_yt_total,
            "structural_edges_count": structural_edges,
            "explicit_association_edges_count": explicit_assoc_edges,
            "verified_edges_count": structural_edges,
            "ai_suggested_edges_count": ai_edges,
        },
    }


def get_topic_knowledge_detail(
    user: User,
    topic_id: int,
    db: Session,
) -> Optional[Dict[str, Any]]:
    """Return full detail for a single student-owned topic node (read-only, 0 Gemini calls)."""
    topic = db.query(Topic).filter(
        Topic.id == topic_id,
        Topic.user_id == user.id,
    ).first()
    if not topic:
        return None

    kmap = build_student_knowledge_map(user=user, db=db, subject_id=topic.subject_id)
    if not kmap:
        return None

    node = next((n for n in kmap["nodes"] if n["topic_id"] == topic.id), None)
    if not node:
        return None

    node_id = node["node_id"]
    related_edges = [
        e for e in kmap["edges"]
        if e["source"] == node_id or e["target"] == node_id
    ]
    structural = [e for e in related_edges if e["relationship_source"] == "STRUCTURAL_VERIFIED"]
    explicit_assocs = [e for e in related_edges if e["relationship_source"] == "EXPLICIT_ASSOCIATION"]
    ai_suggested = [e for e in related_edges if e["relationship_source"] == "AI_SUGGESTED"]
    return {
        "topic": node,
        "structural_relationships": structural,
        "explicit_associations": explicit_assocs,
        "ai_suggested_relationships": ai_suggested,
        "verified_relationships": structural,
    }
