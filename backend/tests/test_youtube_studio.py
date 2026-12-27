"""
Tests for EduLearn AI — YouTube Learning Studio.
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.models import User, YouTubeStudyRecord
from app.youtube_learning.video_service import extract_video_id, format_timestamp
from app.youtube_learning.transcript_cleaner import clean_transcript_segments, segments_to_plain_text
from app.youtube_learning.chunking_service import chunk_transcript_segments
from app.youtube_learning.summary_service import generate_lecture_smart_notes
from app.youtube_learning.question_generation_service import generate_exam_questions
from app.youtube_learning.validation_service import validate_youtube_study_output
from app.youtube_learning.schemas import VideoMetadata


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_youtube_url_validation_and_ssrf_allowlist():
    # 1. Standard watch URL
    vid, norm, err = extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=30s")
    assert vid == "dQw4w9WgXcQ" and norm == "https://www.youtube.com/watch?v=dQw4w9WgXcQ" and err == ""

    # 2. Shortened youtu.be URL
    vid2, _, _ = extract_video_id("https://youtu.be/dQw4w9WgXcQ")
    assert vid2 == "dQw4w9WgXcQ"

    # 3. Shorts URL
    vid3, _, _ = extract_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ")
    assert vid3 == "dQw4w9WgXcQ"

    # 4. Embed URL
    vid4, _, _ = extract_video_id("https://www.youtube.com/embed/dQw4w9WgXcQ")
    assert vid4 == "dQw4w9WgXcQ"

    # 5. Non-YouTube domain rejected (SSRF protection)
    vid_bad, _, err_bad = extract_video_id("http://127.0.0.1:8000/watch?v=dQw4w9WgXcQ")
    assert vid_bad is None and "Unsupported URL domain" in err_bad

    # 6. Invalid video ID rejected
    vid_inv, _, err_inv = extract_video_id("https://www.youtube.com/watch?v=short")
    assert vid_inv is None and err_inv != ""


def test_transcript_cleaning_and_chunking():
    raw = [
        {"start": 2.0, "duration": 3.0, "text": "[Music] An intelligent agent"},
        {"start": 5.0, "duration": 4.0, "text": "perceives its environment through sensors."},
        {"start": 10.0, "duration": 3.0, "text": "[Applause]"},
        {"start": 65.0, "duration": 5.0, "text": "Actuators allow the agent to perform actions in the environment."},
    ]
    cleaned = clean_transcript_segments(raw)
    assert len(cleaned) == 2
    assert "[Music]" not in cleaned[0]["text"]
    assert cleaned[0]["timestamp"] == "00:02"
    assert cleaned[1]["timestamp"] == "01:05"

    chunks = chunk_transcript_segments(cleaned)
    assert len(chunks) == 1
    assert "[00:02]" in chunks[0]["text"]


def test_smart_notes_exam_questions_and_validation():
    segments = [
        {"start": 5.0, "duration": 10.0, "timestamp": "00:05", "text": "Artificial Intelligence is defined as the simulation of human intelligence processes by machines."},
        {"start": 25.0, "duration": 12.0, "timestamp": "00:25", "text": "An Intelligent Agent refers to an autonomous entity that perceives its environment through sensors and acts through actuators."},
        {"start": 55.0, "duration": 12.0, "timestamp": "00:55", "text": "Rationality means selecting the action expected to maximize the performance measure given the percept sequence."},
        {"start": 90.0, "duration": 15.0, "timestamp": "01:30", "text": "For example, a thermostat senses room temperature and activates heating or cooling to maintain a target state."},
        {"start": 125.0, "duration": 15.0, "timestamp": "02:05", "text": "Problem solving agents formulate goals, define state spaces, and use search algorithms such as BFS and DFS."},
        {"start": 160.0, "duration": 15.0, "timestamp": "02:40", "text": "Breadth-First Search explores nodes level by level using a FIFO queue and guarantees completeness."},
    ]
    meta = VideoMetadata(
        video_id="abc12345678",
        video_url="https://www.youtube.com/watch?v=abc12345678",
        title="Introduction to Intelligent Agents",
        channel_name="CS University",
        duration_seconds=200,
    )
    chunks = chunk_transcript_segments(segments)
    plain = segments_to_plain_text(segments)
    notes = generate_lecture_smart_notes(meta, chunks, segments)
    questions = generate_exam_questions(meta, notes, plain)
    notes, questions, _ = validate_youtube_study_output(notes, questions, segments)

    assert notes["overview"]
    assert len(notes["important_definitions"]) >= 2
    assert len(notes["video_references"]) >= 1
    assert len(questions["two_marks"]) >= 2
    assert len(questions["five_marks"]) >= 1

    # Ensure no duplicate questions across 2m, 5m, 10m
    all_qs = [q["question"] for q in questions["two_marks"] + questions["five_marks"] + questions["ten_marks"]]
    assert len(all_qs) == len(set(all_qs))


def test_youtube_record_persistence_and_user_isolation(db):
    u1 = User(email="u1@edulearn.ai", hashed_password="h", full_name="User One")
    u2 = User(email="u2@edulearn.ai", hashed_password="h", full_name="User Two")
    db.add_all([u1, u2])
    db.flush()

    rec = YouTubeStudyRecord(
        user_id=u1.id,
        video_id="xyz98765432",
        video_url="https://www.youtube.com/watch?v=xyz98765432",
        title="DBMS Normalization",
        transcript_text="[00:00] Normalization reduces redundancy.",
        smart_notes={"overview": "Normalization overview."},
        exam_questions={"two_marks": []},
        status="completed",
    )
    db.add(rec)
    db.commit()

    assert db.query(YouTubeStudyRecord).filter(YouTubeStudyRecord.user_id == u1.id).count() == 1
    assert db.query(YouTubeStudyRecord).filter(YouTubeStudyRecord.user_id == u2.id).count() == 0


def test_youtube_knowledge_map_doubt_flashcards_and_quiz_integration():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.core.database import Base
    from app.models.models import User, Subject, YouTubeStudyRecord
    from app.youtube_learning.knowledge_map_service import generate_lecture_knowledge_map
    from app.youtube_learning.doubt_service import answer_lecture_doubt
    from app.youtube_learning.router import (
        generate_youtube_flashcards,
        generate_youtube_quiz,
    )
    from app.youtube_learning.schemas import YouTubeFlashcardGenerateRequest, YouTubeQuizGenerateRequest
    from app.api.flashcards import list_flashcards
    from app.api.quizzes import list_quizzes, submit_quiz_attempt
    from app.schemas.quiz import QuizAttemptSubmit, QuestionAnswerSubmission

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    try:
        user = User(email="yt_int@edu.ai", full_name="YT Student", hashed_password="x")
        db.add(user)
        db.flush()

        sub = Subject(user_id=user.id, name="Artificial Intelligence")
        db.add(sub)
        db.flush()

        segments = [
            {"start": 10.0, "duration": 15.0, "text": "An intelligent agent perceives its environment through sensors and acts through actuators.", "timestamp": "00:10"},
            {"start": 75.0, "duration": 20.0, "text": "Breadth-first search (BFS) explores all nodes at the present depth before moving deeper.", "timestamp": "01:15"},
            {"start": 140.0, "duration": 20.0, "text": "Depth-first search (DFS) explores as far as possible along each branch before backtracking.", "timestamp": "02:20"},
        ]
        smart_notes = {
            "overview": "This lecture covers intelligent agents and uninformed search algorithms BFS and DFS.",
            "subject_area": "Artificial Intelligence",
            "core_concepts": [
                {"title": "Intelligent Agents", "explanation": "Entities that perceive via sensors and act via actuators.", "points": ["Sensors", "Actuators"]},
                {"title": "Breadth-First Search", "explanation": "Explores level by level using a FIFO queue.", "points": ["FIFO Queue", "Complete"]},
            ],
            "important_definitions": [
                {"term": "Intelligent Agent", "definition": "An autonomous entity that perceives its environment through sensors and acts through actuators."},
                {"term": "Breadth-First Search", "definition": "A graph traversal algorithm that explores all neighbor nodes at the current depth prior to moving to nodes at the next depth level."},
            ],
            "video_references": [
                {"topic": "Intelligent Agents", "timestamp": "00:10", "start_seconds": 10},
                {"topic": "Breadth-First Search", "timestamp": "01:15", "start_seconds": 75},
            ],
        }

        rec = YouTubeStudyRecord(
            user_id=user.id,
            video_id="yt123456789",
            video_url="https://www.youtube.com/watch?v=yt123456789",
            title="AI Search & Agents",
            transcript_segments=segments,
            transcript_text=" ".join(s["text"] for s in segments),
            smart_notes=smart_notes,
            exam_questions={"two_marks": [], "five_marks": [], "ten_marks": []},
            subject_id=sub.id,
            status="completed",
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)

        kmap = generate_lecture_knowledge_map(rec.title, smart_notes, segments)
        assert len(kmap["topics"]) >= 2

        doubt = answer_lecture_doubt(rec.title, "Explain Intelligent Agents at 00:10", smart_notes, segments, mode="simple")
        assert doubt["covered_in_lecture"] is True
        assert len(doubt["citations"]) >= 1

        cards = generate_youtube_flashcards(
            record_id=rec.id,
            req=YouTubeFlashcardGenerateRequest(count=4, difficulty="medium"),
            current_user=user,
            db=db,
        )
        assert len(cards) >= 2
        assert all(c.source_type == "youtube" and c.source_video_id == "yt123456789" for c in cards)

        yt_only_cards = list_flashcards(source_type="youtube", current_user=user, db=db)
        doc_only_cards = list_flashcards(source_type="document", current_user=user, db=db)
        assert len(yt_only_cards) == len(cards)
        assert len(doc_only_cards) == 0

        quiz = generate_youtube_quiz(
            record_id=rec.id,
            req=YouTubeQuizGenerateRequest(num_questions=3, difficulty="medium", question_format="mixed"),
            current_user=user,
            db=db,
        )
        assert quiz.source_type == "youtube"
        assert len(quiz.questions) >= 1

        yt_quizzes = list_quizzes(source_type="youtube", current_user=user, db=db)
        assert len(yt_quizzes) == 1

        attempt_res = submit_quiz_attempt(
            attempt_in=QuizAttemptSubmit(
                quiz_id=quiz.id,
                duration_seconds=25,
                responses=[
                    QuestionAnswerSubmission(
                        question_id=q.id,
                        selected_answer=q.correct_answer,
                        time_spent_seconds=8,
                    )
                    for q in quiz.questions
                ],
            ),
            current_user=user,
            db=db,
        )
        assert attempt_res.score_pct == 100.0
    finally:
        db.close()


def test_conversational_noise_filtering_and_clean_headings():
    from app.youtube_learning.transcript_filter import (
        is_conversational_noise,
        clean_academic_sentences,
        extract_clean_topic_title,
    )
    from app.youtube_learning.summary_service import _deterministic_smart_notes
    from app.youtube_learning.knowledge_map_service import generate_lecture_knowledge_map
    from app.youtube_learning.validation_service import validate_youtube_study_output
    from app.youtube_learning.schemas import VideoMetadata

    assert is_conversational_noise("Hey guys, if you're struggling with Java, don't worry. Take a deep breath.") is True
    assert is_conversational_noise("Subscribe to my channel and hit the bell icon!") is True
    assert is_conversational_noise("Encapsulation binds data and methods into a single class unit.") is False

    segments = [
        {"start": 0.0, "duration": 10.0, "text": "Hey guys, if you're struggling with Java, don't worry. Take a deep breath.", "timestamp": "00:00"},
        {"start": 15.0, "duration": 20.0, "text": "Java Primitive Data Types store simple values such as int, double, char, and boolean.", "timestamp": "00:15"},
        {"start": 45.0, "duration": 20.0, "text": "Encapsulation is defined as bundling data fields and methods together inside a class.", "timestamp": "00:45"},
    ]
    cleaned = clean_academic_sentences(segments)
    assert len(cleaned) == 2
    assert all("struggling" not in c["text"].lower() for c in cleaned)

    meta = VideoMetadata(video_id="java1234567", video_url="https://www.youtube.com/watch?v=java1234567", title="Java Programming")
    notes = _deterministic_smart_notes(meta, segments)
    for concept in notes["core_concepts"]:
        assert not is_conversational_noise(concept["title"])

    kmap = generate_lecture_knowledge_map(meta.title, notes, segments)
    assert len(kmap["topics"]) >= 1
    for t in kmap["topics"]:
        assert "struggling" not in t["title"].lower()

    # Validation must strip conversational questions
    _, validated_qs, _ = validate_youtube_study_output(
        notes,
        {"two_marks": [{"question": "Hey guys, don't worry about Java?", "answer": "Some answer text here."}], "five_marks": [], "ten_marks": []},
        segments,
    )
    assert len(validated_qs["two_marks"]) == 0
    assert extract_clean_topic_title("Encapsulation is defined as bundling data.") == "Encapsulation"

