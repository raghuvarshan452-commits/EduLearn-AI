from app.schemas.auth import UserCreate, UserLogin, UserUpdate, UserResponse, Token, TokenData
from app.schemas.exam import TimetableItem, TimetableUploadResponse, ExamCreate, ExamUpdate, ExamResponse, SubjectResponse, SubjectPriorityScore
from app.schemas.material import StudyMaterialResponse, ProcessedDocResponse, TopicResponse
from app.schemas.summary import SummaryGenerateRequest, SummaryResponse
from app.schemas.flashcard import FlashcardGenerateRequest, FlashcardUpdate, FlashcardResponse
from app.schemas.quiz import QuizQuestionSchema, QuizGenerateRequest, QuizSchemaResponse as QuizResponse, QuizAttemptSubmit, QuizAttemptResponse
from app.schemas.calendar import StudyTaskCreate, StudyTaskUpdate, StudyTaskResponse, StudyCalendarResponse, CalendarGenerateRequest, AdaptCalendarRequest, RescheduleMissedRequest
from app.schemas.analytics import TopicAccuracyItem, SubjectProgressItem, AnalyticsOverviewResponse
from app.schemas.coach import AIRecommendationResponse, WhatToStudyNextResponse
