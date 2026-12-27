"""
Phase 4: Separate student-scoped School Mode (TN Class 10 / SSLC) SQLAlchemy models.
Strictly isolated from existing College Mode tables and from the shared read-only corpus DB.
"""
from sqlalchemy import Boolean, Column, Integer, String, Text, DateTime, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.core.time_utils import utc_now_naive


class SchoolProfile(Base):
    __tablename__ = "school_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    board = Column(String(100), default="Tamil Nadu State Board", nullable=False)
    class_level = Column(String(20), default="10", nullable=False)
    medium = Column(String(20), default="English", nullable=False)  # "English" or "Tamil"
    academic_year = Column(String(30), default="", nullable=False)  # Configurable by student
    student_name = Column(String(255), nullable=False)
    preferred_study_days = Column(JSON, default=lambda: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"])
    preferred_subjects = Column(JSON, default=lambda: ["Mathematics", "Science", "Social Science", "English", "Tamil"])
    daily_study_minutes = Column(Integer, default=120, nullable=False)
    created_at = Column(DateTime, default=utc_now_naive)
    updated_at = Column(DateTime, default=utc_now_naive, onupdate=utc_now_naive)

    user = relationship("User", back_populates="school_profile")


class SchoolChapterProgress(Base):
    __tablename__ = "school_chapter_progress"
    __table_args__ = (UniqueConstraint("user_id", "chapter_id", name="uq_school_user_chapter"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    chapter_id = Column(String(64), nullable=False, index=True)
    subject = Column(String(80), nullable=False)
    medium = Column(String(20), nullable=False)
    status = Column(String(30), default="not_started", nullable=False)  # not_started | in_progress | completed
    target_date = Column(String(20), nullable=True)  # YYYY-MM-DD
    completed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=utc_now_naive, onupdate=utc_now_naive)

    user = relationship("User", back_populates="school_chapter_progress")


class SchoolQuestionProgress(Base):
    __tablename__ = "school_question_progress"
    __table_args__ = (UniqueConstraint("user_id", "question_id", name="uq_school_user_question"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(String(64), nullable=False, index=True)
    question_source = Column(String(30), default="book_back", nullable=False)  # book_back | public_exam
    subject = Column(String(80), nullable=False)
    chapter_id = Column(String(64), nullable=True)
    status = Column(String(30), default="completed", nullable=False)  # completed | incorrect | needs_review
    attempts_count = Column(Integer, default=1, nullable=False)
    last_practiced_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="school_question_progress")


class SchoolExamSchedule(Base):
    __tablename__ = "school_exam_schedules"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject = Column(String(80), nullable=False)
    exam_name = Column(String(120), default="Public Examination", nullable=False)
    exam_date = Column(String(20), nullable=False)  # YYYY-MM-DD
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="school_exam_schedules")


class SchoolStudySession(Base):
    __tablename__ = "school_study_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    scheduled_date = Column(String(20), nullable=False, index=True)  # YYYY-MM-DD
    day_name = Column(String(20), nullable=False)
    subject = Column(String(80), nullable=False)
    chapter_id = Column(String(64), nullable=True)
    chapter_title = Column(String(255), nullable=True)
    title = Column(String(255), nullable=False)
    session_type = Column(String(40), default="chapter_study", nullable=False)  # chapter_study | book_back_practice | important_questions | revision
    duration_minutes = Column(Integer, default=45, nullable=False)
    status = Column(String(30), default="planned", nullable=False)  # planned | completed | skipped
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now_naive)

    user = relationship("User", back_populates="school_study_sessions")


class SchoolGeneratedAnswer(Base):
    """
    Cached AI-enriched / AI-generated Class 10 book-back answers.
    Stored separately from the read-only academic corpus and original answer guides.
    Never stores student-private data; keyed by question + source version + model/prompt version.
    """
    __tablename__ = "school_generated_answers"

    id = Column(Integer, primary_key=True, index=True)
    cache_key = Column(String(128), unique=True, nullable=False, index=True)
    question_id = Column(String(64), nullable=False, index=True)
    subject = Column(String(80), nullable=False)
    chapter_id = Column(String(64), nullable=True, index=True)
    marks = Column(Integer, nullable=True)
    source_version = Column(String(64), nullable=False)
    answer_case = Column(String(32), nullable=False)  # GUIDE_VERIFIED | GUIDE_PARTIAL | GUIDE_MISSING
    answer_text = Column(Text, nullable=False)
    textbook_supported_section = Column(Text, nullable=True)
    supplementary_explanation = Column(Text, nullable=True)
    provenance = Column(String(48), nullable=False)
    source_references = Column(JSON, default=list)
    ai_contributions = Column(JSON, default=list)
    model_name = Column(String(80), nullable=False)
    prompt_version = Column(String(32), nullable=False)
    validation_passed = Column(Boolean, default=True, nullable=False)
    validation_issues = Column(JSON, default=list)
    review_status = Column(String(32), default="APPROVED", nullable=False)  # APPROVED | NEEDS_REVIEW | FAILED
    created_at = Column(DateTime, default=utc_now_naive)
    updated_at = Column(DateTime, default=utc_now_naive, onupdate=utc_now_naive)
