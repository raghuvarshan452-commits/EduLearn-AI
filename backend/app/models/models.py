from sqlalchemy import (
    Column, Integer, String, Text, Float, Boolean, DateTime, ForeignKey, JSON
)
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.core.time_utils import utc_now_naive

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    daily_hours_weekday = Column(Float, default=3.0)
    daily_hours_weekend = Column(Float, default=6.0)
    preferred_session_duration_min = Column(Integer, default=45)
    break_duration_min = Column(Integer, default=10)
    target_exam_session = Column(String(100), default="Final Semester 2026")
    is_onboarded = Column(Boolean, default=False)
    education_level = Column(String(32), nullable=True, default=None)  # 'school_class_10' | 'college' | None
    education_level_configured_at = Column(DateTime, nullable=True, default=None)
    created_at = Column(DateTime, default=utc_now_naive)
    updated_at = Column(DateTime, default=utc_now_naive, onupdate=utc_now_naive)

    subjects = relationship("Subject", back_populates="user", cascade="all, delete-orphan")
    exams = relationship("Exam", back_populates="user", cascade="all, delete-orphan")
    materials = relationship("StudyMaterial", back_populates="user", cascade="all, delete-orphan")
    topics = relationship("Topic", back_populates="user", cascade="all, delete-orphan")
    summaries = relationship("Summary", back_populates="user", cascade="all, delete-orphan")
    flashcards = relationship("Flashcard", back_populates="user", cascade="all, delete-orphan")
    flashcard_reviews = relationship("FlashcardReview", back_populates="user", passive_deletes=True)
    quizzes = relationship("Quiz", back_populates="user", cascade="all, delete-orphan")
    quiz_attempts = relationship("QuizAttempt", back_populates="user", cascade="all, delete-orphan")
    topic_performances = relationship("TopicPerformance", back_populates="user", cascade="all, delete-orphan")
    calendars = relationship("StudyCalendar", back_populates="user", cascade="all, delete-orphan")
    tasks = relationship("StudyTask", back_populates="user", cascade="all, delete-orphan")
    recommendations = relationship("AIRecommendation", back_populates="user", cascade="all, delete-orphan")
    audits = relationship("CalendarAudit", back_populates="user", cascade="all, delete-orphan")
    youtube_records = relationship("YouTubeStudyRecord", back_populates="user", passive_deletes=True)
    question_bank_items = relationship("QuestionBankItem", back_populates="user", passive_deletes=True)
    school_profile = relationship("SchoolProfile", back_populates="user", uselist=False, passive_deletes=True)
    school_chapter_progress = relationship("SchoolChapterProgress", back_populates="user", passive_deletes=True)
    school_question_progress = relationship("SchoolQuestionProgress", back_populates="user", passive_deletes=True)
    school_exam_schedules = relationship("SchoolExamSchedule", back_populates="user", passive_deletes=True)
    school_study_sessions = relationship("SchoolStudySession", back_populates="user", passive_deletes=True)


class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    code = Column(String(50), nullable=True)
    color = Column(String(50), default="#3b82f6")  # Blue default
    icon = Column(String(50), default="book")
    syllabus_workload_estimate = Column(Float, default=10.0)  # in estimated hours
    target_grade = Column(String(10), default="A")
    priority_score = Column(Float, default=50.0)  # Dynamic priority (0-100)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="subjects")
    exams = relationship("Exam", back_populates="subject", cascade="all, delete-orphan")
    materials = relationship("StudyMaterial", back_populates="subject", cascade="all, delete-orphan")
    topics = relationship("Topic", back_populates="subject", cascade="all, delete-orphan")
    tasks = relationship("StudyTask", back_populates="subject", cascade="all, delete-orphan")
    summaries = relationship("Summary", back_populates="subject", cascade="all, delete-orphan")
    flashcards = relationship("Flashcard", back_populates="subject", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="subject", cascade="all, delete-orphan")


class Exam(Base):
    __tablename__ = "exams"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    exam_date = Column(DateTime, nullable=False)
    exam_order = Column(Integer, default=1)
    prep_days = Column(Integer, default=0)
    priority_score = Column(Float, default=50.0)
    status = Column(String(50), default="scheduled")  # scheduled, completed, missed
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="exams")
    subject = relationship("Subject", back_populates="exams")


class StudyMaterial(Base):
    __tablename__ = "study_materials"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    file_name = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)  # pdf, pptx, docx, txt, img, audio, video
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, default=0)
    extracted_text_status = Column(String(50), default="pending")  # pending, processing, completed, failed
    upload_date = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="materials")
    subject = relationship("Subject", back_populates="materials")
    processed_doc = relationship("ProcessedDocument", back_populates="material", uselist=False, cascade="all, delete-orphan")


