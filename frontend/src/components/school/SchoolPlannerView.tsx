import React, { useEffect, useMemo, useState } from 'react';
import {
  Calendar,
  Plus,
  Trash2,
  CheckCircle2,
  Circle,
  RefreshCw,
  Clock,
  BookOpen,
} from 'lucide-react';
import { api } from '../../services/api';
import { getDaysRemaining } from '../../utils/dateUtils';
import {
  Card,
  Badge,
  Button,
  Input,
  Select,
  FieldLabel,
  PageHeader,
  ProgressBar,
  CardSkeleton,
  EmptyState,
  ErrorState,
  useToast,
} from '../ui';

const SUBJECTS = ['Mathematics', 'Science', 'Social Science', 'English', 'Tamil'];

const SUBJECT_DOT: Record<string, string> = {
  Mathematics: 'bg-[#4F5D3F]',
  Science: 'bg-[#7D8F68]',
  'Social Science': 'bg-[#8A5A00]',
  English: 'bg-[#5A5E55]',
  Tamil: 'bg-[#A0AD8B]',
};

function formatSessionType(raw: string): string {
  if (!raw) return 'Study';
  return raw
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export const SchoolPlannerView: React.FC = () => {
  const { showToast } = useToast();
  const [exams, setExams] = useState<any[]>([]);
  const [sessions, setSessions] = useState<any[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>('all');
  const [examSubj, setExamSubj] = useState('Mathematics');
  const [examName, setExamName] = useState('Public Examination');
  const [examDate, setExamDate] = useState('');
  const [customTitle, setCustomTitle] = useState('');
  const [customDate, setCustomDate] = useState(new Date().toISOString().split('T')[0]);
  const [customSubj, setCustomSubj] = useState('Science');
  const [customMin, setCustomMin] = useState(45);
  const [generating, setGenerating] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const todayIso = new Date().toISOString().split('T')[0];

  const loadAll = async () => {
    setError(null);
    try {
      const [ex, pl] = await Promise.all([api.listSchoolExams(), api.getSchoolPlanner()]);
      setExams(ex || []);
      setSessions(pl || []);
    } catch (err: any) {
      setError(err.message || 'Unable to load your Class 10 study planner.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const addExam = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!examDate) return;
    try {
      await api.createSchoolExam({ subject: examSubj, exam_name: examName, exam_date: examDate });
      setExamDate('');
      showToast(`Added ${examSubj} exam on ${examDate}.`);
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Could not add exam date.', 'error');
    }
  };

  const removeExam = async (id: number) => {
    try {
      await api.deleteSchoolExam(id);
      showToast('Removed exam from timetable.');
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Could not remove exam.', 'error');
    }
  };

  const generatePlan = async () => {
    setGenerating(true);
    try {
      await api.generateSchoolPlan({ horizon_days: 14, replace_planned: true });
      setSelectedDate('all');
      showToast('Generated a fresh 14-day study plan.');
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Could not generate study plan.', 'error');
    } finally {
      setGenerating(false);
    }
  };

  const addSession = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!customTitle.trim()) return;
    try {
      await api.createSchoolSession({
        scheduled_date: customDate,
        subject: customSubj,
        title: customTitle.trim(),
        session_type: 'chapter_study',
        duration_minutes: customMin,
      });
      setCustomTitle('');
      showToast('Added custom study session.');
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Could not add study session.', 'error');
    }
  };

  const toggleSession = async (s: any) => {
    const nextStatus = s.status === 'completed' ? 'planned' : 'completed';
    try {
      await api.updateSchoolSession(s.id, { status: nextStatus });
      showToast(
        nextStatus === 'completed' ? 'Session marked completed.' : 'Session reopened.'
      );
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Could not update session.', 'error');
    }
  };

  const removeSession = async (id: number) => {
    try {
      await api.deleteSchoolSession(id);
      showToast('Removed study session.');
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Could not remove session.', 'error');
    }
  };

  // Distinct scheduled dates sorted ascending for the calendar strip
  const scheduledDates = useMemo(() => {
    const map = new Map<string, { date: string; dayName: string; count: number; completed: number }>();
    sessions.forEach((s) => {
      const existing = map.get(s.scheduled_date);
      if (existing) {
        existing.count += 1;
        if (s.status === 'completed') existing.completed += 1;
      } else {
        map.set(s.scheduled_date, {
          date: s.scheduled_date,
          dayName: s.day_name || '',
          count: 1,
          completed: s.status === 'completed' ? 1 : 0,
        });
      }
    });
    return Array.from(map.values()).sort((a, b) => a.date.localeCompare(b.date));
  }, [sessions]);

  // Sessions filtered by selected date, grouped by date
  const groupedSessions = useMemo(() => {
    const filtered =
      selectedDate === 'all'
        ? sessions
        : sessions.filter((s) => s.scheduled_date === selectedDate);
    const groups: Array<{ date: string; dayName: string; items: any[] }> = [];
    const lookup = new Map<string, { date: string; dayName: string; items: any[] }>();
    filtered.forEach((s) => {
      let g = lookup.get(s.scheduled_date);
      if (!g) {
        g = { date: s.scheduled_date, dayName: s.day_name || '', items: [] };
        lookup.set(s.scheduled_date, g);
        groups.push(g);
      }
      g.items.push(s);
    });
    return groups.sort((a, b) => a.date.localeCompare(b.date));
  }, [sessions, selectedDate]);

  const completedSessions = sessions.filter((s) => s.status === 'completed').length;

  return (
    <div className="space-y-6 pb-12 min-w-0">
      <PageHeader
        title="Study Planner"
        description="Organize your Class 10 examination timetable and generate balanced daily chapter study and revision sessions."
        actions={
          <Button
            variant="primary"
            onClick={generatePlan}
            loading={generating}
            leftIcon={<RefreshCw className="w-4 h-4" />}
          >
            {generating ? 'Generating Plan...' : 'Generate 14-Day Plan'}
          </Button>
        }
      />

      {error ? (
        <ErrorState message={error} onRetry={loadAll} />
      ) : loading ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 space-y-5">
            <CardSkeleton lines={4} />
            <CardSkeleton lines={3} />
          </div>
          <div className="lg:col-span-7">
            <CardSkeleton lines={6} />
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column: Exam Timetable & Custom Session */}
          <div className="lg:col-span-5 space-y-5 min-w-0">
            <Card padding="md" className="space-y-4">
              <div>
                <h2 className="text-[15px] font-semibold text-[#252923]">
                  Class 10 Exam Timetable
                </h2>
                <p className="text-xs text-[#5A5E55] mt-0.5">
                  Add upcoming exam dates so generated plans prioritize closer papers.
                </p>
              </div>

              <form onSubmit={addExam} className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <FieldLabel htmlFor="exam-subject">Subject</FieldLabel>
                    <Select
                      id="exam-subject"
                      value={examSubj}
                      onChange={(e) => setExamSubj(e.target.value)}
                    >
                      {SUBJECTS.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <FieldLabel htmlFor="exam-date">Exam Date</FieldLabel>
                    <Input
                      id="exam-date"
                      type="date"
                      required
                      value={examDate}
                      onChange={(e) => setExamDate(e.target.value)}
                    />
                  </div>
                </div>

                <div>
                  <FieldLabel htmlFor="exam-name">Examination Name</FieldLabel>
                  <Input
                    id="exam-name"
                    type="text"
                    value={examName}
                    onChange={(e) => setExamName(e.target.value)}
                    placeholder="e.g. Public Examination"
                  />
                </div>

                <Button
                  type="submit"
                  variant="subtle"
                  fullWidth
                  leftIcon={<Plus className="w-4 h-4" />}
                >
                  Add Exam Date
                </Button>
              </form>

              <div className="space-y-2 pt-3 border-t border-[#E6E5DF]">
                {exams.length === 0 ? (
                  <p className="text-xs text-[#5A5E55] py-2">No exam dates added yet.</p>
                ) : (
                  exams.map((ex) => {
                    const days = getDaysRemaining(ex.exam_date);
                    return (
                      <div
                        key={ex.id}
                        className="p-3 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF] flex items-center justify-between gap-3"
                      >
                        <div className="min-w-0">
                          <p className="text-[13px] font-semibold text-[#252923] truncate">
                            {ex.subject} — {ex.exam_name}
                          </p>
                          <div className="flex items-center gap-2 mt-0.5">
                            <span className="text-xs text-[#5A5E55] font-mono">
                              {ex.exam_date}
                            </span>
                            <Badge variant={days <= 7 ? 'warning' : 'sage'} className="tabular-nums">
                              {days <= 0 ? 'Today' : `${days}d`}
                            </Badge>
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => removeExam(ex.id)}
                          aria-label={`Remove ${ex.subject} exam`}
                          className="p-1.5 rounded-lg text-[#777A72] hover:text-[#C23522] hover:bg-[#FDF2F0] transition-colors flex-shrink-0"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    );
                  })
                )}
              </div>
            </Card>

            <Card padding="md" className="space-y-4">
              <div>
                <h2 className="text-[15px] font-semibold text-[#252923]">
                  Add Custom Study Session
                </h2>
                <p className="text-xs text-[#5A5E55] mt-0.5">
                  Schedule an individual chapter revision or practice block.
                </p>
              </div>

              <form onSubmit={addSession} className="space-y-3">
                <div>
                  <FieldLabel htmlFor="session-title">Session Title</FieldLabel>
                  <Input
                    id="session-title"
                    type="text"
                    required
                    value={customTitle}
                    onChange={(e) => setCustomTitle(e.target.value)}
                    placeholder="e.g. Science Unit 1 Book-Back Revision"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                  <div>
                    <FieldLabel htmlFor="session-subject">Subject</FieldLabel>
                    <Select
                      id="session-subject"
                      value={customSubj}
                      onChange={(e) => setCustomSubj(e.target.value)}
                    >
                      {SUBJECTS.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <FieldLabel htmlFor="session-date">Date</FieldLabel>
                    <Input
                      id="session-date"
                      type="date"
                      value={customDate}
                      onChange={(e) => setCustomDate(e.target.value)}
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="session-mins">Minutes</FieldLabel>
                    <Input
                      id="session-mins"
                      type="number"
                      min={15}
                      max={180}
                      value={customMin}
                      onChange={(e) => setCustomMin(Number(e.target.value))}
                    />
                  </div>
                </div>

                <Button
                  type="submit"
                  variant="primary"
                  fullWidth
                  leftIcon={<Plus className="w-4 h-4" />}
                >
                  Add Session
                </Button>
              </form>
            </Card>
          </div>

          {/* Right Column: Calendar Strip + Daily Grouped Study Sessions */}
          <Card padding="md" className="lg:col-span-7 space-y-5 min-w-0">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h2 className="text-[15px] font-semibold text-[#252923]">
                  Scheduled Study Sessions
                </h2>
                <p className="text-xs text-[#5A5E55] mt-0.5 tabular-nums">
                  {completedSessions} of {sessions.length} sessions completed
                </p>
              </div>
              {sessions.length > 0 && (
                <div className="w-full sm:w-44">
                  <ProgressBar
                    value={completedSessions}
                    max={sessions.length}
                    showValue
                  />
                </div>
              )}
            </div>

            {/* Interactive Date Strip */}
            {scheduledDates.length > 0 && (
              <div
                className="flex items-center gap-2 overflow-x-auto pb-1"
                role="tablist"
                aria-label="Filter sessions by date"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={selectedDate === 'all'}
                  onClick={() => setSelectedDate('all')}
                  className={`px-3 py-2 rounded-xl text-xs font-medium border flex-shrink-0 transition-colors ${
                    selectedDate === 'all'
                      ? 'bg-[#7D8F68] text-white border-[#7D8F68]'
                      : 'bg-[#F7F6F2] text-[#252923] border-[#E6E5DF] hover:bg-[#EEF1E8]'
                  }`}
                >
                  All Days ({sessions.length})
                </button>

                {scheduledDates.map((d) => {
                  const active = selectedDate === d.date;
                  const isToday = d.date === todayIso;
                  const dayNum = d.date.slice(8, 10);
                  return (
                    <button
                      key={d.date}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setSelectedDate(d.date)}
                      className={`px-3 py-1.5 rounded-xl border flex flex-col items-center min-w-[60px] flex-shrink-0 transition-colors ${
                        active
                          ? 'bg-[#7D8F68] text-white border-[#7D8F68]'
                          : isToday
                          ? 'bg-[#EEF1E8] text-[#252923] border-[#A0AD8B]'
                          : 'bg-[#FBFAF7] text-[#252923] border-[#E6E5DF] hover:border-[#A0AD8B]'
                      }`}
                    >
                      <span
                        className={`text-[10px] font-medium ${
                          active ? 'text-white/90' : 'text-[#5A5E55]'
                        }`}
                      >
                        {isToday ? 'Today' : d.dayName.slice(0, 3)}
                      </span>
                      <span className="text-sm font-semibold tabular-nums leading-tight mt-0.5">
                        {dayNum}
                      </span>
                      <span
                        className={`text-[10px] tabular-nums ${
                          active ? 'text-white/80' : 'text-[#777A72]'
                        }`}
                      >
                        {d.completed}/{d.count}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}

            {/* Sessions List Grouped by Day */}
            {sessions.length === 0 ? (
              <EmptyState
                icon={<Calendar className="w-5 h-5" />}
                title="No study sessions scheduled"
                description="Generate a 14-day plan tailored to your Class 10 profile or add a custom session."
                action={
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={generatePlan}
                    loading={generating}
                  >
                    Generate 14-Day Plan
                  </Button>
                }
              />
            ) : (
              <div className="space-y-5 max-h-[580px] overflow-y-auto pr-1">
                {groupedSessions.map((group) => {
                  const isToday = group.date === todayIso;
                  return (
                    <div key={group.date} className="space-y-2.5">
                      <div className="flex items-center justify-between gap-2 sticky top-0 bg-white/95 backdrop-blur-xs py-1 z-10">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-semibold text-[#252923] font-mono">
                            {group.date}
                          </span>
                          {group.dayName && (
                            <span className="text-xs text-[#5A5E55]">{group.dayName}</span>
                          )}
                          {isToday && <Badge variant="sage">Today</Badge>}
                        </div>
                        <span className="text-[11px] text-[#777A72] tabular-nums">
                          {group.items.length} session{group.items.length === 1 ? '' : 's'}
                        </span>
                      </div>

                      <div className="space-y-2">
                        {group.items.map((s) => {
                          const done = s.status === 'completed';
                          const isRevision = s.session_type?.includes('revision');
                          return (
                            <div
                              key={s.id}
                              className={`p-3.5 rounded-xl border flex items-start justify-between gap-3 transition-colors ${
                                done
                                  ? 'bg-[#FBFAF7] border-[#E6E5DF]/80'
                                  : 'bg-white border-[#E6E5DF] hover:border-[#A0AD8B]'
                              }`}
                            >
                              <div className="flex items-start gap-3 min-w-0">
                                <button
                                  type="button"
                                  aria-pressed={done}
                                  aria-label={
                                    done
                                      ? `Mark ${s.title} as planned`
                                      : `Mark ${s.title} as completed`
                                  }
                                  onClick={() => toggleSession(s)}
                                  className="mt-0.5 text-[#7D8F68] hover:text-[#4F5D3F] transition-colors flex-shrink-0"
                                >
                                  {done ? (
                                    <CheckCircle2 className="w-5 h-5 fill-[#EEF1E8] text-[#4F5D3F]" />
                                  ) : (
                                    <Circle className="w-5 h-5 text-[#A0AD8B]" />
                                  )}
                                </button>

                                <div className="min-w-0 space-y-1">
                                  <p
                                    className={`text-[13px] font-medium leading-snug break-words ${
                                      done ? 'line-through text-[#777A72]' : 'text-[#252923]'
                                    }`}
                                  >
                                    {s.title}
                                  </p>
                                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#5A5E55]">
                                    <span className="inline-flex items-center gap-1.5 font-medium text-[#252923]">
                                      <span
                                        className={`w-2 h-2 rounded-full ${
                                          SUBJECT_DOT[s.subject] || 'bg-[#7D8F68]'
                                        }`}
                                        aria-hidden="true"
                                      />
                                      {s.subject}
                                    </span>
                                    <span className="text-[#A0AD8B]" aria-hidden="true">·</span>
                                    <span className="inline-flex items-center gap-1 tabular-nums">
                                      <Clock className="w-3 h-3 text-[#777A72]" aria-hidden="true" />
                                      {s.duration_minutes}m
                                    </span>
                                    <Badge variant={isRevision ? 'warning' : 'neutral'}>
                                      {formatSessionType(s.session_type)}
                                    </Badge>
                                  </div>
                                </div>
                              </div>

                              <button
                                type="button"
                                onClick={() => removeSession(s.id)}
                                aria-label={`Delete ${s.title}`}
                                className="p-1.5 rounded-lg text-[#777A72] hover:text-[#C23522] hover:bg-[#FDF2F0] transition-colors flex-shrink-0"
                              >
                                <Trash2 className="w-4 h-4" />
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
};
