"""Pydantic schemas for YouTube Learning Studio."""
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class YouTubeURLRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=500)


class YouTubeAnalyzeRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=500)
    force_regenerate: bool = False
    subject_id: Optional[int] = None
    topic_id: Optional[int] = None


class YouTubeAssociationUpdate(BaseModel):
    subject_id: Optional[int] = None
    topic_id: Optional[int] = None


class YouTubeValidateResponse(BaseModel):
    valid: bool
    video_id: Optional[str] = None
    normalized_url: Optional[str] = None
    already_processed: bool = False
    existing_record_id: Optional[int] = None
    message: str


class VideoMetadata(BaseModel):
    video_id: str
    video_url: str
    title: str
    channel_name: Optional[str] = None
    duration_seconds: Optional[int] = None
    thumbnail_url: Optional[str] = None


class TranscriptSegment(BaseModel):
    start: float
    duration: float = 0.0
    text: str
    timestamp: str


class TimestampReference(BaseModel):
    topic: str
    timestamp: str
    start_seconds: int


class DefinitionEntry(BaseModel):
    term: str
    definition: str
    grounding: str = "Transcript Grounded"


class YouTubeSmartNotes(BaseModel):
    overview: str = ""
    subject_area: str = ""
    learning_objectives: List[str] = Field(default_factory=list)
    core_concepts: List[Dict[str, Any]] = Field(default_factory=list)
    detailed_notes_markdown: str = ""
    important_definitions: List[DefinitionEntry] = Field(default_factory=list)
    examples_and_applications: List[str] = Field(default_factory=list)
    formulas_and_procedures: List[str] = Field(default_factory=list)
    key_takeaways: List[str] = Field(default_factory=list)
    video_references: List[TimestampReference] = Field(default_factory=list)
    grounding_summary: str = "Transcript Grounded"


class ExamQuestionItem(BaseModel):
    question: str
    answer: str
    marks: int
    key_points: List[str] = Field(default_factory=list)
    timestamp: Optional[str] = None
    grounding: str = "Transcript Grounded"


class YouTubeExamQuestions(BaseModel):
    disclaimer: str = "AI-generated exam-oriented practice questions based on the lecture transcript."
    two_marks: List[ExamQuestionItem] = Field(default_factory=list)
    five_marks: List[ExamQuestionItem] = Field(default_factory=list)
    ten_marks: List[ExamQuestionItem] = Field(default_factory=list)
    insufficient_notes: Dict[str, str] = Field(default_factory=dict)


class YouTubeStudyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    video_id: str
    video_url: str
    title: str
    channel_name: Optional[str] = None
    duration_seconds: Optional[int] = None
    thumbnail_url: Optional[str] = None
    source_type: str
    transcript_language: Optional[str] = None
    transcript_segments: List[Dict[str, Any]] = Field(default_factory=list)
    transcript_text: str
    smart_notes: Dict[str, Any] = Field(default_factory=dict)
    exam_questions: Dict[str, Any] = Field(default_factory=dict)
    knowledge_map: Dict[str, Any] = Field(default_factory=dict)
    subject_id: Optional[int] = None
    topic_id: Optional[int] = None
    status: str
    created_at: datetime


class YouTubeAskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    mode: str = "standard"  # standard | simple | exam_5mark
    history: List[Dict[str, str]] = Field(default_factory=list)


class YouTubeAskResponse(BaseModel):
    answer: str
    covered_in_lecture: bool = True
    grounding: str = "Transcript Grounded"
    ai_enriched_note: str = ""
    citations: List[Dict[str, Any]] = Field(default_factory=list)


class YouTubeFlashcardGenerateRequest(BaseModel):
    subject_id: Optional[int] = None
    topic_id: Optional[int] = None
    count: int = 8
    difficulty: str = "medium"
    topic_filter: Optional[str] = None
    regenerate: bool = False


class YouTubeQuizGenerateRequest(BaseModel):
    subject_id: Optional[int] = None
    topic_id: Optional[int] = None
    selected_topics: List[str] = Field(default_factory=list)
    num_questions: int = 5
    difficulty: str = "medium"
    question_format: str = "mixed"  # mixed | mcq | multiple_correct | true_false | assertion_reason
    regenerate: bool = False


class YouTubeStudyListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    video_id: str
    video_url: str
    title: str
    channel_name: Optional[str] = None
    duration_seconds: Optional[int] = None
    thumbnail_url: Optional[str] = None
    source_type: str
    transcript_language: Optional[str] = None
    subject_id: Optional[int] = None
    topic_id: Optional[int] = None
    status: str
    created_at: datetime