class ProcessedDocument(Base):
    __tablename__ = "processed_documents"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("study_materials.id", ondelete="CASCADE"), unique=True, nullable=False)
    extracted_text = Column(Text, nullable=False)
    structured_headings = Column(JSON, default=list)
    topics_detected = Column(JSON, default=list)
    page_count = Column(Integer, default=1)
    metadata_json = Column(JSON, default=dict)
    processed_at = Column(DateTime, default=utc_now_naive)

    material = relationship("StudyMaterial", back_populates="processed_doc")


class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    unit_name = Column(String(255), nullable=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    subtopics = Column(JSON, default=list)
    estimated_hours = Column(Float, default=2.0)
    difficulty_rating = Column(Integer, default=3)  # 1-5
    current_mastery_pct = Column(Float, nullable=True, default=None)  # 0-100 or None if unassessed
    status = Column(String(50), default="Not Assessed")  # Not Assessed, Weak, Developing, Strong
    total_questions_attempted = Column(Integer, default=0)
    total_correct = Column(Integer, default=0)
    last_assessed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="topics")
    subject = relationship("Subject", back_populates="topics")
    performances = relationship("TopicPerformance", back_populates="topic", cascade="all, delete-orphan")
    summaries = relationship("Summary", back_populates="topic", cascade="all, delete-orphan")
    flashcards = relationship("Flashcard", back_populates="topic", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="topic", passive_deletes=True)
    tasks = relationship("StudyTask", back_populates="topic", cascade="all, delete-orphan")


class Summary(Base):
    __tablename__ = "summaries"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    source_material_id = Column(Integer, ForeignKey("study_materials.id", ondelete="SET NULL"), nullable=True, index=True)
    mode = Column(String(50), default="exam_notes")  # quick, exam_notes, detailed, topic
    title = Column(String(255), nullable=False)
    content_markdown = Column(Text, nullable=False)
    key_definitions = Column(JSON, default=list)
    formulas = Column(JSON, default=list)
    source_references = Column(JSON, default=list)
    source_classification = Column(String(32), default="UNKNOWN")  # SOURCE_VERIFIED | AI_ENRICHED | UNKNOWN
    structured_data = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="summaries")
    subject = relationship("Subject", back_populates="summaries")
    topic = relationship("Topic", back_populates="summaries")


class Flashcard(Base):
    __tablename__ = "flashcards"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    card_type = Column(String(50), default="qa")  # qa, fill_blank, true_false, formula
    cognitive_level = Column(String(50), default="understanding")  # recall, understanding, application, analysis
    difficulty = Column(String(50), default="medium")  # easy, medium, hard
    ease_factor = Column(Float, default=2.5)
    interval_days = Column(Integer, default=1)
    repetitions = Column(Integer, default=0)
    is_known = Column(Boolean, default=False)
    is_difficult = Column(Boolean, default=False)
    last_reviewed_at = Column(DateTime, nullable=True)
    next_review_at = Column(DateTime, nullable=True)
    source_reference = Column(String(255), nullable=True)
    source_type = Column(String(50), default="document")  # document | youtube | question_bank
    source_question_id = Column(Integer, ForeignKey("question_bank.id", ondelete="SET NULL"), nullable=True, index=True)
    source_video_id = Column(String(32), nullable=True, index=True)
    source_video_url = Column(String(500), nullable=True)
    timestamp_start = Column(Integer, nullable=True)
    timestamp_label = Column(String(32), nullable=True)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="flashcards")
    subject = relationship("Subject", back_populates="flashcards")
    topic = relationship("Topic", back_populates="flashcards")
    reviews = relationship("FlashcardReview", back_populates="flashcard", passive_deletes=True)


