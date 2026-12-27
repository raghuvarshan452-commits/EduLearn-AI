from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel

class StudyTaskCreate(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    scheduled_date: str  # YYYY-MM-DD
    title: str
    task_type: str = "learn"
    estimated_duration_min: int = 45
    priority: str = "Medium"
    status: str = "Upcoming"
    adaptive_reason: Optional[str] = None

class StudyTaskUpdate(BaseModel):
    scheduled_date: Optional[str] = None
    title: Optional[str] = None
    task_type: Optional[str] = None
    estimated_duration_min: Optional[int] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    adaptive_reason: Optional[str] = None

class StudyTaskResponse(BaseModel):
    id: int
    calendar_id: int
    user_id: int
    subject_id: int
    topic_id: Optional[int]
    scheduled_date: str
    day_name: Optional[str]
    title: str
    task_type: str
    estimated_duration_min: int
    priority: str
    status: str
    adaptive_reason: Optional[str]
    source_citations: List[Dict[str, Any]] = []
    completed_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True

class StudyCalendarResponse(BaseModel):
    id: int
    user_id: int
    name: str
    start_date: datetime
    end_date: datetime
    total_allocated_hours: float
    strategy_mode: str
    is_active: bool
    tasks: List[StudyTaskResponse] = []
    due_flashcards_count: int = 0
    pending_unscheduled_due_flashcards: int = 0
    due_flashcard_groups: List[Dict[str, Any]] = []

    class Config:
        from_attributes = True

class CalendarGenerateRequest(BaseModel):
    start_date: Optional[str] = None  # YYYY-MM-DD
    strategy_mode: Optional[str] = "normal"  # normal, rapid_revision, exam_day
    daily_hours_weekday: Optional[float] = None
    daily_hours_weekend: Optional[float] = None

class AdaptCalendarRequest(BaseModel):
    trigger: str = "quiz_performance"  # quiz_performance, missed_tasks, manual_request
    subject_id: Optional[int] = None
    topic_id: Optional[int] = None
    score_pct: Optional[float] = None

class RescheduleMissedRequest(BaseModel):
    target_start_date: Optional[str] = None  # YYYY-MM-DD


class FlashcardSyncResponse(BaseModel):
    scheduled_count: int = 0
    due_flashcards_count: int = 0
    pending_unscheduled_due_flashcards: int = 0
    due_flashcard_groups: List[Dict[str, Any]] = []
    message: str
