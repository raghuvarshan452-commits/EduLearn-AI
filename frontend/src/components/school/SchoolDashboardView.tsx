import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  ClipboardCheck,
  Award,
  Calendar,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  ShieldCheck,
  Hourglass,
  RotateCcw,
} from 'lucide-react';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';
import { getDaysRemaining } from '../../utils/dateUtils';
import {
  Card,
  Badge,
  Button,
  ProgressBar,
  PageHeader,
  DashboardSkeleton,
  EmptyState,
  ErrorState,
} from '../ui';

export const SchoolDashboardView: React.FC<{ onSelectSubject?: (subject: string) => void }> = ({
  onSelectSubject,
}) => {
  const { setCurrentView, navigateSchoolView } = useApp();
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getSchoolDashboard();
      setData(res);
    } catch (err: any) {
      console.error('Failed to load school dashboard:', err);
      setError(err.message || 'Unable to load your Class 10 dashboard.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (loading) {
    return <DashboardSkeleton />;
  }

  if (error || !data) {
    return (
      <div className="py-4">
        <ErrorState
          title="Could not load School Dashboard"
          message={error || 'Dashboard data is currently unavailable.'}
          onRetry={load}
        />
      </div>
    );
  }

  const s = data.summary;
  const profile = data.profile;
  const chapterPct = s.chapter_completion_pct ?? 0;
  const sessionPct =
    s.total_planned_sessions > 0
      ? Math.round((s.sessions_completed / s.total_planned_sessions) * 100)
      : 0;

  return (
    <div className="space-y-7 pb-12 min-w-0">
      {/* Editorial Academic Header */}
      <PageHeader
        title={`Welcome back, ${profile?.student_name || 'Student'}`}
        description="Track your Samacheer Kalvi Class 10 chapter completion, book-back practice, and upcoming exam schedule."
        meta={
          <>
            <Badge variant="sage" dot>
              Tamil Nadu State Board · Class 10
            </Badge>
            <Badge variant="outline">{data.medium} Medium</Badge>
            {profile?.academic_year && (
              <Badge variant="outline">{profile.academic_year}</Badge>
            )}
          </>
        }
        actions={
          <>
            <Button
              variant="primary"
              onClick={() => setCurrentView('school_book_back')}
              leftIcon={<ClipboardCheck className="w-4 h-4" />}
            >
              Practice Book-Back
            </Button>
            <Button
              variant="secondary"
              onClick={() => setCurrentView('school_important')}
              leftIcon={<Award className="w-4 h-4 text-[#7D8F68]" />}
            >
              Important Questions
            </Button>
          </>
        }
      />

      {data.medium_availability_notice && (
        <div
          role="status"
          className="p-4 rounded-2xl bg-[#FEF9EE] border border-[#F0D9A8] flex items-start gap-3 text-[13px] text-[#6E4700] leading-relaxed"
        >
          <AlertTriangle className="w-4 h-4 text-[#8A5A00] flex-shrink-0 mt-0.5" aria-hidden="true" />
          <span>{data.medium_availability_notice}</span>
        </div>
      )}

      {/* Academic Progress Summary */}
      <section aria-label="Study progress overview" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card padding="sm" className="p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[#5A5E55]">Chapter Completion</span>
            <BookOpen className="w-4 h-4 text-[#7D8F68]" aria-hidden="true" />
          </div>
          <div className="space-y-2">
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-2xl font-semibold text-[#252923] tabular-nums tracking-tight">
                {s.chapter_completion_pct !== null ? `${s.chapter_completion_pct}%` : '—'}
              </span>
              <span className="text-xs text-[#777A72] tabular-nums">
                {s.chapters_completed}/{s.chapters_available} chapters
              </span>
            </div>
            <ProgressBar value={chapterPct} max={100} />
          </div>
        </Card>

        <Card padding="sm" className="p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[#5A5E55]">Book-Back Practice</span>
            <ClipboardCheck className="w-4 h-4 text-[#7D8F68]" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <div className="flex items-baseline gap-1.5">
              <span className="text-2xl font-semibold text-[#252923] tabular-nums tracking-tight">
                {s.book_back_completed}
              </span>
              <span className="text-xs text-[#777A72] tabular-nums">
                of {s.book_back_available} practiced
              </span>
            </div>
            <p className="text-xs text-[#5A5E55] tabular-nums">
              {s.book_back_incorrect > 0 ? (
                <span className="text-[#8A5A00] font-medium">
                  {s.book_back_incorrect} marked to review
                </span>
              ) : (
                'No incorrect questions pending'
              )}
            </p>
          </div>
        </Card>

        <Card padding="sm" className="p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[#5A5E55]">High Priority Questions</span>
            <Award className="w-4 h-4 text-[#7D8F68]" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <p className="text-2xl font-semibold text-[#252923] tabular-nums tracking-tight">
              {s.high_priority_questions_available}
            </p>
            <p className="text-xs text-[#5A5E55]">
              Official Public Exams (2021–2026)
            </p>
          </div>
        </Card>

        <Card padding="sm" className="p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[#5A5E55]">Planned Sessions</span>
            <CheckCircle2 className="w-4 h-4 text-[#7D8F68]" aria-hidden="true" />
          </div>
          <div className="space-y-2">
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-2xl font-semibold text-[#252923] tabular-nums tracking-tight">
                {s.sessions_completed}
              </span>
              <span className="text-xs text-[#777A72] tabular-nums">
                of {s.total_planned_sessions} ({s.revision_sessions_completed} revision)
              </span>
            </div>
            <ProgressBar value={sessionPct} max={100} />
          </div>
        </Card>
      </section>

      {/* Core Subjects */}
      <section aria-labelledby="subjects-heading" className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 id="subjects-heading" className="text-base font-semibold text-[#252923]">
              Class 10 Core Subjects
            </h2>
            <p className="text-xs text-[#5A5E55] mt-0.5">
              Select a subject to inspect verified chapters, topics, and practice sets.
            </p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setCurrentView('school_subjects')}
            rightIcon={<ArrowRight className="w-3.5 h-3.5" />}
          >
            All Chapters
          </Button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {data.subjects.map((sub: any) => {
            const hasChapters = (sub.chapters_count || 0) > 0;
            const status = sub.availability_status;
            const completed = sub.chapters_completed || 0;
            const totalCh = sub.chapters_count || 0;
            const reviewCh = sub.review_chapters_count || 0;

            const badgeMeta =
              status === 'AVAILABLE'
                ? { variant: 'sage' as const, label: 'Verified', icon: <ShieldCheck className="w-3 h-3 text-[#4F5D3F]" /> }
                : status === 'PARTIALLY_AVAILABLE'
                ? { variant: 'warning' as const, label: 'Partially Validated', icon: <AlertTriangle className="w-3 h-3 text-[#8A5A00]" /> }
                : status === 'NEEDS_REVIEW'
                ? { variant: 'warning' as const, label: 'Review Flagged', icon: <AlertTriangle className="w-3 h-3 text-[#8A5A00]" /> }
                : { variant: 'neutral' as const, label: 'OCR Pending', icon: <Hourglass className="w-3 h-3 text-[#777A72]" /> };

            return (
              <Card
                key={sub.subject}
                interactive
                padding="sm"
                tabIndex={0}
                role="button"
                onClick={() => {
                  onSelectSubject?.(sub.subject);
                  navigateSchoolView('school_subjects', { subject: sub.subject });
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    onSelectSubject?.(sub.subject);
                    navigateSchoolView('school_subjects', { subject: sub.subject });
                  }
                }}
                className="p-5 flex flex-col justify-between gap-4 group"
              >
                <div className="flex items-start justify-between gap-2.5">
                  <div className="min-w-0">
                    <h3 className="text-[15px] font-semibold text-[#252923] group-hover:text-[#4F5D3F] transition-colors truncate">
                      {sub.subject}
                    </h3>
                    <p className="text-xs text-[#777A72] mt-0.5">{sub.medium} Medium</p>
                  </div>
                  <Badge variant={badgeMeta.variant} icon={badgeMeta.icon}>
                    {badgeMeta.label}
                  </Badge>
                </div>

                {hasChapters ? (
                  <div className="space-y-3.5">
                    <ProgressBar
                      value={completed}
                      max={totalCh}
                      label={`${completed} of ${totalCh} chapters completed`}
                      showValue
                    />

                    <div className="grid grid-cols-3 gap-2 pt-3 border-t border-[#E6E5DF]/80">
                      <div>
                        <p className="text-[11px] text-[#777A72]">Chapters</p>
                        <p className="text-sm font-semibold text-[#252923] tabular-nums mt-0.5">
                          {totalCh}
                        </p>
                      </div>
                      <div>
                        <p className="text-[11px] text-[#777A72]">Book-Back</p>
                        <p className="text-sm font-semibold text-[#252923] tabular-nums mt-0.5">
                          {sub.book_back_count}
                        </p>
                      </div>
                      <div>
                        <p className="text-[11px] text-[#777A72]">
                          {reviewCh > 0 ? 'Review Q' : 'Public Qs'}
                        </p>
                        <p className="text-sm font-semibold text-[#252923] tabular-nums mt-0.5">
                          {reviewCh > 0 ? `${reviewCh} ch` : sub.public_exam_questions_count}
                        </p>
                      </div>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-[#5A5E55] bg-[#F7F6F2] border border-[#E6E5DF] rounded-xl p-3 leading-relaxed">
                    {sub.notice || 'Awaiting OCR validation before verified chapters are shown.'}
                  </p>
                )}
              </Card>
            );
          })}
        </div>
      </section>

      {/* Bottom Workflow Row: Today's Study Plan, Upcoming Exams, Revision & Activity */}
      <section aria-label="Schedule and activity" className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Today's Study Plan */}
        <Card padding="sm" className="p-5 flex flex-col gap-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#252923] flex items-center gap-2">
              <Clock className="w-4 h-4 text-[#7D8F68]" aria-hidden="true" />
              <span>Today&apos;s Study Plan</span>
            </h3>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setCurrentView('school_planner')}
            >
              Open Planner
            </Button>
          </div>

          {data.today_sessions.length === 0 ? (
            <EmptyState
              compact
              title="No sessions scheduled today"
              description="Generate a 14-day plan or add a study session in Study Planner."
              action={
                <Button
                  variant="subtle"
                  size="sm"
                  onClick={() => setCurrentView('school_planner')}
                >
                  Go to Planner
                </Button>
              }
            />
          ) : (
            <div className="space-y-2">
              {data.today_sessions.map((ts: any) => (
                <div
                  key={ts.id}
                  className="p-3 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF] flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <p
                      className={`text-[13px] font-medium truncate ${
                        ts.status === 'completed'
                          ? 'line-through text-[#777A72]'
                          : 'text-[#252923]'
                      }`}
                    >
                      {ts.title}
                    </p>
                    {ts.subject && (
                      <p className="text-[11px] text-[#777A72] mt-0.5">{ts.subject}</p>
                    )}
                  </div>
                  <Badge variant="outline" className="tabular-nums flex-shrink-0">
                    {ts.duration_minutes}m
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* Upcoming Exams */}
        <Card padding="sm" className="p-5 flex flex-col gap-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#252923] flex items-center gap-2">
              <Calendar className="w-4 h-4 text-[#7D8F68]" aria-hidden="true" />
              <span>Upcoming Examinations</span>
            </h3>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setCurrentView('school_planner')}
            >
              Manage
            </Button>
          </div>

          {data.upcoming_exams.length === 0 ? (
            <EmptyState
              compact
              title="No exam dates added"
              description="Add your Class 10 timetable in Study Planner to prioritize revision."
              action={
                <Button
                  variant="subtle"
                  size="sm"
                  onClick={() => setCurrentView('school_planner')}
                >
                  Add Timetable
                </Button>
              }
            />
          ) : (
            <div className="space-y-2">
              {data.upcoming_exams.map((ex: any) => {
                const days = getDaysRemaining(ex.exam_date);
                return (
                  <div
                    key={ex.id}
                    className="p-3 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF] flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <p className="text-[13px] font-semibold text-[#252923] truncate">
                        {ex.subject}
                      </p>
                      <p className="text-[11px] text-[#5A5E55] truncate mt-0.5">
                        {ex.exam_name} · <span className="font-mono">{ex.exam_date}</span>
                      </p>
                    </div>
                    <Badge
                      variant={days <= 7 ? 'warning' : 'sage'}
                      className="tabular-nums flex-shrink-0"
                    >
                      {days <= 0 ? 'Today' : `${days}d left`}
                    </Badge>
                  </div>
                );
              })}
            </div>
          )}
        </Card>

        {/* Revision & Recent Activity */}
        <Card padding="sm" className="p-5 flex flex-col gap-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#252923] flex items-center gap-2">
              <RotateCcw className="w-4 h-4 text-[#7D8F68]" aria-hidden="true" />
              <span>Recent Activity</span>
            </h3>
            {s.book_back_incorrect > 0 && (
              <Badge variant="warning" className="tabular-nums">
                {s.book_back_incorrect} to review
              </Badge>
            )}
          </div>

          {data.recent_activity.length === 0 ? (
            <EmptyState
              compact
              title="No practice recorded yet"
              description="Start practicing book-back questions to build your revision log."
              action={
                <Button
                  variant="subtle"
                  size="sm"
                  onClick={() => setCurrentView('school_book_back')}
                >
                  Start Practice
                </Button>
              }
            />
          ) : (
            <div className="space-y-2">
              {data.recent_activity.map((act: any, idx: number) => (
                <div
                  key={idx}
                  className="p-3 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF] space-y-0.5"
                >
                  <p className="text-[13px] font-medium text-[#252923]">{act.subject}</p>
                  <p className="text-xs text-[#5A5E55] leading-relaxed">{act.detail}</p>
                </div>
              ))}
            </div>
          )}
        </Card>
      </section>
    </div>
  );
};
