from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel

class FlashcardGenerateRequest(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    count: Optional[int] = 10
    cognitive_levels: Optional[List[str]] = ["recall", "understanding", "application"]
    regenerate: Optional[bool] = False

class FlashcardCreate(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    question: str
    answer: str
    card_type: str = "qa"
    cognitive_level: str = "understanding"
    difficulty: str = "medium"
    source_reference: Optional[str] = None


class FlashcardUpdate(BaseModel):
    question: Optional[str] = None
    answer: Optional[str] = None
    is_known: Optional[bool] = None
    is_difficult: Optional[bool] = None
    rating: Optional[str] = None  # again, hard, good, easy (spaced repetition)
    duration_seconds: Optional[int] = None  # Optional actual review duration in seconds

class FlashcardResponse(BaseModel):
    id: int
    user_id: int
    subject_id: int
    topic_id: Optional[int]
    question: str
    answer: str
    card_type: str
    cognitive_level: str
    difficulty: str
    ease_factor: float
    interval_days: int
    repetitions: int
    is_known: bool
    is_difficult: bool
    last_reviewed_at: Optional[datetime] = None
    next_review_at: Optional[datetime] = None
    source_reference: Optional[str] = None
    source_type: Optional[str] = "document"
    source_question_id: Optional[int] = None
    source_video_id: Optional[str] = None
    source_video_url: Optional[str] = None
    timestamp_start: Optional[int] = None
    timestamp_label: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
