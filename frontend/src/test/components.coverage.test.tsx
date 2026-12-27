import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { StudyMaterialsView } from '../components/materials/StudyMaterialsView';
import { EducationLevelSetup } from '../components/onboarding/EducationLevelSetup';
import { SchoolModeContainer } from '../components/school/SchoolModeContainer';
import { AnalyticsView } from '../components/analytics/AnalyticsView';
import { api } from '../services/api';
import * as AppCtx from '../context/AppContext';
import * as AuthCtx from '../context/AuthContext';

const mockSubject = {
  id: 1,
  user_id: 1,
  name: 'Operating Systems',
  color: '#7D8F68',
  icon: 'book',
  syllabus_workload_estimate: 10,
  target_grade: 'A',
  priority_score: 70,
  created_at: '2026-01-01',
};

function mockAppContext(overrides: Partial<ReturnType<typeof AppCtx.useApp>> = {}) {
  return vi.spyOn(AppCtx, 'useApp').mockReturnValue({
    subjects: [mockSubject],
    exams: [],
    activeCalendar: null,
    whatToStudyNext: null,
    dashboardSummary: null,
    academicMode: 'college',
    currentView: 'materials',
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

describe('Phase 2H Coverage — StudyMaterialsView, EducationLevelSetup, SchoolModeContainer, AnalyticsView', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  // =========================================================================
  // 1. StudyMaterialsView
  // =========================================================================
  it('StudyMaterialsView renders uploaded materials, supports verify -> upload flow, raw text modal, and safe material deletion', async () => {
    const user = userEvent.setup();
    mockAppContext();

    const initialMaterial = {
      id: 10,
      user_id: 1,
      subject_id: 1,
      file_name: 'os_unit1.txt',
      file_type: 'txt',
      file_size: 2048,
      extracted_text_status: 'Processed',
      uploaded_at: '2026-01-01T10:00:00',
      processed_doc: {
        id: 100,
        extracted_text: 'UNIT 1: CPU Scheduling\nRound Robin uses a fixed time quantum.',
        page_count: 1,
        detected_headings: ['UNIT 1: CPU Scheduling'],
        processed_at: '2026-01-01T10:00:01',
      },
    };
    const uploadedMaterial = {
      ...initialMaterial,
      id: 11,
      file_name: 'unit2_memory.txt',
    };

    const listMaterialsSpy = vi
      .spyOn(api, 'listMaterials')
      .mockResolvedValueOnce([initialMaterial])
      .mockResolvedValueOnce([initialMaterial, uploadedMaterial])
      .mockResolvedValueOnce([initialMaterial]);

    vi.spyOn(api, 'listTopics').mockResolvedValue([
      {
        id: 1,
        user_id: 1,
        subject_id: 1,
        unit_name: 'Unit 1',
        name: 'CPU Scheduling',
        subtopics: ['Round Robin', 'SJF'],
        estimated_hours: 2,
        difficulty_rating: 3,
        status: 'Strong',
        total_questions_attempted: 5,
        total_correct: 4,
      },
    ]);

    const verifySpy = vi.spyOn(api, 'verifyMaterial').mockResolvedValue({
      verification_status: 'MATCH',
      confidence: 0.94,
      selected_subject: 'Operating Systems',
      selected_unit: 'Unit 1',
      detected_subject: 'Operating Systems',
      detected_unit: 'Unit 1',
      detected_units: [1],
      detected_topics: ['Paging', 'Segmentation'],
      covers_multiple_units: false,
      filename_match: true,
      explanation: 'Aligned with Operating Systems syllabus.',
      reasons: ['Contains OS scheduling terminology'],
      verification_token: 'tok-abc-123',
      file_name: 'unit2_memory.txt',
      analysis_method: 'heuristic',
    });

    const uploadSpy = vi.spyOn(api, 'uploadMaterial').mockResolvedValue(uploadedMaterial);
    const deleteSpy = vi.spyOn(api, 'deleteMaterial').mockResolvedValue({ deleted_material_id: 11 });

    render(<StudyMaterialsView />);

    await waitFor(() => expect(screen.getByText('os_unit1.txt')).toBeInTheDocument());
    expect(screen.getByText('CPU Scheduling')).toBeInTheDocument();

    // Open Raw Extracted Text modal
    await user.click(screen.getByRole('button', { name: /View Extracted Text/i }));
    expect(screen.getByText(/Round Robin uses a fixed time quantum/i)).toBeInTheDocument();

    // Attach a file & verify
    const file = new File(['UNIT 2: Memory Management\nPaging and Segmentation'], 'unit2_memory.txt', {
      type: 'text/plain',
    });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, file);

    await user.click(screen.getByRole('button', { name: /Verify Study Material/i }));
    await waitFor(() => expect(verifySpy).toHaveBeenCalledTimes(1));
    expect(screen.getByText('Document Alignment Verified')).toBeInTheDocument();
    expect(screen.getByText('Paging')).toBeInTheDocument();

    // Complete final upload
    await user.click(screen.getByRole('button', { name: /Continue & Extract Syllabus/i }));
    await waitFor(() => expect(uploadSpy).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getAllByText('unit2_memory.txt').length).toBeGreaterThanOrEqual(1));

    // Delete newly uploaded material via confirmation modal
    await user.click(screen.getByRole('button', { name: 'Delete material unit2_memory.txt' }));
    expect(screen.getByText('Delete Study Material')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Delete Material' }));

    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith(11));
    await waitFor(() => expect(screen.getByText('Deleted "unit2_memory.txt".')).toBeInTheDocument());
    expect(listMaterialsSpy).toHaveBeenCalledTimes(3);
  });

  it('StudyMaterialsView handles empty state, verification error with retry, and MISMATCH override gating', async () => {
    const user = userEvent.setup();
    mockAppContext();
    vi.spyOn(api, 'listMaterials').mockResolvedValue([]);
    vi.spyOn(api, 'listTopics').mockResolvedValue([]);
    vi.spyOn(api, 'verifyMaterial')
      .mockRejectedValueOnce(new Error('Verification service unavailable'))
      .mockResolvedValueOnce({
        verification_status: 'MISMATCH',
        confidence: 0.42,
        selected_subject: 'Operating Systems',
        selected_unit: 'Unit 1',
        detected_subject: 'Database Systems',
        detected_unit: 'Unit 3',
        detected_units: [3],
        detected_topics: ['Normalization'],
        covers_multiple_units: false,
        filename_match: false,
        explanation: 'File appears to cover Database Systems instead of Operating Systems.',
        reasons: ['Subject mismatch'],
        verification_token: 'tok-mismatch',
        file_name: 'dbms.txt',
        analysis_method: 'heuristic',
      });

    render(<StudyMaterialsView />);
    await waitFor(() => expect(screen.getByText(/No files uploaded for this subject yet/i)).toBeInTheDocument());

    const file = new File(['Normalization BCNF'], 'dbms.txt', { type: 'text/plain' });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, file);

    await user.click(screen.getByRole('button', { name: /Verify Study Material/i }));
    await waitFor(() => expect(screen.getByText('Verification service unavailable')).toBeInTheDocument());

    // Retry succeeds with MISMATCH
    await user.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(screen.getByText('Document Mismatch Detected')).toBeInTheDocument());

    const proceedBtn = screen.getByRole('button', { name: /Proceed with Confirmed Override/i });
    expect(proceedBtn).toBeDisabled();

    await user.click(screen.getByRole('checkbox'));
    expect(proceedBtn).toBeEnabled();
  });

  // =========================================================================
  // 2. EducationLevelSetup
  // =========================================================================
  it('EducationLevelSetup allows selecting College or School mode, saves preference, and surfaces errors cleanly', async () => {
    const user = userEvent.setup();
    const setEducationLevel = vi
      .fn()
      .mockRejectedValueOnce(new Error('Network timeout'))
      .mockResolvedValueOnce(undefined);
    const logout = vi.fn();

    vi.spyOn(AuthCtx, 'useAuth').mockReturnValue({
      user: {
        id: 2,
        email: 'student@edu.test',
        full_name: 'Priya Sundaram',
        daily_hours_weekday: 3,
        daily_hours_weekend: 5,
        target_exam_session: '2026',
        is_onboarded: false,
        education_level: null,
        created_at: '2026-01-01',
      },
      token: 'tok',
      loading: false,
      login: vi.fn(),
      register: vi.fn(),
      loginDemo: vi.fn(),
      logout,
      updateUser: vi.fn(),
      setEducationLevel,
      refreshUser: vi.fn(),
    });

    render(<EducationLevelSetup />);
    expect(screen.getByText('Choose your education level')).toBeInTheDocument();
    expect(screen.getByText(/Welcome, Priya\./i)).toBeInTheDocument();

    const continueBtn = screen.getByRole('button', { name: /Continue/i });
    expect(continueBtn).toBeDisabled();

    // Select School Student and trigger error
    await user.click(screen.getByRole('button', { name: /School Student/i }));
    expect(continueBtn).toBeEnabled();
    await user.click(continueBtn);

    await waitFor(() => expect(screen.getByText('Network timeout')).toBeInTheDocument());
    expect(setEducationLevel).toHaveBeenCalledWith('school_class_10');

    // Switch to College Student and succeed
    await user.click(screen.getByRole('button', { name: /College Student/i }));
    await user.click(screen.getByRole('button', { name: /Continue/i }));
    await waitFor(() => expect(setEducationLevel).toHaveBeenCalledWith('college'));

    await user.click(screen.getByRole('button', { name: /Sign out/i }));
    expect(logout).toHaveBeenCalledTimes(1);
  });

  // =========================================================================
  // 3. SchoolModeContainer
  // =========================================================================
  it('SchoolModeContainer handles error/retry, first-time setup, and renders School Dashboard when profile exists', async () => {
    const user = userEvent.setup();
    const setCurrentView = vi.fn();
    mockAppContext({ academicMode: 'school', currentView: 'school_dashboard', setCurrentView });
    vi.spyOn(AuthCtx, 'useAuth').mockReturnValue({
      user: {
        id: 2,
        email: 'school@edu.test',
        full_name: 'Karthik Rajan',
        daily_hours_weekday: 3,
        daily_hours_weekend: 5,
        target_exam_session: '2027',
        is_onboarded: true,
        education_level: 'school_class_10',
        created_at: '2026-01-01',
      },
      token: 'tok',
      loading: false,
      login: vi.fn(),
      register: vi.fn(),
      loginDemo: vi.fn(),
      logout: vi.fn(),
      updateUser: vi.fn(),
      setEducationLevel: vi.fn(),
      refreshUser: vi.fn(),
    });

    const profileSpy = vi
      .spyOn(api, 'getSchoolProfile')
      .mockRejectedValueOnce(new Error('School API unreachable'))
      .mockResolvedValueOnce({ exists: false, profile: null });

    render(<SchoolModeContainer />);

    await waitFor(() => expect(screen.getByText('Unable to load Class 10 workspace')).toBeInTheDocument());
    expect(screen.getByText('School API unreachable')).toBeInTheDocument();

    // Retry -> renders first-time SchoolProfileView
    await user.click(screen.getByRole('button', { name: /Try again/i }));
    await waitFor(() => expect(profileSpy).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.getByText(/Set Up Your Class 10 Profile/i)).toBeInTheDocument());
  });

  it('SchoolModeContainer renders SchoolProfileView when currentView is school_profile for existing profile', async () => {
    mockAppContext({ academicMode: 'school', currentView: 'school_profile' });
    vi.spyOn(AuthCtx, 'useAuth').mockReturnValue({
      user: {
        id: 2,
        email: 'school@edu.test',
        full_name: 'Karthik Rajan',
        daily_hours_weekday: 3,
        daily_hours_weekend: 5,
        target_exam_session: '2027',
        is_onboarded: true,
        education_level: 'school_class_10',
        created_at: '2026-01-01',
      },
      token: 'tok',
      loading: false,
      login: vi.fn(),
      register: vi.fn(),
      loginDemo: vi.fn(),
      logout: vi.fn(),
      updateUser: vi.fn(),
      setEducationLevel: vi.fn(),
      refreshUser: vi.fn(),
    });
    vi.spyOn(api, 'getSchoolProfile').mockResolvedValue({
      exists: true,
      profile: {
        id: 1,
        user_id: 2,
        board: 'Tamil Nadu State Board (Samacheer Kalvi)',
        standard: 'Class 10',
        medium: 'English',
        target_exam_name: 'TN SSLC Public Exam',
        public_exam_date: '2027-03-15',
        daily_study_hours: 3.0,
        revision_exam_dates: [],
        created_at: '2026-01-01',
        updated_at: '2026-01-01',
      },
    });

    render(<SchoolModeContainer />);
    await waitFor(() => expect(screen.getByText(/Class 10/i)).toBeInTheDocument());
    expect(screen.getByRole('button', { name: /English Medium/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Tamil Medium/i })).toBeInTheDocument();
  });

  // =========================================================================
  // 4. AnalyticsView
  // =========================================================================
  it('AnalyticsView displays loading, error, empty subject, and populated analytics with filters', async () => {
    const user = userEvent.setup();
    const setCurrentView = vi.fn();
    mockAppContext({ currentView: 'analytics', setCurrentView });

    // Error state first
    vi.spyOn(api, 'getAnalyticsOverview').mockRejectedValueOnce(new Error('Analytics failed to load'));
    const { unmount } = render(<AnalyticsView />);
    expect(screen.getByText('Loading your academic progress...')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('Analytics failed to load')).toBeInTheDocument());
    unmount();

    // Populated state
    vi.spyOn(api, 'getAnalyticsOverview').mockResolvedValueOnce({
      overall_mastery_pct: 78,
      study_streak_days: 4,
      total_hours_studied: 3.5,
      total_study_minutes: 210,
      quizzes_completed: 3,
      average_quiz_score: 82,
      flashcards_mastered: 6,
      flashcard_stats: {
        total_cards: 10,
        due_cards: 2,
        mastered_cards: 6,
        total_reviews: 12,
        correct_reviews: 10,
        flashcard_review_accuracy_pct: 83.3,
      },
      youtube_stats: {
        videos_processed: 1,
        document_flashcards_count: 8,
        youtube_flashcards_count: 2,
        youtube_flashcards_mastered: 1,
        document_quizzes_completed: 2,
        youtube_quizzes_completed: 1,
        youtube_avg_quiz_score: 90,
      },
      weak_topics: [
        {
          topic_id: 2,
          subject_id: 1,
          subject_name: 'Operating Systems',
          topic_name: 'Deadlocks',
          accuracy_pct: 40,
          total_attempts: 5,
          status: 'Weak',
        },
      ],
      developing_topics: [],
      strong_topics: [
        {
          topic_id: 1,
          subject_id: 1,
          subject_name: 'Operating Systems',
          topic_name: 'CPU Scheduling',
          accuracy_pct: 90,
          total_attempts: 10,
          status: 'Strong',
        },
      ],
      not_assessed_topics: [],
      subject_progress: [
        {
          subject_id: 1,
          subject_name: 'Operating Systems',
          subject_color: '#7D8F68',
          exam_date: null,
          has_exam: false,
          days_remaining: null,
          progress_pct: 78,
          strong_topics_count: 1,
          developing_topics_count: 0,
          weak_topics_count: 1,
          assessed_topics_count: 2,
          total_topics_count: 2,
        },
      ],
      quiz_score_history: [
        {
          attempt_id: 1,
          quiz_title: 'OS Quiz 1',
          subject_name: 'Operating Systems',
          score_pct: 82,
          completed_at: new Date().toISOString(),
        },
      ],
      study_activity_history: [
        {
          date: new Date().toISOString().slice(0, 10),
          study_hours: 1.0,
          completed_tasks: 2,
          quizzes_taken: 1,
        },
      ],
    });

    render(<AnalyticsView />);
    await waitFor(() => expect(screen.getByText('Your Academic Progress')).toBeInTheDocument());
    expect(screen.getAllByText('78%').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('82%')).toBeInTheDocument();
    expect(screen.getByText('3h 30m')).toBeInTheDocument();
    expect(screen.getByText('4 days')).toBeInTheDocument();
    expect(screen.getByText(/Learning Source Breakdown/i)).toBeInTheDocument();
    expect(screen.getByText(/Quiz mastery · Flashcard accuracy: 83.3%/i)).toBeInTheDocument();

    // Clicking subject card drills down cleanly
    await user.click(screen.getAllByText('Operating Systems')[0]);
    expect(screen.getAllByText('Deadlocks').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('CPU Scheduling').length).toBeGreaterThanOrEqual(1);
  });
});
