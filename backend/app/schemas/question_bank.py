from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class QuestionBankCreate(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    source_material_id: Optional[int] = None
    source_summary_id: Optional[int] = None
    source_youtube_record_id: Optional[int] = None
    question_text: str
    question_type: str = "short_answer"  # two_mark, short_answer, long_answer, mcq, true_false, problem_solving
    mark_allocation: Optional[str] = None  # e.g., "2 Marks", "3-5 Marks", "10+ Marks"
    marks_numeric: Optional[int] = None
    difficulty: str = "medium"  # easy, medium, hard
    options: List[str] = Field(default_factory=list)
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None
    source_reference: Optional[str] = None
    question_source_classification: str = "SOURCE_VERIFIED"  # SOURCE_VERIFIED | AI_ENRICHED
    answer_source_classification: str = "AI_ENRICHED"  # SOURCE_VERIFIED | AI_ENRICHED


class QuestionBankUpdate(BaseModel):
    topic_id: Optional[int] = None
    question_text: Optional[str] = None
    question_type: Optional[str] = None
    mark_allocation: Optional[str] = None
    marks_numeric: Optional[int] = None
    difficulty: Optional[str] = None
    options: Optional[List[str]] = None
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None
    source_reference: Optional[str] = None
    question_source_classification: Optional[str] = None
    answer_source_classification: Optional[str] = None


class QuestionBankResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    subject_id: int
    topic_id: Optional[int] = None
    source_material_id: Optional[int] = None
    source_summary_id: Optional[int] = None
    source_youtube_record_id: Optional[int] = None
    question_text: str
    question_type: str
    mark_allocation: Optional[str] = None
    marks_numeric: Optional[int] = None
    difficulty: str
    options: List[str] = Field(default_factory=list)
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None
    source_reference: Optional[str] = None
    question_source_classification: str
    answer_source_classification: str
    source_classification: str
    created_at: datetime
    updated_at: datetime


class QuestionBankSyncResponse(BaseModel):
    summary_id: int
    created_count: int
    skipped_duplicates: int
    questions: List[QuestionBankResponse] = Field(default_factory=list)


class QuestionBankToQuizRequest(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    question_ids: Optional[List[int]] = None
    mark_allocation: Optional[str] = None
    question_type: Optional[str] = None
    num_questions: int = 5
    title: Optional[str] = None
