import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { AuthProvider, useAuth } from '../context/AuthContext';
import { AppProvider, useApp } from '../context/AppContext';
import { api } from '../services/api';

const mockUser = {
  id: 10,
  email: 'student@edu.test',
  full_name: 'Test Student',
  daily_hours_weekday: 3,
  daily_hours_weekend: 5,
  target_exam_session: 'May 2026',
  is_onboarded: true,
  education_level: 'college' as const,
  created_at: '2026-01-01T00:00:00',
};

const Harness: React.FC = () => {
  const { user, loading, login, logout } = useAuth();
  const { subjects, selectedSubjectId, setSelectedSubjectId, currentView, setCurrentView } = useApp();

  return (
    <div>
      <div data-testid="loading">{String(loading)}</div>
      <div data-testid="user-email">{user?.email || 'NONE'}</div>
      <div data-testid="subjects-count">{subjects.length}</div>
      <div data-testid="selected-sub">{selectedSubjectId ?? 'NONE'}</div>
      <div data-testid="current-view">{currentView}</div>
      <button onClick={() => login({ email: 'student@edu.test', password: 'pw' })}>Do Login</button>
      <button onClick={() => setSelectedSubjectId(101)}>Select Subject</button>
      <button onClick={() => setCurrentView('summaries')}>Go Summaries</button>
      <button onClick={() => logout()}>Do Logout</button>
    </div>
  );
};

describe('AuthContext & AppContext State Lifecycle', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.spyOn(api, 'listSubjects').mockResolvedValue([
      { id: 101, user_id: 10, name: 'Operating Systems', color: '#7D8F68', icon: 'book', syllabus_workload_estimate: 10, target_grade: 'A', priority_score: 70, created_at: '2026-01-01' },
    ]);
    vi.spyOn(api, 'listExams').mockResolvedValue([]);
    vi.spyOn(api, 'getActiveCalendar').mockResolvedValue(null);
    vi.spyOn(api, 'getWhatToStudyNext').mockResolvedValue(null);
    vi.spyOn(api, 'getDashboardSummary').mockResolvedValue(null);
  });

  it('persists session on login, loads AppContext data, navigates views, and resets ALL stale state on logout', async () => {
    const user = userEvent.setup();
    vi.spyOn(api, 'login').mockResolvedValue({ access_token: 'tok-abc', user: mockUser });
    vi.spyOn(api, 'getMe').mockResolvedValue(mockUser);

    render(
      <AuthProvider>
        <AppProvider>
          <Harness />
        </AppProvider>
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByTestId('loading')).toHaveTextContent('false'));
    expect(screen.getByTestId('user-email')).toHaveTextContent('NONE');

    await user.click(screen.getByText('Do Login'));
    await waitFor(() => expect(screen.getByTestId('user-email')).toHaveTextContent('student@edu.test'));
    await waitFor(() => expect(screen.getByTestId('subjects-count')).toHaveTextContent('1'));
    expect(localStorage.getItem('edufusion_token')).toBe('tok-abc');

    await user.click(screen.getByText('Select Subject'));
    await user.click(screen.getByText('Go Summaries'));
    expect(screen.getByTestId('selected-sub')).toHaveTextContent('101');
    expect(screen.getByTestId('current-view')).toHaveTextContent('summaries');

    // Logout must clear token AND reset all user-scoped AppContext state (no stale data leak!)
    await user.click(screen.getByText('Do Logout'));
    await waitFor(() => expect(screen.getByTestId('user-email')).toHaveTextContent('NONE'));
    expect(localStorage.getItem('edufusion_token')).toBeNull();
    expect(screen.getByTestId('subjects-count')).toHaveTextContent('0');
    expect(screen.getByTestId('selected-sub')).toHaveTextContent('NONE');
  });

  it('clears expired/invalid token when api.getMe() fails on startup', async () => {
    localStorage.setItem('edufusion_token', 'expired-token');
    vi.spyOn(api, 'getMe').mockRejectedValue(new Error('Could not validate credentials'));

    render(
      <AuthProvider>
        <AppProvider>
          <Harness />
        </AppProvider>
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByTestId('loading')).toHaveTextContent('false'));
    expect(screen.getByTestId('user-email')).toHaveTextContent('NONE');
    expect(localStorage.getItem('edufusion_token')).toBeNull();
  });
});
