import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  HelpCircle,
  Play,
  CheckCircle,
  XCircle,
  Sparkles,
  RefreshCw,
  Award,
  RotateCcw,
  BookOpen,
  ShieldCheck,
  AlertCircle,
  Clock,
  Flag,
  ChevronLeft,
  ChevronRight,
  Eraser,
  CheckSquare,
  Square
} from 'lucide-react';
import confetti from 'canvas-confetti';
import { api } from '../../services/api';
import { Quiz, QuizAttempt, Topic } from '../../types';
import { useApp } from '../../context/AppContext';

export const QuizView: React.FC = () => {
  const { subjects, refreshData, setCurrentView } = useApp();
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | null>(subjects[0]?.id || null);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [scopeSelection, setScopeSelection] = useState<string>('all'); // 'all' | 'unit::<name>' | 'topic::<id>'

  // Generation parameters
  const [difficulty, setDifficulty] = useState<'easy' | 'medium' | 'hard'>('medium');
  const [numQuestions, setNumQuestions] = useState<number>(5);
  const [questionFormat, setQuestionFormat] = useState<'mixed' | 'mcq' | 'true_false' | 'multiple_correct'>('mixed');

  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [activeQuiz, setActiveQuiz] = useState<Quiz | null>(() => {
    try {
      const saved = sessionStorage.getItem('edufusion_quiz_active');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [activeQuestionIndex, setActiveQuestionIndex] = useState<number>(0);
  const [answers, setAnswers] = useState<{ [key: number]: string }>({});
  const [markedForReview, setMarkedForReview] = useState<{ [key: number]: boolean }>({});
  const [timeLeftSec, setTimeLeftSec] = useState<number>(0);
  const [elapsedSec, setElapsedSec] = useState<number>(0);

  const [submitting, setSubmitting] = useState<boolean>(false);
  const submittingRef = useRef<boolean>(false);
  const [showSubmitModal, setShowSubmitModal] = useState<boolean>(false);
  const [attemptResult, setAttemptResult] = useState<QuizAttempt | null>(() => {
    try {
      const saved = sessionStorage.getItem('edufusion_quiz_attempt_result');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [generating, setGenerating] = useState<boolean>(false);
  const [isTakingQuiz, setIsTakingQuiz] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [sourceFilter, setSourceFilter] = useState<'all' | 'document' | 'youtube'>(() => {
    try {
      const saved = sessionStorage.getItem('edufusion_quiz_source') as 'all' | 'document' | 'youtube' | null;
      if (saved) sessionStorage.removeItem('edufusion_quiz_source');
      return saved || 'all';
    } catch {
      return 'all';
    }
  });

  useEffect(() => {
    try {
      const pendingQuizId = sessionStorage.getItem('edufusion_start_quiz_id');
      if (pendingQuizId) {
        sessionStorage.removeItem('edufusion_start_quiz_id');
        api.getQuiz(parseInt(pendingQuizId, 10)).then((q) => {
          if (q) startQuiz(q);
        }).catch(() => {});
      }
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    if (selectedSubjectId || sourceFilter === 'youtube') {
      loadQuizzes();
    }
    if (selectedSubjectId) {
      loadTopics();
      setScopeSelection('all');
    }
  }, [selectedSubjectId, sourceFilter]);

  // Timer during active exam
  useEffect(() => {
    if (!isTakingQuiz || attemptResult) return;
    const timer = setInterval(() => {
      setElapsedSec(prev => prev + 1);
      setTimeLeftSec(prev => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [isTakingQuiz, attemptResult]);

  // Auto-submit once when quiz timer expires (preserving all selected answers)
  useEffect(() => {
    if (isTakingQuiz && activeQuiz && !attemptResult && timeLeftSec === 0 && elapsedSec > 0 && !submittingRef.current) {
      handleSubmitQuiz();
    }
  }, [isTakingQuiz, activeQuiz, attemptResult, timeLeftSec, elapsedSec]);

  const loadQuizzes = async () => {
    try {
      const list = await api.listQuizzes(
        sourceFilter === 'youtube' ? undefined : (selectedSubjectId || undefined),
        sourceFilter
      );
      setQuizzes(list || []);
    } catch (err) {
      console.error(err);
    }
  };

  const loadTopics = async () => {
    if (!selectedSubjectId) return;
    try {
      const tList = await api.listTopics(selectedSubjectId);
      setTopics(tList || []);
    } catch (err) {
      console.error(err);
    }
  };

  const groupedUnits = useMemo(() => {
    return topics.reduce((acc: { [key: string]: Topic[] }, t) => {
      const uName = t.unit_name || 'Unit 1: Core Syllabus';
      if (!acc[uName]) acc[uName] = [];
      acc[uName].push(t);
      return acc;
    }, {});
  }, [topics]);

  const handleGenerate = async () => {
    if (!selectedSubjectId) return;
    setGenerating(true);
    setError(null);

    let topicId: number | undefined;
    let unitName: string | undefined;
    if (scopeSelection.startsWith('topic::')) {
      topicId = parseInt(scopeSelection.replace('topic::', ''), 10);
    } else if (scopeSelection.startsWith('unit::')) {
      unitName = scopeSelection.replace('unit::', '');
    }

    try {
      const q = await api.generateQuiz({
        subject_id: selectedSubjectId,
        topic_id: topicId,
        unit_name: unitName,
        num_questions: numQuestions,
        difficulty,
        question_format: questionFormat,
        force_regenerate: true
      });
      await loadQuizzes();
      await refreshData();
      startQuiz(q);
    } catch (err: any) {
      console.error(err);
      setError(err.message || 'Failed to generate adaptive quiz for this selection.');
    } finally {
      setGenerating(false);
    }
  };

  const startQuiz = (q: Quiz) => {
    try {
      sessionStorage.removeItem('edufusion_quiz_attempt_result');
      sessionStorage.removeItem('edufusion_quiz_active');
    } catch {
      // ignore storage errors
    }
    setError(null);
    setActiveQuiz(q);
    setActiveQuestionIndex(0);
    setAnswers({});
    setMarkedForReview({});
    setAttemptResult(null);
    setShowSubmitModal(false);
    setElapsedSec(0);
    setTimeLeftSec((q.time_limit_minutes || Math.max(5, q.total_questions * 2)) * 60);
    setIsTakingQuiz(true);
  };

  const handleSelectSingle = (qIdx: number, option: string) => {
    setAnswers(prev => ({ ...prev, [qIdx]: option }));
  };

  const handleToggleMulti = (qIdx: number, option: string) => {
    setAnswers(prev => {
      const existing = prev[qIdx] ? prev[qIdx].split(' || ').filter(Boolean) : [];
      const next = existing.includes(option)
        ? existing.filter(x => x !== option)
        : [...existing, option];
      return { ...prev, [qIdx]: next.join(' || ') };
    });
  };

  const handleClearResponse = (qIdx: number) => {
    setAnswers(prev => {
      const copy = { ...prev };
      delete copy[qIdx];
      return copy;
    });
  };

  const handleToggleMark = (qIdx: number) => {
    setMarkedForReview(prev => ({ ...prev, [qIdx]: !prev[qIdx] }));
  };

  const handleSubmitQuiz = async () => {
    if (!activeQuiz || submitting || submittingRef.current) return;
    if (attemptResult && attemptResult.quiz_id === activeQuiz.id) {
      setShowSubmitModal(false);
      setIsTakingQuiz(false);
      return;
    }

    submittingRef.current = true;
    setSubmitting(true);
    setError(null);

    try {
      const responses = activeQuiz.questions.map((q, idx) => ({
        question_id: q.id || idx + 1,
        selected_answer: answers[idx] || '',
        time_spent_seconds: Math.max(5, Math.round(elapsedSec / Math.max(1, activeQuiz.questions.length)))
      }));

      const res = await api.submitQuizAttempt({
        quiz_id: activeQuiz.id,
        duration_seconds: Math.max(1, elapsedSec),
        responses
      });

      if (!res || typeof res.score_pct !== 'number') {
        throw new Error('Invalid assessment response received from server.');
      }

      try {
        sessionStorage.setItem('edufusion_quiz_active', JSON.stringify(activeQuiz));
        sessionStorage.setItem('edufusion_quiz_attempt_result', JSON.stringify(res));
      } catch {
        // ignore storage quota errors
      }

      setAttemptResult(res);
      setShowSubmitModal(false);
      setIsTakingQuiz(false);

      Promise.allSettled([loadQuizzes(), refreshData()]).catch(err =>
        console.error('Background refresh after quiz submission failed:', err)
      );

      if (res.score_pct >= 75) {
        confetti({ particleCount: 70, spread: 60, origin: { y: 0.65 } });
      }
    } catch (err: any) {
      console.error('Quiz submission failed:', err);
      setError(
        err?.message && err.message !== 'Failed to fetch'
          ? `Unable to submit your assessment (${err.message}). Your answers have been preserved. Please try again.`
          : 'Unable to submit your assessment. Your answers have been preserved. Please try again.'
      );
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  };

  const formatClock = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  };

  const currentSubject = subjects.find(s => s.id === selectedSubjectId);

  // ===========================================================================
  // VIEW 1: ASSESSMENT RESULT & PERFORMANCE ANALYSIS
  // ===========================================================================
  if (attemptResult && activeQuiz) {
    const total = attemptResult.total_questions;
    const correct = attemptResult.correct_count;
    const unanswered = attemptResult.learning_insights?.unanswered_count ?? 0;
    const incorrect = Math.max(0, total - correct - unanswered);

    return (
      <div className="space-y-6 max-w-4xl mx-auto pb-14">
        {/* Performance Overview Card */}
        <div className="figma-card p-6 sm:p-8 space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#E6E3DA] pb-5">
            <div>
              <span className="text-[11px] font-semibold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC]">
                Assessment Complete
              </span>
              <h2 className="text-2xl font-bold text-[#252821] mt-2">{activeQuiz.title}</h2>
              <p className="text-xs text-[#5C6155] mt-0.5">
                Difficulty: <strong className="capitalize text-[#252821]">{activeQuiz.difficulty}</strong> • Time Taken: <strong className="text-[#252821]">{formatClock(attemptResult.duration_seconds)}</strong>
              </p>
            </div>

            <div className="text-left sm:text-right">
              <div className={`text-4xl font-bold ${attemptResult.score_pct >= 75 ? 'text-[#556743]' : attemptResult.score_pct >= 50 ? 'text-[#252821]' : 'text-[#E8412C]'}`}>
                {attemptResult.score_pct}%
              </div>
              <span className="text-xs font-medium text-[#5C6155]">
                Mastery: <strong className="text-[#252821]">{attemptResult.topic_mastery_updates?.new_status || 'Updated'}</strong>
              </span>
            </div>
          </div>

          {/* Stats Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-3.5 rounded-xl bg-[#F7F5EF] border border-[#E6E3DA]">
              <span className="text-[11px] text-[#5C6155] block">Total Questions</span>
              <span className="text-xl font-bold text-[#252821]">{total}</span>
            </div>
            <div className="p-3.5 rounded-xl bg-[#EEF2EA] border border-[#D6DFCC]">
              <span className="text-[11px] text-[#556743] block">Correct</span>
              <span className="text-xl font-bold text-[#556743]">{correct}</span>
            </div>
            <div className="p-3.5 rounded-xl bg-[#FDF0EE] border border-[#F7CFC9]">
              <span className="text-[11px] text-[#E8412C] block">Incorrect</span>
              <span className="text-xl font-bold text-[#E8412C]">{incorrect}</span>
            </div>
            <div className="p-3.5 rounded-xl bg-white border border-[#E6E3DA]">
              <span className="text-[11px] text-[#5C6155] block">Unanswered</span>
              <span className="text-xl font-bold text-[#5C6155]">{unanswered}</span>
            </div>
          </div>

          {/* Learning Insights */}
          <div className="p-4 rounded-xl bg-[#EEF2EA]/70 border border-[#D6DFCC] space-y-2 text-xs">
            <div className="font-bold text-[#252821] flex items-center gap-1.5">
              <Award className="w-4 h-4 text-[#6E8359]" /> Learning Insights & Adaptive Update
            </div>
            {attemptResult.adaptive_recommendation && (
              <p className="text-[#252821]">{attemptResult.adaptive_recommendation}</p>
            )}
            {attemptResult.learning_insights?.weak_topics && attemptResult.learning_insights.weak_topics.length > 0 && (
              <p className="text-[#E8412C] font-medium">
                Needs Revision: {attemptResult.learning_insights.weak_topics.join(', ')}
              </p>
            )}
            {attemptResult.learning_insights?.suggested_action && (
              <p className="text-[#556743] font-medium">{attemptResult.learning_insights.suggested_action}</p>
            )}
          </div>

          {/* Action Buttons */}
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              onClick={() => {
                try {
                  sessionStorage.removeItem('edufusion_quiz_attempt_result');
                  sessionStorage.removeItem('edufusion_quiz_active');
                } catch {
                  // ignore
                }
                setAttemptResult(null);
                setActiveQuiz(null);
              }}
              className="px-4 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition inline-flex items-center gap-1.5"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Back to Quiz Setup
            </button>
            <button
              onClick={() => setCurrentView('summaries')}
              className="px-4 py-2 rounded-xl bg-white border border-[#E6E3DA] hover:border-[#9CAF88] text-[#252821] text-xs font-semibold transition"
            >
              Review Smart Summaries
            </button>
            <button
              onClick={() => setCurrentView('flashcards')}
              className="px-4 py-2 rounded-xl bg-white border border-[#E6E3DA] hover:border-[#9CAF88] text-[#252821] text-xs font-semibold transition"
            >
              Practice Flashcards
            </button>
          </div>
        </div>

        {/* Question-wise Review */}
        <div className="space-y-4">
          <h3 className="text-sm font-bold uppercase tracking-wider text-[#5C6155]">
            Question-wise Assessment Review
          </h3>

          {(attemptResult.question_results || []).map((qr, idx) => (
            <div
              key={idx}
              className={`figma-card p-5 space-y-3 ${
                qr.is_correct ? 'border-[#D6DFCC]' : 'border-[#F7CFC9]'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <p className="text-sm font-bold text-[#252821] whitespace-pre-line">
                  <span className="text-[#556743] mr-1.5">Q{idx + 1}.</span>
                  {qr.question_text}
                </p>
                {qr.is_correct ? (
                  <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-[#EEF2EA] text-[#556743] text-[11px] font-semibold border border-[#D6DFCC] flex-shrink-0">
                    <CheckCircle className="w-3.5 h-3.5" /> Correct
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-[#FDF0EE] text-[#E8412C] text-[11px] font-semibold border border-[#F7CFC9] flex-shrink-0">
                    <XCircle className="w-3.5 h-3.5" /> Incorrect
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                <div className={`p-3 rounded-xl border ${qr.is_correct ? 'bg-[#EEF2EA]/60 border-[#D6DFCC]' : 'bg-[#FDF0EE]/70 border-[#F7CFC9]'}`}>
                  <span className="text-[10px] font-semibold uppercase text-[#5C6155] block mb-0.5">Your Answer</span>
                  <span className="font-semibold text-[#252821]">{qr.selected_answer || 'Unanswered'}</span>
                </div>
                <div className="p-3 rounded-xl bg-[#EEF2EA]/70 border border-[#D6DFCC]">
                  <span className="text-[10px] font-semibold uppercase text-[#556743] block mb-0.5">Correct Answer</span>
                  <span className="font-semibold text-[#252821]">{qr.correct_answer}</span>
                </div>
              </div>

              <div className="p-3.5 rounded-xl bg-[#F7F5EF] border border-[#E6E3DA] text-xs text-[#252821] leading-relaxed">
                <strong className="text-[#556743]">Explanation: </strong>
                {qr.explanation}
              </div>

              {(qr.source_reference || (qr.timestamp_start != null && activeQuiz.source_video_url)) && (
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5C6155]">
                  {qr.source_reference && (
                    <div className="flex items-center gap-1">
                      <ShieldCheck className="w-3.5 h-3.5 text-[#6E8359]" />
                      Source: {qr.source_reference}
                    </div>
                  )}
                  {qr.timestamp_start != null && activeQuiz.source_video_url && (
                    <a
                      href={`${activeQuiz.source_video_url}&t=${qr.timestamp_start}s`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#EEF2EA] hover:bg-[#D6DFCC] text-[#556743] font-semibold border border-[#D6DFCC] transition"
                    >
                      Revisit Lecture at {qr.timestamp_label || `${qr.timestamp_start}s`}
                    </a>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  }

  // ===========================================================================
  // VIEW 2: ONLINE EXAMINATION INTERFACE
  // ===========================================================================
  if (isTakingQuiz && activeQuiz) {
    const questions = activeQuiz.questions || [];
    const currentQ = questions[activeQuestionIndex];
    const totalQ = questions.length;
    const answeredCount = Object.values(answers).filter(v => v && v.trim() !== '').length;
    const unansweredCount = totalQ - answeredCount;
    const progressPct = Math.round(((activeQuestionIndex + 1) / Math.max(1, totalQ)) * 100);
    const isMulti = currentQ?.question_type === 'multiple_correct';
    const selectedMulti = (answers[activeQuestionIndex] || '').split(' || ').filter(Boolean);

    return (
      <div className="space-y-5 max-w-6xl mx-auto pb-14">
        {/* Quiz Header */}
        <div className="figma-card p-4 sm:p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base sm:text-lg font-bold text-[#252821]">{activeQuiz.title}</h2>
              <div className="flex flex-wrap items-center gap-2 text-xs text-[#5C6155] mt-0.5">
                <span>{currentSubject?.name}</span>
                <span>•</span>
                <span className="capitalize font-medium text-[#556743]">{activeQuiz.difficulty}</span>
                <span>•</span>
                <span>Question {activeQuestionIndex + 1} of {totalQ}</span>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <div className={`px-3 py-1.5 rounded-xl border text-xs font-mono font-bold flex items-center gap-1.5 ${
                timeLeftSec <= 60 ? 'bg-[#FDF0EE] border-[#F7CFC9] text-[#E8412C]' : 'bg-[#F7F5EF] border-[#E6E3DA] text-[#252821]'
              }`}>
                <Clock className="w-3.5 h-3.5" /> {formatClock(timeLeftSec)}
              </div>

              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setShowSubmitModal(true);
                }}
                disabled={submitting}
                className="px-4 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50"
              >
                Submit Quiz
              </button>
            </div>
          </div>

          {/* Progress Bar */}
          <div className="space-y-1">
            <div className="flex justify-between text-[11px] font-medium text-[#5C6155]">
              <span>Question {activeQuestionIndex + 1} of {totalQ}</span>
              <span>Progress: {progressPct}% ({answeredCount} answered)</span>
            </div>
            <div className="w-full bg-[#F7F5EF] h-2 rounded-full overflow-hidden border border-[#E6E3DA]">
              <div
                className="bg-[#6E8359] h-full rounded-full transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </div>
        </div>

        {error && (
          <div className="p-4 rounded-2xl bg-[#FDF0EE] border border-[#F7CFC9] text-[#E8412C] text-xs flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{error}</span>
            </div>
            <button
              type="button"
              onClick={() => setError(null)}
              className="px-2.5 py-1 rounded-lg bg-white border border-[#F7CFC9] text-[11px] font-semibold hover:bg-[#FBE0DC]"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Main Exam Grid: Question Card + Navigation Palette */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Question Card (8 cols) */}
          {currentQ && (
            <div className="lg:col-span-8 figma-card p-6 sm:p-8 space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E6E3DA] pb-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold px-2.5 py-1 rounded-lg bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC]">
                    Q{activeQuestionIndex + 1}
                  </span>
                  <span className="text-[11px] font-semibold text-[#5C6155] uppercase tracking-wide">
                    {currentQ.question_type === 'multiple_correct'
                      ? 'Multiple Correct (Select All)'
                      : currentQ.question_type === 'true_false'
                      ? 'True / False'
                      : currentQ.question_type === 'assertion_reason'
                      ? 'Assertion & Reason'
                      : 'Single-Choice MCQ'}
                  </span>
                </div>

                <div className="flex items-center gap-2 text-[11px] font-semibold">
                  <span className="px-2 py-0.5 rounded bg-[#F7F5EF] text-[#5C6155] border border-[#E6E3DA] capitalize">
                    {currentQ.difficulty}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-[#EEF2EA] text-[#556743]">
                    1 Mark
                  </span>
                </div>
              </div>

              <div className="space-y-2">
                <p className="text-base sm:text-lg font-semibold text-[#252821] leading-relaxed whitespace-pre-line">
                  {currentQ.question_text}
                </p>
                {isMulti && (
                  <p className="text-xs text-[#556743] font-medium">
                    Select all options that apply.
                  </p>
                )}
              </div>

              {/* Options */}
              <div className="space-y-2.5">
                {currentQ.options.map((opt, oIdx) => {
                  const isSelected = isMulti
                    ? selectedMulti.includes(opt)
                    : answers[activeQuestionIndex] === opt;

                  return (
                    <button
                      key={oIdx}
                      type="button"
                      onClick={() => isMulti ? handleToggleMulti(activeQuestionIndex, opt) : handleSelectSingle(activeQuestionIndex, opt)}
                      className={`w-full text-left p-4 rounded-xl border transition flex items-start gap-3 text-xs sm:text-sm ${
                        isSelected
                          ? 'bg-[#EEF2EA] border-[#6E8359] text-[#252821] font-semibold ring-1 ring-[#6E8359]'
                          : 'bg-white border-[#E6E3DA] text-[#252821] hover:bg-[#FBFAF7] hover:border-[#9CAF88]'
                      }`}
                    >
                      <span className="mt-0.5 flex-shrink-0 text-[#556743]">
                        {isMulti ? (
                          isSelected ? <CheckSquare className="w-4 h-4" /> : <Square className="w-4 h-4 text-[#8A8F82]" />
                        ) : (
                          <span className={`w-5 h-5 rounded-full border flex items-center justify-center text-[11px] font-bold ${
                            isSelected ? 'bg-[#6E8359] border-[#6E8359] text-white' : 'border-[#8A8F82] text-[#5C6155]'
                          }`}>
                            {String.fromCharCode(65 + oIdx)}
                          </span>
                        )}
                      </span>
                      <span className="leading-relaxed">{opt}</span>
                    </button>
                  );
                })}
              </div>

              {/* Bottom Navigation Controls */}
              <div className="flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-[#E6E3DA]">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleToggleMark(activeQuestionIndex)}
                    className={`px-3 py-2 rounded-xl border text-xs font-semibold transition inline-flex items-center gap-1.5 ${
                      markedForReview[activeQuestionIndex]
                        ? 'bg-[#FDF0EE] border-[#E8412C] text-[#E8412C]'
                        : 'bg-white border-[#E6E3DA] text-[#5C6155] hover:text-[#252821]'
                    }`}
                  >
                    <Flag className="w-3.5 h-3.5" />
                    {markedForReview[activeQuestionIndex] ? 'Marked' : 'Mark for Review'}
                  </button>

                  <button
                    type="button"
                    onClick={() => handleClearResponse(activeQuestionIndex)}
                    disabled={!answers[activeQuestionIndex]}
                    className="px-3 py-2 rounded-xl border border-[#E6E3DA] bg-white text-[#5C6155] hover:text-[#252821] text-xs font-semibold transition disabled:opacity-40 inline-flex items-center gap-1.5"
                  >
                    <Eraser className="w-3.5 h-3.5" /> Clear
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setActiveQuestionIndex(prev => Math.max(0, prev - 1))}
                    disabled={activeQuestionIndex === 0}
                    className="px-4 py-2 rounded-xl border border-[#E6E3DA] bg-white hover:bg-[#F7F5EF] text-[#252821] text-xs font-semibold disabled:opacity-40 transition inline-flex items-center gap-1"
                  >
                    <ChevronLeft className="w-4 h-4" /> Previous
                  </button>

                  {activeQuestionIndex < totalQ - 1 ? (
                    <button
                      type="button"
                      onClick={() => setActiveQuestionIndex(prev => Math.min(totalQ - 1, prev + 1))}
                      className="px-4 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition inline-flex items-center gap-1"
                    >
                      Next <ChevronRight className="w-4 h-4" />
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setShowSubmitModal(true)}
                      className="px-5 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition"
                    >
                      Review & Submit
                    </button>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Question Navigation Palette (4 cols) */}
          <div className="lg:col-span-4 figma-card p-5 space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#5C6155] border-b border-[#E6E3DA] pb-2">
              Question Palette
            </h3>

            <div className="grid grid-cols-5 gap-2">
              {questions.map((_, idx) => {
                const isAns = Boolean(answers[idx] && answers[idx].trim() !== '');
                const isRev = Boolean(markedForReview[idx]);
                const isCur = idx === activeQuestionIndex;

                return (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => setActiveQuestionIndex(idx)}
                    className={`h-9 rounded-xl text-xs font-bold border transition ${
                      isCur ? 'ring-2 ring-[#252821] ' : ''
                    }${
                      isRev
                        ? 'bg-[#FDF0EE] border-[#E8412C] text-[#E8412C]'
                        : isAns
                        ? 'bg-[#6E8359] border-[#6E8359] text-white'
                        : 'bg-[#F7F5EF] border-[#E6E3DA] text-[#5C6155] hover:border-[#9CAF88]'
                    }`}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>

            <div className="space-y-1.5 pt-2 border-t border-[#E6E3DA] text-[11px] text-[#5C6155]">
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded bg-[#6E8359]" /> Answered ({answeredCount})
              </div>
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded bg-[#F7F5EF] border border-[#E6E3DA]" /> Unanswered ({unansweredCount})
              </div>
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded bg-[#FDF0EE] border border-[#E8412C]" /> Marked for Review ({Object.values(markedForReview).filter(Boolean).length})
              </div>
            </div>
          </div>
        </div>

        {/* Submit Confirmation Modal */}
        {showSubmitModal && (
          <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4">
            <div className="bg-white rounded-2xl border border-[#E6E3DA] shadow-xl max-w-md w-full p-6 space-y-4">
              <h3 className="text-base font-bold text-[#252821]">Submit Assessment?</h3>
              <p className="text-xs sm:text-sm text-[#5C6155] leading-relaxed">
                You have answered <strong className="text-[#252821]">{answeredCount}</strong> out of <strong className="text-[#252821]">{totalQ}</strong> questions.
                {unansweredCount > 0 && (
                  <span className="text-[#E8412C] font-medium"> {unansweredCount} question(s) remain unanswered.</span>
                )}{' '}
                Are you sure you want to submit?
              </p>

              {error && (
                <div className="p-3 rounded-xl bg-[#FDF0EE] border border-[#F7CFC9] text-[#E8412C] text-xs flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                  <span>{error}</span>
                </div>
              )}

              <div className="flex items-center justify-end gap-2.5 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    if (!submitting) {
                      setShowSubmitModal(false);
                    }
                  }}
                  disabled={submitting}
                  className="px-4 py-2 rounded-xl border border-[#E6E3DA] bg-white text-[#252821] text-xs font-semibold hover:bg-[#F7F5EF] disabled:opacity-50"
                >
                  Return to Quiz
                </button>
                <button
                  type="button"
                  onClick={handleSubmitQuiz}
                  disabled={submitting}
                  className="px-5 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50"
                >
                  {submitting ? 'Submitting your assessment...' : 'Confirm & Submit'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    );
  }

  // ===========================================================================
  // VIEW 3: QUIZ GENERATION & PAST QUIZZES HUB
  // ===========================================================================
  return (
    <div className="space-y-6 max-w-5xl mx-auto pb-14">
      <div className="border-b border-[#E6E3DA] pb-5">
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EEF2EA] text-[#556743] text-xs font-semibold uppercase tracking-wider mb-2 border border-[#D6DFCC]">
          <HelpCircle className="w-3.5 h-3.5" /> Grounded Assessment Engine
        </div>
        <h1 className="text-2xl sm:text-3xl font-bold text-[#252821] tracking-tight">
          Adaptive Quizzes & Mastery
        </h1>
        <p className="text-[#5C6155] text-xs sm:text-sm mt-1">
          Test your conceptual understanding, application, and reasoning with exam-style questions grounded in your uploaded notes.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-[#FDF0EE] border border-[#F7CFC9] text-[#E8412C] text-xs flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            <span>{error}</span>
          </div>
          <button
            onClick={() => setCurrentView('materials')}
            className="px-3 py-1.5 rounded-xl bg-white border border-[#F7CFC9] font-semibold text-xs hover:bg-[#FBE0DC]"
          >
            Upload Materials
          </button>
        </div>
      )}

      {/* Quiz Configuration Card */}
      <div className="figma-card p-6 space-y-5">
        {/* Subject Tabs */}
        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-[#5C6155] mb-2">
            1. Select Subject
          </label>
          <div className="flex items-center gap-2 overflow-x-auto pb-1">
            {subjects.map(s => (
              <button
                key={s.id}
                onClick={() => setSelectedSubjectId(s.id)}
                className={`px-4 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition ${
                  selectedSubjectId === s.id
                    ? 'bg-[#6E8359] text-white'
                    : 'bg-[#F7F5EF] text-[#5C6155] hover:text-[#252821] border border-[#E6E3DA]'
                }`}
              >
                {s.name}
              </button>
            ))}
          </div>
        </div>

        {/* Topic, Difficulty, Count, Format Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 pt-2 border-t border-[#E6E3DA]">
          {/* Topic Scope */}
          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold text-[#252821] mb-1.5">
              2. Unit or Topic Scope
            </label>
            <select
              value={scopeSelection}
              onChange={(e) => setScopeSelection(e.target.value)}
              className="w-full bg-[#FBFAF7] border border-[#E6E3DA] rounded-xl px-3 py-2 text-xs text-[#252821] font-medium focus:outline-none focus:border-[#6E8359]"
            >
              <option value="all">All Topics ({topics.length} available)</option>
              {Object.entries(groupedUnits).map(([uName, uTopics]) => (
                <optgroup key={uName} label={uName}>
                  <option value={`unit::${uName}`}>Entire {uName}</option>
                  {uTopics.map(t => (
                    <option key={t.id} value={`topic::${t.id}`}>
                      {t.name}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>

          {/* Difficulty */}
          <div>
            <label className="block text-xs font-semibold text-[#252821] mb-1.5">
              3. Difficulty Level
            </label>
            <select
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value as any)}
              className="w-full bg-[#FBFAF7] border border-[#E6E3DA] rounded-xl px-3 py-2 text-xs text-[#252821] font-medium focus:outline-none focus:border-[#6E8359]"
            >
              <option value="easy">Easy (Definitions & Concepts)</option>
              <option value="medium">Medium (Relationships & Application)</option>
              <option value="hard">Hard (Analysis & Scenarios)</option>
            </select>
          </div>

          {/* Question Count */}
          <div>
            <label className="block text-xs font-semibold text-[#252821] mb-1.5">
              4. Number of Questions
            </label>
            <select
              value={numQuestions}
              onChange={(e) => setNumQuestions(parseInt(e.target.value, 10))}
              className="w-full bg-[#FBFAF7] border border-[#E6E3DA] rounded-xl px-3 py-2 text-xs text-[#252821] font-medium focus:outline-none focus:border-[#6E8359]"
            >
              <option value={5}>5 Questions</option>
              <option value={10}>10 Questions</option>
              <option value={15}>15 Questions</option>
              <option value={20}>20 Questions</option>
            </select>
          </div>
        </div>

        {/* Question Format & Generate CTA */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-3 border-t border-[#E6E3DA]">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs font-semibold text-[#5C6155] mr-1">Format:</span>
            {([
              { id: 'mixed', label: 'Mixed Assessment' },
              { id: 'mcq', label: 'MCQ Only' },
              { id: 'true_false', label: 'True / False' },
              { id: 'multiple_correct', label: 'Multiple Correct' },
            ] as const).map(fmt => (
              <button
                key={fmt.id}
                type="button"
                onClick={() => setQuestionFormat(fmt.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  questionFormat === fmt.id
                    ? 'bg-[#EEF2EA] text-[#556743] border border-[#9CAF88]'
                    : 'bg-[#F7F5EF] text-[#5C6155] border border-transparent hover:text-[#252821]'
                }`}
              >
                {fmt.label}
              </button>
            ))}
          </div>

          <button
            onClick={handleGenerate}
            disabled={generating || !selectedSubjectId}
            className="px-6 py-2.5 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50 inline-flex items-center justify-center gap-2 whitespace-nowrap"
          >
            {generating ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            {generating ? 'Generating & Validating Quiz...' : 'Generate Adaptive Quiz'}
          </button>
        </div>
      </div>

      {/* Existing Quizzes List */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#5C6155]">
            {sourceFilter === 'youtube'
              ? 'Saved YouTube Studio Quizzes'
              : `Saved Quizzes for ${currentSubject?.name || 'Subject'}`}
          </h3>

          <div className="flex flex-wrap items-center gap-1.5">
            {([
              { id: 'all', label: 'All Sources' },
              { id: 'document', label: 'Uploaded Study Materials' },
              { id: 'youtube', label: 'YouTube Studio' }
            ] as const).map((src) => (
              <button
                key={src.id}
                type="button"
                onClick={() => setSourceFilter(src.id)}
                className={`px-3 py-1 rounded-full text-[11px] font-semibold border transition ${
                  sourceFilter === src.id
                    ? 'bg-[#6E8359] text-white border-[#6E8359]'
                    : 'bg-white text-[#5C6155] border-[#E6E3DA] hover:border-[#9CAF88]'
                }`}
              >
                {src.label}
              </button>
            ))}
          </div>
        </div>

        {quizzes.length === 0 ? (
          <div className="figma-card p-10 text-center space-y-2">
            <BookOpen className="w-8 h-8 mx-auto text-[#9CAF88]" />
            <p className="text-sm font-semibold text-[#252821]">No quizzes generated yet</p>
            <p className="text-xs text-[#5C6155]">
              Configure your topic, difficulty, and format above, then click Generate Adaptive Quiz.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {quizzes.map(qz => (
              <div key={qz.id} className="figma-card p-5 flex items-center justify-between gap-4">
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <h4 className="text-sm font-bold text-[#252821] truncate">{qz.title}</h4>
                    {qz.source_type === 'youtube' && (
                      <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC] flex-shrink-0">
                        YouTube
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2 text-xs text-[#5C6155]">
                    <span className="capitalize font-medium text-[#556743]">{qz.difficulty}</span>
                    <span>•</span>
                    <span>{qz.total_questions} Questions</span>
                    <span>•</span>
                    <span>{qz.time_limit_minutes} min</span>
                  </div>
                </div>
                <button
                  onClick={() => startQuiz(qz)}
                  className="px-4 py-2 rounded-xl bg-[#EEF2EA] hover:bg-[#D6DFCC] text-[#556743] text-xs font-semibold border border-[#D6DFCC] transition inline-flex items-center gap-1.5 flex-shrink-0"
                >
                  <Play className="w-3.5 h-3.5 fill-current" /> Start
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
