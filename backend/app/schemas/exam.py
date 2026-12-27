from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel

class TimetableItem(BaseModel):
    subject_name: str
    subject_code: Optional[str] = None
    exam_date: str  # YYYY-MM-DD
    day: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    session: Optional[str] = None
    exam_order: Optional[int] = 1
    notes: Optional[str] = None
    syllabus_workload: Optional[float] = 10.0
    confidence: Optional[float] = 0.95
    is_uncertain: Optional[bool] = False

class TimetableUploadResponse(BaseModel):
    extracted_exams: List[TimetableItem]
    confidence_score: float
    message: str

class ExamCreate(BaseModel):
    subject_name: str
    subject_code: Optional[str] = None
    exam_date: datetime
    exam_order: Optional[int] = 1
    syllabus_workload_estimate: Optional[float] = 10.0
    notes: Optional[str] = None

class ExamUpdate(BaseModel):
    exam_date: Optional[datetime] = None
    exam_order: Optional[int] = None
    status: Optional[str] = None
    notes: Optional[str] = None

class SubjectResponse(BaseModel):
    id: int
    user_id: int
    name: str
    code: Optional[str]
    color: str
    icon: str
    syllabus_workload_estimate: float
    target_grade: str
    priority_score: float
    created_at: datetime

    class Config:
        from_attributes = True


class ExamResponse(BaseModel):
    id: int
    user_id: int
    subject_id: int
    subject: SubjectResponse
    exam_date: datetime
    exam_order: int
    prep_days: int
    priority_score: float
    status: str
    notes: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class TimetableConfirmResponse(BaseModel):
    exams: List[ExamResponse]
    exams_count: int
    sessions_generated: int
    capacity_warning: Optional[str] = None
    message: str

class SubjectPriorityScore(BaseModel):
    subject_id: int
    subject_name: str
    exam_date: datetime
    days_remaining: int
    urgency_score: float
    workload_score: float
    weakness_score: float
    revision_score: float
    total_priority_score: float
    rationale: str
