import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  TrendingUp,
  CheckCircle2,
  AlertTriangle,
  BookOpen,
  Clock,
  HelpCircle,
  ChevronDown,
  ChevronRight,
  Calendar,
  Flame,
  Award,
  Sparkles,
  ArrowRight
} from 'lucide-react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip
} from 'recharts';
import { api } from '../../services/api';
import { AnalyticsOverview, AnalyticsTopicItem } from '../../types';
import { useApp } from '../../context/AppContext';
import { formatDateHuman } from '../../utils/dateUtils';

type TimeRange = '7d' | '30d' | 'all';
type MasteryFilter = 'all' | 'Strong' | 'Developing' | 'Weak' | 'Not Assessed';

const formatStudyDuration = (totalMinutes: number, fallbackHours: number): string => {
  const mins = totalMinutes > 0 ? totalMinutes : Math.round((fallbackHours || 0) * 60);
  if (mins <= 0) return '0m';
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  if (h === 0) return `${m}m`;
  if (m === 0) return `${h}h`;
  return `${h}h ${m}m`;
};

const getSubjectStatus = (
  progressPct: number,
  assessedCount: number,
  strongCount: number,
  weakCount: number,
  developingCount: number
) => {
  const isAssessed = assessedCount > 0 || strongCount > 0 || weakCount > 0 || developingCount > 0;
  if (!isAssessed) {
    return {
      label: 'Not yet assessed',
      badgeClass: 'bg-[#F3F4F6] text-[#5C6155] border-[#E5E7EB]',
      barColor: '#9CA3AF'
    };
  }
  if (progressPct >= 75) {
    return {
      label: 'Strong progress',
      badgeClass: 'bg-[#E8EFE3] text-[#4E633D] border-[#D6DFCC]',
      barColor: '#6E8359'
    };
  }
  if (progressPct >= 50) {
    return {
      label: 'Needs improvement',
      badgeClass: 'bg-[#FFF2DD] text-[#B45309] border-[#FDE2B8]',
      barColor: '#D97706'
    };
  }
  return {
    label: 'Requires attention',
    badgeClass: 'bg-[#FCEBE8] text-[#D93824] border-[#F7CFC9]',
    barColor: '#E8412C'
  };
};

