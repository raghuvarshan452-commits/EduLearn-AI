from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SchoolProfileUpsert(BaseModel):
    board: str = "Tamil Nadu State Board"
    class_level: str = "10"
    medium: str = Field(..., pattern="^(English|Tamil)$")
    academic_year: str = Field(..., min_length=4, max_length=30)
    student_name: str = Field(..., min_length=1, max_length=255)
    preferred_study_days: List[str] = Field(default_factory=lambda: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"])
    preferred_subjects: List[str] = Field(default_factory=lambda: ["Mathematics", "Science", "Social Science", "English", "Tamil"])
    daily_study_minutes: int = Field(default=120, ge=30, le=600)


class SchoolProfileResponse(BaseModel):
    id: int
    user_id: int
    board: str
    class_level: str
    medium: str
    academic_year: str
    student_name: str
    preferred_study_days: List[str]
    preferred_subjects: List[str]
    daily_study_minutes: int


class ChapterProgressUpdate(BaseModel):
    subject: str
    medium: str
    status: str = Field(..., pattern="^(not_started|in_progress|completed)$")
    target_date: Optional[str] = None


class QuestionPracticeUpdate(BaseModel):
    subject: str
    chapter_id: Optional[str] = None
    question_source: str = Field(default="book_back", pattern="^(book_back|public_exam)$")
    status: str = Field(..., pattern="^(completed|incorrect|needs_review|revision)$")


class SchoolExamCreate(BaseModel):
    subject: str = Field(..., min_length=2, max_length=80)
    exam_name: str = Field(default="Public Examination", max_length=120)
    exam_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    notes: Optional[str] = None


class SchoolSessionCreate(BaseModel):
    scheduled_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    subject: str
    chapter_id: Optional[str] = None
    chapter_title: Optional[str] = None
    title: str = Field(..., min_length=2, max_length=255)
    session_type: str = Field(default="chapter_study", pattern="^(chapter_study|book_back_practice|important_questions|revision)$")
    duration_minutes: int = Field(default=45, ge=15, le=240)


class SchoolSessionUpdate(BaseModel):
    scheduled_date: Optional[str] = None
    subject: Optional[str] = None
    title: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, ge=15, le=240)
    status: Optional[str] = Field(default=None, pattern="^(planned|completed|skipped)$")


class SchoolPlanGenerateRequest(BaseModel):
    horizon_days: int = Field(default=14, ge=3, le=60)
    preferred_days: Optional[List[str]] = None
    preferred_subjects: Optional[List[str]] = None
    daily_study_minutes: Optional[int] = Field(default=None, ge=30, le=600)
    replace_planned: bool = True
