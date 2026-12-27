from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel

class AIRecommendationResponse(BaseModel):
    id: int
    user_id: int
    subject_id: Optional[int]
    topic_id: Optional[int]
    recommendation_type: str
    headline: str
    rationale: str
    confidence_score: float
    suggested_action: str
    action_payload: Dict[str, Any]
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True

class WhatToStudyNextResponse(BaseModel):
    recommended_subject_id: int
    recommended_subject_name: str
    recommended_topic_id: Optional[int]
    recommended_topic_name: str
    recommended_duration_min: int
    recommended_task_type: str
    exam_proximity_days: int
    latest_accuracy_pct: Optional[float] = None
    confidence_level: str = "High"  # High, Medium, Low
    evidence_status: str = "Grounded in recent quiz attempts"
    headline: str
    explainable_rationale: str
    immediate_actions: List[Dict[str, Any]]
