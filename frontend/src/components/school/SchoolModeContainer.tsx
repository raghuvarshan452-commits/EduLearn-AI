import React, { useEffect, useState } from 'react';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';
import { SchoolProfileView } from './SchoolProfileView';
import { SchoolDashboardView } from './SchoolDashboardView';
import { SchoolSubjectsView } from './SchoolSubjectsView';
import { BookBackPracticeView } from './BookBackPracticeView';
import { ImportantQuestionsView } from './ImportantQuestionsView';
import { SchoolPlannerView } from './SchoolPlannerView';
import { DashboardSkeleton, ErrorState } from '../ui';

export const SchoolModeContainer: React.FC = () => {
  const { currentView, setCurrentView, schoolNavContext } = useApp();
  const [profile, setProfile] = useState<any | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedSubject, setSelectedSubject] = useState<string>('Science');

  const fetchProfile = () => {
    setLoaded(false);
    setLoadError(null);
    api
      .getSchoolProfile()
      .then((res) => {
        setProfile(res.exists ? res.profile : null);
      })
      .catch((err) => {
        console.error('Failed to load school profile:', err);
        setLoadError(err.message || 'Could not load your Class 10 profile.');
      })
      .finally(() => setLoaded(true));
  };

  useEffect(() => {
    fetchProfile();
  }, []);

  if (!loaded) {
    return <DashboardSkeleton />;
  }

  if (loadError) {
    return (
      <div className="py-6">
        <ErrorState
          title="Unable to load Class 10 workspace"
          message={loadError}
          onRetry={fetchProfile}
        />
      </div>
    );
  }

  // First-time School Mode setup if no Class 10 profile exists yet
  if (!profile) {
    return (
      <SchoolProfileView
        initialProfile={null}
        isFirstTime={true}
        onSaved={(saved) => {
          setProfile(saved);
          setCurrentView('school_dashboard');
        }}
      />
    );
  }

  return (
    <div className="min-h-full min-w-0 animate-fade-in">
      {currentView === 'school_dashboard' && (
        <SchoolDashboardView onSelectSubject={(subj) => setSelectedSubject(subj)} />
      )}
      {currentView === 'school_subjects' && (
        <SchoolSubjectsView initialSubject={schoolNavContext.subject || selectedSubject} />
      )}
      {currentView === 'school_book_back' && (
        <BookBackPracticeView
          initialSubject={schoolNavContext.subject}
          initialChapterId={schoolNavContext.chapterId}
        />
      )}
      {currentView === 'school_important' && (
        <ImportantQuestionsView initialSubject={schoolNavContext.subject} />
      )}
      {currentView === 'school_planner' && <SchoolPlannerView />}
      {currentView === 'school_profile' && (
        <SchoolProfileView initialProfile={profile} onSaved={(saved) => setProfile(saved)} />
      )}
      {![
        'school_dashboard',
        'school_subjects',
        'school_book_back',
        'school_important',
        'school_planner',
        'school_profile',
      ].includes(currentView) && (
        <SchoolDashboardView onSelectSubject={(subj) => setSelectedSubject(subj)} />
      )}
    </div>
  );
};
