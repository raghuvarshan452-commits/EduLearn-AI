from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class ActivityDayItem(BaseModel):
    date: str
    day_label: str
    weekday: str
    core_hours: float
    revision_hours: float
    total_hours: float


class StudyCapacityData(BaseModel):
    today_active_hours: float
    max_active_hours: float
    display_capacity: str
    is_weekend: bool


class DashboardUpcomingExam(BaseModel):
    id: int
    subject_id: int
    subject_name: str
    exam_date: str
    days_remaining: int
    urgency_status: str


class DashboardRecentActivity(BaseModel):
    id: str
    type: str
    title: str
    subject_name: str
    detail: str
    timestamp: str


class DashboardSummaryResponse(BaseModel):
    user_name: str
    today_date: str
    study_streak_days: int
    study_capacity: StudyCapacityData
    topics_mastered_pct: Optional[float] = None
    topics_mastered_count: int = 0
    topics_assessed_count: int = 0
    overall_quiz_mastery_pct: Optional[float] = None
    quizzes_completed: int = 0
    average_quiz_score: Optional[float] = None
    active_tasks_count_today: int = 0
    total_hours_this_week: float = 0.0
    week_comparison_text: str
    week_trend_text: str
    week_trend_direction: str
    hours_activity_days: List[ActivityDayItem]
    upcoming_exams: List[DashboardUpcomingExam]
    next_action: Optional[Dict[str, Any]] = None
    total_materials: int = 0
    total_summaries: int = 0
    total_flashcards: int = 0
    due_flashcards_count: int = 0
    overdue_flashcards_count: int = 0
    flashcard_review_accuracy_pct: Optional[float] = None
    due_flashcard_groups: List[Dict[str, Any]] = []
    study_time_breakdown: Dict[str, Any] = {}
    recent_activities: List[DashboardRecentActivity] = []
