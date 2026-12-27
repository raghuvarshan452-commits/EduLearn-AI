export type EducationLevel = 'school_class_10' | 'college';

export interface User {
  id: number;
  email: string;
  full_name: string;
  daily_hours_weekday: number;
  daily_hours_weekend: number;
  preferred_session_duration_min?: number;
  break_duration_min?: number;
  target_exam_session: string;
  is_onboarded: boolean;
  education_level?: EducationLevel | null;
  education_level_configured_at?: string | null;
  created_at: string;
}

export interface Subject {
  id: number;
  user_id: number;
  name: string;
  code?: string;
  color: string;
  icon: string;
  syllabus_workload_estimate: number;
  target_grade: string;
  priority_score: number;
  created_at: string;
}

export interface Exam {
  id: number;
  user_id: number;
  subject_id: number;
  subject: Subject;
  exam_date: string;
  exam_order: number;
  prep_days: number;
  priority_score: number;
  status: string;
  notes?: string;
  created_at: string;
}

export interface TimetableItem {
  subject_name: string;
  subject_code?: string;
  exam_date: string;
  day?: string;
  start_time?: string;
  end_time?: string;
  session?: string;
  notes?: string;
  syllabus_workload?: number;
  exam_order?: number;
  confidence?: number;
  is_uncertain?: boolean;
}

export interface TimetableConfirmResponse {
  exams: Exam[];
  exams_count: number;
  sessions_generated: number;
  capacity_warning?: string | null;
  message: string;
}

export interface SubjectPriorityScore {
  subject_id: number;
  subject_name: string;
  exam_date: string;
  days_remaining: number;
  urgency_score: number;
  workload_score: number;
  weakness_score: number;
  revision_score: number;
  total_priority_score: number;
  rationale: string;
}

export interface Topic {
  id: number;
  user_id: number;
  subject_id: number;
  unit_name?: string;
  name: string;
  description?: string;
  subtopics?: string[];
  estimated_hours: number;
  difficulty_rating: number;
  current_mastery_pct?: number | null;
  status: string;
  total_questions_attempted: number;
  total_correct: number;
  last_assessed_at?: string;
}

export interface ProcessedDoc {
  id: number;
  material_id: number;
  extracted_text: string;
  structured_headings: Array<{ title: string; page: number; level: number }>;
  topics_detected: Array<{ name: string; estimated_hours?: number }>;
  page_count: number;
  metadata_json: Record<string, any>;
  processed_at: string;
}

export interface StudyMaterial {
  id: number;
  user_id: number;
  subject_id: number;
  file_name: string;
  file_type: string;
  file_size: number;
  extracted_text_status: string;
  upload_date: string;
  processed_doc?: ProcessedDoc;
}

export type VerificationStatus = 'MATCH' | 'MISMATCH' | 'UNCERTAIN';

export interface MaterialVerificationResult {
  verification_status: VerificationStatus;
  selected_subject: string;
  selected_unit?: string | null;
  selected_topic?: string | null;
  detected_subject?: string | null;
  detected_unit?: string | null;
  detected_units: number[];
  detected_topics: string[];
  filename_match?: boolean | null;
  content_match?: boolean | null;
  covers_multiple_units: boolean;
  confidence: number;
  explanation: string;
  reasons: string[];
  analysis_method: string;
  file_name: string;
  verification_token?: string | null;
}

export interface Summary {
  id: number;
  user_id: number;
  subject_id: number;
  topic_id?: number;
  source_material_id?: number | null;
  mode: 'quick' | 'exam_notes' | 'detailed' | 'topic';
  title: string;
  content_markdown: string;
  key_definitions: Array<{ term: string; definition: string; source?: string }>;
  formulas: Array<{ name: string; formula: string; source?: string }>;
  source_references: Array<{ file_name?: string; section: string; page?: number; relevance: string; excerpt?: string }>;
  source_classification?: 'SOURCE_VERIFIED' | 'AI_ENRICHED' | 'UNKNOWN' | string;
  structured_data?: any;
  created_at: string;
}