class FlashcardReview(Base):
    """
    Persisted per-review history for SM-2 flashcard sessions (Phase 2E.2).
    Kept strictly separate from quiz-based Topic.current_mastery_pct.
    Uses ON DELETE SET NULL on flashcard_id so deleting a card never erases
    historical review analytics or study streaks.
    """
    __tablename__ = "flashcard_reviews"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    flashcard_id = Column(Integer, ForeignKey("flashcards.id", ondelete="SET NULL"), nullable=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    rating = Column(String(20), nullable=False)  # again, hard, good, easy
    is_correct = Column(Boolean, nullable=False)  # True for good/easy, False for again/hard
    previous_interval_days = Column(Integer, default=1, nullable=False)
    new_interval_days = Column(Integer, default=1, nullable=False)
    previous_ease_factor = Column(Float, default=2.5, nullable=False)
    new_ease_factor = Column(Float, default=2.5, nullable=False)
    next_review_at = Column(DateTime, nullable=True)
    duration_seconds = Column(Integer, nullable=True)  # Recorded only when supplied; never fabricated
    reviewed_at = Column(DateTime, default=utc_now_naive, nullable=False, index=True)

    user = relationship("User", back_populates="flashcard_reviews")
    flashcard = relationship("Flashcard", back_populates="reviews")


class Quiz(Base):
    __tablename__ = "quizzes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    difficulty = Column(String(50), default="medium")
    total_questions = Column(Integer, default=5)
    time_limit_minutes = Column(Integer, default=10)
    source_type = Column(String(50), default="document")  # document | youtube
    source_video_id = Column(String(32), nullable=True, index=True)
    source_video_url = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="quizzes")
    subject = relationship("Subject", back_populates="quizzes")
    topic = relationship("Topic", back_populates="quizzes")
    questions = relationship("QuizQuestion", back_populates="quiz", cascade="all, delete-orphan", lazy="joined")
    attempts = relationship("QuizAttempt", back_populates="quiz", cascade="all, delete-orphan")


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id = Column(Integer, primary_key=True, index=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    question_text = Column(Text, nullable=False)
    question_type = Column(String(50), default="mcq")  # mcq, true_false
    options = Column(JSON, nullable=False)  # List of strings
    correct_answer = Column(String(255), nullable=False)
    explanation = Column(Text, nullable=False)
    cognitive_level = Column(String(50), default="understanding")
    difficulty = Column(String(50), default="medium")
    topic_name = Column(String(255), nullable=True)
    source_reference = Column(String(255), nullable=True)
    source_question_id = Column(Integer, ForeignKey("question_bank.id", ondelete="SET NULL"), nullable=True, index=True)
    timestamp_start = Column(Integer, nullable=True)
    timestamp_label = Column(String(32), nullable=True)

    quiz = relationship("Quiz", back_populates="questions")
    responses = relationship("QuizResponse", back_populates="question", cascade="all, delete-orphan")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    score_pct = Column(Float, nullable=False)
    total_questions = Column(Integer, nullable=False)
    correct_count = Column(Integer, nullable=False)
    duration_seconds = Column(Integer, default=0)
    completed_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="quiz_attempts")
    quiz = relationship("Quiz", back_populates="attempts")
    responses = relationship("QuizResponse", back_populates="attempt", cascade="all, delete-orphan")


class QuizResponse(Base):
    __tablename__ = "quiz_responses"

    id = Column(Integer, primary_key=True, index=True)
    attempt_id = Column(Integer, ForeignKey("quiz_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(Integer, ForeignKey("quiz_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    selected_answer = Column(String(255), nullable=False)
    is_correct = Column(Boolean, nullable=False)
    time_spent_seconds = Column(Integer, default=0)

    attempt = relationship("QuizAttempt", back_populates="responses")
    question = relationship("QuizQuestion", back_populates="responses")


class TopicPerformance(Base):
    __tablename__ = "topic_performances"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    accuracy_pct = Column(Float, default=0.0)
    total_attempts = Column(Integer, default=0)
    last_attempt_at = Column(DateTime, default=utc_now_naive)
    classification = Column(String(50), default="Weak")  # Weak, Moderate, Strong

    user = relationship("User", back_populates="topic_performances")
    topic = relationship("Topic", back_populates="performances")


class StudyCalendar(Base):
    __tablename__ = "study_calendars"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), default="Primary Study Calendar")
    start_date = Column(DateTime, default=utc_now_naive)
    end_date = Column(DateTime, nullable=False)
    total_allocated_hours = Column(Float, default=0.0)
    strategy_mode = Column(String(50), default="normal")  # normal, rapid_revision, exam_day
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utc_now_naive)
    updated_at = Column(DateTime, default=utc_now_naive, onupdate=utc_now_naive)

    user = relationship("User", back_populates="calendars")
    tasks = relationship("StudyTask", back_populates="calendar", cascade="all, delete-orphan")


