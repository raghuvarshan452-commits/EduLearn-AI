import React, { useState, useMemo } from 'react';
import {
  Calendar as CalendarIcon,
  CheckCircle2,
  RefreshCw,
  Play,
  Sparkles,
  Clock,
  AlertCircle,
  Coffee,
  Check,
  X,
  ChevronLeft,
  ChevronRight,
  Plus,
  Trash2
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { useAuth } from '../../context/AuthContext';
import { api } from '../../services/api';
import { StudyTask, Subject } from '../../types';
import { getTodayString } from '../../utils/dateUtils';
import { Modal } from '../ui';

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

interface SubjectTheme {
  pill: string;
  dot: string;
  badge: string;
}

const FALLBACK_THEMES: SubjectTheme[] = [
  { pill: 'bg-[#EEF2EA] text-[#556743] border-[#D6DFCC]', dot: 'bg-[#6E8359]', badge: 'bg-[#EEF2EA] text-[#556743]' },
  { pill: 'bg-blue-50 text-blue-800 border-blue-200', dot: 'bg-blue-600', badge: 'bg-blue-100 text-blue-800' },
  { pill: 'bg-emerald-50 text-emerald-800 border-emerald-200', dot: 'bg-emerald-600', badge: 'bg-emerald-100 text-emerald-800' },
  { pill: 'bg-orange-50 text-orange-800 border-orange-200', dot: 'bg-orange-500', badge: 'bg-orange-100 text-orange-800' },
  { pill: 'bg-indigo-50 text-indigo-800 border-indigo-200', dot: 'bg-indigo-600', badge: 'bg-indigo-100 text-indigo-800' },
  { pill: 'bg-teal-50 text-teal-800 border-teal-200', dot: 'bg-teal-600', badge: 'bg-teal-100 text-teal-800' },
];

function getSubjectTheme(subjectName: string = '', subjectId: number = 0): SubjectTheme {
  const n = subjectName.toLowerCase();
  if (n.includes('dbms') || n.includes('database')) return FALLBACK_THEMES[0]; // Purple
  if (n.includes('artificial') || n.includes('ai')) return FALLBACK_THEMES[1]; // Blue
  if (n.includes('operating') || n.includes('os')) return FALLBACK_THEMES[2]; // Green
  if (n.includes('network') || n.includes('cn')) return FALLBACK_THEMES[3]; // Orange
  return FALLBACK_THEMES[Math.abs(subjectId) % FALLBACK_THEMES.length];
}

function toLocalDateStr(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function parseYMD(ymd: string): Date {
  const [y, m, d] = ymd.split('-').map(Number);
  return new Date(y, (m || 1) - 1, d || 1);
}

function formatLongDate(ymd: string): string {
  const d = parseYMD(ymd);
  return d.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

export const CalendarView: React.FC = () => {
  const { activeCalendar, subjects, exams, setFocusTask, refreshData } = useApp();
  const { user } = useAuth();

  const todayStr = getTodayString();
  const todayDate = parseYMD(todayStr);

  // Calendar Navigation & View State
  const [viewMode, setViewMode] = useState<'month' | 'week'>('month');
  const [currentMonth, setCurrentMonth] = useState<Date>(new Date(todayDate.getFullYear(), todayDate.getMonth(), 1));
  const [selectedDate, setSelectedDate] = useState<string>(todayStr);
  const [selectedSubject, setSelectedSubject] = useState<number | null>(null);

  // Recovery & Notification State
  const [isRescheduling, setIsRescheduling] = useState(false);
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [notification, setNotification] = useState<string | null>(null);
  const [showRecoveryModal, setShowRecoveryModal] = useState(false);
  const [recoveryPreview, setRecoveryPreview] = useState<any | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);

  // Manual Task CRUD & Flashcard Sync State (Phase 2E.3)
  const [isSyncingFlashcards, setIsSyncingFlashcards] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newTaskTitle, setNewTaskTitle] = useState('');
  const [newTaskSubjectId, setNewTaskSubjectId] = useState<number>(subjects[0]?.id || 0);
  const [newTaskDate, setNewTaskDate] = useState<string>(todayStr);
  const [newTaskDuration, setNewTaskDuration] = useState<number>(45);
  const [newTaskPriority, setNewTaskPriority] = useState<'High' | 'Medium' | 'Low'>('Medium');
  const [createTaskError, setCreateTaskError] = useState<string | null>(null);
  const [isCreatingTask, setIsCreatingTask] = useState(false);
  const [taskToDelete, setTaskToDelete] = useState<StudyTask | null>(null);
  const [isDeletingTask, setIsDeletingTask] = useState(false);

  const subjectMap = useMemo(() => {
    const map: Record<number, Subject> = {};
    subjects.forEach((s) => {
      map[s.id] = s;
    });
    return map;
  }, [subjects]);

  const tasks = activeCalendar?.tasks || [];

  // Filter tasks by subject if selected
  const filteredTasks = useMemo(() => {
    return tasks.filter((t) => {
      if (selectedSubject && t.subject_id !== selectedSubject) return false;
      return true;
    });
  }, [tasks, selectedSubject]);

  // Group exams by exam_date (YYYY-MM-DD)
  const examsByDate = useMemo(() => {
    const map: Record<string, typeof exams> = {};
    (exams || []).forEach((ex) => {
      if (selectedSubject && ex.subject_id !== selectedSubject) return;
      const dStr = (ex.exam_date || '').slice(0, 10);
      if (!dStr) return;
      if (!map[dStr]) map[dStr] = [];
      map[dStr].push(ex);
    });
    return map;
  }, [exams, selectedSubject]);

  // Group tasks by scheduled_date (YYYY-MM-DD)
  const tasksByDate = useMemo(() => {
    return filteredTasks.reduce<Record<string, StudyTask[]>>((acc, task) => {
      if (!acc[task.scheduled_date]) acc[task.scheduled_date] = [];
      acc[task.scheduled_date].push(task);
      return acc;
    }, {});
  }, [filteredTasks]);

  // Helper to format minutes into clock timeline starting at 09:00 AM
  const formatTimelineSlots = (tasksForDay: StudyTask[]) => {
    let currentHour = 9;
    let currentMin = 0;

    return tasksForDay.map((task, idx) => {
      const startStr = `${String(currentHour).padStart(2, '0')}:${String(currentMin).padStart(2, '0')}`;
      const dur = task.estimated_duration_min || 45;

      const totalMin = currentMin + dur;
      currentHour += Math.floor(totalMin / 60);
      currentMin = totalMin % 60;
      const endStr = `${String(currentHour).padStart(2, '0')}:${String(currentMin).padStart(2, '0')}`;

      const breakStart = endStr;
      const totalBreakMin = currentMin + 10;
      const breakEndHour = currentHour + Math.floor(totalBreakMin / 60);
      const breakEndMin = totalBreakMin % 60;
      const breakEndStr = `${String(breakEndHour).padStart(2, '0')}:${String(breakEndMin).padStart(2, '0')}`;

      currentHour = breakEndHour;
      currentMin = breakEndMin;

      return {
        task,
        startTime: startStr,
        endTime: endStr,
        hasBreakAfter: idx < tasksForDay.length - 1,
        breakStart,
        breakEnd: breakEndStr,
      };
    });
  };

  // Monthly grid days (42 cells: 6 weeks x 7 days, Sunday -> Saturday)
  const monthGridDays = useMemo(() => {
    const year = currentMonth.getFullYear();
    const month = currentMonth.getMonth();
    const firstDayOfMonth = new Date(year, month, 1);
    const startOffset = firstDayOfMonth.getDay(); // 0 = Sunday
    const gridStart = new Date(year, month, 1 - startOffset);

    const days: Array<{ dateStr: string; dateObj: Date; inCurrentMonth: boolean }> = [];
    for (let i = 0; i < 42; i++) {
      const d = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i);
      days.push({
        dateStr: toLocalDateStr(d),
        dateObj: d,
        inCurrentMonth: d.getMonth() === month,
      });
    }
    return days;
  }, [currentMonth]);

  // Weekly grid days (7 days Sunday -> Saturday containing selectedDate)
  const weekGridDays = useMemo(() => {
    const sel = parseYMD(selectedDate);
    const dayOfWeek = sel.getDay(); // 0 = Sun
    const weekStart = new Date(sel.getFullYear(), sel.getMonth(), sel.getDate() - dayOfWeek);

    const days: Array<{ dateStr: string; dateObj: Date }> = [];
    for (let i = 0; i < 7; i++) {
      const d = new Date(weekStart.getFullYear(), weekStart.getMonth(), weekStart.getDate() + i);
      days.push({
        dateStr: toLocalDateStr(d),
        dateObj: d,
      });
    }
    return days;
  }, [selectedDate]);

  // Navigation Handlers
  const handlePrev = () => {
    if (viewMode === 'month') {
      setCurrentMonth(new Date(currentMonth.getFullYear(), currentMonth.getMonth() - 1, 1));
    } else {
      const sel = parseYMD(selectedDate);
      const prevWeek = new Date(sel.getFullYear(), sel.getMonth(), sel.getDate() - 7);
      setSelectedDate(toLocalDateStr(prevWeek));
      setCurrentMonth(new Date(prevWeek.getFullYear(), prevWeek.getMonth(), 1));
    }
  };

  const handleNext = () => {
    if (viewMode === 'month') {
      setCurrentMonth(new Date(currentMonth.getFullYear(), currentMonth.getMonth() + 1, 1));
    } else {
      const sel = parseYMD(selectedDate);
      const nextWeek = new Date(sel.getFullYear(), sel.getMonth(), sel.getDate() + 7);
      setSelectedDate(toLocalDateStr(nextWeek));
      setCurrentMonth(new Date(nextWeek.getFullYear(), nextWeek.getMonth(), 1));
    }
  };

  const handleToday = () => {
    setSelectedDate(todayStr);
    setCurrentMonth(new Date(todayDate.getFullYear(), todayDate.getMonth(), 1));
  };

  const handleSelectDate = (dateStr: string, inCurrentMonth: boolean = true) => {
    setSelectedDate(dateStr);
    if (!inCurrentMonth) {
      const d = parseYMD(dateStr);
      setCurrentMonth(new Date(d.getFullYear(), d.getMonth(), 1));
    }
  };

  // Task Status & Recovery Handlers
  const handleOpenRecovery = async () => {
    setLoadingPreview(true);
    setShowRecoveryModal(true);
    try {
      const preview = await api.getReschedulePreview();
      setRecoveryPreview(preview);
    } catch (err) {
      console.error('Failed to fetch reschedule preview:', err);
    } finally {
      setLoadingPreview(false);
    }
  };

  const handleApplyReschedule = async () => {
    setIsRescheduling(true);
    try {
      const res = await api.rescheduleMissed();
      setNotification(res.message || 'Rescheduled missed study sessions successfully.');
      await refreshData();
      setShowRecoveryModal(false);
      setTimeout(() => setNotification(null), 6000);
    } catch (err) {
      console.error(err);
      setNotification('Failed to apply reschedule.');
    } finally {
      setIsRescheduling(false);
    }
  };

  const handleToggleTaskStatus = async (task: StudyTask) => {
    const newStatus = task.status === 'Completed' ? 'Upcoming' : 'Completed';
    try {
      await api.updateTask(task.id, { status: newStatus });
      await refreshData();
    } catch (err) {
      console.error(err);
    }
  };

  // Selected Date Schedule & Capacity Metrics
  const selectedDayTasks = tasksByDate[selectedDate] || [];
  const selectedDaySlots = useMemo(() => formatTimelineSlots(selectedDayTasks), [selectedDayTasks]);

  const selectedDateObj = parseYMD(selectedDate);
  const isSelectedWeekend = selectedDateObj.getDay() === 0 || selectedDateObj.getDay() === 6;
  const capacityHours = isSelectedWeekend
    ? user?.daily_hours_weekend || 6.0
    : user?.daily_hours_weekday || 3.0;
  const capacityMinutes = capacityHours * 60;
  const scheduledMinutes = selectedDayTasks.reduce((acc, t) => acc + (t.estimated_duration_min || 45), 0);
  const remainingMinutes = Math.max(0, capacityMinutes - scheduledMinutes);
  const completedCount = selectedDayTasks.filter((t) => t.status === 'Completed').length;
  const pendingCount = selectedDayTasks.length - completedCount;

  const isTaskMissed = (task: StudyTask) => {
    if (task.status === 'Completed') return false;
    return task.status === 'Missed' || task.scheduled_date < todayStr;
  };

  const monthYearLabel =
    viewMode === 'month'
      ? currentMonth.toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
      : (() => {
          const first = weekGridDays[0].dateObj;
          const last = weekGridDays[6].dateObj;
          if (first.getMonth() === last.getMonth()) {
            return `${first.toLocaleDateString('en-US', { month: 'long' })} ${first.getFullYear()}`;
          }
          return `${first.toLocaleDateString('en-US', { month: 'short' })} – ${last.toLocaleDateString('en-US', { month: 'short', year: 'numeric' })}`;
        })();

  return (
    <div className="space-y-6 max-w-6xl mx-auto pb-12">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EEF2EA] text-[#556743] text-xs font-bold uppercase tracking-wider mb-2 border border-[#D6DFCC]">
            <CalendarIcon className="w-3.5 h-3.5" /> Capacity-Constrained Study Planner
          </div>
          <h1 className="text-2xl sm:text-3xl font-black text-figma-textDark tracking-tight">
            Adaptive Study Calendar
          </h1>
          <p className="text-figma-textMuted text-xs sm:text-sm mt-0.5">
            Plan, track, and manage your study sessions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start sm:self-center">
          <button
            onClick={() => {
              setNewTaskSubjectId(subjects[0]?.id || 0);
              setNewTaskDate(selectedDate || todayStr);
              setNewTaskTitle('');
              setNewTaskDuration(45);
              setNewTaskPriority('Medium');
              setCreateTaskError(null);
              setShowCreateModal(true);
            }}
            disabled={subjects.length === 0}
            className="flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-white border border-[#E6E3DA] hover:border-[#9CAF88] text-[#252821] text-xs font-bold transition disabled:opacity-50"
          >
            <Plus className="w-3.5 h-3.5 text-[#6E8359]" />
            Add Task
          </button>

          <button
            onClick={async () => {
              setIsSyncingFlashcards(true);
              try {
                const res = await api.syncFlashcardReviews();
                await refreshData();
                setNotification(res?.message || 'Flashcard review schedule synchronized.');
              } catch (err: any) {
                setNotification(err?.message || 'Unable to sync flashcard reviews.');
              } finally {
                setIsSyncingFlashcards(false);
              }
            }}
            disabled={isSyncingFlashcards}
            className="flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-white border border-[#E6E3DA] hover:border-[#9CAF88] text-[#252821] text-xs font-bold transition disabled:opacity-50"
          >
            <Sparkles className={`w-3.5 h-3.5 text-amber-600 ${isSyncingFlashcards ? 'animate-pulse' : ''}`} />
            {isSyncingFlashcards ? 'Syncing...' : 'Sync Flashcards'}
          </button>

          <button
            onClick={async () => {
              setIsRegenerating(true);
              try {
                const cal = await api.generateCalendar({});
                await refreshData();
                setNotification(`Study schedule regenerated (${cal?.tasks?.length || 0} sessions).`);
              } catch (err: any) {
                setNotification(err?.message || 'Unable to regenerate schedule.');
              } finally {
                setIsRegenerating(false);
              }
            }}
            disabled={isRegenerating}
            className="flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-white border border-[#E6E3DA] hover:border-[#9CAF88] text-[#252821] text-xs font-bold transition disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-[#6E8359] ${isRegenerating ? 'animate-spin' : ''}`} />
            {isRegenerating ? 'Generating...' : 'Regenerate Plan'}
          </button>

          <button
            onClick={handleOpenRecovery}
            className="flex items-center gap-2 px-5 py-2.5 rounded-2xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-bold shadow-sm transition"
          >
            <RefreshCw className="w-3.5 h-3.5 text-[#D6DFCC]" />
            Reschedule Missed Sessions
          </button>
        </div>
      </div>

      {notification && (
        <div className="p-4 rounded-2xl bg-[#EEF2EA] border border-[#D6DFCC] text-figma-sidebar text-xs flex items-center gap-2.5">
          <Sparkles className="w-4 h-4 text-[#6E8359] flex-shrink-0" />
          <span className="font-bold leading-relaxed">{notification}</span>
        </div>
      )}

      {/* Calendar Controls & Subject Filter Bar */}
      <div className="bg-white border border-slate-200 rounded-2xl p-3.5 shadow-2xs space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Left: Month/Week Navigation & Today */}
          <div className="flex items-center gap-2">
            <div className="flex items-center border border-slate-200 rounded-xl bg-slate-50/70 p-0.5">
              <button
                onClick={handlePrev}
                className="p-1.5 rounded-lg hover:bg-white text-slate-600 hover:text-figma-sidebar transition"
                aria-label="Previous"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <button
                onClick={handleToday}
                className="px-3 py-1 rounded-lg hover:bg-white text-xs font-bold text-figma-textDark transition"
              >
                Today
              </button>
              <button
                onClick={handleNext}
                className="p-1.5 rounded-lg hover:bg-white text-slate-600 hover:text-figma-sidebar transition"
                aria-label="Next"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>

            <h2 className="text-base sm:text-lg font-extrabold text-figma-textDark tracking-tight pl-1">
              {monthYearLabel}
            </h2>
          </div>

          {/* Right: View Switcher (Month | Week) */}
          <div className="flex items-center bg-[#F7F5EF] p-1 rounded-xl">
            {(['month', 'week'] as const).map((m) => (
              <button
                key={m}
                onClick={() => setViewMode(m)}
                className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition capitalize ${
                  viewMode === m
                    ? 'bg-white text-figma-sidebar shadow-xs'
                    : 'text-slate-500 hover:text-slate-900'
                }`}
              >
                {m}
              </button>
            ))}
          </div>
        </div>

        {/* Subject Filter Strip */}
        <div className="flex items-center gap-1.5 overflow-x-auto pt-2.5 border-t border-slate-100">
          <button
            onClick={() => setSelectedSubject(null)}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold transition whitespace-nowrap ${
              selectedSubject === null
                ? 'bg-figma-sidebar text-white shadow-xs'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            All Subjects
          </button>
          {subjects.map((s) => {
            const theme = getSubjectTheme(s.name, s.id);
            const active = selectedSubject === s.id;
            return (
              <button
                key={s.id}
                onClick={() => setSelectedSubject(s.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold transition whitespace-nowrap flex items-center gap-1.5 ${
                  active
                    ? 'bg-figma-sidebar text-white shadow-xs'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                <span className={`w-2 h-2 rounded-full ${active ? 'bg-white' : theme.dot}`} />
                {s.name}
              </button>
            );
          })}
        </div>
      </div>

      {/* MAIN CALENDAR GRID (MONTH OR WEEK VIEW) */}
      {viewMode === 'month' ? (
        <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-2xs">
          {/* Weekday Headers */}
          <div className="grid grid-cols-7 border-b border-slate-200 bg-slate-50/80">
            {WEEKDAYS.map((day) => (
              <div
                key={day}
                className="py-2.5 text-center text-[11px] font-bold uppercase tracking-wider text-slate-500"
              >
                {day}
              </div>
            ))}
          </div>

          {/* 7-Column Calendar Cells */}
          <div className="grid grid-cols-7 divide-x divide-y divide-slate-100">
            {monthGridDays.map(({ dateStr, dateObj, inCurrentMonth }) => {
              const dayTasks = tasksByDate[dateStr] || [];
              const dayExams = examsByDate[dateStr] || [];
              const isToday = dateStr === todayStr;
              const isSelected = dateStr === selectedDate;
              const visibleTasks = dayTasks.slice(0, dayExams.length > 0 ? 1 : 2);
              const extraCount = dayTasks.length - visibleTasks.length;

              return (
                <button
                  key={dateStr}
                  type="button"
                  onClick={() => handleSelectDate(dateStr, inCurrentMonth)}
                  className={`min-h-[82px] sm:min-h-[112px] p-1.5 sm:p-2 text-left flex flex-col justify-between transition focus:outline-none relative ${
                    !inCurrentMonth
                      ? 'bg-slate-50/60 text-slate-400 hover:bg-slate-100/70'
                      : isSelected
                      ? 'bg-[#EEF2EA]/70 ring-2 ring-inset ring-[#6E8359] z-10'
                      : 'bg-white hover:bg-slate-50/80'
                  }`}
                >
                  {/* Date Number Row */}
                  <div className="flex items-center justify-between w-full mb-1">
                    <span
                      className={`inline-flex items-center justify-center w-6 h-6 sm:w-7 sm:h-7 rounded-full text-xs font-bold ${
                        isToday
                          ? 'bg-[#6E8359] text-white'
                          : isSelected
                          ? 'text-[#556743] font-extrabold'
                          : inCurrentMonth
                          ? 'text-slate-700'
                          : 'text-slate-400'
                      }`}
                    >
                      {dateObj.getDate()}
                    </span>

                    {dayTasks.length > 0 && (
                      <span className="hidden sm:inline-block text-[10px] font-semibold text-slate-400">
                        {dayTasks.length}
                      </span>
                    )}
                  </div>

                  {/* Mobile Compact Dots */}
                  {dayTasks.length > 0 && (
                    <div className="flex sm:hidden flex-wrap gap-1 mt-auto pt-1">
                      {dayTasks.slice(0, 4).map((t) => {
                        const sub = subjectMap[t.subject_id];
                        const theme = getSubjectTheme(sub?.name, t.subject_id);
                        return (
                          <span
                            key={t.id}
                            className={`w-1.5 h-1.5 rounded-full ${
                              t.status === 'Completed'
                                ? 'bg-emerald-500'
                                : isTaskMissed(t)
                                ? 'bg-[#E8412C]'
                                : theme.dot
                            }`}
                          />
                        );
                      })}
                    </div>
                  )}

                  {/* Desktop/Tablet Compact Session Indicators */}
                  <div className="hidden sm:flex flex-col gap-1 w-full mt-auto">
                    {dayExams.map((ex) => (
                      <div
                        key={`exam-${ex.id}`}
                        className="px-1.5 py-0.5 rounded-md border bg-[#FCEBE8] text-[#D93824] border-[#F7CFC9] text-[10px] font-bold truncate flex items-center gap-1"
                      >
                        <span className="w-1.5 h-1.5 rounded-full bg-[#E8412C] flex-shrink-0" />
                        <span className="truncate">Exam: {ex.subject?.name || subjectMap[ex.subject_id]?.name || 'Subject'}</span>
                      </div>
                    ))}
                    {visibleTasks.map((t) => {
                      const sub = subjectMap[t.subject_id];
                      const theme = getSubjectTheme(sub?.name, t.subject_id);
                      const completed = t.status === 'Completed';
                      const missed = isTaskMissed(t);

                      return (
                        <div
                          key={t.id}
                          className={`px-1.5 py-0.5 rounded-md border text-[10px] font-semibold truncate flex items-center gap-1 ${
                            completed
                              ? 'bg-slate-100 text-slate-400 border-slate-200 line-through'
                              : missed
                              ? 'bg-[#FDF0EE] text-[#E8412C] border-[#F7CFC9]'
                              : theme.pill
                          }`}
                        >
                          <span
                            className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${
                              completed ? 'bg-emerald-500' : missed ? 'bg-[#E8412C]' : theme.dot
                            }`}
                          />
                          <span className="truncate">{sub?.name || t.title}</span>
                        </div>
                      );
                    })}
                    {extraCount > 0 && (
                      <span className="text-[10px] font-bold text-[#556743] pl-1">
                        +{extraCount} more
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      ) : (
        /* WEEKLY CALENDAR VIEW */
        <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-2xs">
          <div className="grid grid-cols-1 md:grid-cols-7 divide-y md:divide-y-0 md:divide-x divide-slate-200">
            {weekGridDays.map(({ dateStr, dateObj }) => {
              const dayTasks = tasksByDate[dateStr] || [];
              const slots = formatTimelineSlots(dayTasks);
              const isToday = dateStr === todayStr;
              const isSelected = dateStr === selectedDate;

              return (
                <div
                  key={dateStr}
                  onClick={() => handleSelectDate(dateStr, true)}
                  className={`min-h-[220px] p-3 flex flex-col cursor-pointer transition ${
                    isSelected ? 'bg-[#EEF2EA]/70/70' : 'bg-white hover:bg-slate-50/50'
                  }`}
                >
                  {/* Day Column Header */}
                  <div className="flex items-center justify-between pb-2.5 mb-2.5 border-b border-slate-100">
                    <div>
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                        {WEEKDAYS[dateObj.getDay()]}
                      </span>
                      <span
                        className={`inline-flex items-center justify-center w-7 h-7 rounded-full text-sm font-extrabold mt-0.5 ${
                          isToday
                            ? 'bg-[#6E8359] text-white'
                            : isSelected
                            ? 'bg-[#EEF2EA] text-[#556743]'
                            : 'text-figma-textDark'
                        }`}
                      >
                        {dateObj.getDate()}
                      </span>
                    </div>
                    {dayTasks.length > 0 && (
                      <span className="text-[10px] font-bold text-slate-500 bg-slate-100 px-2 py-0.5 rounded-full">
                        {dayTasks.length}
                      </span>
                    )}
                  </div>

                  {/* Positioned Sessions */}
                  <div className="space-y-2 flex-1">
                    {slots.length === 0 ? (
                      <p className="text-[11px] text-slate-400 italic py-4 text-center">No sessions</p>
                    ) : (
                      slots.map(({ task, startTime, endTime }) => {
                        const sub = subjectMap[task.subject_id];
                        const theme = getSubjectTheme(sub?.name, task.subject_id);
                        const completed = task.status === 'Completed';
                        const missed = isTaskMissed(task);

                        return (
                          <div
                            key={task.id}
                            onClick={(e) => {
                              e.stopPropagation();
                              handleSelectDate(dateStr, true);
                              if (!completed) setFocusTask(task);
                            }}
                            className={`p-2 rounded-xl border text-left transition space-y-1 ${
                              completed
                                ? 'bg-slate-50 border-slate-200 opacity-65'
                                : missed
                                ? 'bg-[#FDF0EE] border-[#F7CFC9] hover:border-[#E8412C]'
                                : `${theme.pill} hover:shadow-xs`
                            }`}
                          >
                            <div className="flex items-center justify-between gap-1">
                              <span className="font-mono text-[10px] font-bold opacity-80">
                                {startTime}–{endTime}
                              </span>
                              {completed && <CheckCircle2 className="w-3 h-3 text-emerald-600 flex-shrink-0" />}
                            </div>
                            <p className={`text-[11px] font-bold leading-snug line-clamp-2 ${completed ? 'line-through' : ''}`}>
                              {task.title}
                            </p>
                            <span className="text-[10px] font-medium opacity-75 block truncate">
                              {sub?.name}
                            </span>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* SELECTED DATE DEDICATED SCHEDULE & DAILY SUMMARY PANEL */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 shadow-2xs space-y-5">
        {/* Daily Header & Summary */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-4 border-b border-slate-100">
          <div className="flex flex-wrap items-center gap-2.5">
            <h3 className="text-base sm:text-lg font-extrabold text-figma-textDark tracking-tight">
              Study Schedule – {formatLongDate(selectedDate)}
            </h3>
            {selectedDate === todayStr && (
              <span className="text-[10px] bg-[#EEF2EA] text-[#556743] font-bold px-2.5 py-0.5 rounded-full border border-[#D6DFCC]">
                Today
              </span>
            )}
            {isSelectedWeekend && (
              <span className="text-[10px] bg-indigo-50 text-indigo-700 font-semibold px-2.5 py-0.5 rounded-full border border-indigo-200">
                Weekend Capacity ({capacityHours}h)
              </span>
            )}
          </div>

          {/* Daily Study Summary Metrics */}
          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 font-medium">
            <span>
              Sessions: <strong className="text-figma-textDark">{selectedDayTasks.length}</strong>
            </span>
            <span className="text-slate-300">•</span>
            <span>
              Completed: <strong className="text-emerald-700">{completedCount}</strong>
            </span>
            <span className="text-slate-300">•</span>
            <span>
              Pending: <strong className="text-figma-sidebar">{pendingCount}</strong>
            </span>
            <span className="text-slate-300">•</span>
            <span>
              Scheduled: <strong className="text-figma-sidebar">{(scheduledMinutes / 60).toFixed(1)}h</strong> / {capacityHours}h
            </span>
            <span className="text-slate-300">•</span>
            <span>
              Remaining Cap: <strong className="text-emerald-700">{(remainingMinutes / 60).toFixed(1)}h</strong>
            </span>
          </div>
        </div>

        {/* Capacity Bar */}
        <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
          <div
            className="bg-figma-sidebar h-full rounded-full transition-all duration-500"
            style={{ width: `${Math.min(100, (scheduledMinutes / capacityMinutes) * 100)}%` }}
          />
        </div>

        {/* Examination Events on Selected Date */}
        {(examsByDate[selectedDate] || []).length > 0 && (
          <div className="space-y-2">
            {(examsByDate[selectedDate] || []).map((ex) => (
              <div
                key={`sel-exam-${ex.id}`}
                className="p-3.5 rounded-xl bg-[#FCEBE8]/80 border border-[#F7CFC9] flex flex-wrap items-center justify-between gap-2 text-xs"
              >
                <div className="flex items-center gap-2.5">
                  <span className="px-2 py-0.5 rounded-md bg-[#E8412C] text-white text-[10px] font-bold uppercase tracking-wider">
                    Examination Day
                  </span>
                  <strong className="text-[#252820] text-sm">
                    {ex.subject?.name || subjectMap[ex.subject_id]?.name || 'Subject'}
                  </strong>
                  {ex.subject?.code && (
                    <span className="text-[11px] font-mono text-[#5C6155]">({ex.subject.code})</span>
                  )}
                </div>
                {ex.notes && (
                  <span className="text-xs font-semibold text-[#D93824]">{ex.notes}</span>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Selected Date Tasks List or Empty State */}
        {selectedDaySlots.length === 0 ? (
          <div className="py-10 text-center space-y-2">
            <CalendarIcon className="w-8 h-8 mx-auto text-slate-300" />
            <p className="text-sm font-bold text-slate-700">No study sessions scheduled for this date.</p>
            <p className="text-xs text-slate-500">
              Available study capacity: {(remainingMinutes / 60).toFixed(1)}h ({isSelectedWeekend ? 'Weekend limit' : 'Weekday limit'}).
            </p>
          </div>
        ) : (
          <div className="space-y-2.5">
            {selectedDaySlots.map(({ task, startTime, endTime, hasBreakAfter, breakStart, breakEnd }) => {
              const sub = subjectMap[task.subject_id];
              const theme = getSubjectTheme(sub?.name, task.subject_id);
              const isCompleted = task.status === 'Completed';
              const missed = isTaskMissed(task);

              return (
                <React.Fragment key={task.id}>
                  <div
                    className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-xl border transition ${
                      isCompleted
                        ? 'bg-slate-50/80 border-slate-200 opacity-70'
                        : missed
                        ? 'bg-[#FDF0EE]/70 border-[#F7CFC9]'
                        : 'bg-white border-slate-200 hover:border-[#D6DFCC]'
                    }`}
                  >
                    <div className="flex items-start sm:items-center gap-3">
                      {/* Completion Checkbox */}
                      <button
                        onClick={() => handleToggleTaskStatus(task)}
                        className={`mt-0.5 sm:mt-0 w-5 h-5 rounded-md flex items-center justify-center border flex-shrink-0 transition ${
                          isCompleted
                            ? 'bg-emerald-600 border-emerald-600 text-white'
                            : 'border-slate-300 hover:border-[#6E8359]'
                        }`}
                        aria-label={isCompleted ? 'Mark incomplete' : 'Mark complete'}
                      >
                        {isCompleted && <CheckCircle2 className="w-3.5 h-3.5" />}
                      </button>

                      {/* Time Range */}
                      <div className="font-mono text-xs font-semibold text-slate-500 whitespace-nowrap flex items-center gap-1">
                        <Clock className="w-3.5 h-3.5 text-slate-400 hidden sm:inline" />
                        {startTime}–{endTime}
                      </div>

                      {/* Subject Badge & Topic Title */}
                      <div className="space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          {sub && (
                            <span className={`text-[10px] font-bold px-2 py-0.5 rounded-md ${theme.badge}`}>
                              {sub.name}
                            </span>
                          )}
                          <p className={`text-xs sm:text-sm font-bold ${isCompleted ? 'line-through text-slate-400' : 'text-figma-textDark'}`}>
                            {task.title}
                          </p>
                        </div>
                        {task.adaptive_reason && (
                          <p className="text-[11px] text-slate-500 line-clamp-1">
                            {task.adaptive_reason}
                          </p>
                        )}
                      </div>
                    </div>

                    {/* Right Metadata & Focus Action */}
                    <div className="flex items-center justify-between sm:justify-end gap-2 pl-8 sm:pl-0">
                      <span className="text-[11px] font-semibold px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">
                        {task.estimated_duration_min} min
                      </span>
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-md border ${
                          task.priority === 'High'
                            ? 'bg-[#EEF2EA] text-[#556743] border-[#D6DFCC]'
                            : 'bg-slate-50 text-slate-600 border-slate-200'
                        }`}
                      >
                        {task.priority}
                      </span>
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-md ${
                          isCompleted
                            ? 'bg-emerald-50 text-emerald-700'
                            : missed
                            ? 'bg-[#FDF0EE] text-[#E8412C] border border-[#F7CFC9]'
                            : 'bg-amber-50 text-amber-800'
                        }`}
                      >
                        {isCompleted ? 'Completed' : missed ? 'Missed' : 'Pending'}
                      </span>

                      {!isCompleted && (
                        <button
                          onClick={() => setFocusTask(task)}
                          className="px-3 py-1.5 rounded-xl bg-[#EEF2EA] hover:bg-[#D6DFCC]/60 text-figma-sidebar text-xs font-bold transition flex items-center gap-1 border border-[#D6DFCC]"
                        >
                          <Play className="w-3 h-3 fill-current" /> Focus
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => setTaskToDelete(task)}
                        className="p-1.5 rounded-xl text-slate-400 hover:text-[#C23522] hover:bg-[#FDF2F0] transition"
                        aria-label={`Delete task ${task.title}`}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {/* 10-Minute Break Interval */}
                  {hasBreakAfter && (
                    <div className="flex items-center gap-2 py-0.5 px-4 text-[11px] text-slate-400 font-medium italic">
                      <Coffee className="w-3.5 h-3.5 text-amber-500" />
                      <span>{breakStart}–{breakEnd} (10 min Break — does not consume study capacity)</span>
                    </div>
                  )}
                </React.Fragment>
              );
            })}
          </div>
        )}
      </div>

      {/* CONFIRMATION MODAL: MISSED STUDY RECOVERY */}
      {showRecoveryModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-xl w-full p-6 space-y-5 animate-in fade-in zoom-in-95 duration-200">
            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-xl bg-[#EEF2EA] text-[#556743] flex items-center justify-center border border-[#D6DFCC]">
                  <RefreshCw className="w-4 h-4" />
                </div>
                <h3 className="font-bold text-figma-textDark text-base">Missed Study Recovery</h3>
              </div>
              <button
                onClick={() => setShowRecoveryModal(false)}
                className="text-slate-400 hover:text-slate-600 p-1 rounded-lg"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {loadingPreview ? (
              <div className="py-12 text-center text-xs text-slate-500 space-y-2">
                <RefreshCw className="w-6 h-6 animate-spin mx-auto text-figma-sidebar" />
                <p>Computing optimal capacity redistribution before your exams...</p>
              </div>
            ) : recoveryPreview ? (
              <div className="space-y-4">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="p-3 rounded-2xl bg-slate-50 border border-slate-200">
                    <span className="text-[10px] uppercase font-bold text-slate-500 block">Missed Sessions</span>
                    <span className="text-xl font-black text-figma-textDark mt-1 block">
                      {recoveryPreview.missed_count}
                    </span>
                  </div>
                  <div className="p-3 rounded-2xl bg-slate-50 border border-slate-200">
                    <span className="text-[10px] uppercase font-bold text-slate-500 block">Unfinished</span>
                    <span className="text-xl font-black text-figma-textDark mt-1 block">
                      {recoveryPreview.total_unfinished_hours}h
                    </span>
                  </div>
                  <div className="p-3 rounded-2xl bg-slate-50 border border-slate-200">
                    <span className="text-[10px] uppercase font-bold text-slate-500 block">Available Cap</span>
                    <span className="text-xl font-black text-figma-sidebar mt-1 block">
                      {recoveryPreview.available_capacity_hours}h
                    </span>
                  </div>
                  <div className="p-3 rounded-2xl bg-slate-50 border border-slate-200">
                    <span className="text-[10px] uppercase font-bold text-slate-500 block">Recoverable</span>
                    <span className="text-xl font-black text-emerald-700 mt-1 block">
                      {recoveryPreview.recoverable_hours}h
                    </span>
                  </div>
                </div>

                {recoveryPreview.has_unallocated && (
                  <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2.5 leading-relaxed">
                    <AlertCircle className="w-4 h-4 text-amber-600 flex-shrink-0 mt-0.5" />
                    <div>
                      <span className="font-bold block">Capacity Warning</span>
                      {recoveryPreview.message} High-priority and weak exam topics have been prioritized into the feasible slots.
                    </div>
                  </div>
                )}

                <div className="space-y-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-500 block">
                    Proposed Daily Redistribution
                  </span>
                  <div className="max-h-48 overflow-y-auto space-y-1.5 pr-1 border border-slate-100 rounded-2xl p-2 bg-slate-50">
                    {recoveryPreview.daily_previews.length === 0 ? (
                      <p className="text-xs text-slate-400 text-center py-4">No sessions needed for redistribution.</p>
                    ) : (
                      recoveryPreview.daily_previews.map((d: any, idx: number) => (
                        <div
                          key={idx}
                          className="flex items-center justify-between p-2 rounded-xl bg-white border border-slate-200 text-xs"
                        >
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-figma-textDark w-24">
                              {d.day_name.slice(0, 3).toUpperCase()} {d.date.slice(5)}
                            </span>
                            {d.is_weekend && (
                              <span className="text-[9px] bg-indigo-50 text-indigo-700 font-bold px-1.5 py-0.5 rounded border border-indigo-200">
                                Weekend (6h)
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-3">
                            <span className="text-slate-500">
                              <span className="font-bold text-figma-sidebar">{d.newly_allocated_hours}h</span> allocated ({d.sessions_count} sessions)
                            </span>
                            <span className="text-[10px] text-slate-400">
                              {d.remaining_hours}h cap left
                            </span>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
                  <button
                    onClick={() => setShowRecoveryModal(false)}
                    className="px-4 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-bold transition"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleApplyReschedule}
                    disabled={isRescheduling || recoveryPreview.missed_count === 0}
                    className="px-5 py-2 rounded-xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-bold shadow-xs transition disabled:opacity-50 flex items-center gap-2"
                  >
                    {isRescheduling ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
                    {isRescheduling ? 'Applying...' : 'Apply Reschedule'}
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}

      {/* Create Task Modal */}
      <Modal
        open={showCreateModal}
        onClose={() => setShowCreateModal(false)}
        title="Add Study Task"
        subtitle="Schedule a study session within your daily capacity."
        footer={
          <>
            <button
              type="button"
              onClick={() => setShowCreateModal(false)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-slate-700 text-xs font-bold hover:bg-slate-50 transition"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={isCreatingTask}
              onClick={async () => {
                if (!newTaskTitle.trim() || !newTaskSubjectId) {
                  setCreateTaskError('Please enter a title and choose a subject.');
                  return;
                }
                setIsCreatingTask(true);
                setCreateTaskError(null);
                try {
                  await api.createTask({
                    subject_id: newTaskSubjectId,
                    scheduled_date: newTaskDate,
                    title: newTaskTitle.trim(),
                    estimated_duration_min: newTaskDuration,
                    priority: newTaskPriority,
                  });
                  await refreshData();
                  setShowCreateModal(false);
                  setNotification(`Added "${newTaskTitle.trim()}" on ${newTaskDate}.`);
                } catch (err: any) {
                  setCreateTaskError(err?.message || 'Unable to create task.');
                } finally {
                  setIsCreatingTask(false);
                }
              }}
              className="px-5 py-2 rounded-xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-bold transition disabled:opacity-50"
            >
              {isCreatingTask ? 'Saving...' : 'Create Task'}
            </button>
          </>
        }
      >
        <div className="space-y-4">
          {createTaskError && (
            <div className="p-3 rounded-xl bg-[#FDF2F0] border border-[#F5C6BF] text-[#C23522] text-xs font-medium">
              {createTaskError}
            </div>
          )}
          <div>
            <label className="block text-xs font-semibold text-[#252923] mb-1">Task Title</label>
            <input
              type="text"
              value={newTaskTitle}
              onChange={(e) => setNewTaskTitle(e.target.value)}
              placeholder="e.g. DBMS: Normalization Practice"
              className="w-full px-3 py-2 rounded-xl border border-[#E6E5DF] text-xs text-[#252923] focus:outline-none focus:border-[#7D8F68]"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-[#252923] mb-1">Subject</label>
              <select
                value={newTaskSubjectId}
                onChange={(e) => setNewTaskSubjectId(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl border border-[#E6E5DF] text-xs text-[#252923] bg-white focus:outline-none focus:border-[#7D8F68]"
              >
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#252923] mb-1">Date</label>
              <input
                type="date"
                value={newTaskDate}
                onChange={(e) => setNewTaskDate(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-[#E6E5DF] text-xs text-[#252923] focus:outline-none focus:border-[#7D8F68]"
              />
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-[#252923] mb-1">Duration (minutes)</label>
              <input
                type="number"
                min={5}
                max={360}
                value={newTaskDuration}
                onChange={(e) => setNewTaskDuration(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl border border-[#E6E5DF] text-xs text-[#252923] focus:outline-none focus:border-[#7D8F68]"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#252923] mb-1">Priority</label>
              <select
                value={newTaskPriority}
                onChange={(e) => setNewTaskPriority(e.target.value as 'High' | 'Medium' | 'Low')}
                className="w-full px-3 py-2 rounded-xl border border-[#E6E5DF] text-xs text-[#252923] bg-white focus:outline-none focus:border-[#7D8F68]"
              >
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>
            </div>
          </div>
        </div>
      </Modal>

      {/* Delete Task Confirmation Modal */}
      <Modal
        open={Boolean(taskToDelete)}
        onClose={() => setTaskToDelete(null)}
        title="Delete Study Task"
        subtitle={taskToDelete?.title}
        maxWidthClass="max-w-md"
        footer={
          <>
            <button
              type="button"
              onClick={() => setTaskToDelete(null)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-slate-700 text-xs font-bold hover:bg-slate-50 transition"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={isDeletingTask}
              onClick={async () => {
                if (!taskToDelete) return;
                setIsDeletingTask(true);
                try {
                  await api.deleteTask(taskToDelete.id);
                  await refreshData();
                  setNotification(`Deleted "${taskToDelete.title}".`);
                  setTaskToDelete(null);
                } catch (err: any) {
                  setNotification(err?.message || 'Unable to delete task.');
                } finally {
                  setIsDeletingTask(false);
                }
              }}
              className="px-4 py-2 rounded-xl bg-[#C23522] hover:bg-[#A62B1A] text-white text-xs font-bold transition disabled:opacity-50"
            >
              {isDeletingTask ? 'Deleting...' : 'Delete Task'}
            </button>
          </>
        }
      >
        <p className="text-xs text-[#5A5E55] leading-relaxed">
          Remove this study session from your calendar? Your quiz attempts, flashcard reviews, and topic mastery history will not be affected.
        </p>
      </Modal>
    </div>
  );
};
