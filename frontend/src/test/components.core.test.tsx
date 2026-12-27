import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from '../App';
import { DashboardView } from '../components/dashboard/DashboardView';
import { SummariesView } from '../components/summaries/SummariesView';
import { api } from '../services/api';
import * as AppCtx from '../context/AppContext';
import * as AuthCtx from '../context/AuthContext';

describe('Core Views — Auth, Dashboard, Smart Summaries & Question Bank', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('AuthScreen renders login form, displays invalid-credential error, and toggles to Sign Up', async () => {
    const user = userEvent.setup();
    vi.spyOn(api, 'login').mockRejectedValue(new Error('Incorrect email or password.'));

    render(<App />);
    await waitFor(() => expect(screen.getByRole('button', { name: /sign in/i })).toBeInTheDocument());

    await user.type(screen.getByLabelText(/email address/i), 'bad@edu.test');
    await user.type(screen.getByLabelText(/password/i), 'wrongpass');
    await user.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Incorrect email or password.')
    );

    await user.click(screen.getByRole('button', { name: /sign up/i }));
    expect(screen.getByLabelText(/full name/i)).toBeInTheDocument();
  });

  it('DashboardView renders study capacity using actual max_active_hours, streak, mastery, and AI Coach card', async () => {
    const analyticsSpy = vi.spyOn(api, 'getAnalyticsOverview').mockResolvedValue({
      overall_mastery_pct: 80,
      study_streak_days: 3,
      total_hours_studied: 4.5,
      quizzes_completed: 2,
      average_quiz_score: 85,
      flashcards_mastered: 5,
      weak_topics: [],
      strong_topics: [],
      subject_progress: [],
      quiz_score_history: [],
    });

    vi.spyOn(AuthCtx, 'useAuth').mockReturnValue({
      user: {
        id: 1, email: 'a@b.com', full_name: 'Aarav Kumar',
        daily_hours_weekday: 3, daily_hours_weekend: 5, target_exam_session: '2026',
        is_onboarded: true, education_level: 'college', created_at: '2026-01-01',
      },
      token: 'tok', loading: false, login: vi.fn(), register: vi.fn(),
      loginDemo: vi.fn(), logout: vi.fn(), updateUser: vi.fn(),
      setEducationLevel: vi.fn(), refreshUser: vi.fn(),
    });

    vi.spyOn(AppCtx, 'useApp').mockReturnValue({
      subjects: [{ id: 1, user_id: 1, name: 'Operating Systems', color: '#7D8F68', icon: 'book', syllabus_workload_estimate: 10, target_grade: 'A', priority_score: 70, created_at: '2026-01-01' }],
      exams: [{
        id: 1, user_id: 1, subject_id: 1,
        subject: { id: 1, user_id: 1, name: 'Operating Systems', color: '#7D8F68', icon: 'book', syllabus_workload_estimate: 10, target_grade: 'A', priority_score: 70, created_at: '2026-01-01' },
        exam_date: '2027-01-05T10:00:00', exam_order: 1, prep_days: 9, priority_score: 80, status: 'scheduled', created_at: '2026-01-01',
      }],
      activeCalendar: null,
      whatToStudyNext: {
        recommended_subject_id: 1,
        recommended_subject_name: 'Operating Systems',
        recommended_topic_name: 'Deadlocks',
        recommended_duration_min: 45,
        recommended_task_type: 'quiz',
        exam_proximity_days: 9,
        confidence_level: 'Medium',
        headline: 'Take Diagnostic Quiz: Operating Systems',
        explainable_rationale: "'Deadlocks' has not yet been assessed.",
        immediate_actions: [{ label: 'Start', type: 'quiz', subject_id: 1 }],
      },
      dashboardSummary: {
        user_name: 'Aarav Kumar',
        today_date: '2026-12-27',
        study_streak_days: 3,
        study_capacity: { today_active_hours: 1.5, max_active_hours: 5, display_capacity: '1.5h / 5h', is_weekend: true },
        topics_mastered_pct: 100,
        topics_mastered_count: 1,
        topics_assessed_count: 1,
        quizzes_completed: 2,
        average_quiz_score: 85,
        active_tasks_count_today: 1,
        total_hours_this_week: 2.5,
        week_comparison_text: '2.5h logged this week',
        week_trend_text: '+100%',
        week_trend_direction: 'up',
        hours_activity_days: [],
        upcoming_exams: [],
        next_action: null,
        total_summaries: 3,
        total_flashcards: 4,
        recent_activities: [],
      } as any,
      academicMode: 'college',
      currentView: 'dashboard',
      selectedSubjectId: 1,
      focusTask: null,
      schoolNavContext: {},
      devPreviewEnabled: false,
      devPreviewMode: null,
      refreshData: vi.fn(),
      setDevPreviewMode: vi.fn(),
      setCurrentView: vi.fn(),
      navigateSchoolView: vi.fn(),
      setSelectedSubjectId: vi.fn(),
      setFocusTask: vi.fn(),
    });

    render(<DashboardView />);
    expect(screen.getByText(/Welcome back, Aarav!/i)).toBeInTheDocument();
    expect(screen.getByText('1.5h / 5h')).toBeInTheDocument();
    expect(screen.getByText('Weekend cap: 5h active')).toBeInTheDocument();
    expect(screen.getByText('Take Diagnostic Quiz: Operating Systems')).toBeInTheDocument();
    // Flush DashboardView's async useEffect (api.getAnalyticsOverview) cleanly inside act()
    await waitFor(() => expect(analyticsSpy).toHaveBeenCalledTimes(1));
  });

  it('SummariesView auto-selects subject, renders distinct Verified/AI Enriched/Unknown badges, and supports Question Bank filters & reuse', async () => {
    const user = userEvent.setup();
    const setSelectedSubjectId = vi.fn();
    const setCurrentView = vi.fn();

    vi.spyOn(AppCtx, 'useApp').mockReturnValue({
      subjects: [{ id: 1, user_id: 1, name: 'Operating Systems', color: '#7D8F68', icon: 'book', syllabus_workload_estimate: 10, target_grade: 'A', priority_score: 70, created_at: '2026-01-01' }],
      exams: [], activeCalendar: null, whatToStudyNext: null, dashboardSummary: null,
      academicMode: 'college', currentView: 'summaries', selectedSubjectId: 1,
      focusTask: null, schoolNavContext: {}, devPreviewEnabled: false, devPreviewMode: null,
      refreshData: vi.fn(), setDevPreviewMode: vi.fn(), setCurrentView, navigateSchoolView: vi.fn(),
      setSelectedSubjectId, setFocusTask: vi.fn(),
    });

    vi.spyOn(api, 'listTopics').mockResolvedValue([
      { id: 11, user_id: 1, subject_id: 1, unit_name: 'Unit 1', name: 'CPU Scheduling', estimated_hours: 2, difficulty_rating: 3, status: 'Strong', total_questions_attempted: 5, total_correct: 4 },
    ]);
    vi.spyOn(api, 'listSummaries').mockResolvedValue([
      { id: 1, user_id: 1, subject_id: 1, topic_id: 11, mode: 'exam_notes', title: 'Verified Notes', content_markdown: '## Verified', key_definitions: [], formulas: [], source_references: [], source_classification: 'SOURCE_VERIFIED', created_at: '2026-01-01' },
      { id: 2, user_id: 1, subject_id: 1, topic_id: 11, mode: 'detailed', title: 'Enriched Notes', content_markdown: '## Enriched', key_definitions: [], formulas: [], source_references: [], source_classification: 'AI_ENRICHED', created_at: '2026-01-01' },
      { id: 3, user_id: 1, subject_id: 1, topic_id: 11, mode: 'quick', title: 'Legacy Notes', content_markdown: '## Legacy', key_definitions: [], formulas: [], source_references: [], source_classification: 'UNKNOWN', created_at: '2026-01-01' },
    ]);
    const listQbMock = vi.spyOn(api, 'listQuestionBank').mockResolvedValue([
      {
        id: 50, user_id: 1, subject_id: 1, topic_id: 11, question_text: 'Which scheduler uses a quantum?',
        question_type: 'mcq', mark_allocation: '2 Marks', marks_numeric: 2, difficulty: 'easy',
        options: ['FCFS', 'Round Robin'], correct_answer: 'Round Robin', explanation: 'Quantum based.',
        source_reference: 'os.txt', question_source_classification: 'SOURCE_VERIFIED',
        answer_source_classification: 'AI_ENRICHED', source_classification: 'AI_ENRICHED',
        created_at: '2026-01-01', updated_at: '2026-01-01',
      },
      {
        id: 51, user_id: 1, subject_id: 1, topic_id: 11, question_text: 'Legacy essay question?',
        question_type: 'long_answer', mark_allocation: '10+ Marks', marks_numeric: 10, difficulty: 'hard',
        options: [], correct_answer: 'Detailed comparison.', explanation: '',
        source_reference: 'Legacy', question_source_classification: 'UNKNOWN',
        answer_source_classification: 'UNKNOWN', source_classification: 'UNKNOWN',
        created_at: '2026-01-01', updated_at: '2026-01-01',
      },
    ]);
    const toFcMock = vi.spyOn(api, 'createFlashcardFromQuestion').mockResolvedValue({ id: 99 });
    const toQzMock = vi.spyOn(api, 'createQuizFromQuestions').mockResolvedValue({ id: 77 });

    render(<SummariesView />);

    await waitFor(() => expect(screen.getByText('Saved Summaries')).toBeInTheDocument());
    expect(screen.getAllByText('Verified').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('AI Enriched').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('Unknown').length).toBeGreaterThanOrEqual(1);

    // Switch to Question Bank tab
    await user.click(screen.getByRole('button', { name: /Question Bank/i }));
    await waitFor(() => expect(screen.getByText('Which scheduler uses a quantum?')).toBeInTheDocument());
    expect(screen.getByText('Q: SOURCE_VERIFIED · Ans: AI_ENRICHED · os.txt')).toBeInTheDocument();
    expect(screen.getByText('UNKNOWN')).toBeInTheDocument();

    // Filter by Marks
    await user.selectOptions(screen.getByLabelText('Filter Question Bank by Marks'), '2 Marks');
    await waitFor(() =>
      expect(listQbMock).toHaveBeenCalledWith(expect.objectContaining({ mark_allocation: '2 Marks' }))
    );

    // Add to Flashcards & Practice as Quiz
    await user.click(screen.getAllByRole('button', { name: /Add to Flashcards/i })[0]);
    await waitFor(() => expect(toFcMock).toHaveBeenCalledWith(50));
    expect(screen.getByText(/Added to Flashcards/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Practice as Quiz/i }));
    await waitFor(() => expect(toQzMock).toHaveBeenCalled());
    expect(setCurrentView).toHaveBeenCalledWith('quizzes');
  });
});