class StudyTask(Base):
    __tablename__ = "study_tasks"

    id = Column(Integer, primary_key=True, index=True)
    calendar_id = Column(Integer, ForeignKey("study_calendars.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    scheduled_date = Column(String(50), nullable=False, index=True)  # YYYY-MM-DD
    day_name = Column(String(50), nullable=True)  # Monday, Tuesday...
    title = Column(String(255), nullable=False)
    task_type = Column(String(50), default="learn")  # learn, summarize, flashcards, quiz, rapid_revise, review_mistakes, formula_practice
    estimated_duration_min = Column(Integer, default=45)
    priority = Column(String(50), default="Medium")  # High, Medium, Low
    status = Column(String(50), default="Upcoming")  # Upcoming, InProgress, Completed, Postponed, Missed, NeedsRevision
    adaptive_reason = Column(Text, nullable=True)
    source_citations = Column(JSON, default=list)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now_naive)

    calendar = relationship("StudyCalendar", back_populates="tasks")
    user = relationship("User", back_populates="tasks")
    subject = relationship("Subject", back_populates="tasks")
    topic = relationship("Topic", back_populates="tasks")


class AIRecommendation(Base):
    __tablename__ = "ai_recommendations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    recommendation_type = Column(String(50), default="study_next")  # study_next, urgent_revision, quiz_retake, rapid_mode, workload_warning
    headline = Column(String(255), nullable=False)
    rationale = Column(Text, nullable=False)
    confidence_score = Column(Float, default=0.95)
    suggested_action = Column(String(100), default="start_session")
    action_payload = Column(JSON, default=dict)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="recommendations")


class CalendarAudit(Base):
    __tablename__ = "calendar_audits"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(50), nullable=False)  # initial_gen, performance_adapt, missed_reschedule, user_edit
    trigger_description = Column(Text, nullable=False)
    changes_summary = Column(JSON, default=dict)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="audits")


class YouTubeStudyRecord(Base):
    __tablename__ = "youtube_study_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    video_id = Column(String(32), nullable=False, index=True)
    video_url = Column(String(500), nullable=False)
    title = Column(String(500), nullable=False)
    channel_name = Column(String(255), nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    thumbnail_url = Column(String(500), nullable=True)
    source_type = Column(String(50), default="youtube_transcript")  # youtube_transcript | uploaded_media
    transcript_language = Column(String(32), nullable=True)
    transcript_segments = Column(JSON, default=list)  # [{start, duration, text, timestamp}]
    transcript_text = Column(Text, nullable=False)
    smart_notes = Column(JSON, default=dict)
    exam_questions = Column(JSON, default=dict)
    knowledge_map = Column(JSON, default=dict)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(50), default="completed")
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="youtube_records")


class QuestionBankItem(Base):
    """
    Independent, student-owned Question Bank repository (Phase 2E.5).
    Decouples academic questions from Smart Summary JSON and YouTube payloads so
    questions can be filtered, updated, reused by Flashcards and Quizzes, and
    safely deleted without destroying learning history (via ON DELETE SET NULL).
    """
    __tablename__ = "question_bank"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    source_material_id = Column(Integer, ForeignKey("study_materials.id", ondelete="SET NULL"), nullable=True, index=True)
    source_summary_id = Column(Integer, ForeignKey("summaries.id", ondelete="SET NULL"), nullable=True, index=True)
    source_youtube_record_id = Column(Integer, ForeignKey("youtube_study_records.id", ondelete="SET NULL"), nullable=True, index=True)

    question_text = Column(Text, nullable=False)
    normalized_hash = Column(String(64), nullable=False, index=True)
    question_type = Column(String(50), default="short_answer", nullable=False)  # two_mark, short_answer, long_answer, mcq, true_false, problem_solving
    mark_allocation = Column(String(32), nullable=True, index=True)  # e.g., "2 Marks", "3-5 Marks", "10+ Marks"
    marks_numeric = Column(Integer, nullable=True)
    difficulty = Column(String(32), default="medium", nullable=False)  # easy, medium, hard

    options = Column(JSON, default=list)  # Optional list of choices for objective/MCQ items
    correct_answer = Column(Text, nullable=True)
    explanation = Column(Text, nullable=True)
    source_reference = Column(String(255), nullable=True)

    # Strict provenance separation (Phase 2C / 2E.5):
    # A question derived from uploaded notes does not automatically verify an AI-generated answer.
    question_source_classification = Column(String(32), default="SOURCE_VERIFIED", nullable=False)  # SOURCE_VERIFIED | AI_ENRICHED
    answer_source_classification = Column(String(32), default="AI_ENRICHED", nullable=False)  # SOURCE_VERIFIED | AI_ENRICHED
    source_classification = Column(String(32), default="AI_ENRICHED", nullable=False)  # Conservative overall: SOURCE_VERIFIED only if both verified

    created_at = Column(DateTime, default=utc_now_naive, nullable=False)
    updated_at = Column(DateTime, default=utc_now_naive, onupdate=utc_now_naive, nullable=False)

    user = relationship("User", back_populates="question_bank_items")
    subject = relationship("Subject")
    topic = relationship("Topic")
    source_material = relationship("StudyMaterial")
    source_summary = relationship("Summary")
    source_youtube_record = relationship("YouTubeStudyRecord")
