import React, { createContext, useContext, useState, useEffect, useMemo } from 'react';
import { Subject, Exam, StudyCalendar, StudyTask, WhatToStudyNext, DashboardSummary } from '../types';
import { api } from '../services/api';
import { useAuth } from './AuthContext';

export type AcademicMode = 'college' | 'school';

export interface SchoolNavContext {
  subject?: string;
  chapterId?: string;
}

interface AppContextType {
  subjects: Subject[];
  exams: Exam[];
  activeCalendar: StudyCalendar | null;
  whatToStudyNext: WhatToStudyNext | null;
  dashboardSummary: DashboardSummary | null;
  academicMode: AcademicMode;
  currentView: string;
  selectedSubjectId: number | null;
  focusTask: StudyTask | null;
  schoolNavContext: SchoolNavContext;
  devPreviewEnabled: boolean;
  devPreviewMode: AcademicMode | null;
  refreshData: () => Promise<void>;
  setDevPreviewMode: (mode: AcademicMode | null) => void;
  setCurrentView: (view: string) => void;
  navigateSchoolView: (view: string, ctx?: SchoolNavContext) => void;
  setSelectedSubjectId: (id: number | null) => void;
  setFocusTask: (task: StudyTask | null) => void;
}

const AppContext = createContext<AppContextType | undefined>(undefined);

function isDevPreviewActivated(): boolean {
  if (!(import.meta as any).env?.DEV) return false;
  try {
    const params = new URLSearchParams(window.location.search);
    if (params.get('devPreview') === '1') {
      localStorage.setItem('edufusion_dev_preview', '1');
      return true;
    }
    if (params.get('devPreview') === '0') {
      localStorage.removeItem('edufusion_dev_preview');
      return false;
    }
    return localStorage.getItem('edufusion_dev_preview') === '1';
  } catch {
    return false;
  }
}

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, token } = useAuth();
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [exams, setExams] = useState<Exam[]>([]);
  const [activeCalendar, setActiveCalendar] = useState<StudyCalendar | null>(null);
  const [whatToStudyNext, setWhatToStudyNext] = useState<WhatToStudyNext | null>(null);
  const [dashboardSummary, setDashboardSummary] = useState<DashboardSummary | null>(null);

  const devPreviewEnabled = useMemo(() => isDevPreviewActivated(), []);
  const [devPreviewMode, setDevPreviewModeState] = useState<AcademicMode | null>(null);

  // Derive academic mode strictly from the user's persisted education_level
  // (with an isolated dev-only preview override never shown to normal students)
  const accountMode: AcademicMode =
    user?.education_level === 'school_class_10' ? 'school' : 'college';
  const academicMode: AcademicMode =
    devPreviewEnabled && devPreviewMode ? devPreviewMode : accountMode;

  const [currentView, setCurrentView] = useState<string>(
    academicMode === 'school' ? 'school_dashboard' : 'dashboard'
  );
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | null>(null);
  const [focusTask, setFocusTask] = useState<StudyTask | null>(null);
  const [schoolNavContext, setSchoolNavContext] = useState<SchoolNavContext>({});

  // Keep default landing view aligned whenever academicMode changes
  useEffect(() => {
    setCurrentView((prev) => {
      const isSchoolView = prev.startsWith('school_');
      if (academicMode === 'school' && !isSchoolView) return 'school_dashboard';
      if (academicMode === 'college' && isSchoolView) return 'dashboard';
      return prev;
    });
  }, [academicMode]);

  const setDevPreviewMode = (mode: AcademicMode | null) => {
    if (!devPreviewEnabled) return;
    setDevPreviewModeState(mode);
  };

  const navigateSchoolView = (view: string, ctx?: SchoolNavContext) => {
    if (ctx) {
      setSchoolNavContext(ctx);
    }
    setCurrentView(view);
  };

  const refreshData = async () => {
    if (!token || !user || academicMode !== 'college') return;
    try {
      const [subs, exs, cal, nextRec, dashSum] = await Promise.all([
        api.listSubjects(),
        api.listExams(),
        api.getActiveCalendar().catch(() => null),
        api.getWhatToStudyNext().catch(() => null),
        api.getDashboardSummary().catch(() => null),
      ]);
      setSubjects(subs || []);
      setExams(exs || []);
      setActiveCalendar(cal);
      setWhatToStudyNext(nextRec);
      setDashboardSummary(dashSum);
    } catch (err) {
      console.error('Failed to load app data', err);
    }
  };

  useEffect(() => {
    if (!user || !token) {
      // Clear all user-scoped state immediately on logout or account switch to prevent stale data leaks
      setSubjects([]);
      setExams([]);
      setActiveCalendar(null);
      setWhatToStudyNext(null);
      setDashboardSummary(null);
      setSelectedSubjectId(null);
      setFocusTask(null);
      setSchoolNavContext({});
      return;
    }
    if (academicMode === 'college') {
      refreshData();
    }
  }, [user, token, academicMode]);

  return (
    <AppContext.Provider
      value={{
        subjects,
        exams,
        activeCalendar,
        whatToStudyNext,
        dashboardSummary,
        academicMode,
        currentView,
        selectedSubjectId,
        focusTask,
        schoolNavContext,
        devPreviewEnabled,
        devPreviewMode,
        refreshData,
        setDevPreviewMode,
        setCurrentView,
        navigateSchoolView,
        setSelectedSubjectId,
        setFocusTask,
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export const useApp = () => {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
};