export interface QuestionBankItem {
  id: number;
  user_id: number;
  subject_id: number;
  topic_id?: number | null;
  source_material_id?: number | null;
  source_summary_id?: number | null;
  source_youtube_record_id?: number | null;
  question_text: string;
  question_type: string;
  mark_allocation?: string | null;
  marks_numeric?: number | null;
  difficulty: string;
  options: string[];
  correct_answer?: string | null;
  explanation?: string | null;
  source_reference?: string | null;
  question_source_classification: 'SOURCE_VERIFIED' | 'AI_ENRICHED' | 'UNKNOWN' | string;
  answer_source_classification: 'SOURCE_VERIFIED' | 'AI_ENRICHED' | 'UNKNOWN' | string;
  source_classification: 'SOURCE_VERIFIED' | 'AI_ENRICHED' | 'UNKNOWN' | string;
  created_at: string;
  updated_at: string;
}

export interface Flashcard {
  id: number;
  user_id: number;
  subject_id: number;
  topic_id?: number;
  question: string;
  answer: string;
  card_type: 'definition' | 'concept' | 'technical' | 'comparison' | 'application' | 'process' | 'qa' | string;
  cognitive_level: 'recall' | 'understanding' | 'application' | 'analysis';
  difficulty: 'easy' | 'medium' | 'hard';
  ease_factor: number;
  interval_days: number;
  repetitions: number;
  is_known: boolean;
  is_difficult: boolean;
  last_reviewed_at?: string;
  next_review_at?: string;
  source_reference?: string;
  source_type?: 'document' | 'youtube' | 'question_bank' | string;
  source_question_id?: number | null;
  source_video_id?: string | null;
  source_video_url?: string | null;
  timestamp_start?: number | null;
  timestamp_label?: string | null;
  created_at: string;
}

export interface QuizQuestion {
  id?: number;
  question_text: string;
  question_type: string;
  options: string[];
  correct_answer?: string;
  explanation?: string;
  cognitive_level: string;
  difficulty: string;
  topic_name?: string;
  source_reference?: string;
  source_question_id?: number | null;
  timestamp_start?: number | null;
  timestamp_label?: string | null;
}

export interface Quiz {
  id: number;
  user_id: number;
  subject_id: number;
  topic_id?: number;
  title: string;
  description?: string;
  difficulty: string;
  total_questions: number;
  time_limit_minutes: number;
  source_type?: 'document' | 'youtube' | string;
  source_video_id?: string | null;
  source_video_url?: string | null;
  created_at: string;
  questions: QuizQuestion[];
  attempts?: QuizAttemptResponse[];
}

export interface QuestionResultDetail {
  question_id: number;
  question_text: string;
  question_type?: string;
  selected_answer: string;
  correct_answer: string;
  is_correct: boolean;
  explanation: string;
  topic_name?: string;
  source_reference?: string;
  source_question_id?: number | null;
  timestamp_start?: number | null;
  timestamp_label?: string | null;
}

export interface QuizAttemptResponse {
  id: number;
  quiz_id: number;
  score_pct: number;
  total_questions: number;
  correct_count: number;
  duration_seconds: number;
  completed_at: string;
  question_results?: QuestionResultDetail[];
  topic_mastery_updates?: {
    new_status: string;
    score?: number;
    new_mastery_pct?: number;
    adaptive_recommendation?: string;
  };
  adaptive_recommendation?: string;
  learning_insights?: {
    strong_topics?: string[];
    weak_topics?: string[];
    answered_count?: number;
    unanswered_count?: number;
    suggested_action?: string;
  };
}

export type QuizAttempt = QuizAttemptResponse;

export interface StudyTask {
  id: number;
  calendar_id: number;
  user_id: number;
  subject_id: number;
  topic_id?: number;
  scheduled_date: string;
  day_name?: string;
  title: string;
  task_type: 'learn' | 'summarize' | 'flashcards' | 'quiz' | 'rapid_revise' | 'review_mistakes' | 'formula_practice';
  estimated_duration_min: number;
  priority: 'High' | 'Medium' | 'Low';
  status: 'Upcoming' | 'InProgress' | 'Completed' | 'Postponed' | 'Missed' | 'NeedsRevision';
  adaptive_reason?: string;
  source_citations?: Array<Record<string, any>>;
  completed_at?: string;
  created_at: string;
}

