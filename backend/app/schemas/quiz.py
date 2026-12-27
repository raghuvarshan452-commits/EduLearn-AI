from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, ConfigDict


class QuizQuestionSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None
    question_text: str
    question_type: str = "mcq"
    options: List[str]
    correct_answer: str
    explanation: str
    cognitive_level: str = "understanding"
    difficulty: str = "medium"
    topic_name: Optional[str] = None
    source_reference: Optional[str] = None
    source_question_id: Optional[int] = None
    timestamp_start: Optional[int] = None
    timestamp_label: Optional[str] = None


class QuizQuestionPublicSchema(BaseModel):
    """Public question schema returned before submission — hides correct_answer and explanation."""
    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None
    question_text: str
    question_type: str = "mcq"
    options: List[str]
    cognitive_level: str = "understanding"
    difficulty: str = "medium"
    topic_name: Optional[str] = None
    source_reference: Optional[str] = None
    source_question_id: Optional[int] = None
    timestamp_start: Optional[int] = None
    timestamp_label: Optional[str] = None


class QuizGenerateRequest(BaseModel):
    subject_id: int
    topic_id: Optional[int] = None
    unit_name: Optional[str] = None
    topic_name: Optional[str] = None
    num_questions: int = 5
    difficulty: str = "medium"
    question_format: str = "mixed"  # mixed, mcq, true_false, multiple_correct
    cognitive_level: Optional[str] = "mixed"
    force_regenerate: bool = False


class QuizSchemaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    subject_id: int
    topic_id: Optional[int]
    title: str
    description: Optional[str]
    difficulty: str
    total_questions: int
    time_limit_minutes: int
    source_type: Optional[str] = "document"
    source_video_id: Optional[str] = None
    source_video_url: Optional[str] = None
    created_at: datetime
    questions: List[QuizQuestionPublicSchema] = []


class QuestionAnswerSubmission(BaseModel):
    question_id: int
    selected_answer: str
    time_spent_seconds: Optional[int] = 0


class QuizAttemptSubmit(BaseModel):
    quiz_id: int
    duration_seconds: int
    responses: List[QuestionAnswerSubmission]


class QuestionResultDetail(BaseModel):
    question_id: int
    question_text: str
    question_type: str = "mcq"
    selected_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str
    topic_name: Optional[str] = None
    source_reference: Optional[str] = None
    source_question_id: Optional[int] = None
    timestamp_start: Optional[int] = None
    timestamp_label: Optional[str] = None


class QuizAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    quiz_id: int
    score_pct: float
    total_questions: int
    correct_count: int
    duration_seconds: int
    completed_at: datetime
    question_results: List[QuestionResultDetail] = []
    topic_mastery_updates: Dict[str, Any] = {}
    adaptive_recommendation: Optional[str] = None
    learning_insights: Dict[str, Any] = {}
