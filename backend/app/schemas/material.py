from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel

class ProcessedDocResponse(BaseModel):
    id: int
    material_id: int
    extracted_text: str
    structured_headings: List[Dict[str, Any]]
    topics_detected: List[Dict[str, Any]]
    page_count: int
    metadata_json: Dict[str, Any]
    processed_at: datetime

    class Config:
        from_attributes = True

class StudyMaterialResponse(BaseModel):
    id: int
    user_id: int
    subject_id: int
    file_name: str
    file_type: str
    file_size: int
    extracted_text_status: str
    upload_date: datetime
    processed_doc: Optional[ProcessedDocResponse] = None

    class Config:
        from_attributes = True

class TopicResponse(BaseModel):
    id: int
    user_id: int
    subject_id: int
    unit_name: Optional[str] = None
    name: str
    description: Optional[str] = None
    subtopics: List[str] = []
    estimated_hours: float
    difficulty_rating: int
    current_mastery_pct: Optional[float] = None
    status: str
    total_questions_attempted: int
    total_correct: int
    last_assessed_at: Optional[datetime] = None

    class Config:
        from_attributes = True
