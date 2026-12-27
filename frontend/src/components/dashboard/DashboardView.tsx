import React, { useState, useEffect } from 'react';
import {
  Calendar as CalendarIcon,
  Clock,
  Sparkles,
  CheckCircle2,
  Play,
  Layers,
  FileText,
  BarChart3,
  ArrowRight,
  ShieldCheck,
  BookOpen,
  Award,
  Activity,
  Check,
  Zap,
  HelpCircle
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { useAuth } from '../../context/AuthContext';
import { api } from '../../services/api';
import { StudyTask, Topic } from '../../types';
import { getDaysRemaining, formatDateHuman } from '../../utils/dateUtils';
import { Scene3D } from '../common/Scene3D';
import { MetricPillCard } from '../common/MetricPillCard';
import { StudyActivityChart } from '../common/StudyActivityChart';
import { TaskPill } from '../common/TaskPill';
import { EventDateCard } from '../common/EventDateCard';
import { MiniCalendarStrip } from '../common/MiniCalendarStrip';

export const DashboardView: React.FC = () => {
  const { exams, activeCalendar, whatToStudyNext, dashboardSummary, setCurrentView, setFocusTask, refreshData } = useApp();
  const { user } = useAuth();
  const [analyticsOverview, setAnalyticsOverview] = useState<any | null>(null);
  const [weakTopics, setWeakTopics] = useState<Topic[]>([]);

  const now = new Date();
  const todayStr = now.toISOString().split('T')[0];

  const sortedExams = [...exams].sort((a, b) => new Date(a.exam_date).getTime() - new Date(b.exam_date).getTime());
  const nextExam = sortedExams[0];
  const nextExamDays = nextExam ? getDaysRemaining(nextExam.exam_date) : null;

  const todayTasks = activeCalendar?.tasks?.filter(t => t.scheduled_date === todayStr) || [];

  // Fetch real analytics to get weak topics and overall mastery
  useEffect(() => {
    api.getAnalyticsOverview()
      .then((data) => {
        setAnalyticsOverview(data);
        if (data && data.weak_topics) {
          setWeakTopics(data.weak_topics);
        }
      })
      .catch((err) => console.error('Failed to load analytics overview:', err));
  }, []);

  const handleToggleTaskStatus = async (task: StudyTask) => {
    const newStatus = task.status === 'Completed' ? 'Upcoming' : 'Completed';
    try {
      await api.updateTask(task.id, { status: newStatus });
      await refreshData();
    } catch (err) {
      console.error(err);
    }
  };

  const studentName = user?.full_name?.split(' ')[0] || 'Student';

  // If no exams are configured, show welcome onboarding state
  if (!exams || exams.length === 0) {
    return (
      <div className="figma-card p-10 text-center max-w-xl mx-auto my-12 space-y-6">
        <div className="w-16 h-16 bg-[#EEF2EA] text-figma-sidebar rounded-2xl flex items-center justify-center mx-auto border border-[#E6E3DA] shadow-sm">
          <CalendarIcon className="w-8 h-8" />
        </div>
        <div className="space-y-1">
          <h2 className="text-2xl font-black text-figma-textDark">Welcome to EduLearn AI</h2>
          <p className="text-xs text-figma-textMuted max-w-sm mx-auto">
            Get started by entering your upcoming examination dates to activate adaptive capacity-based planning.
          </p>
        </div>
        <button
          onClick={() => setCurrentView('subjects')}
          className="px-6 py-3 rounded-2xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-bold inline-flex items-center gap-2 shadow-md transition"
        >
          Add Examination Schedule <ArrowRight className="w-4 h-4" />
        </button>
      </div>
    );
  }

  // Dynamic greeting subtext based on real exam proximity or real streak
  const greetingSubtext = (() => {
    if (nextExamDays !== null && nextExamDays <= 7) {
      return `High-yield exam phase: ${nextExam?.subject?.name} is in ${nextExamDays} days. Focus on weak topics today!`;
    }
    const streak = dashboardSummary?.study_streak_days ?? 0;
    if (streak > 1) {
      return `You have completed study sessions for ${streak} consecutive days! Keep up the momentum!`;
    } else if (streak === 1) {
      return `Great work logging your study session today! Consistency builds mastery.`;
    }
    return `Welcome to your study hub. Complete today's scheduled tasks to begin your study streak!`;
  })();

  // Study Capacity Display: real scheduled vs maximum capacity
  const maxCapHours = dashboardSummary?.study_capacity?.max_active_hours;
  const studyCapacityDisplay = dashboardSummary?.study_capacity?.display_capacity || '0h / 3h';
  const studyCapacitySubtitle = dashboardSummary?.study_capacity?.is_weekend
    ? `Weekend cap: ${maxCapHours ?? 5}h active`
    : `Weekday cap: ${maxCapHours ?? 3}h active`;

  // Topics Mastered Display: percentage of ASSESSED topics only
  const topicsMasteredDisplay = dashboardSummary?.topics_mastered_pct !== null && dashboardSummary?.topics_mastered_pct !== undefined
    ? `${Math.round(dashboardSummary.topics_mastered_pct)}%`
    : 'Not yet assessed';
  const topicsMasteredSubtitle = dashboardSummary?.topics_assessed_count
    ? `${dashboardSummary.topics_mastered_count} of ${dashboardSummary.topics_assessed_count} assessed`
    : 'No assessed topics yet';

  // Quizzes Solved Display: real count of completed attempts
  const quizzesSolvedDisplay = dashboardSummary?.quizzes_completed ?? (analyticsOverview?.quizzes_completed ?? 0);

  return (
    <div className="space-y-6 pb-12">
      {/* 2-COLUMN MAIN FIGMA DASHBOARD GRID */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* ========================================================================= */}
        {/* LEFT MAIN COLUMN (~68% width - 8 cols on lg) */}
        {/* ========================================================================= */}
        <div className="lg:col-span-8 space-y-6">
          {/* 1. GREETING BANNER: Calm Sage & Off-White Editorial Card */}
          <div className="rounded-2xl bg-[#EEF2EA] border border-[#D6DFCC] p-6 sm:p-8 relative overflow-hidden flex flex-col sm:flex-row sm:items-center justify-between gap-6">
            <div className="space-y-2 max-w-md z-10">
              <h1 className="text-2xl sm:text-3xl font-bold text-[#252821] tracking-tight">
                Welcome back, {studentName}!
              </h1>
              <p className="text-xs sm:text-sm text-[#5C6155] leading-relaxed font-normal">
                {greetingSubtext}
              </p>
              <div className="pt-2 flex items-center gap-3">
                <button
                  onClick={() => setCurrentView('calendar')}
                  className="px-4 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition inline-flex items-center gap-1.5"
                >
                  View Today's Plan →
                </button>
                <button
                  onClick={() => setCurrentView('quizzes')}
                  className="px-4 py-2 rounded-xl bg-white hover:bg-[#FBFAF7] text-[#252821] text-xs font-semibold border border-[#D6DFCC] transition"
                >
                  Practice Drill
                </button>
              </div>
            </div>

            {/* 3D Student Vector Figure matching Figma reference */}
            <div className="flex-shrink-0 self-center sm:self-auto z-10">
              <Scene3D variant="student" />
            </div>
          </div>

          {/* 2. THREE KPI METRIC CARDS (All Bound to Real Database Metrics) */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {/* Card 1: Real Study Capacity (Coral) */}
            <MetricPillCard
              variant="coral"
              title="Study Capacity"
              value={studyCapacityDisplay}
              subtitle={studyCapacitySubtitle}
              icon={Clock}
              onClick={() => setCurrentView('calendar')}
            />

            {/* Card 2: Real Topics Mastered (Cyan) */}
            <MetricPillCard
              variant="cyan"
              title="Topics Mastered"
              value={topicsMasteredDisplay}
              subtitle={topicsMasteredSubtitle}
              icon={Award}
              onClick={() => setCurrentView('analytics')}
            />

            {/* Card 3: Real Quizzes Solved (Lilac) */}
            <MetricPillCard
              variant="lilac"
              title="Quizzes Solved"
              value={quizzesSolvedDisplay}
              subtitle="Completed assessments"
              icon={CheckCircle2}
              onClick={() => setCurrentView('quizzes')}
            />
          </div>

          {/* 3. STUDY HOURS ACTIVITY (Real 7-Day Chart & Comparisons) */}
          <StudyActivityChart
            dailyActivity={dashboardSummary?.hours_activity_days}
            totalHoursSpent={dashboardSummary?.total_hours_this_week ?? 0}
            averageScore={dashboardSummary?.average_quiz_score}
            activeTasksCount={dashboardSummary?.active_tasks_count_today ?? todayTasks.filter(t => t.status !== 'Completed').length}
            comparisonText={dashboardSummary?.week_comparison_text}
            trendText={dashboardSummary?.week_trend_text}
            trendDirection={dashboardSummary?.week_trend_direction}
          />

          {/* 4. EXAM HORIZON & AI STUDY COACH ROW */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {/* Left: Real Exam Horizon 3D Card */}
            {nextExam && (
              <div className="figma-card p-5 flex flex-col justify-between space-y-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-1">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-[#556743] bg-[#EEF2EA] px-2 py-0.5 rounded-md border border-[#D6DFCC]">
                      Next Exam Horizon
                    </span>
                    <h3 className="text-lg font-black text-figma-textDark tracking-tight truncate">
                      {nextExam.subject?.name}
                    </h3>
                    <p className="text-[11px] text-figma-textMuted font-medium">
                      Date: {formatDateHuman(nextExam.exam_date)}
                    </p>
                  </div>

                  {/* 3D Physical Plaque */}
                  <Scene3D variant="countdown" value={nextExamDays ?? 0} label="Days Left" />
                </div>

                <button
                  onClick={() => setCurrentView('calendar')}
                  className="w-full py-2 px-3 rounded-xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-bold shadow-xs transition flex items-center justify-center gap-1.5"
                >
                  <CalendarIcon className="w-3.5 h-3.5" /> View Exam Plan
                </button>
              </div>
            )}

            {/* Right: AI Study Coach Next Best Action */}
            {whatToStudyNext && (
              <div className="figma-card p-5 flex flex-col justify-between space-y-3">
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-[#556743] bg-[#EEF2EA] px-2 py-0.5 rounded-md border border-[#D6DFCC]">
                      Next Best Action
                    </span>
                    <span className="text-[10px] font-semibold text-[#4A5D3A] bg-[#EEF2EA] px-2 py-0.5 rounded-md border border-[#D6DFCC]">
                      {whatToStudyNext.confidence_level} Impact
                    </span>
                  </div>

                  <h3 className="text-sm sm:text-base font-bold text-figma-textDark line-clamp-1">
                    {whatToStudyNext.headline}
                  </h3>
                  <p className="text-[11px] text-figma-textMuted line-clamp-2 leading-relaxed font-medium">
                    {whatToStudyNext.explainable_rationale}
                  </p>
                </div>

                <div className="flex items-center gap-2 pt-1">
                  <button
                    onClick={() => {
                      const firstAction = whatToStudyNext.immediate_actions?.[0];
                      if (firstAction?.type === 'summary') setCurrentView('summaries');
                      else if (firstAction?.type === 'flashcards') setCurrentView('flashcards');
                      else if (firstAction?.type === 'quiz') setCurrentView('quizzes');
                      else setCurrentView('summaries');
                    }}
                    className="flex-1 py-2 px-3 rounded-xl bg-[#9CAF88]/25 hover:bg-[#9CAF88]/40 text-[#252821] text-xs font-semibold border border-[#9CAF88]/50 transition text-center"
                  >
                    Start Now
                  </button>
                  <button
                    onClick={() => setCurrentView('analytics')}
                    className="py-2 px-3 rounded-xl bg-slate-50 hover:bg-slate-100 text-slate-600 text-xs font-semibold border border-slate-200 transition"
                  >
                    View Analytics
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* 5. CURRENT FOCUS & QUICK ACTIONS */}
          <div className="figma-card p-6 space-y-4">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <div>
                <span className="text-[10px] font-extrabold uppercase tracking-wider text-figma-sidebar">
                  Active Syllabus Focus
                </span>
                <h3 className="text-base font-bold text-figma-textDark">
                  {nextExam ? `${nextExam.subject?.name} — Core Concepts` : 'Curriculum Focus'}
                </h3>
              </div>
              <button
                onClick={() => setCurrentView('summaries')}
                className="text-xs font-bold text-figma-sidebar hover:text-[#556743] transition"
              >
                Continue Learning →
              </button>
            </div>

            {/* Quick Action Tiles */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
              <button
                onClick={() => setCurrentView('summaries')}
                className="p-3.5 rounded-2xl bg-[#EEF2EA]/70 hover:bg-[#D6DFCC]/80 border border-[#E6E3DA] text-left transition space-y-1.5 group"
              >
                <div className="w-8 h-8 rounded-xl bg-white text-figma-sidebar flex items-center justify-center shadow-xs group-hover:scale-105 transition-transform">
                  <FileText className="w-4 h-4" />
                </div>
                <p className="text-xs font-bold text-figma-textDark">Smart Summary</p>
                <p className="text-[10px] text-figma-textMuted font-medium">Grounded notes</p>
              </button>

              <button
                onClick={() => setCurrentView('flashcards')}
                className="p-3.5 rounded-2xl bg-amber-50/70 hover:bg-amber-100/80 border border-amber-100 text-left transition space-y-1.5 group"
              >
                <div className="w-8 h-8 rounded-xl bg-white text-amber-600 flex items-center justify-center shadow-xs group-hover:scale-105 transition-transform">
                  <Sparkles className="w-4 h-4" />
                </div>
                <p className="text-xs font-bold text-figma-textDark">Flashcards</p>
                <p className="text-[10px] text-figma-textMuted font-medium">
                  {(dashboardSummary?.due_flashcards_count ?? 0) > 0
                    ? `${dashboardSummary?.due_flashcards_count} due for review`
                    : 'SM-2 Spaced recall'}
                </p>
              </button>

              <button
                onClick={() => setCurrentView('quizzes')}
                className="p-3.5 rounded-2xl bg-blue-50/70 hover:bg-blue-100/80 border border-blue-100 text-left transition space-y-1.5 group"
              >
                <div className="w-8 h-8 rounded-xl bg-white text-blue-600 flex items-center justify-center shadow-xs group-hover:scale-105 transition-transform">
                  <HelpCircle className="w-4 h-4" />
                </div>
                <p className="text-xs font-bold text-figma-textDark">Take Quiz</p>
                <p className="text-[10px] text-figma-textMuted font-medium">Diagnostic drill</p>
              </button>
            </div>
          </div>
        </div>

        {/* ========================================================================= */}
        {/* RIGHT COLUMN (~32% width - 4 cols on lg) */}
        {/* ========================================================================= */}
        <div className="lg:col-span-4 space-y-6">
          {/* 1. FIGMA CALENDER CARD: Month Nav + Weekday Strip + Today Tasks */}
          <div className="figma-card p-6 space-y-5">
            <div className="flex items-center justify-between pb-1">
              <h3 className="text-lg font-bold text-figma-textDark tracking-tight">
                Calender
              </h3>
              <button
                onClick={() => setCurrentView('calendar')}
                className="text-xs font-bold text-figma-sidebar hover:text-[#556743] transition"
              >
                See All
              </button>
            </div>

            {/* Horizontal Weekday Strip */}
            <MiniCalendarStrip onSeeAll={() => setCurrentView('calendar')} />

            {/* Subheader: Today Tasks */}
            <div className="pt-2 border-t border-slate-100 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-bold text-figma-textDark">
                  Today Tasks
                </span>
                <button
                  onClick={() => setCurrentView('calendar')}
                  className="text-xs font-bold text-figma-sidebar hover:text-[#556743] transition"
                >
                  More Tasks
                </button>
              </div>

              {/* Tasks in Figma Pastel Pills (Real Calendar Tasks Only) */}
              <div className="space-y-2.5">
                {todayTasks.length === 0 ? (
                  <div className="p-4 rounded-2xl bg-slate-50 border border-dashed border-slate-200 text-center text-xs text-figma-textMuted py-6 space-y-1">
                    <p className="font-bold text-figma-textDark">No study tasks scheduled for today.</p>
                    <p className="text-[11px]">Tasks will appear here once scheduled in your calendar.</p>
                  </div>
                ) : (
                  todayTasks.map((task, idx) => (
                    <TaskPill
                      key={task.id}
                      title={task.title}
                      durationMin={task.estimated_duration_min}
                      isActive={idx === 0 && task.status !== 'Completed'}
                      isCompleted={task.status === 'Completed'}
                      onToggleStatus={() => handleToggleTaskStatus(task)}
                      onClick={() => setFocusTask(task)}
                    />
                  ))
                )}
              </div>
            </div>
          </div>

          {/* 2. FIGMA UPCOMING EVENTS CARD: Yellow Date Blocks (Real Exams Only) */}
          <div className="figma-card p-6 space-y-4">
            <div className="flex items-center justify-between pb-1">
              <h3 className="text-lg font-bold text-figma-textDark tracking-tight">
                Upcoming Events
              </h3>
              <button
                onClick={() => setCurrentView('subjects')}
                className="text-xs font-bold text-figma-sidebar hover:text-[#556743] transition"
              >
                See All
              </button>
            </div>

            <div className="space-y-3">
              {sortedExams.slice(0, 3).map((ex) => {
                const exDate = new Date(ex.exam_date);
                const dayNum = exDate.getDate();
                const dayLabel = exDate.toLocaleDateString('en-US', { weekday: 'short' });

                return (
                  <EventDateCard
                    key={ex.id}
                    dayNum={dayNum}
                    dayLabel={dayLabel}
                    title={ex.subject?.name || 'Curriculum Exam'}
                    timeSlot="10:00 AM - 1:00 PM"
                    actionText="View Plan"
                    onAction={() => setCurrentView('calendar')}
                  />
                );
              })}

              {sortedExams.length === 0 && (
                <div className="p-4 rounded-2xl bg-slate-50 border border-dashed border-slate-200 text-center text-xs text-figma-textMuted py-6 space-y-1">
                  <p className="font-bold text-figma-textDark">No upcoming exams scheduled.</p>
                  <p className="text-[11px]">Add your exam timetable in Subjects & Exams.</p>
                </div>
              )}
            </div>
          </div>

          {/* 3. LEARNING HEALTH & WEAK TOPICS CARD */}
          <div className="figma-card p-6 space-y-4">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <h3 className="text-base font-bold text-figma-textDark">
                Learning Health
              </h3>
              <span className="text-xs font-bold text-figma-sidebar bg-[#EEF2EA] px-2 py-0.5 rounded-full border border-[#E6E3DA]">
                Diagnostic
              </span>
            </div>

            <div className="flex items-center justify-center py-2">
              <Scene3D
                variant="mastery"
                value={dashboardSummary?.topics_mastered_pct ?? (analyticsOverview?.overall_mastery_pct ?? 0)}
                label="Mastery"
              />
            </div>

            {/* Real Weak Topics */}
            <div className="space-y-2 pt-2 border-t border-slate-100">
              <span className="text-[11px] font-extrabold uppercase tracking-wider text-figma-textMuted">
                Priority Weak Topics
              </span>
              {weakTopics.length > 0 ? (
                weakTopics.slice(0, 3).map((top) => (
                  <div key={top.id} className="space-y-1">
                    <div className="flex justify-between text-xs font-bold text-figma-textDark">
                      <span className="truncate max-w-[180px]">{top.name}</span>
                      <span className="text-red-600 font-mono">
                        {top.current_mastery_pct !== null ? `${Math.round(top.current_mastery_pct)}%` : 'Not Assessed'}
                      </span>
                    </div>
                    <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden">
                      <div
                        style={{ width: `${top.current_mastery_pct || 30}%` }}
                        className="h-full bg-[#FDF0EE]0 rounded-full"
                      />
                    </div>
                  </div>
                ))
              ) : (
                <p className="text-xs text-figma-textMuted italic py-2">
                  No assessed weak topics yet. Complete a quiz to diagnose!
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
