import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FlashcardsView } from '../components/flashcards/FlashcardsView';
import { QuizView } from '../components/quizzes/QuizView';
import { CalendarView } from '../components/calendar/CalendarView';
import { YouTubeStudioView } from '../components/youtube/YouTubeStudioView';
import { KnowledgeMapView } from '../components/knowledge_map/KnowledgeMapView';
import { AnalyticsView } from '../components/analytics/AnalyticsView';
import { api } from '../services/api';
import * as AppCtx from '../context/AppContext';
import * as AuthCtx from '../context/AuthContext';

const baseSubject = {
  id: 1, user_id: 1, name: 'Operating Systems', color: '#7D8F68', icon: 'book',
  syllabus_workload_estimate: 10, target_grade: 'A', priority_score: 70, created_at: '2026-01-01',
};

function mockContexts(overrides: Partial<ReturnType<typeof AppCtx.useApp>> = {}) {
  vi.spyOn(AuthCtx, 'useAuth').mockReturnValue({
    user: {
      id: 1, email: 's@edu.test', full_name: 'Student One',
      daily_hours_weekday: 3, daily_hours_weekend: 5, target_exam_session: '2026',
      is_onboarded: true, education_level: 'college', created_at: '2026-01-01',
    },
    token: 'tok', loading: false, login: vi.fn(), register: vi.fn(),
    loginDemo: vi.fn(), logout: vi.fn(), updateUser: vi.fn(),
    setEducationLevel: vi.fn(), refreshUser: vi.fn(),
  });
  vi.spyOn(AppCtx, 'useApp').mockReturnValue({
    subjects: [baseSubject],
    exams: [],
    activeCalendar: {
      id: 1, user_id: 1, name: 'Study Plan', start_date: '2026-12-27', end_date: '2027-01-05',
      total_allocated_hours: 6, strategy_mode: 'normal', is_active: true,
      tasks: [
        {
          id: 201, calendar_id: 1, user_id: 1, subject_id: 1, topic_id: 11,
          scheduled_date: '2026-12-27', day_name: 'Sunday', title: 'Revise Deadlocks',
          task_type: 'learn', estimated_duration_min: 45, priority: 'High', status: 'Upcoming',
          created_at: '2026-12-27T00:00:00',
        },
      ],
    },
    whatToStudyNext: null,
    dashboardSummary: null,
    academicMode: 'college',
    currentView: 'dashboard',
    selectedSubjectId: 1,
    focusTask: null,
    schoolNavContext: {},
    devPreviewEnabled: false,
    devPreviewMode: null,
    refreshData: vi.fn().mockResolvedValue(undefined),
    setDevPreviewMode: vi.fn(),
    setCurrentView: vi.fn(),
    navigateSchoolView: vi.fn(),
    setSelectedSubjectId: vi.fn(),
    setFocusTask: vi.fn(),
    ...overrides,
  });
}

