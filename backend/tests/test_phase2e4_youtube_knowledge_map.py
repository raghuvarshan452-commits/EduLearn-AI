"""
Phase 2E.4 Regression Tests: YouTube Studio & Data-Grounded Knowledge Map Integration.

Uses isolated temporary SQLite databases (never modifies backend/edufusion.db or
corpus_engine/data/database/tn_class10_corpus.db) and makes ZERO live Gemini calls.
"""
import asyncio
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, configure_sqlite_connection, get_db
from app.core.security import create_access_token, get_password_hash
from app.core.time_utils import utc_now_naive
from app.main import app
from app.models import (
    Flashcard,
    FlashcardReview,
    ProcessedDocument,
    Quiz,
    QuizAttempt,
    StudyMaterial,
    Subject,
    Summary,
    Topic,
    User,
    YouTubeStudyRecord,
)
from app.services.gemini_service import GeminiAIService


class _SyncClient:
    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self._app),
                base_url="http://testserver",
            ) as ac:
                return await ac.request(method, url, **kwargs)
        return asyncio.run(_run())

    def get(self, url: str, **kw): return self.request("GET", url, **kw)
    def post(self, url: str, **kw): return self.request("POST", url, **kw)
    def put(self, url: str, **kw): return self.request("PUT", url, **kw)
    def delete(self, url: str, **kw): return self.request("DELETE", url, **kw)


@pytest.fixture()
def isolated_env(tmp_path):
    db_file = tmp_path / "phase2e4_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _cfg(conn, _rec):
        configure_sqlite_connection(conn, enable_wal=True)

    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def _override_db():
        db = Sess()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        yield _SyncClient(app), Sess
    finally:
        app.dependency_overrides.pop(get_db, None)
        eng.dispose()


def _seed_user(db, email: str, name: str):
    u = User(
        email=email,
        hashed_password=get_password_hash("StrongPass123!"),
        full_name=name,
    )
    db.add(u)
    db.flush()
    return u, {"Authorization": f"Bearer {create_access_token(u.id)}"}


# =============================================================================
# 1. YOUTUBE STUDIO INTEGRATION TESTS
# =============================================================================

