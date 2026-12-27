from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel

class TopicAccuracyItem(BaseModel):
    topic_id: int
    topic_name: str
    subject_id: int = 0
    subject_name: str
    accuracy_pct: Optional[float] = None
    total_attempts: int
    status: str  # Not Assessed, Weak, Developing, Strong

class SubjectProgressItem(BaseModel):
    subject_id: int
    subject_name: str
    subject_color: str
    exam_date: Optional[datetime] = None
    has_exam: bool = False
    days_remaining: Optional[int] = None
    progress_pct: float
    assessed_topics_count: int = 0
    weak_topics_count: int
    developing_topics_count: int = 0
    strong_topics_count: int
    total_topics_count: int

class AnalyticsOverviewResponse(BaseModel):
    overall_mastery_pct: float
    overall_quiz_mastery_pct: Optional[float] = None
    topics_strong_count: int = 0
    topics_strong_pct: Optional[float] = None
    assessed_topics_count: int = 0
    study_streak_days: int = 0
    total_hours_studied: float
    total_study_minutes: int = 0
    study_time_breakdown: Dict[str, Any] = {}
    quizzes_completed: int
    average_quiz_score: float
    flashcards_mastered: int
    flashcard_stats: Dict[str, Any] = {}
    weak_topics: List[TopicAccuracyItem]
    developing_topics: List[TopicAccuracyItem] = []
    strong_topics: List[TopicAccuracyItem]
    not_assessed_topics: List[TopicAccuracyItem] = []
    subject_progress: List[SubjectProgressItem]
    quiz_score_history: List[Dict[str, Any]]
    study_activity_history: List[Dict[str, Any]] = []
    recent_activity: List[Dict[str, Any]] = []
    youtube_stats: Dict[str, Any] = {}
    question_bank_stats: Dict[str, Any] = {}