export interface StudyCalendar {
  id: number;
  user_id: number;
  name: string;
  start_date: string;
  end_date: string;
  total_allocated_hours: number;
  strategy_mode: 'normal' | 'rapid_revision' | 'exam_day';
  is_active: boolean;
  tasks: StudyTask[];
}

export interface AIRecommendation {
  id: number;
  user_id: number;
  subject_id?: number;
  topic_id?: number;
  recommendation_type: string;
  headline: string;
  rationale: string;
  confidence_score: number;
  suggested_action: string;
  action_payload: Record<string, any>;
  is_active: boolean;
  created_at: string;
}

export interface WhatToStudyNext {
  recommended_subject_id: number;
  recommended_subject_name: string;
  recommended_topic_id?: number;
  recommended_topic_name: string;
  recommended_duration_min: number;
  recommended_task_type: string;
  exam_proximity_days: number;
  latest_accuracy_pct?: number | null;
  confidence_level?: string;
  evidence_status?: string;
  headline: string;
  explainable_rationale: string;
  immediate_actions: Array<{ label: string; type: string; subject_id: number; topic_id?: number }>;
}

export interface AnalyticsTopicItem {
  topic_id: number;
  topic_name: string;
  subject_id?: number;
  subject_name: string;
  accuracy_pct?: number | null;
  total_attempts: number;
  status: string;
}

export interface AnalyticsOverview {
  overall_mastery_pct: number;
  overall_quiz_mastery_pct?: number | null;
  topics_strong_count?: number;
  topics_strong_pct?: number | null;
  assessed_topics_count?: number;
  study_streak_days: number;
  total_hours_studied: number;
  total_study_minutes?: number;
  study_time_breakdown?: {
    estimated_task_minutes: number;
    recorded_quiz_minutes: number;
    recorded_flashcard_minutes: number;
    actual_recorded_minutes: number;
    total_study_minutes: number;
    total_hours_studied: number;
  };
  quizzes_completed: number;
  average_quiz_score: number;
  flashcards_mastered: number;
  flashcard_stats?: {
    total_cards: number;
    mastered_cards: number;
    due_cards_count: number;
    overdue_cards_count: number;
    total_reviews: number;
    correct_reviews: number;
    incorrect_reviews: number;
    flashcard_review_accuracy_pct: number | null;
    due_groups: Array<Record<string, any>>;
    topic_flashcard_progress: Array<Record<string, any>>;
  };
  weak_topics: AnalyticsTopicItem[];
  developing_topics?: AnalyticsTopicItem[];
  strong_topics: AnalyticsTopicItem[];
  not_assessed_topics?: AnalyticsTopicItem[];
  subject_progress: Array<{
    subject_id: number;
    subject_name: string;
    subject_color: string;
    exam_date: string | null;
    has_exam?: boolean;
    days_remaining: number | null;
    progress_pct: number;
    assessed_topics_count?: number;
    weak_topics_count: number;
    developing_topics_count?: number;
    strong_topics_count: number;
    total_topics_count: number;
  }>;
  quiz_score_history: Array<{
    attempt_id: number;
    quiz_id: number;
    quiz_title?: string;
    subject_name?: string;
    score_pct: number;
    date: string;
    completed_at?: string;
  }>;
  study_activity_history?: Array<{
    date: string;
    label: string;
    minutes: number;
    hours: number;
  }>;
  recent_activity?: Array<{
    id: string;
    type: 'quiz' | 'study_session' | 'flashcard';
    title: string;
    subject_name: string;
    detail: string;
    score_pct?: number | null;
    date: string;
    timestamp: string;
  }>;
  youtube_stats?: {
    videos_processed: number;
    youtube_flashcards_count: number;
    youtube_flashcards_mastered: number;
    youtube_quizzes_completed: number;
    youtube_avg_quiz_score: number;
    document_flashcards_count: number;
    document_quizzes_completed: number;
  };
}

export interface ActivityDayItem {
  date: string;
  day_label: string;
  weekday: string;
  core_hours: number;
  revision_hours: number;
  total_hours: number;
}

export interface StudyCapacityData {
  today_active_hours: number;
  max_active_hours: number;
  display_capacity: string;
  is_weekend: boolean;
}