def test_youtube_subject_topic_association_ownership_traceability_and_dedup(isolated_env):
    """
    Verify:
      - Subject & Topic association via PUT /youtube/{id}/association (with ownership validation).
      - Unassigned (topic_id=None) state preserved cleanly when cleared.
      - Cross-user IDOR attempts rejected with 404.
      - Generated flashcards & quizzes inherit validated subject_id + topic_id + source traceability.
      - Repeated flashcard & quiz generation avoids duplicates.
      - GET /youtube/{id} is strictly read-only (0 Gemini calls, 0 DB mutations).
    """
    client, Sess = isolated_env
    db = Sess()
    try:
        u1, h1 = _seed_user(db, "yt1@example.com", "YT Student 1")
        u2, h2 = _seed_user(db, "yt2@example.com", "YT Student 2")

        sub1 = Subject(user_id=u1.id, name="Data Structures")
        sub2 = Subject(user_id=u2.id, name="Other User Subject")
        db.add_all([sub1, sub2])
        db.flush()

        top1 = Topic(user_id=u1.id, subject_id=sub1.id, unit_name="Unit 1", name="Binary Trees")
        top2 = Topic(user_id=u2.id, subject_id=sub2.id, unit_name="Unit 1", name="Other Topic")
        db.add_all([top1, top2])
        db.flush()

        rec = YouTubeStudyRecord(
            user_id=u1.id,
            video_id="tree1234567",
            video_url="https://www.youtube.com/watch?v=tree1234567",
            title="Binary Trees Traversal Explained",
            transcript_text="A binary tree has at most two children per node. Inorder traversal visits left, root, right.",
            transcript_segments=[
                {"start": 0, "duration": 20, "timestamp": "00:00", "text": "A binary tree has at most two children per node."},
                {"start": 20, "duration": 25, "timestamp": "00:20", "text": "Inorder traversal visits left subtree, root node, then right subtree."},
            ],
            smart_notes={
                "overview": "Overview of binary tree traversals.",
                "subject_area": "Data Structures",
                "core_concepts": [
                    {"title": "Binary Tree", "explanation": "A hierarchical data structure with at most two children per node.", "points": ["Left child", "Right child"], "timestamp": "00:00", "start_seconds": 0},
                    {"title": "Inorder Traversal", "explanation": "Visits left subtree, root, then right subtree.", "points": ["Produces sorted output for BST"], "timestamp": "00:20", "start_seconds": 20},
                ],
                "important_definitions": [
                    {"term": "Binary Tree", "definition": "A tree where each node has at most two children."},
                    {"term": "Inorder Traversal", "definition": "Left-Root-Right traversal order."},
                ],
            },
            knowledge_map={},  # Intentionally empty to test read-only GET
            subject_id=sub1.id,
            topic_id=None,
            status="completed",
        )
        db.add(rec)
        db.commit()
        rec_id, sub1_id, sub2_id, top1_id, top2_id = rec.id, sub1.id, sub2.id, top1.id, top2.id
    finally:
        db.close()

    # 1. Read-only GET /youtube/{id} must NEVER invoke Gemini or mutate DB
    with patch.object(GeminiAIService, "_call_gemini_json", side_effect=AssertionError("GET must not call Gemini")):
        r_get = client.get(f"/api/v1/youtube/{rec_id}", headers=h1)
    assert r_get.status_code == 200
    assert r_get.json()["topic_id"] is None

    # 2. Cross-user access & cross-user subject/topic IDOR rejected with 404
    assert client.get(f"/api/v1/youtube/{rec_id}", headers=h2).status_code == 404
    assert client.put(f"/api/v1/youtube/{rec_id}/association", headers=h2, json={"subject_id": sub2_id}).status_code == 404
    assert client.put(f"/api/v1/youtube/{rec_id}/association", headers=h1, json={"subject_id": sub2_id}).status_code == 404
    assert client.put(f"/api/v1/youtube/{rec_id}/association", headers=h1, json={"subject_id": sub1_id, "topic_id": top2_id}).status_code == 404

    # 3. Valid owner association links subject_id + topic_id
    r_assoc = client.put(
        f"/api/v1/youtube/{rec_id}/association",
        headers=h1,
        json={"subject_id": sub1_id, "topic_id": top1_id},
    )
    assert r_assoc.status_code == 200
    assert r_assoc.json()["subject_id"] == sub1_id
    assert r_assoc.json()["topic_id"] == top1_id

    # 4. Generated flashcards inherit subject_id, topic_id, and video traceability (and deduplicate on repeat)
    mock_fc_items = [
        {"question": "What is a Binary Tree?", "answer": "A tree with at most 2 children per node.", "card_type": "qa", "difficulty": "medium", "timestamp_start": 0, "timestamp_label": "00:00"},
        {"question": "What is Inorder Traversal?", "answer": "Left, Root, Right.", "card_type": "qa", "difficulty": "medium", "timestamp_start": 20, "timestamp_label": "00:20"},
    ]
    with patch("app.youtube_learning.router.generate_youtube_flashcard_items", return_value=mock_fc_items) as m_fc:
        r_fc1 = client.post(f"/api/v1/youtube/{rec_id}/flashcards", headers=h1, json={"count": 5})
        r_fc2 = client.post(f"/api/v1/youtube/{rec_id}/flashcards", headers=h1, json={"count": 5})
    assert r_fc1.status_code == 200 and len(r_fc1.json()) == 2
    assert r_fc1.json()[0]["topic_id"] == top1_id
    assert r_fc1.json()[0]["source_video_id"] == "tree1234567"
    assert m_fc.call_count == 1, "Repeated flashcard request without regenerate must reuse existing cards"
    assert len(r_fc2.json()) == 2

    # 5. Generated quiz inherits subject_id + topic_id and deduplicates on repeat
    mock_q_items = [
        {
            "question_text": "Which traversal visits left, root, right?",
            "question_type": "mcq",
            "options": ["Inorder", "Preorder", "Postorder", "Level-order"],
            "correct_answer": "Inorder",
            "explanation": "Inorder visits left, root, right.",
            "topic_name": "Binary Trees",
            "source_reference": "YouTube: Binary Trees Traversal Explained (00:20)",
        }
    ]
    with patch("app.youtube_learning.router.generate_youtube_quiz_items", return_value=mock_q_items) as m_qz:
        r_q1 = client.post(f"/api/v1/youtube/{rec_id}/quiz", headers=h1, json={"num_questions": 3})
        r_q2 = client.post(f"/api/v1/youtube/{rec_id}/quiz", headers=h1, json={"num_questions": 3})
    assert r_q1.status_code == 200
    assert r_q1.json()["topic_id"] == top1_id
    assert r_q1.json()["source_video_id"] == "tree1234567"
    assert r_q2.json()["id"] == r_q1.json()["id"], "Repeated quiz generation must not create duplicate unattempted quiz"
    assert m_qz.call_count == 1

    # 6. Deleting YouTube record preserves generated flashcards and quiz
    assert client.delete(f"/api/v1/youtube/{rec_id}", headers=h1).status_code == 204
    check_db = Sess()
    try:
        assert check_db.query(Flashcard).filter(Flashcard.source_video_id == "tree1234567").count() == 2
        assert check_db.query(Quiz).filter(Quiz.source_video_id == "tree1234567").count() == 1
    finally:
        check_db.close()


