import React, { useState } from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AppProvider, useApp } from './context/AppContext';
import { Layout } from './components/layout/Layout';
import { OnboardingWizard } from './components/onboarding/OnboardingWizard';
import { EducationLevelSetup } from './components/onboarding/EducationLevelSetup';
import { DashboardView } from './components/dashboard/DashboardView';
import { CalendarView } from './components/calendar/CalendarView';
import { SubjectsView } from './components/subjects/SubjectsView';
import { StudyMaterialsView } from './components/materials/StudyMaterialsView';
import { SummariesView } from './components/summaries/SummariesView';
import { YouTubeStudioView } from './components/youtube/YouTubeStudioView';
import { FlashcardsView } from './components/flashcards/FlashcardsView';
import { QuizView } from './components/quizzes/QuizView';
import { AnalyticsView } from './components/analytics/AnalyticsView';
import { KnowledgeMapView } from './components/knowledge_map/KnowledgeMapView';
import { SchoolModeContainer } from './components/school/SchoolModeContainer';
import { ToastProvider, Button, Input, FieldLabel } from './components/ui';
import { Lock, Mail, User as UserIcon } from 'lucide-react';

const AuthScreen: React.FC = () => {
  const { login, register } = useAuth();
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      if (isRegister) {
        await register({ email, password, full_name: fullName });
      } else {
        await login({ email, password });
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F7F6F2] flex flex-col items-center justify-center p-4">
      <div className="w-full max-w-md bg-white border border-[#E6E5DF] rounded-2xl p-7 sm:p-8 shadow-elevated animate-slide-up">
        <div className="text-center mb-7">
          <div className="w-11 h-11 rounded-xl bg-[#EEF1E8] border border-[#D8DFCE] flex items-center justify-center mx-auto mb-3.5">
            <svg viewBox="0 0 32 32" className="w-6 h-6" aria-hidden="true">
              <rect x="6" y="6" width="5" height="15" rx="2.5" fill="#7D8F68" />
              <rect x="13.5" y="4" width="5" height="17" rx="2.5" fill="#A0AD8B" />
              <rect x="21" y="7" width="5" height="14" rx="2.5" fill="#7D8F68" />
              <polygon points="8,22.5 24,22.5 16,28.5" fill="#252923" />
            </svg>
          </div>
          <h1 className="text-2xl font-semibold text-[#252923] tracking-tight">
            EduLearn <span className="text-[#7D8F68]">AI</span>
          </h1>
          <p className="text-xs text-[#5A5E55] mt-1">
            Structured academic preparation for school and college exams
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="mb-4 p-3 rounded-xl bg-[#FDF2F0] border border-[#F5C6BF] text-[#C23522] text-xs font-medium"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {isRegister && (
            <div>
              <FieldLabel htmlFor="auth-fullname">Full Name</FieldLabel>
              <Input
                id="auth-fullname"
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Ananya Krishnan"
                leftIcon={<UserIcon className="w-4 h-4" />}
              />
            </div>
          )}

          <div>
            <FieldLabel htmlFor="auth-email">Email Address</FieldLabel>
            <Input
              id="auth-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="student@school.edu"
              leftIcon={<Mail className="w-4 h-4" />}
            />
          </div>

          <div>
            <FieldLabel htmlFor="auth-password">Password</FieldLabel>
            <Input
              id="auth-password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              leftIcon={<Lock className="w-4 h-4" />}
            />
          </div>

          <Button
            type="submit"
            variant="primary"
            size="lg"
            fullWidth
            loading={loading}
            className="mt-2"
          >
            {loading ? 'Authenticating...' : isRegister ? 'Create Student Account' : 'Sign In'}
          </Button>
        </form>

        <div className="mt-6 text-center text-xs text-[#5A5E55]">
          {isRegister ? 'Already have an account?' : "Don't have an account yet?"}{' '}
          <button
            type="button"
            onClick={() => {
              setIsRegister(!isRegister);
              setError(null);
            }}
            className="text-[#4F5D3F] font-semibold hover:underline ml-1"
          >
            {isRegister ? 'Sign In' : 'Sign Up'}
          </button>
        </div>
      </div>
    </div>
  );
};

const MainRouter: React.FC = () => {
  const { user, loading } = useAuth();
  const { academicMode, currentView } = useApp();

  if (loading) {
    return (
      <div className="min-h-screen bg-[#F7F6F2] flex items-center justify-center text-[#5A5E55] text-sm">
        <div className="flex items-center gap-2.5">
          <div className="w-4 h-4 border-2 border-[#7D8F68] border-t-transparent rounded-full animate-spin" />
          <span>Starting EduLearn AI...</span>
        </div>
      </div>
    );
  }

  if (!user) {
    return <AuthScreen />;
  }

  // First-time or unconfigured existing user: select Education Level once and persist it
  if (!user.education_level) {
    return <EducationLevelSetup />;
  }

  if (academicMode === 'school') {
    return (
      <Layout>
        <SchoolModeContainer />
      </Layout>
    );
  }

  if (!user.is_onboarded) {
    return <OnboardingWizard />;
  }

  return (
    <Layout>
      {currentView === 'dashboard' && <DashboardView />}
      {currentView === 'calendar' && <CalendarView />}
      {currentView === 'subjects' && <SubjectsView />}
      {currentView === 'materials' && <StudyMaterialsView />}
      {currentView === 'summaries' && <SummariesView />}
      {currentView === 'youtube' && <YouTubeStudioView />}
      {currentView === 'flashcards' && <FlashcardsView />}
      {currentView === 'quizzes' && <QuizView />}
      {currentView === 'analytics' && <AnalyticsView />}
      {currentView === 'knowledge_map' && <KnowledgeMapView />}
    </Layout>
  );
};

export function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <AppProvider>
          <MainRouter />
        </AppProvider>
      </AuthProvider>
    </ToastProvider>
  );
}

export default App;