export const AnalyticsView: React.FC = () => {
  const { setCurrentView, setSelectedSubjectId } = useApp();
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedSubjectFilter, setSelectedSubjectFilter] = useState<string>('all');
  const [selectedMasteryFilter, setSelectedMasteryFilter] = useState<MasteryFilter>('all');
  const [expandedSubjects, setExpandedSubjects] = useState<Record<string, boolean>>({});
  const [timeRange, setTimeRange] = useState<TimeRange>('30d');

  const topicSectionRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setLoading(true);
    api
      .getAnalyticsOverview()
      .then((res) => {
        setData(res);
        setError(null);
        // Expand the first subject group by default for scannability
        if (res?.subject_progress?.length) {
          setExpandedSubjects({ [res.subject_progress[0].subject_name]: true });
        }
      })
      .catch((err: any) => {
        setError(err?.message || 'Unable to load learning analytics.');
      })
      .finally(() => setLoading(false));
  }, []);

  const allTopics = useMemo(() => {
    if (!data) return [];
    const list: Array<AnalyticsTopicItem & { tier: MasteryFilter }> = [
      ...(data.weak_topics || []).map((t) => ({ ...t, tier: 'Weak' as const })),
      ...(data.developing_topics || []).map((t) => ({ ...t, tier: 'Developing' as const })),
      ...(data.strong_topics || []).map((t) => ({ ...t, tier: 'Strong' as const })),
      ...(data.not_assessed_topics || []).map((t) => ({ ...t, tier: 'Not Assessed' as const }))
    ];
    return list;
  }, [data]);

  const filteredTopics = useMemo(() => {
    return allTopics.filter((t) => {
      const subOk = selectedSubjectFilter === 'all' || t.subject_name === selectedSubjectFilter;
      const tierOk = selectedMasteryFilter === 'all' || t.tier === selectedMasteryFilter;
      return subOk && tierOk;
    });
  }, [allTopics, selectedSubjectFilter, selectedMasteryFilter]);

  const groupedTopics = useMemo(() => {
    const groups: Record<string, Array<AnalyticsTopicItem & { tier: MasteryFilter }>> = {};
    for (const t of filteredTopics) {
      if (!groups[t.subject_name]) groups[t.subject_name] = [];
      groups[t.subject_name].push(t);
    }
    return groups;
  }, [filteredTopics]);

  const subjectNames = useMemo(() => {
    if (!data) return [];
    const names = new Set<string>(data.subject_progress.map((s) => s.subject_name));
    allTopics.forEach((t) => names.add(t.subject_name));
    return Array.from(names);
  }, [data, allTopics]);

  const filteredQuizHistory = useMemo(() => {
    const history = data?.quiz_score_history || [];
    if (timeRange === 'all') return history;
    const days = timeRange === '7d' ? 7 : 30;
    const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
    return history.filter((item) => {
      if (!item.completed_at) return true;
      const ts = new Date(item.completed_at).getTime();
      return !Number.isNaN(ts) && ts >= cutoff;
    });
  }, [data, timeRange]);

  const filteredStudyHistory = useMemo(() => {
    const history = data?.study_activity_history || [];
    if (timeRange === 'all') return history;
    const days = timeRange === '7d' ? 7 : 30;
    const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
    return history.filter((item) => {
      const ts = new Date(item.date).getTime();
      return !Number.isNaN(ts) && ts >= cutoff;
    });
  }, [data, timeRange]);

  const sortedWeakTopics = useMemo(() => {
    return [...(data?.weak_topics || [])].sort(
      (a, b) => (a.accuracy_pct ?? 100) - (b.accuracy_pct ?? 100)
    );
  }, [data]);

  const handleNavigateAction = (view: 'quizzes' | 'summaries', subjectId?: number) => {
    if (subjectId && subjectId > 0) {
      setSelectedSubjectId(subjectId);
    }
    setCurrentView(view);
  };

  const handleSelectSubjectCard = (subjectName: string) => {
    setSelectedSubjectFilter(subjectName);
    setSelectedMasteryFilter('all');
    setExpandedSubjects((prev) => ({ ...prev, [subjectName]: true }));
    topicSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const toggleSubjectGroup = (subjectName: string) => {
    setExpandedSubjects((prev) => ({ ...prev, [subjectName]: !prev[subjectName] }));
  };

  if (loading) {
    return (
      <div className="max-w-6xl mx-auto py-16 text-center text-[#5C6155] text-sm">
        Loading your academic progress...
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="max-w-6xl mx-auto py-12">
        <div className="bg-white border border-[#F7CFC9] rounded-2xl p-6 text-center space-y-2">
          <p className="text-sm font-semibold text-[#E8412C]">{error || 'No analytics data available.'}</p>
        </div>
      </div>
    );
  }

  const totalStudyFormatted = formatStudyDuration(data.total_study_minutes || 0, data.total_hours_studied);
  const weakCount = data.weak_topics?.length || 0;
  const developingCount = data.developing_topics?.length || 0;
  const strongCount = data.strong_topics?.length || 0;
  const notAssessedCount = data.not_assessed_topics?.length || 0;

  return (
    <div className="space-y-8 max-w-6xl mx-auto pb-14 text-[#252820]">
      {/* SECTION 1: ACADEMIC OVERVIEW */}
      <section className="space-y-5">
        <div className="border-b border-[#E6E3DA] pb-5">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#252820] tracking-tight">
            Your Academic Progress
          </h1>
          <p className="text-[#5C6155] text-xs sm:text-sm mt-1">
            Track your learning, understand your strengths and improve the topics that need attention.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* Card 1: Overall Mastery */}
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-5 shadow-xs space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-[#5C6155]">Overall Quiz Mastery</span>
              <span className="w-7 h-7 rounded-lg bg-[#E8EFE3] text-[#4E633D] flex items-center justify-center">
                <Award className="w-4 h-4" />
              </span>
            </div>
            <p className="text-2xl sm:text-3xl font-bold text-[#252820]">{data.overall_mastery_pct}%</p>
            <div className="w-full h-1.5 bg-[#F7F5EF] rounded-full overflow-hidden">
              <div
                className="h-full bg-[#6E8359] rounded-full transition-all duration-500"
                style={{ width: `${Math.min(100, Math.max(0, data.overall_mastery_pct))}%` }}
              />
            </div>
            <p className="text-[11px] text-[#5C6155]">
              {data.flashcard_stats && data.flashcard_stats.total_reviews > 0
                ? `Quiz mastery · Flashcard accuracy: ${data.flashcard_stats.flashcard_review_accuracy_pct}%`
                : 'Based on assessed quiz topics.'}
            </p>
          </div>

          {/* Card 2: Average Quiz Score */}
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-5 shadow-xs space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-[#5C6155]">Average Quiz Score</span>
              <span className="w-7 h-7 rounded-lg bg-[#E8EFE3] text-[#4E633D] flex items-center justify-center">
                <CheckCircle2 className="w-4 h-4" />
              </span>
            </div>
            <p className="text-2xl sm:text-3xl font-bold text-[#252820]">{data.average_quiz_score}%</p>
            <p className="text-[11px] text-[#5C6155] pt-1">
              {data.quizzes_completed === 0
                ? 'No quizzes completed yet'
                : `${data.quizzes_completed} completed quiz ${data.quizzes_completed === 1 ? 'attempt' : 'attempts'}`}
            </p>
          </div>

          {/* Card 3: Study Time */}
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-5 shadow-xs space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-[#5C6155]">Study Time</span>
              <span className="w-7 h-7 rounded-lg bg-[#E8EFE3] text-[#4E633D] flex items-center justify-center">
                <Clock className="w-4 h-4" />
              </span>
            </div>
            <p className="text-2xl sm:text-3xl font-bold text-[#252820]">{totalStudyFormatted}</p>
            <p className="text-[11px] text-[#5C6155] pt-1">Total completed study sessions</p>
          </div>

          {/* Card 4: Study Streak */}
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-5 shadow-xs space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-[#5C6155]">Study Streak</span>
              <span className="w-7 h-7 rounded-lg bg-[#FFF2DD] text-[#B45309] flex items-center justify-center">
                <Flame className="w-4 h-4" />
              </span>
            </div>
            <p className="text-2xl sm:text-3xl font-bold text-[#252820]">
              {data.study_streak_days} {data.study_streak_days === 1 ? 'day' : 'days'}
            </p>
            <p className="text-[11px] text-[#5C6155] pt-1">Consecutive study days</p>
          </div>
        </div>

        {/* Source Attribution Summary: Uploaded Materials vs. YouTube Studio */}
        {data.youtube_stats && (data.youtube_stats.videos_processed > 0 || data.youtube_stats.youtube_flashcards_count > 0 || data.youtube_stats.youtube_quizzes_completed > 0) && (
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-4 flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex items-center gap-2 font-semibold text-[#252820]">
              <span className="w-2 h-2 rounded-full bg-[#6E8359]" />
              <span>Learning Source Breakdown</span>
            </div>
            <div className="flex flex-wrap items-center gap-4 text-[#5C6155]">
              <span>
                <strong className="text-[#252820]">Uploaded Materials:</strong>{' '}
                {data.youtube_stats.document_flashcards_count} flashcards, {data.youtube_stats.document_quizzes_completed} quizzes
              </span>
              <span className="text-[#D6DFCC]">|</span>
              <span>
                <strong className="text-[#4E633D]">YouTube Studio:</strong>{' '}
                {data.youtube_stats.videos_processed} lectures, {data.youtube_stats.youtube_flashcards_count} flashcards ({data.youtube_stats.youtube_flashcards_mastered} mastered), {data.youtube_stats.youtube_quizzes_completed} quizzes
                {data.youtube_stats.youtube_quizzes_completed > 0 ? ` (${data.youtube_stats.youtube_avg_quiz_score}% avg)` : ''}
              </span>
            </div>
          </div>
        )}
      </section>

      {/* SECTION 2: SUBJECT-WISE PROGRESS */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-[#252820]">Your Subject Progress</h2>
            <p className="text-xs text-[#5C6155]">
              Click any subject to inspect its topic-wise mastery breakdown.
            </p>
          </div>
        </div>

        {data.subject_progress.length === 0 ? (
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-8 text-center text-xs text-[#5C6155]">
            No subjects found. Add your subjects in Exam Schedule to track progress.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {data.subject_progress.map((sp) => {
              const status = getSubjectStatus(
                sp.progress_pct,
                sp.assessed_topics_count ?? 0,
                sp.strong_topics_count,
                sp.weak_topics_count,
                sp.developing_topics_count ?? 0
              );
              const isAssessed =
                (sp.assessed_topics_count ?? 0) > 0 ||
                sp.strong_topics_count > 0 ||
                sp.weak_topics_count > 0 ||
                (sp.developing_topics_count ?? 0) > 0;

              return (
                <button
                  key={sp.subject_id}
                  type="button"
                  onClick={() => handleSelectSubjectCard(sp.subject_name)}
                  className="bg-white border border-[#E6E3DA] hover:border-[#9CAF88] rounded-2xl p-5 text-left transition shadow-xs space-y-3.5 group"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="text-sm font-bold text-[#252820] group-hover:text-[#4E633D] transition">
                        {sp.subject_name}
                      </h3>
                      <p className="text-[11px] text-[#5C6155] mt-0.5 flex items-center gap-1.5">
                        <Calendar className="w-3 h-3 text-[#8A8F82]" />
                        {sp.has_exam === false || !sp.exam_date
                          ? 'No exam scheduled'
                          : `Exam: ${formatDateHuman(sp.exam_date)} (${sp.days_remaining ?? 0}d left)`}
                      </p>
                    </div>

                    <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${status.badgeClass}`}>
                      {status.label}
                    </span>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-[#5C6155]">Assessed Mastery</span>
                      <span className="font-bold text-[#252820]">
                        {isAssessed ? `${sp.progress_pct}%` : 'Not assessed'}
                      </span>
                    </div>
                    <div className="w-full h-2 bg-[#F7F5EF] rounded-full overflow-hidden border border-[#E6E3DA]/60">
                      <div
                        className="h-full rounded-full transition-all duration-500"
                        style={{
                          width: `${isAssessed ? Math.min(100, Math.max(0, sp.progress_pct)) : 0}%`,
                          backgroundColor: status.barColor
                        }}
                      />
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-1 border-t border-[#F1EFE8] text-[11px] text-[#5C6155]">
                    <div className="flex items-center gap-4">
                      <span>
                        <strong className="text-[#4E633D]">{sp.strong_topics_count}</strong> Strong
                      </span>
                      <span>
                        <strong className="text-[#E8412C]">{sp.weak_topics_count}</strong> Weak
                      </span>
                      <span>
                        <strong className="text-[#252820]">{sp.total_topics_count}</strong> Total topics
                      </span>
                    </div>
                    <span className="text-[#556743] font-semibold inline-flex items-center gap-1">
                      Details <ArrowRight className="w-3 h-3" />
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {/* SECTION 3: TOPIC-WISE PERFORMANCE */}
      <section ref={topicSectionRef} className="space-y-4">
        <div>
          <h2 className="text-lg font-bold text-[#252820]">Understand Your Topic Mastery</h2>
          <p className="text-xs text-[#5C6155]">
            Topics are grouped by subject and categorized strictly from your quiz assessments. Unassessed topics are never marked as weak.
          </p>
        </div>

        {/* 4 Mastery Category Summary Cards (Interactive Filters) */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            {
              key: 'Strong' as const,
              title: 'Strong (75–100%)',
              meaning: 'You understand this topic well',
              count: strongCount,
              style: 'bg-[#E8EFE3]/70 border-[#D6DFCC] text-[#4E633D]',
              activeRing: 'ring-2 ring-[#6E8359]'
            },
            {
              key: 'Developing' as const,
              title: 'Developing (50–74%)',
              meaning: 'More practice will help',
              count: developingCount,
              style: 'bg-[#FFF2DD]/70 border-[#FDE2B8] text-[#B45309]',
              activeRing: 'ring-2 ring-[#D97706]'
            },
            {
              key: 'Weak' as const,
              title: 'Needs Improvement (<50%)',
              meaning: 'Focus on revising this topic',
              count: weakCount,
              style: 'bg-[#FCEBE8]/70 border-[#F7CFC9] text-[#D93824]',
              activeRing: 'ring-2 ring-[#E8412C]'
            },
            {
              key: 'Not Assessed' as const,
              title: 'Not Assessed',
              meaning: 'Take a quiz to evaluate your understanding',
              count: notAssessedCount,
              style: 'bg-[#F7F5EF] border-[#E6E3DA] text-[#5C6155]',
              activeRing: 'ring-2 ring-[#6E8359]'
            }
          ].map((cat) => {
            const isSelected = selectedMasteryFilter === cat.key;
            return (
              <button
                key={cat.key}
                type="button"
                onClick={() => setSelectedMasteryFilter(isSelected ? 'all' : cat.key)}
                className={`rounded-2xl border p-4 text-left transition ${cat.style} ${isSelected ? cat.activeRing : 'hover:opacity-95'}`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold">{cat.title}</span>
                  <span className="text-base font-bold">{cat.count}</span>
                </div>
                <p className="text-[11px] opacity-85 mt-1">{cat.meaning}</p>
              </button>
            );
          })}
        </div>

        {/* Subject Filter Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setSelectedSubjectFilter('all')}
              className={`px-3.5 py-1.5 rounded-full text-xs font-semibold border transition ${
                selectedSubjectFilter === 'all'
                  ? 'bg-[#6E8359] text-white border-[#6E8359]'
                  : 'bg-white text-[#5C6155] border-[#E6E3DA] hover:border-[#9CAF88]'
              }`}
            >
              All Subjects
            </button>
            {subjectNames.map((name) => (
              <button
                key={name}
                type="button"
                onClick={() => {
                  setSelectedSubjectFilter(name);
                  setExpandedSubjects((prev) => ({ ...prev, [name]: true }));
                }}
                className={`px-3.5 py-1.5 rounded-full text-xs font-semibold border transition ${
                  selectedSubjectFilter === name
                    ? 'bg-[#6E8359] text-white border-[#6E8359]'
                    : 'bg-white text-[#5C6155] border-[#E6E3DA] hover:border-[#9CAF88]'
                }`}
              >
                {name}
              </button>
            ))}
          </div>

          {selectedMasteryFilter !== 'all' && (
            <button
              type="button"
              onClick={() => setSelectedMasteryFilter('all')}
              className="text-xs font-semibold text-[#556743] hover:underline"
            >
              Clear category filter ({selectedMasteryFilter})
            </button>
          )}
        </div>

        {/* Collapsible Subject Groups */}
        {Object.keys(groupedTopics).length === 0 ? (
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-8 text-center text-xs text-[#5C6155]">
            No topics match the selected filters.
          </div>
        ) : (
          <div className="space-y-3">
            {Object.entries(groupedTopics).map(([subjectName, topicList]) => {
              const isOpen = selectedSubjectFilter !== 'all' || !!expandedSubjects[subjectName];
              return (
                <div key={subjectName} className="bg-white border border-[#E6E3DA] rounded-2xl overflow-hidden shadow-xs">
                  <button
                    type="button"
                    onClick={() => toggleSubjectGroup(subjectName)}
                    className="w-full px-5 py-3.5 flex items-center justify-between bg-[#FBFAF7] hover:bg-[#F7F5EF] transition text-left"
                  >
                    <div className="flex items-center gap-2.5">
                      {isOpen ? (
                        <ChevronDown className="w-4 h-4 text-[#5C6155]" />
                      ) : (
                        <ChevronRight className="w-4 h-4 text-[#5C6155]" />
                      )}
                      <span className="text-sm font-bold text-[#252820]">{subjectName}</span>
                      <span className="text-[11px] font-medium text-[#5C6155] bg-white px-2 py-0.5 rounded-full border border-[#E6E3DA]">
                        {topicList.length} {topicList.length === 1 ? 'topic' : 'topics'}
                      </span>
                    </div>
                  </button>

                  {isOpen && (
                    <div className="divide-y divide-[#F1EFE8]">
                      {topicList.map((topic) => {
                        const isAssessed = topic.tier !== 'Not Assessed' && topic.accuracy_pct !== null && topic.accuracy_pct !== undefined;
                        const statusBadge =
                          topic.tier === 'Strong'
                            ? 'bg-[#E8EFE3] text-[#4E633D] border-[#D6DFCC]'
                            : topic.tier === 'Developing'
                            ? 'bg-[#FFF2DD] text-[#B45309] border-[#FDE2B8]'
                            : topic.tier === 'Weak'
                            ? 'bg-[#FCEBE8] text-[#D93824] border-[#F7CFC9]'
                            : 'bg-[#F3F4F6] text-[#5C6155] border-[#E5E7EB]';

                        const statusText =
                          topic.tier === 'Weak'
                            ? 'Needs Improvement'
                            : topic.tier === 'Not Assessed'
                            ? 'Not Assessed'
                            : topic.tier;

                        return (
                          <div
                            key={topic.topic_id}
                            className="px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                          >
                            <div className="space-y-0.5">
                              <p className="font-semibold text-[#252820]">{topic.topic_name}</p>
                              <p className="text-[11px] text-[#5C6155]">
                                {topic.subject_name}
                                {isAssessed
                                  ? ` • ${topic.accuracy_pct}% mastery (${topic.total_attempts} questions)`
                                  : ' • Insufficient quiz data'}
                              </p>
                            </div>

                            <div className="flex items-center gap-2.5 flex-shrink-0">
                              <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${statusBadge}`}>
                                {statusText}
                              </span>

                              {topic.tier === 'Weak' || topic.tier === 'Not Assessed' ? (
                                <button
                                  type="button"
                                  onClick={() => handleNavigateAction('quizzes', topic.subject_id)}
                                  className="px-3 py-1.5 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-[11px] font-semibold transition"
                                >
                                  Practice Quiz
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  onClick={() => handleNavigateAction('summaries', topic.subject_id)}
                                  className="px-3 py-1.5 rounded-xl bg-white border border-[#E6E3DA] hover:border-[#9CAF88] text-[#252820] text-[11px] font-semibold transition"
                                >
                                  Review Topic
                                </button>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* SECTION 4: PERFORMANCE TRENDS */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-[#252820]">Your Learning Progress Over Time</h2>
            <p className="text-xs text-[#5C6155]">
              Visual trends based on your completed quizzes, study sessions, and subject mastery.
            </p>
          </div>

          <div className="inline-flex items-center bg-white border border-[#E6E3DA] rounded-xl p-1">
            {[
              { id: '7d' as const, label: 'Last 7 Days' },
              { id: '30d' as const, label: 'Last 30 Days' },
              { id: 'all' as const, label: 'All Time' }
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setTimeRange(opt.id)}
                className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                  timeRange === opt.id
                    ? 'bg-[#6E8359] text-white'
                    : 'text-[#5C6155] hover:text-[#252820]'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Chart A: Quiz Performance Trend */}
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-5 shadow-xs space-y-3">
            <div>
              <h3 className="text-sm font-bold text-[#252820]">Quiz Performance Trend</h3>
              <p className="text-[11px] text-[#5C6155]">Scores across completed quiz attempts</p>
            </div>

            {filteredQuizHistory.length === 0 ? (
              <div className="h-52 flex flex-col items-center justify-center text-center px-4 bg-[#FBFAF7] rounded-xl border border-dashed border-[#E6E3DA]">
                <HelpCircle className="w-6 h-6 text-[#8A8F82] mb-2" />
                <p className="text-xs font-medium text-[#5C6155]">
                  No completed quizzes in this period yet. Complete an adaptive quiz to see your score trend.
                </p>
              </div>
            ) : (
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={filteredQuizHistory} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EFECE4" />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#5C6155' }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#5C6155' }} unit="%" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderColor: '#E6E3DA',
                        borderRadius: '12px',
                        fontSize: '12px'
                      }}
                      formatter={(value: any) => [`${value}%`, 'Score']}
                    />
                    <Line
                      type="monotone"
                      dataKey="score_pct"
                      name="Quiz Score"
                      stroke="#6E8359"
                      strokeWidth={2.5}
                      dot={{ r: 4, fill: '#6E8359' }}
                      activeDot={{ r: 6, fill: '#556743' }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Chart B: Study Activity */}
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-5 shadow-xs space-y-3">
            <div>
              <h3 className="text-sm font-bold text-[#252820]">Study Activity</h3>
              <p className="text-[11px] text-[#5C6155]">Completed study time per day (minutes)</p>
            </div>

            {filteredStudyHistory.length === 0 ? (
              <div className="h-52 flex flex-col items-center justify-center text-center px-4 bg-[#FBFAF7] rounded-xl border border-dashed border-[#E6E3DA]">
                <Clock className="w-6 h-6 text-[#8A8F82] mb-2" />
                <p className="text-xs font-medium text-[#5C6155]">
                  No completed study sessions recorded in this period. Mark sessions complete in Study Calendar.
                </p>
              </div>
            ) : (
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={filteredStudyHistory} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EFECE4" />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#5C6155' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#5C6155' }} unit="m" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderColor: '#E6E3DA',
                        borderRadius: '12px',
                        fontSize: '12px'
                      }}
                      formatter={(value: any) => [`${value} min`, 'Study Time']}
                    />
                    <Bar dataKey="minutes" name="Study Minutes" fill="#9CAF88" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Chart C: Subject Comparison */}
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-5 shadow-xs space-y-3">
            <div>
              <h3 className="text-sm font-bold text-[#252820]">Subject Comparison</h3>
              <p className="text-[11px] text-[#5C6155]">Assessed mastery percentage across subjects</p>
            </div>

            {data.subject_progress.length === 0 ? (
              <div className="h-52 flex flex-col items-center justify-center text-center px-4 bg-[#FBFAF7] rounded-xl border border-dashed border-[#E6E3DA]">
                <BookOpen className="w-6 h-6 text-[#8A8F82] mb-2" />
                <p className="text-xs font-medium text-[#5C6155]">
                  Add subjects and complete quizzes to compare mastery across subjects.
                </p>
              </div>
            ) : (
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={data.subject_progress.map((s) => ({
                      name: s.subject_name.length > 14 ? `${s.subject_name.slice(0, 12)}…` : s.subject_name,
                      mastery: s.progress_pct
                    }))}
                    margin={{ top: 8, right: 12, left: -18, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#EFECE4" />
                    <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#5C6155' }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#5C6155' }} unit="%" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderColor: '#E6E3DA',
                        borderRadius: '12px',
                        fontSize: '12px'
                      }}
                      formatter={(value: any) => [`${value}%`, 'Assessed Mastery']}
                    />
                    <Bar dataKey="mastery" name="Mastery" fill="#6E8359" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* SECTION 5 & SECTION 6: TOPICS TO FOCUS ON + RECENT LEARNING ACTIVITY */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* SECTION 5: TOPICS TO FOCUS ON (7 cols) */}
        <section className="lg:col-span-7 space-y-4">
          <div>
            <h2 className="text-lg font-bold text-[#252820]">Topics to Focus On</h2>
            <p className="text-xs text-[#5C6155]">
              Lowest-performing assessed topics prioritized for immediate revision.
            </p>
          </div>

          {sortedWeakTopics.length === 0 ? (
            <div className="bg-[#E8EFE3]/60 border border-[#D6DFCC] rounded-2xl p-6 flex items-start gap-3">
              <CheckCircle2 className="w-5 h-5 text-[#4E633D] flex-shrink-0 mt-0.5" />
              <div className="space-y-1">
                <p className="text-sm font-bold text-[#252820]">You have no weak assessed topics right now.</p>
                <p className="text-xs text-[#5C6155]">
                  Great work! Keep practicing Adaptive Quizzes on unassessed or developing topics to maintain strong mastery.
                </p>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              {sortedWeakTopics.map((topic) => (
                <div
                  key={topic.topic_id}
                  className="bg-white border border-[#F7CFC9] rounded-2xl p-4 sm:p-5 shadow-xs space-y-3"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <span className="text-[11px] font-semibold text-[#5C6155]">{topic.subject_name}</span>
                      <h3 className="text-sm font-bold text-[#252820]">{topic.topic_name}</h3>
                    </div>
                    <span className="px-2.5 py-1 rounded-full bg-[#FCEBE8] text-[#D93824] border border-[#F7CFC9] text-xs font-bold flex-shrink-0">
                      {topic.accuracy_pct ?? 0}% Quiz Score
                    </span>
                  </div>

                  <p className="text-xs text-[#5C6155]">
                    Your recent quiz score indicates that this topic needs more practice.
                  </p>

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => handleNavigateAction('quizzes', topic.subject_id)}
                      className="px-3.5 py-1.5 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition"
                    >
                      Practice Quiz
                    </button>
                    <button
                      type="button"
                      onClick={() => handleNavigateAction('summaries', topic.subject_id)}
                      className="px-3.5 py-1.5 rounded-xl bg-white border border-[#E6E3DA] hover:border-[#9CAF88] text-[#252820] text-xs font-semibold transition"
                    >
                      Review Smart Summary
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* SECTION 6: RECENT LEARNING ACTIVITY (5 cols) */}
        <section className="lg:col-span-5 space-y-4">
          <div>
            <h2 className="text-lg font-bold text-[#252820]">Recent Learning Activity</h2>
            <p className="text-xs text-[#5C6155]">
              Your latest completed quizzes, study sessions, and flashcard reviews.
            </p>
          </div>

          <div className="bg-white border border-[#E6E3DA] rounded-2xl shadow-xs overflow-hidden">
            {!data.recent_activity || data.recent_activity.length === 0 ? (
              <div className="p-6 text-center text-xs text-[#5C6155]">
                No recent learning activity recorded yet. Complete a quiz, study task, or flashcard session to see your history here.
              </div>
            ) : (
              <div className="divide-y divide-[#F1EFE8]">
                {data.recent_activity.map((act) => {
                  const Icon =
                    act.type === 'quiz'
                      ? HelpCircle
                      : act.type === 'flashcard'
                      ? Sparkles
                      : CheckCircle2;
                  const iconBg =
                    act.type === 'quiz'
                      ? 'bg-[#E8EFE3] text-[#4E633D]'
                      : act.type === 'flashcard'
                      ? 'bg-[#FFF2DD] text-[#B45309]'
                      : 'bg-[#F7F5EF] text-[#556743]';

                  return (
                    <div key={act.id} className="p-4 flex items-start gap-3 text-xs">
                      <div className={`w-8 h-8 rounded-xl flex items-center justify-center flex-shrink-0 ${iconBg}`}>
                        <Icon className="w-4 h-4" />
                      </div>
                      <div className="min-w-0 flex-1 space-y-0.5">
                        <div className="flex items-center justify-between gap-2">
                          <p className="font-semibold text-[#252820] truncate">{act.title}</p>
                          <span className="text-[11px] text-[#5C6155] flex-shrink-0">{act.date}</span>
                        </div>
                        <p className="text-[11px] text-[#5C6155]">
                          {act.subject_name} • {act.detail}
                        </p>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
};