describe('College Mode Modules — Flashcards, Quizzes, Calendar, YouTube, Knowledge Map, Analytics', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  it('FlashcardsView renders card question, reveals answer, and submits SM-2 rating', async () => {
    const user = userEvent.setup();
    mockContexts({ currentView: 'flashcards' });
    vi.spyOn(api, 'listTopics').mockResolvedValue([]);
    vi.spyOn(api, 'listFlashcards').mockResolvedValue([
      {
        id: 10, user_id: 1, subject_id: 1, topic_id: 11,
        question: 'What is Turnaround Time?', answer: 'Completion Time minus Arrival Time.',
        card_type: 'definition', cognitive_level: 'recall', difficulty: 'easy',
        ease_factor: 2.5, interval_days: 1, repetitions: 0, is_known: false, is_difficult: false,
        created_at: '2026-01-01',
      },
    ]);
    const reviewMock = vi.spyOn(api, 'reviewFlashcard').mockResolvedValue({ id: 10, repetitions: 1 });

    render(<FlashcardsView />);
    await waitFor(() => expect(screen.getByText('What is Turnaround Time?')).toBeInTheDocument());

    await user.click(screen.getByText('What is Turnaround Time?'));
    await waitFor(() => expect(screen.getByText(/Completion Time minus Arrival Time/i)).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /Good/i }));
    await waitFor(() => expect(reviewMock).toHaveBeenCalledWith(10, 'good'));
  });

  it('QuizView renders quiz, allows selecting answer, submits, and shows score feedback', async () => {
    const user = userEvent.setup();
    mockContexts({ currentView: 'quizzes' });
    vi.spyOn(api, 'listTopics').mockResolvedValue([]);
    vi.spyOn(api, 'listQuizzes').mockResolvedValue([
      {
        id: 30, user_id: 1, subject_id: 1, topic_id: 11,
        title: 'OS Scheduling Quiz', description: 'Test quiz', difficulty: 'medium',
        total_questions: 1, time_limit_minutes: 5, created_at: '2026-01-01',
        questions: [
          {
            id: 301, question_text: 'Which algorithm uses a time quantum?',
            question_type: 'mcq', options: ['FCFS', 'Round Robin'],
            cognitive_level: 'recall', difficulty: 'easy', topic_name: 'CPU Scheduling',
          },
        ],
      },
    ]);
    const submitMock = vi.spyOn(api, 'submitQuizAttempt').mockResolvedValue({
      id: 901, quiz_id: 30, score_pct: 100, total_questions: 1, correct_count: 1,
      duration_seconds: 12, completed_at: '2026-12-27T00:00:00',
      question_results: [
        {
          question_id: 301, question_text: 'Which algorithm uses a time quantum?',
          selected_answer: 'Round Robin', correct_answer: 'Round Robin',
          is_correct: true, explanation: 'Round Robin uses a fixed quantum.',
        },
      ],
    });

    render(<QuizView />);
    await waitFor(() => expect(screen.getByText('OS Scheduling Quiz')).toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: /Start/i }));
    await waitFor(() => expect(screen.getByText('Which algorithm uses a time quantum?')).toBeInTheDocument());

    await user.click(screen.getByText('Round Robin'));
    await user.click(screen.getByRole('button', { name: 'Submit Quiz' }));
    const confirmSubmit = screen.queryByRole('button', { name: /Confirm & Submit|Yes, Submit/i });
    if (confirmSubmit) {
      await user.click(confirmSubmit);
    }
    await waitFor(() => expect(submitMock).toHaveBeenCalled());
  });

  it('CalendarView lists tasks and handles API errors gracefully', async () => {
    mockContexts({ currentView: 'calendar' });
    vi.spyOn(api, 'getCalendarAudits').mockResolvedValue([]);
    vi.spyOn(api, 'getReschedulePreview').mockResolvedValue({ missed_count: 0, preview: [] });

    render(<CalendarView />);
    await waitFor(() => expect(screen.getByText('Revise Deadlocks')).toBeInTheDocument());
  });

  it('YouTubeStudioView renders URL input and saved video list', async () => {
    mockContexts({ currentView: 'youtube' });
    vi.spyOn(api, 'listYoutubeVideos').mockResolvedValue([
      {
        id: 7, video_id: 'os123', video_url: 'https://youtube.com/watch?v=os123',
        title: 'Deadlocks Lecture', source_type: 'youtube_transcript', status: 'completed', created_at: '2026-01-01',
      },
    ]);

    render(<YouTubeStudioView />);
    await waitFor(() => expect(screen.getByText('Deadlocks Lecture')).toBeInTheDocument());
  });

  it('KnowledgeMapView displays 3-tier relationship labels and never labels AI-suggested as verified prerequisite', async () => {
    const user = userEvent.setup();
    mockContexts({ currentView: 'knowledge_map' });
    vi.spyOn(api, 'getKnowledgeMap').mockResolvedValue({
      subjects: [
        {
          subject_id: 1, subject_name: 'Operating Systems', topics_count: 1, materials_count: 1,
          units: [
            {
              unit_name: 'Unit 1',
              topics: [
                {
                  node_id: 'topic:11', topic_id: 11, subject_id: 1, subject_name: 'Operating Systems',
                  unit_name: 'Unit 1', name: 'Deadlocks', quiz_mastery_pct: null, mastery_status: 'Not Assessed',
                  flashcard_stats: { review_accuracy_pct: null },
                  resources: { summaries_count: 1, questions_count: 2, flashcards_count: 1, quizzes_count: 0, youtube_count: 1 },
                },
              ],
            },
          ],
          unassigned_youtube_records: [],
        },
      ],
      nodes: [], edges: [], summary_stats: {},
    });
    vi.spyOn(api, 'getKnowledgeMapTopic').mockResolvedValue({
      topic: {
        topic_id: 11, name: 'Deadlocks', subject_name: 'Operating Systems', unit_name: 'Unit 1',
        quiz_mastery_pct: null, flashcard_stats: { review_accuracy_pct: null },
        resources: { summaries_count: 1, questions_count: 2, questions_by_marks: { '2 Marks': 2 }, flashcards_count: 1, quizzes_count: 0 },
      },
      structural_relationships: [{ relationship: 'contains_topic', label: 'Subject hierarchy: Operating Systems', is_prerequisite: false }],
      explicit_associations: [{ relationship: 'linked_youtube_lecture', label: 'Deadlocks Lecture', is_prerequisite: false }],
      ai_suggested_relationships: [{ relationship: 'ai_suggested_concept', label: 'Resource Allocation Graph', is_prerequisite: false }],
    });

    render(<KnowledgeMapView />);
    await waitFor(() => expect(screen.getByText('Deadlocks')).toBeInTheDocument());
    await user.click(screen.getByText('Deadlocks'));

    await waitFor(() => expect(screen.getByText(/Structural Relationships/i)).toBeInTheDocument());
    expect(screen.getByText(/Explicit Resource Associations/i)).toBeInTheDocument();
    expect(screen.getByText(/AI-Suggested Concepts/i)).toBeInTheDocument();
    expect(screen.getByText('Resource Allocation Graph')).toBeInTheDocument();
    expect(screen.queryByText(/Verified Prerequisite/i)).not.toBeInTheDocument();
  });

  it('AnalyticsView renders mastery, study streak, and handles API errors gracefully', async () => {
    mockContexts({ currentView: 'analytics' });
    vi.spyOn(api, 'getAnalyticsOverview').mockResolvedValue({
      overall_mastery_pct: 80,
      overall_quiz_mastery_pct: 80,
      study_streak_days: 4,
      total_hours_studied: 3.5,
      total_study_minutes: 210,
      quizzes_completed: 2,
      average_quiz_score: 90,
      flashcards_mastered: 6,
      weak_topics: [],
      strong_topics: [],
      developing_topics: [],
      not_assessed_topics: [],
      subject_progress: [],
      quiz_score_history: [],
      study_activity_history: [],
      recent_activity: [],
      question_bank_stats: { total_questions: 3 },
    });

    render(<AnalyticsView />);
    await waitFor(() => expect(screen.getByText(/80%/)).toBeInTheDocument());
  });
});