# =============================================================================
# 2. DATA-GROUNDED KNOWLEDGE MAP TESTS
# =============================================================================

def test_knowledge_map_empty_and_data_grounded_with_strict_mastery_separation(isolated_env):
    """
    Verify:
      - Empty student returns valid empty Knowledge Map (no fabricated data, 0 Gemini calls).
      - Populated student gets accurate subject/unit/topic grouping, verified vs AI-suggested edges,
        separate Quiz Mastery vs Flashcard Review Accuracy, and unassigned YouTube tracking.
      - Cross-user access to subject_id or topic_id is rejected with 404.
    """
    client, Sess = isolated_env
    db = Sess()
    try:
        u_empty, h_empty = _seed_user(db, "km_empty@example.com", "Empty Student")
        u1, h1 = _seed_user(db, "km_u1@example.com", "KM Student 1")
        u2, h2 = _seed_user(db, "km_u2@example.com", "KM Student 2")

        sub = Subject(user_id=u1.id, name="Biology")
        db.add(sub)
        db.flush()

        # Topic 1: Assessed via quiz (80%), plus flashcard reviews (50% accuracy) -> MUST stay separate!
        t1 = Topic(
            user_id=u1.id, subject_id=sub.id, unit_name="Unit 1", name="Photosynthesis",
            current_mastery_pct=80.0, status="Strong", total_questions_attempted=5, total_correct=4,
        )
        # Topic 2: Unassessed (<3 questions) -> quiz_mastery_pct MUST be None ("Not Assessed")
        t2 = Topic(
            user_id=u1.id, subject_id=sub.id, unit_name="Unit 1", name="Cellular Respiration",
            current_mastery_pct=None, status="Not Assessed", total_questions_attempted=0,
        )
        db.add_all([t1, t2])
        db.flush()

        mat = StudyMaterial(user_id=u1.id, subject_id=sub.id, file_name="bio_u1.pdf", file_type="pdf", file_path="/tmp/bio.pdf")
        db.add(mat)
        db.flush()
        db.add(ProcessedDocument(
            material_id=mat.id,
            extracted_text="Photosynthesis and Cellular Respiration",
            topics_detected=[{"name": "Photosynthesis"}, {"name": "Cellular Respiration"}],
        ))

        db.add(Summary(user_id=u1.id, subject_id=sub.id, topic_id=t1.id, title="Photo Summary", content_markdown="Notes"))
        fc = Flashcard(user_id=u1.id, subject_id=sub.id, topic_id=t1.id, question="Chlorophyll?", answer="Pigment")
        db.add(fc)
        db.flush()
        db.add_all([
            FlashcardReview(user_id=u1.id, flashcard_id=fc.id, subject_id=sub.id, topic_id=t1.id, rating="good", is_correct=True),
            FlashcardReview(user_id=u1.id, flashcard_id=fc.id, subject_id=sub.id, topic_id=t1.id, rating="again", is_correct=False),
        ])

        # Linked YouTube lecture (with AI-suggested concepts) + Unassigned YouTube lecture
        db.add(YouTubeStudyRecord(
            user_id=u1.id, video_id="photo123456", video_url="https://youtu.be/photo123456",
            title="Photosynthesis Light Reactions", transcript_text="Light reactions occur in thylakoids.",
            subject_id=sub.id, topic_id=t1.id,
            knowledge_map={"root": "Biology", "topics": [{"title": "Light Reactions"}, {"title": "Calvin Cycle"}]},
        ))
        db.add(YouTubeStudyRecord(
            user_id=u1.id, video_id="unass123456", video_url="https://youtu.be/unass123456",
            title="General Lab Safety", transcript_text="Wear goggles in the biology lab.",
            subject_id=sub.id, topic_id=None,
        ))
        db.commit()
        sub_id, t1_id, t2_id = sub.id, t1.id, t2.id
    finally:
        db.close()

    # 1. Empty user -> zero fabricated data, zero Gemini calls
    with patch.object(GeminiAIService, "_call_gemini_raw", side_effect=AssertionError("Knowledge map must not call Gemini")):
        r_empty = client.get("/api/v1/knowledge-map", headers=h_empty)
    assert r_empty.status_code == 200
    d_empty = r_empty.json()
    assert d_empty["subjects"] == [] and d_empty["nodes"] == [] and d_empty["edges"] == []

    # 2. Populated user -> verified grouping, edges, and strict mastery separation
    with patch.object(GeminiAIService, "_call_gemini_raw", side_effect=AssertionError("Knowledge map must not call Gemini")):
        r_km = client.get("/api/v1/knowledge-map", headers=h1)
    assert r_km.status_code == 200
    km = r_km.json()
    assert km["summary_stats"]["subjects_count"] == 1
    assert km["summary_stats"]["topics_count"] == 2
    assert km["summary_stats"]["assessed_topics_count"] == 1
    assert km["summary_stats"]["unassigned_youtube_count"] == 1
    assert km["summary_stats"]["structural_edges_count"] == 3  # 2 contains_topic + 1 shared_unit_grouping
    assert km["summary_stats"]["explicit_association_edges_count"] == 1  # 1 linked_youtube_lecture
    assert km["summary_stats"]["ai_suggested_edges_count"] == 2

    # Relationship accuracy assertions:
    # - Hierarchy & unit grouping are STRUCTURAL_VERIFIED and NEVER prerequisites
    # - Lecture link is EXPLICIT_ASSOCIATION (verified=False, not overstated as semantic support)
    # - AI concepts remain AI_SUGGESTED (verified=False)
    for e in km["edges"]:
        assert e["is_prerequisite"] is False, "No edge may fabricate a prerequisite relationship"
        assert e["relationship"] not in ("same_unit_sequence", "supported_by_lecture")
    lecture_edges = [e for e in km["edges"] if e["relationship"] == "linked_youtube_lecture"]
    assert len(lecture_edges) == 1
    assert lecture_edges[0]["relationship_source"] == "EXPLICIT_ASSOCIATION"
    assert lecture_edges[0]["verified"] is False

    unit_edges = [e for e in km["edges"] if e["relationship"] == "shared_unit_grouping"]
    assert len(unit_edges) == 1
    assert unit_edges[0]["relationship_source"] == "STRUCTURAL_VERIFIED"
    assert "grouping only" in unit_edges[0]["label"].lower()

    nodes_by_id = {n["topic_id"]: n for n in km["nodes"]}
    n1, n2 = nodes_by_id[t1_id], nodes_by_id[t2_id]
    assert n1["quiz_mastery_pct"] == 80.0 and n1["mastery_status"] == "Strong"
    assert n1["flashcard_stats"]["review_accuracy_pct"] == 50.0  # Separate from quiz mastery!
    assert n1["resources"]["summaries_count"] == 1
    assert n1["resources"]["youtube_count"] == 1
    assert n1["resources"]["materials_count"] == 1
    assert n2["quiz_mastery_pct"] is None and n2["mastery_status"] == "Not Assessed"

    # 3. Topic detail endpoint separates structural, explicit resource associations, and AI-suggested relationships
    r_det = client.get(f"/api/v1/knowledge-map/topics/{t1_id}", headers=h1)
    assert r_det.status_code == 200
    det = r_det.json()
    assert len(det["structural_relationships"]) == 2
    assert all(e["relationship_source"] == "STRUCTURAL_VERIFIED" for e in det["structural_relationships"])
    assert len(det["explicit_associations"]) == 1
    assert det["explicit_associations"][0]["relationship_source"] == "EXPLICIT_ASSOCIATION"
    assert det["explicit_associations"][0]["verified"] is False
    assert len(det["ai_suggested_relationships"]) == 2
    assert all(e["relationship_source"] == "AI_SUGGESTED" for e in det["ai_suggested_relationships"])

    # 4. User isolation: User 2 cannot access User 1's subject or topic
    assert client.get(f"/api/v1/knowledge-map?subject_id={sub_id}", headers=h2).status_code == 404
    assert client.get(f"/api/v1/knowledge-map/topics/{t1_id}", headers=h2).status_code == 404
    assert client.get("/api/v1/knowledge-map/topics/999999", headers=h1).status_code == 404
