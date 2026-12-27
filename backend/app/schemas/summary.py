from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel

class SummaryGenerateRequest(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    mode: str = "exam_notes"  # quick, exam_notes, detailed, topic
    regenerate: Optional[bool] = False
    custom_instructions: Optional[str] = None

class SummaryResponse(BaseModel):
    id: int
    user_id: int
    subject_id: int
    topic_id: Optional[int]
    source_material_id: Optional[int] = None
    mode: str
    title: str
    content_markdown: str
    key_definitions: List[Dict[str, Any]]
    formulas: List[Dict[str, Any]]
    source_references: List[Dict[str, Any]]
    source_classification: Optional[str] = "UNKNOWN"
    structured_data: Optional[Dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True