export interface DashboardUpcomingExam {
  id: number;
  subject_id: number;
  subject_name: string;
  exam_date: string;
  days_remaining: number;
  urgency_status: string;
}

export interface DashboardSummary {
  user_name: string;
  today_date: string;
  study_streak_days: number;
  study_capacity: StudyCapacityData;
  topics_mastered_pct: number | null;
  topics_mastered_count?: number;
  topics_assessed_count?: number;
  overall_quiz_mastery_pct?: number | null;
  quizzes_completed: number;
  average_quiz_score: number | null;
  active_tasks_count_today: number;
  total_hours_this_week: number;
  week_comparison_text: string;
  week_trend_text: string;
  week_trend_direction: 'up' | 'down' | 'neutral';
  hours_activity_days: ActivityDayItem[];
  upcoming_exams: DashboardUpcomingExam[];
  next_action: any;
  due_flashcards_count?: number;
  overdue_flashcards_count?: number;
  flashcard_review_accuracy_pct?: number | null;
  due_flashcard_groups?: Array<Record<string, any>>;
  study_time_breakdown?: Record<string, any>;
}

export interface YouTubeValidateResult {
  valid: boolean;
  video_id?: string | null;
  normalized_url?: string | null;
  already_processed: boolean;
  existing_record_id?: number | null;
  message: string;
}

export interface YouTubeTranscriptSegment {
  start: number;
  duration: number;
  text: string;
  timestamp: string;
}

export interface YouTubeExamQuestionItem {
  question: string;
  answer: string;
  marks: number;
  key_points?: string[];
  timestamp?: string | null;
  grounding?: string;
}

export interface YouTubeStudyRecord {
  id: number;
  user_id: number;
  video_id: string;
  video_url: string;
  title: string;
  channel_name?: string | null;
  duration_seconds?: number | null;
  thumbnail_url?: string | null;
  source_type: 'youtube_transcript' | 'uploaded_media' | string;
  transcript_language?: string | null;
  transcript_segments: YouTubeTranscriptSegment[];
  transcript_text: string;
  smart_notes: {
    overview?: string;
    subject_area?: string;
    learning_objectives?: string[];
    core_concepts?: Array<{
      title: string;
      explanation: string;
      points?: string[];
      technical_terms?: string[];
      timestamp?: string | null;
      start_seconds?: number | null;
      grounding?: string;
    }>;
    detailed_notes_markdown?: string;
    important_definitions?: Array<{ term: string; definition: string; grounding?: string }>;
    examples_and_applications?: string[];
    formulas_and_procedures?: string[];
    key_takeaways?: string[];
    quick_revision?: {
      keywords?: string[];
      confused_concepts?: string[];
      exam_points?: string[];
    };
    video_references?: Array<{ topic: string; timestamp: string; start_seconds: number }>;
    grounding_summary?: string;
  };
  exam_questions: {
    disclaimer?: string;
    two_marks?: YouTubeExamQuestionItem[];
    five_marks?: YouTubeExamQuestionItem[];
    ten_marks?: YouTubeExamQuestionItem[];
    insufficient_notes?: Record<string, string>;
  };
  knowledge_map?: {
    root?: string;
    topics?: Array<{
      id: string;
      title: string;
      summary?: string;
      timestamp?: string | null;
      start_seconds?: number | null;
      subtopics?: Array<{
        id: string;
        title: string;
        timestamp?: string | null;
        start_seconds?: number | null;
      }>;
    }>;
  };
  subject_id?: number | null;
  topic_id?: number | null;
  status: string;
  created_at: string;
}

export interface YouTubeAskResponse {
  answer: string;
  covered_in_lecture: boolean;
  grounding: string;
  ai_enriched_note?: string;
  citations: Array<{
    timestamp: string;
    start_seconds: number;
    excerpt: string;
  }>;
}

export interface YouTubeStudyListItem {
  id: number;
  video_id: string;
  video_url: string;
  title: string;
  channel_name?: string | null;
  duration_seconds?: number | null;
  thumbnail_url?: string | null;
  source_type: string;
  transcript_language?: string | null;
  status: string;
  created_at: string;
}
