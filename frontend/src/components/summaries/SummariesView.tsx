import React, { useState, useEffect, useMemo } from 'react';
import {
  BookOpen,
  Sparkles,
  RefreshCw,
  Copy,
  Check,
  ShieldCheck,
  AlertCircle,
  Hash,
  FolderOpen,
  CheckCircle2,
  Award,
  ArrowRight,
  HelpCircle,
  Zap,
  Bookmark,
  Layers,
  Table,
  ListOrdered
} from 'lucide-react';
import { api } from '../../services/api';
import { QuestionBankItem, Summary, Topic } from '../../types';
import { useApp } from '../../context/AppContext';
import { AcademicMarkdown } from '../common/AcademicMarkdown';

export const SummariesView: React.FC = () => {
  const { subjects, selectedSubjectId, setSelectedSubjectId, setCurrentView } = useApp();
  const [topics, setTopics] = useState<Topic[]>([]);
  const [selectedTopicId, setSelectedTopicId] = useState<number | null>(null);
  const [summaries, setSummaries] = useState<Summary[]>([]);
  const [activeSummary, setActiveSummary] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [generationStage, setGenerationStage] = useState<string>('');
  const [copied, setCopied] = useState(false);
  const [activeSectionId, setActiveSectionId] = useState<string>('sec-1');
  const [selectedSourceIdx, setSelectedSourceIdx] = useState<number | null>(null);
  const [questionTab, setQuestionTab] = useState<'all' | '2m' | '3_5m' | '10m'>('all');
  const [panelMode, setPanelMode] = useState<'notes' | 'question_bank'>('notes');
  const [qbItems, setQbItems] = useState<QuestionBankItem[]>([]);
  const [qbLoading, setQbLoading] = useState(false);
  const [qbMarkFilter, setQbMarkFilter] = useState<string>('all');
  const [qbTopicFilter, setQbTopicFilter] = useState<number | 'all'>('all');
  const [qbNotice, setQbNotice] = useState<string | null>(null);

  // Auto-select the first subject if none is selected yet (or if selection is stale)
  useEffect(() => {
    if (subjects.length > 0 && (!selectedSubjectId || !subjects.some((s) => s.id === selectedSubjectId))) {
      setSelectedSubjectId(subjects[0].id);
    }
  }, [subjects, selectedSubjectId, setSelectedSubjectId]);

  // Load topics and existing summaries for the selected subject
  useEffect(() => {
    if (!selectedSubjectId) return;
    setLoading(true);
    setError(null);

    Promise.allSettled([
      api.listTopics(selectedSubjectId),
      api.listSummaries(selectedSubjectId)
    ])
      .then(([topicsResult, summariesResult]) => {
        const topicList = topicsResult.status === 'fulfilled' ? (topicsResult.value || []) : [];
        const sumList = summariesResult.status === 'fulfilled' ? (summariesResult.value || []) : [];

        setTopics(topicList);
        setSummaries(sumList);

        if (topicsResult.status === 'rejected') {
          console.error('Failed to load topics:', topicsResult.reason);
          setError('Failed to load syllabus topics. Please try refreshing.');
        } else if (summariesResult.status === 'rejected') {
          console.warn('Failed to load existing notes:', summariesResult.reason);
        }

        if (topicList.length > 0) {
          const firstTopic = topicList[0];
          setSelectedTopicId(firstTopic.id);
          // Prefer best structured summary available (exam_notes or detailed)
          const match = sumList.find(s => s.topic_id === firstTopic.id && s.mode === 'exam_notes')
            || sumList.find(s => s.topic_id === firstTopic.id && s.mode === 'detailed')
            || sumList.find(s => s.topic_id === firstTopic.id);
          setActiveSummary(match || null);
        } else {
          setSelectedTopicId(null);
          setActiveSummary(null);
        }
      })
      .catch(err => {
        console.error('Failed to load topic notes:', err);
        setError('Failed to load syllabus topics and existing notes.');
      })
      .finally(() => setLoading(false));
  }, [selectedSubjectId]);

  // Synchronize active summary when selectedTopicId changes
  useEffect(() => {
    if (!selectedTopicId) {
      setActiveSummary(null);
      return;
    }
    const match = summaries.find(s => s.topic_id === selectedTopicId && s.mode === 'exam_notes')
      || summaries.find(s => s.topic_id === selectedTopicId && s.mode === 'detailed')
      || summaries.find(s => s.topic_id === selectedTopicId);
    setActiveSummary(match || null);
    setSelectedSourceIdx(null);
  }, [selectedTopicId, summaries]);

  const loadQuestionBank = async () => {
    if (!selectedSubjectId) return;
    setQbLoading(true);
    try {
      const list = await api.listQuestionBank({
        subject_id: selectedSubjectId,
        topic_id: qbTopicFilter === 'all' ? undefined : qbTopicFilter,
        mark_allocation: qbMarkFilter === 'all' ? undefined : qbMarkFilter,
      });
      setQbItems(list || []);
    } catch (err) {
      console.error('Failed to load Question Bank:', err);
    } finally {
      setQbLoading(false);
    }
  };

  useEffect(() => {
    if (panelMode === 'question_bank' && selectedSubjectId) {
      loadQuestionBank();
    }
  }, [panelMode, selectedSubjectId, qbTopicFilter, qbMarkFilter]);

  const handleSendToFlashcard = async (questionId: number) => {
    setQbNotice(null);
    try {
      await api.createFlashcardFromQuestion(questionId);
      setQbNotice('Added to Flashcards (existing SM-2 deck preserved).');
    } catch (err: any) {
      setError(err?.message || 'Could not create flashcard from this question.');
    }
  };

  const handlePracticeQuizFromBank = async () => {
    if (!selectedSubjectId) return;
    setQbNotice(null);
    setError(null);
    try {
      const quiz = await api.createQuizFromQuestions({
        subject_id: selectedSubjectId,
        topic_id: qbTopicFilter === 'all' ? undefined : qbTopicFilter,
        mark_allocation: qbMarkFilter === 'all' ? undefined : qbMarkFilter,
        num_questions: 5,
      });
      if (quiz?.id) {
        sessionStorage.setItem('edufusion_start_quiz_id', String(quiz.id));
        setCurrentView('quizzes');
      }
    } catch (err: any) {
      setError(err?.message || 'Unable to build quiz from Question Bank items.');
    }
  };

  // Unified Synthesis / Regeneration
  const handleGenerate = async (forceRegenerate: boolean = false) => {
    if (!selectedSubjectId || !selectedTopicId) return;
    setGenerating(true);
    setGenerationStage('Analyzing syllabus topic & source notes...');
    setError(null);

    const t1 = setTimeout(() => setGenerationStage('Extracting examinable concepts & principles...'), 1500);
    const t2 = setTimeout(() => setGenerationStage('Drafting structured university notes & Q&As...'), 4000);
    const t3 = setTimeout(() => setGenerationStage('Polishing academic explanations...'), 7000);

    try {
      const res = await api.generateSummary({
        subject_id: selectedSubjectId,
        topic_id: selectedTopicId,
        mode: 'exam_notes',
        regenerate: forceRegenerate
      });

      const updatedList = await api.listSummaries(selectedSubjectId);
      setSummaries(updatedList || []);

      const match = (updatedList || []).find(s => s.topic_id === selectedTopicId && s.mode === 'exam_notes')
        || (updatedList || []).find(s => s.topic_id === selectedTopicId && s.mode === 'detailed')
        || res;
      setActiveSummary(match);
    } catch (err: any) {
      console.error('Failed to generate summary:', err);
      const msg = err.response?.data?.detail || err.message || 'AI generation is temporarily unavailable. Please try again.';
      setError(msg);
    } finally {
      clearTimeout(t1);
      clearTimeout(t2);
      clearTimeout(t3);
      setGenerating(false);
      setGenerationStage('');
    }
  };

  const copyToClipboard = () => {
    if (!activeSummary) return;
    navigator.clipboard.writeText(activeSummary.content_markdown);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const currentSubject = subjects.find(s => s.id === selectedSubjectId);
  const activeTopic = topics.find(t => t.id === selectedTopicId);

  // Clean conversational prefixes from topic names
  const cleanTopicName = (name: string = '') => {
    return name
      .replace(/^(?:so,\s*we\s*can\s*define|we\s*can\s*define|definition\s*of|introduction\s*to)\s*/i, '')
      .replace(/[:\-–—\s]+$/, '')
      .trim();
  };

  // Group topics by unit_name
  const groupedUnits = topics.reduce((acc: { [key: string]: Topic[] }, t) => {
    const uName = t.unit_name || 'Unit 1: Core Syllabus';
    if (!acc[uName]) acc[uName] = [];
    acc[uName].push(t);
    return acc;
  }, {});

  const structuredData = activeSummary?.structured_data;

  // Filter detailed markdown notes to avoid repeating sections already covered in Overview, Questions, or Exam Tips
  const nonDuplicateMarkdownSections = useMemo(() => {
    if (!activeSummary?.content_markdown) return [];
    const rawSections = activeSummary.content_markdown.split(/(?=\n##\s+)/g);
    const filtered: Array<{ title: string; body: string }> = [];

    rawSections.forEach((sec) => {
      const trimmed = sec.trim();
      if (!trimmed) return;
      const lines = trimmed.split('\n');
      const firstLine = lines[0] || '';
      if (!firstLine.startsWith('## ')) return;
      const title = firstLine.replace('## ', '').trim();
      const lower = title.toLowerCase();

      // Skip sections that duplicate Overview, Questions, Exam Focus, or Recall
      if (
        lower.includes('overview') ||
        lower.includes('question') ||
        lower.includes('model answer') ||
        lower.includes('exam focus') ||
        lower.includes('high-yield') ||
        lower.includes('recall') ||
        lower.includes('memory trigger') ||
        lower.includes('tips')
      ) {
        return;
      }

      const body = lines.slice(1).join('\n').trim();
      if (body) {
        filtered.push({ title, body });
      }
    });

    return filtered;
  }, [activeSummary?.content_markdown]);

  // Word count calculation
  const wordCount = useMemo(() => {
    if (!activeSummary?.content_markdown) return 0;
    return activeSummary.content_markdown.trim().split(/\s+/).filter(Boolean).length;
  }, [activeSummary?.content_markdown]);

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-16">
      {/* Top Banner / Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-5">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EEF2EA] text-[#556743] text-xs font-heading font-bold uppercase tracking-wider mb-2 border border-[#D6DFCC]">
            <BookOpen className="w-3.5 h-3.5" /> University Digital Study Notebook
          </div>
          <h1 className="text-2xl sm:text-3xl font-heading font-extrabold text-[#252821] tracking-tight">
            Academic Topic Summaries & Study Notes
          </h1>
          <p className="font-body font-normal text-slate-500 text-xs sm:text-sm mt-1 leading-relaxed">
            Clean, structured, university-exam-oriented study notes synthesized directly from your course syllabus.
          </p>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-2 self-start sm:self-center">
          {activeSummary && (
            <button
              onClick={() => handleGenerate(true)}
              disabled={generating}
              className="px-4 py-2 rounded-2xl border border-[#D6DFCC] bg-[#F5F7F2] hover:bg-[#EEF2EA] text-[#556743] text-xs font-heading font-bold transition disabled:opacity-50 flex items-center gap-1.5"
              title="Force regenerate fresh notes using AI"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${generating ? 'animate-spin' : ''}`} />
              Regenerate
            </button>
          )}
          <button
            onClick={() => handleGenerate(false)}
            disabled={generating || !selectedTopicId}
            className="px-5 py-2.5 rounded-2xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-heading font-bold shadow-xs transition disabled:opacity-50 flex items-center gap-2"
          >
            {generating ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            {generating ? (generationStage || 'Synthesizing Notes...') : activeSummary ? 'Refresh Notes' : 'Synthesize Study Notes'}
          </button>
        </div>
      </div>

      {/* Subject Navigation Strip */}
      <div className="figma-card p-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 overflow-x-auto">
          <span className="text-xs font-heading font-bold text-slate-400 uppercase tracking-wider pl-2 pr-1 hidden sm:inline">
            Subject:
          </span>
          <div className="flex items-center gap-1.5 overflow-x-auto">
            {subjects.map((s) => (
              <button
                key={s.id}
                onClick={() => {
                  setSelectedSubjectId(s.id);
                  setQbTopicFilter('all');
                }}
                className={`px-4 py-1.5 rounded-xl text-xs font-heading font-semibold whitespace-nowrap transition ${
                  selectedSubjectId === s.id
                    ? 'bg-figma-sidebar text-white shadow-xs font-bold'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {s.name}
              </button>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl text-xs">
          <button
            type="button"
            onClick={() => setPanelMode('notes')}
            className={`px-3 py-1 rounded-lg font-heading font-bold transition ${
              panelMode === 'notes' ? 'bg-white text-[#556743] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            Study Notes ({summaries.length})
          </button>
          <button
            type="button"
            onClick={() => setPanelMode('question_bank')}
            className={`px-3 py-1 rounded-lg font-heading font-bold transition ${
              panelMode === 'question_bank' ? 'bg-white text-[#556743] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            Question Bank
          </button>
        </div>
      </div>

      {panelMode === 'question_bank' && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3">
            <div>
              <h2 className="text-base font-heading font-bold text-[#252821]">
                Independent Question Bank
              </h2>
              <p className="text-xs text-slate-500">
                Reusable questions extracted from Smart Summaries and study materials with explicit source provenance.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={qbTopicFilter === 'all' ? 'all' : String(qbTopicFilter)}
                onChange={(e) => setQbTopicFilter(e.target.value === 'all' ? 'all' : Number(e.target.value))}
                className="px-3 py-1.5 rounded-xl bg-[#F7F6F2] border border-[#E6E5DF] text-xs font-medium text-[#252923]"
                aria-label="Filter Question Bank by Topic"
              >
                <option value="all">All Topics</option>
                {topics.map((t) => (
                  <option key={t.id} value={t.id}>{cleanTopicName(t.name)}</option>
                ))}
              </select>
              <select
                value={qbMarkFilter}
                onChange={(e) => setQbMarkFilter(e.target.value)}
                className="px-3 py-1.5 rounded-xl bg-[#F7F6F2] border border-[#E6E5DF] text-xs font-medium text-[#252923]"
                aria-label="Filter Question Bank by Marks"
              >
                <option value="all">All Marks</option>
                <option value="2 Marks">2 Marks</option>
                <option value="3-5 Marks">3-5 Marks</option>
                <option value="10+ Marks">10+ Marks</option>
              </select>
              <button
                type="button"
                onClick={handlePracticeQuizFromBank}
                disabled={qbItems.length === 0}
                className="px-3.5 py-1.5 rounded-xl bg-[#7D8F68] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50"
              >
                Practice as Quiz
              </button>
            </div>
          </div>

          {qbNotice && (
            <div className="p-3 rounded-xl bg-[#EEF1E8] border border-[#D6DFCC] text-[#4E633D] text-xs font-medium">
              {qbNotice}
            </div>
          )}

          {qbLoading ? (
            <p className="text-xs text-slate-500 py-6 text-center">Loading Question Bank...</p>
          ) : qbItems.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">
              No saved Question Bank items match these filters yet. Synthesize a Smart Summary to populate questions automatically.
            </div>
          ) : (
            <div className="space-y-3">
              {qbItems.map((q) => (
                <div key={q.id} className="p-4 rounded-xl border border-[#E6E5DF] bg-[#F7F6F2]/50 space-y-2">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <p className="text-xs sm:text-sm font-semibold text-[#252923] flex-1">
                      {q.question_text}
                    </p>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {q.mark_allocation && (
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#EEF1E8] text-[#4E633D] border border-[#D6DFCC]">
                          {q.mark_allocation}
                        </span>
                      )}
                      <span
                        className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${
                          q.source_classification === 'SOURCE_VERIFIED'
                            ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                            : q.source_classification === 'AI_ENRICHED'
                              ? 'bg-amber-50 text-amber-800 border-amber-200'
                              : 'bg-slate-100 text-slate-600 border-slate-300'
                        }`}
                        title={`Question: ${q.question_source_classification} | Answer: ${q.answer_source_classification}`}
                      >
                        {q.source_classification === 'SOURCE_VERIFIED'
                          ? 'SOURCE_VERIFIED'
                          : q.source_classification === 'AI_ENRICHED'
                            ? 'AI_ENRICHED'
                            : 'UNKNOWN'}
                      </span>
                    </div>
                  </div>
                  {q.correct_answer && (
                    <div className="text-xs text-slate-700 bg-white p-3 rounded-lg border border-slate-200/80">
                      <AcademicMarkdown content={q.correct_answer} />
                    </div>
                  )}
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px] text-slate-500">
                    <span>
                      Q: {q.question_source_classification} · Ans: {q.answer_source_classification}
                      {q.source_reference ? ` · ${q.source_reference}` : ''}
                    </span>
                    <button
                      type="button"
                      onClick={() => handleSendToFlashcard(q.id)}
                      className="px-2.5 py-1 rounded-lg bg-white border border-[#D6DFCC] hover:bg-[#EEF1E8] text-[#4E633D] font-semibold transition"
                    >
                      Add to Flashcards
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {error && (
        <div className="p-4 rounded-2xl bg-[#FDF0EE] border border-[#F7CFC9] text-[#E8412C] text-xs flex items-center justify-between shadow-2xs">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-[#E8412C] flex-shrink-0" />
            <span>{error}</span>
          </div>
          <button
            onClick={() => setCurrentView('materials')}
            className="px-3 py-1.5 rounded-xl bg-[#FBE0DC] hover:bg-rose-200 text-rose-900 font-bold transition text-xs"
          >
            Upload Material
          </button>
        </div>
      )}

      {/* Multi-Stage Loading Progression Banner */}
      {generating && (
        <div className="p-4 rounded-2xl bg-[#EEF2EA] border border-[#D6DFCC] text-[#556743] text-xs font-bold flex items-center justify-between shadow-xs animate-pulse">
          <div className="flex items-center gap-2.5">
            <RefreshCw className="w-4 h-4 animate-spin text-[#556743]" />
            <span className="tracking-wide text-sm">{generationStage || 'Synthesizing University Notes...'}</span>
          </div>
          <span className="text-[10px] font-mono uppercase bg-white/90 px-3 py-1 rounded-full text-[#556743] border border-[#D6DFCC] font-bold">
            Summary Engine
          </span>
        </div>
      )}

      {/* MAIN 3-COLUMN ENTERPRISE KNOWLEDGE PLATFORM */}
      {panelMode === 'notes' && (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* COLUMN 1 (3 cols): Syllabus Topic Tree & Document Outline */}
        <div className="lg:col-span-3 space-y-4 lg:sticky lg:top-4">
          {/* Saved Summaries Quick Reopen */}
          {summaries.length > 0 && (
            <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs space-y-2">
              <div className="flex items-center justify-between pb-1.5 border-b border-slate-100">
                <span className="text-xs font-heading font-bold uppercase tracking-wider text-slate-500">
                  Saved Summaries
                </span>
                <span className="text-[10px] text-slate-400 font-medium">{summaries.length}</span>
              </div>
              <div className="space-y-1 max-h-40 overflow-y-auto pr-1">
                {summaries.map((sm) => (
                  <button
                    key={sm.id}
                    type="button"
                    onClick={() => {
                      if (sm.topic_id) setSelectedTopicId(sm.topic_id);
                      setActiveSummary(sm);
                    }}
                    className={`w-full text-left px-2.5 py-1.5 rounded-lg text-[11px] transition flex items-center justify-between gap-1.5 ${
                      activeSummary?.id === sm.id
                        ? 'bg-[#EEF1E8] text-[#4E633D] font-semibold border border-[#D6DFCC]'
                        : 'text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    <span className="truncate">{sm.title}</span>
                    <span
                      className={`text-[9px] uppercase px-1.5 py-0.5 rounded border flex-shrink-0 ${
                        sm.source_classification === 'SOURCE_VERIFIED'
                          ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                          : sm.source_classification === 'AI_ENRICHED'
                            ? 'bg-amber-50 border-amber-200 text-amber-700'
                            : 'bg-slate-100 border-slate-200 text-slate-500'
                      }`}
                    >
                      {sm.source_classification === 'SOURCE_VERIFIED'
                        ? 'Verified'
                        : sm.source_classification === 'AI_ENRICHED'
                          ? 'AI Enriched'
                          : 'Unknown'}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
          {/* Syllabus Topics Explorer */}
          <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <span className="text-xs font-heading font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <FolderOpen className="w-3.5 h-3.5 text-[#556743]" /> Syllabus Topics
              </span>
              <span className="text-[10px] text-slate-400 font-medium">
                {topics.length} Topics
              </span>
            </div>

            <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
              {Object.keys(groupedUnits).length === 0 ? (
                <p className="text-xs text-slate-400 italic">No syllabus topics extracted yet.</p>
              ) : (
                Object.entries(groupedUnits).map(([uName, uTopics]) => (
                  <div key={uName} className="space-y-1">
                    <span className="text-[10px] font-heading font-bold uppercase tracking-wider text-[#556743] bg-[#EEF2EA] px-2.5 py-1 rounded-lg block truncate border border-[#D6DFCC]/60">
                      {uName}
                    </span>
                    <div className="space-y-0.5 pl-1.5">
                      {uTopics.map((t) => (
                        <button
                          key={t.id}
                          onClick={() => setSelectedTopicId(t.id)}
                          className={`w-full text-left px-3 py-2 rounded-xl text-xs transition flex items-center justify-between gap-1.5 ${
                            selectedTopicId === t.id
                              ? 'bg-figma-sidebar text-white font-heading font-bold shadow-xs'
                              : 'font-body font-medium text-slate-700 hover:bg-slate-50'
                          }`}
                        >
                          <span className="truncate">{cleanTopicName(t.name)}</span>
                          {summaries.some(s => s.topic_id === t.id) && (
                            <CheckCircle2 className={`w-3.5 h-3.5 flex-shrink-0 ${selectedTopicId === t.id ? 'text-white' : 'text-emerald-600'}`} />
                          )}
                        </button>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Quick Academic Navigation Outline */}
          {activeSummary && (
            <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <span className="text-xs font-heading font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                  <Hash className="w-3.5 h-3.5 text-slate-400" /> Academic Outline
                </span>
                <span className="text-[10px] text-[#556743] bg-[#EEF2EA] px-2 py-0.5 rounded-full font-bold">
                  5 Sections
                </span>
              </div>

              <nav className="space-y-1">
                {[
                  { id: 'sec-1', label: '1. Topic Overview & Scope' },
                  { id: 'sec-2', label: '2. Key Concepts & Principles' },
                  { id: 'sec-3', label: '3. Detailed Academic Notes' },
                  { id: 'sec-4', label: '4. University Exam Q&As' },
                  { id: 'sec-5', label: '5. Exam Focus & Revision' },
                ].map((item) => (
                  <button
                    key={item.id}
                    onClick={() => {
                      setActiveSectionId(item.id);
                      document.getElementById(item.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                    }}
                    className={`w-full text-left px-3 py-2 rounded-xl text-xs transition flex items-center gap-2 ${
                      activeSectionId === item.id
                        ? 'bg-[#EEF2EA] text-[#556743] font-heading font-bold'
                        : 'font-body font-medium text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-[#556743]/70" />
                    <span className="truncate">{item.label}</span>
                  </button>
                ))}
              </nav>
            </div>
          )}
        </div>

        {/* COLUMN 2 (6 cols): Main Unified Academic Study Notes Reader */}
        <div className="lg:col-span-6 space-y-6">
          {activeSummary ? (
            <div className="bg-white border border-slate-200 rounded-3xl p-6 sm:p-8 shadow-xs space-y-8">
              {/* SECTION A: SUMMARY HEADER */}
              <div className="border-b border-slate-100 pb-6">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                  <div className="flex items-center gap-2">
                    <span className="px-3 py-1 rounded-full text-xs font-heading font-bold bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC]">
                      University Study Notes
                    </span>
                    <span className="text-xs text-slate-400 font-medium">
                      • {wordCount} words
                    </span>
                  </div>

                  <button
                    onClick={copyToClipboard}
                    className="px-3 py-1.5 rounded-xl border border-slate-200 text-slate-600 hover:text-figma-sidebar hover:bg-[#EEF2EA] transition flex items-center gap-1.5 text-xs font-semibold"
                    title="Copy full study notes to clipboard"
                  >
                    {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                    <span>{copied ? 'Copied!' : 'Copy Notes'}</span>
                  </button>
                </div>

                <h2 className="text-2xl sm:text-3xl font-heading font-extrabold text-[#252821] tracking-tight">
                  {cleanTopicName(activeTopic?.name || activeSummary.title)}
                </h2>

                <div className="flex items-center gap-2 mt-2">
                  <span className="text-xs font-heading font-bold text-figma-sidebar">
                    {currentSubject?.name}
                  </span>
                  <span className="text-slate-300">•</span>
                  <span className="text-xs text-slate-600 font-body font-semibold">
                    {activeTopic?.unit_name || 'Unit 1'}
                  </span>
                  {structuredData?.profile?.topic_type && (
                    <>
                      <span className="text-slate-300">•</span>
                      <span className="text-[11px] font-mono font-bold text-[#556743] bg-[#EEF2EA] px-2 py-0.5 rounded-md border border-[#E6E3DA] uppercase">
                        {structuredData.profile.topic_type}
                      </span>
                    </>
                  )}
                </div>

                {/* Grounding Status Badges */}
                <div className="flex flex-wrap gap-2 mt-4">
                  <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-body font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                    <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" /> Grounded in Uploaded Material
                  </span>
                  <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-body font-semibold bg-[#F5F7F2] text-[#3E4B31] border border-[#D6DFCC]">
                    <Zap className="w-3.5 h-3.5 text-indigo-600" />
                    {structuredData?._generation_meta?.provider === 'google_gemini'
                      ? `Google Gemini (${structuredData._generation_meta.model || 'gemini-2.5-flash'})`
                      : 'Deterministic Extractor (Offline Fallback)'}
                  </span>
                </div>
              </div>

              {/* SECTION B: 1. TOPIC OVERVIEW & ACADEMIC SCOPE */}
              <div id="sec-1" className="scroll-mt-6 p-6 rounded-2xl bg-[#F5F7F2] border border-[#D6DFCC]/80 space-y-3 shadow-2xs">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E6E3DA]/80 pb-2">
                  <span className="text-xs sm:text-[13px] font-heading font-extrabold uppercase tracking-tight text-[#556743] flex items-center gap-2">
                    <Sparkles className="w-4 h-4 text-[#556743]" /> 1. Topic Overview & Academic Scope
                  </span>
                  {structuredData?.profile?.expected_exam_depth && (
                    <span className="text-[10px] font-semibold text-slate-600 bg-white px-2.5 py-0.5 rounded-full border border-slate-200">
                      Scope: {structuredData.profile.expected_exam_depth}
                    </span>
                  )}
                </div>

                <div className="font-body text-xs sm:text-sm text-slate-800 leading-[1.75]">
                  <AcademicMarkdown
                    content={
                      structuredData?.overview ||
                      (activeSummary.content_markdown ? activeSummary.content_markdown.split('\n\n')[1] || activeSummary.content_markdown.slice(0, 400) : "Comprehensive academic study notes synthesized specifically for this syllabus topic.")
                    }
                  />
                </div>
              </div>

              {/* SECTION C: 2. KEY CONCEPTS & CORE PRINCIPLES */}
              <div id="sec-2" className="scroll-mt-6 space-y-4">
                <div className="flex items-center gap-2 pb-2 border-b border-slate-100">
                  <div className="w-1.5 h-4 rounded-full bg-[#556743]" />
                  <h3 className="text-sm sm:text-base font-heading font-extrabold uppercase tracking-tight text-slate-900 flex items-center gap-2">
                    <Bookmark className="w-4 h-4 text-[#556743]" /> 2. Key Concepts & Core Principles
                  </h3>
                </div>

                {structuredData?.key_concepts && structuredData.key_concepts.length > 0 ? (
                  <div className="grid grid-cols-1 gap-3.5">
                    {structuredData.key_concepts.map((kc: any, ki: number) => (
                      <div key={ki} className="p-4 sm:p-5 rounded-2xl bg-white border border-slate-200/90 shadow-2xs space-y-2 hover:border-[#D6DFCC] transition">
                        <h4 className="text-xs sm:text-sm font-heading font-bold text-[#556743] flex items-center gap-2">
                          <span className="w-2 h-2 rounded-full bg-[#556743]" />
                          {kc.title}
                        </h4>
                        <div className="font-body text-xs sm:text-sm text-slate-700 leading-[1.7]">
                          <AcademicMarkdown content={kc.explanation} />
                        </div>
                        {kc.points && kc.points.length > 0 && (
                          <ul className="space-y-1.5 pl-3 pt-1 text-xs sm:text-sm font-body text-slate-600 leading-[1.65]">
                            {kc.points.map((pt: string, pi: number) => (
                              <li key={pi} className="flex items-start gap-2">
                                <span className="text-[#556743] font-bold mt-0.5">•</span>
                                <span className="flex-1"><AcademicMarkdown content={pt} /></span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-600">
                    Key concepts are organized within the detailed academic notes below.
                  </div>
                )}
              </div>

              {/* SECTION D: 3. DETAILED ACADEMIC NOTES */}
              <div id="sec-3" className="scroll-mt-6 space-y-5">
                <div className="flex items-center gap-2 pb-2 border-b border-slate-100">
                  <div className="w-1.5 h-4 rounded-full bg-[#556743]" />
                  <h3 className="text-sm sm:text-base font-heading font-extrabold uppercase tracking-tight text-slate-900 flex items-center gap-2">
                    <Layers className="w-4 h-4 text-[#556743]" /> 3. Detailed Academic Notes
                  </h3>
                </div>

                {/* (a) Historical Domain: Chronological Timeline */}
                {structuredData?.timeline && structuredData.timeline.length > 0 && (
                  <div className="p-5 rounded-2xl bg-slate-50/80 border border-slate-200 space-y-3">
                    <span className="text-xs font-heading font-bold uppercase tracking-wider text-slate-700 block">
                      Chronological Milestones & Historical Timeline
                    </span>
                    <div className="space-y-2">
                      {structuredData.timeline.map((d: any, di: number) => (
                        <div key={di} className="flex items-start gap-3 p-3 rounded-xl bg-white border border-slate-200 text-xs">
                          <span className="px-2.5 py-1 rounded-md bg-[#EEF2EA] text-[#556743] font-mono font-bold text-xs flex-shrink-0">
                            {d.year}
                          </span>
                          <div className="space-y-1">
                            <p className="font-heading font-bold text-xs sm:text-sm text-slate-800">{d.event}</p>
                            {d.significance && (
                              <p className="text-xs font-body text-slate-500 italic leading-relaxed">
                                Significance: {d.significance}
                              </p>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* (b) Causes and Consequences Comparison */}
                {(structuredData?.causes?.length > 0 || structuredData?.effects?.length > 0) && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    {structuredData.causes && structuredData.causes.length > 0 && (
                      <div className="p-4 rounded-2xl bg-amber-50/50 border border-amber-200/80 space-y-2.5">
                        <span className="text-xs font-heading font-bold uppercase tracking-wider text-amber-950 block">
                          Key Causes & Drivers
                        </span>
                        <ul className="space-y-1.5 text-xs sm:text-sm font-body text-slate-700 leading-relaxed">
                          {structuredData.causes.map((c: string, ci: number) => (
                            <li key={ci} className="flex items-start gap-2">
                              <span className="text-amber-600 font-bold mt-0.5">•</span>
                              <span className="flex-1">{c}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {structuredData.effects && structuredData.effects.length > 0 && (
                      <div className="p-4 rounded-2xl bg-[#FDF0EE]/50 border border-[#F7CFC9]/80 space-y-2.5">
                        <span className="text-xs font-heading font-bold uppercase tracking-wider text-rose-950 block">
                          Consequences & Systemic Impact
                        </span>
                        <ul className="space-y-1.5 text-xs sm:text-sm font-body text-slate-700 leading-relaxed">
                          {structuredData.effects.map((e: string, ei: number) => (
                            <li key={ei} className="flex items-start gap-2">
                              <span className="text-[#E8412C] font-bold mt-0.5">•</span>
                              <span className="flex-1">{e}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}

                {/* (c) Algorithm Complexity & Specifications */}
                {structuredData?.algorithms && structuredData.algorithms.length > 0 && (
                  <div className="p-5 rounded-2xl bg-[#F5F7F2]/50 border border-[#D6DFCC]/80 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-heading font-bold uppercase tracking-wider text-[#252821]">
                        {structuredData.algorithms[0].name || "Algorithm Specifications"}
                      </span>
                      <span className="text-xs font-mono font-bold bg-white px-2.5 py-0.5 rounded-lg text-[#556743] border border-[#D6DFCC]">
                        {structuredData.algorithms[0].data_structure || "Data Structure"}
                      </span>
                    </div>
                    <p className="text-xs sm:text-sm font-body text-slate-700 leading-relaxed">
                      {structuredData.algorithms[0].strategy}
                    </p>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-1">
                      <div className="p-2.5 rounded-xl bg-white border border-[#E6E3DA] text-center">
                        <span className="text-[10px] text-slate-400 block font-medium">Time Complexity</span>
                        <span className="font-mono text-xs font-bold text-[#556743]">{structuredData.algorithms[0].time_complexity || "O(b^d)"}</span>
                      </div>
                      <div className="p-2.5 rounded-xl bg-white border border-[#E6E3DA] text-center">
                        <span className="text-[10px] text-slate-400 block font-medium">Space Complexity</span>
                        <span className="font-mono text-xs font-bold text-[#556743]">{structuredData.algorithms[0].space_complexity || "O(b*d)"}</span>
                      </div>
                      <div className="p-2.5 rounded-xl bg-white border border-[#E6E3DA] text-center">
                        <span className="text-[10px] text-slate-400 block font-medium">Completeness</span>
                        <span className="text-xs font-heading font-bold text-slate-800">{structuredData.algorithms[0].completeness || "Yes"}</span>
                      </div>
                      <div className="p-2.5 rounded-xl bg-white border border-[#E6E3DA] text-center">
                        <span className="text-[10px] text-slate-400 block font-medium">Optimality</span>
                        <span className="text-xs font-heading font-bold text-slate-800">{structuredData.algorithms[0].optimality || "Yes"}</span>
                      </div>
                    </div>
                  </div>
                )}

                {/* (d) Execution Steps / Processes */}
                {structuredData?.processes && structuredData.processes.length > 0 && (
                  <div className="p-5 rounded-2xl bg-white border border-slate-200 space-y-3 shadow-2xs">
                    <span className="text-xs font-heading font-bold uppercase tracking-wider text-slate-800 flex items-center gap-2">
                      <ListOrdered className="w-4 h-4 text-[#556743]" />
                      {structuredData.processes[0].name || "Execution Steps & Workflow"}
                    </span>
                    <ol className="space-y-2 pl-4 list-decimal text-xs sm:text-sm font-body text-slate-700 leading-relaxed">
                      {structuredData.processes[0].steps.map((st: string, sti: number) => (
                        <li key={sti} className="pl-1">
                          <AcademicMarkdown content={st} />
                        </li>
                      ))}
                    </ol>
                  </div>
                )}

                {/* (e) Comparison Tables */}
                {structuredData?.comparisons && structuredData.comparisons.length > 0 && (
                  <div className="p-5 rounded-2xl bg-white border border-slate-200 space-y-3 shadow-2xs">
                    <span className="text-xs font-heading font-bold uppercase tracking-wider text-slate-800 flex items-center gap-2">
                      <Table className="w-4 h-4 text-[#556743]" />
                      Comparative Academic Analysis
                    </span>
                    <div className="overflow-x-auto rounded-xl border border-slate-200">
                      <table className="w-full text-left border-collapse text-xs">
                        <thead>
                          <tr className="bg-[#F5F7F2] border-b border-[#D6DFCC]/80">
                            <th className="p-3 font-heading font-bold text-[#556743]">Basis of Comparison</th>
                            <th className="p-3 font-heading font-bold text-[#556743]">{structuredData.comparisons[0].entity_a || "Concept A"}</th>
                            <th className="p-3 font-heading font-bold text-[#556743]">{structuredData.comparisons[0].entity_b || "Concept B"}</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 bg-white">
                          {structuredData.comparisons.map((c: any, ci: number) => (
                            <tr key={ci} className="hover:bg-slate-50/70 transition">
                              <td className="p-3 font-bold text-slate-800">{c.aspect || c.criterion || `Point ${ci + 1}`}</td>
                              <td className="p-3 text-slate-700">{c.diff_a || c.desc_a || "—"}</td>
                              <td className="p-3 text-slate-700">{c.diff_b || c.desc_b || "—"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* (f) Detailed Narrative Sections from Authored Material */}
                {nonDuplicateMarkdownSections.map((sec, idx) => (
                  <div key={idx} className="p-6 rounded-2xl bg-white border border-slate-200/90 shadow-2xs space-y-3">
                    <h4 className="text-sm sm:text-base font-heading font-bold text-[#252821] pb-1 border-b border-slate-100 flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-[#556743]" />
                      {sec.title}
                    </h4>
                    <div className="font-body text-xs sm:text-sm text-slate-700 leading-[1.75]">
                      <AcademicMarkdown content={sec.body} />
                    </div>
                  </div>
                ))}
              </div>

              {/* SECTION E: 4. IMPORTANT UNIVERSITY QUESTIONS & ANSWERS */}
              <div id="sec-4" className="scroll-mt-6 space-y-5">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-2 border-b border-slate-100">
                  <div className="flex items-center gap-2">
                    <div className="w-1.5 h-4 rounded-full bg-[#556743]" />
                    <h3 className="text-sm sm:text-base font-heading font-extrabold uppercase tracking-tight text-slate-900 flex items-center gap-2">
                      <HelpCircle className="w-4 h-4 text-[#556743]" /> 4. Important University Questions & Answers
                    </h3>
                  </div>

                  {/* Mark Category Filter Tabs */}
                  <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl text-xs self-start sm:self-center">
                    <button
                      onClick={() => setQuestionTab('all')}
                      className={`px-3 py-1 rounded-lg font-heading font-bold transition text-xs ${
                        questionTab === 'all' ? 'bg-white text-[#556743] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      All
                    </button>
                    <button
                      onClick={() => setQuestionTab('2m')}
                      className={`px-3 py-1 rounded-lg font-heading font-bold transition text-xs ${
                        questionTab === '2m' ? 'bg-white text-[#556743] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      2 Marks
                    </button>
                    <button
                      onClick={() => setQuestionTab('3_5m')}
                      className={`px-3 py-1 rounded-lg font-heading font-bold transition text-xs ${
                        questionTab === '3_5m' ? 'bg-white text-[#556743] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      3–5 Marks
                    </button>
                    <button
                      onClick={() => setQuestionTab('10m')}
                      className={`px-3 py-1 rounded-lg font-heading font-bold transition text-xs ${
                        questionTab === '10m' ? 'bg-white text-[#556743] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      10+ Marks
                    </button>
                  </div>
                </div>

                <div className="space-y-4">
                  {/* 2-Mark Questions */}
                  {(questionTab === 'all' || questionTab === '2m') && structuredData?.two_mark_questions && structuredData.two_mark_questions.length > 0 && (
                    <div className="space-y-3">
                      <div className="text-[11px] font-heading font-extrabold uppercase tracking-wider text-slate-500 pl-1">
                        Short Answer (2 Marks)
                      </div>
                      {structuredData.two_mark_questions.map((q: any, idx: number) => (
                        <div key={`2m-${idx}`} className="p-4 rounded-2xl bg-white border border-slate-200/90 shadow-2xs space-y-2.5 hover:border-[#D6DFCC] transition">
                          <div className="flex items-start justify-between gap-3">
                            <span className="text-xs sm:text-sm font-heading font-bold text-slate-900 leading-snug flex items-start gap-2">
                              <span className="text-[#556743] font-black">Q{idx + 1}.</span>
                              <span>{q.question}</span>
                            </span>
                            <span className="text-[10px] font-heading font-bold text-[#556743] bg-[#EEF2EA] px-2.5 py-1 rounded-md whitespace-nowrap border border-[#D6DFCC] flex-shrink-0">
                              2 Marks
                            </span>
                          </div>
                          <div className="text-xs sm:text-sm font-body text-slate-700 pl-3 border-l-2 border-[#556743]/60 leading-[1.7] pt-0.5">
                            <AcademicMarkdown content={q.answer} />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* 3-5 Mark Questions */}
                  {(questionTab === 'all' || questionTab === '3_5m') && structuredData?.short_answers && structuredData.short_answers.length > 0 && (
                    <div className="space-y-3 pt-2">
                      <div className="text-[11px] font-heading font-extrabold uppercase tracking-wider text-[#556743] pl-1">
                        Descriptive Points (3–5 Marks)
                      </div>
                      {structuredData.short_answers.map((sa: any, idx: number) => (
                        <div key={`sa-${idx}`} className="p-5 rounded-2xl bg-[#F5F7F2]/30 border border-[#E6E3DA] shadow-2xs space-y-2.5">
                          <div className="flex items-start justify-between gap-3">
                            <span className="text-xs sm:text-sm font-heading font-bold text-slate-900 leading-snug">
                              {sa.question}
                            </span>
                            <span className="text-[10px] font-heading font-bold text-[#556743] bg-white px-2.5 py-1 rounded-md border border-[#D6DFCC] whitespace-nowrap flex-shrink-0">
                              {sa.marks || "3–5 Marks"}
                            </span>
                          </div>
                          <div className="text-xs sm:text-sm font-body text-slate-700 pl-2 leading-[1.7]">
                            <AcademicMarkdown content={sa.answer || (sa.key_points ? sa.key_points.map((p: string) => `• ${p}`).join('\n') : '')} />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* 10+ Mark Questions */}
                  {(questionTab === 'all' || questionTab === '10m') && structuredData?.long_answers && structuredData.long_answers.length > 0 && (
                    <div className="space-y-3 pt-2">
                      <div className="text-[11px] font-heading font-extrabold uppercase tracking-wider text-[#556743] pl-1">
                        Comprehensive Essay (10–15 Marks)
                      </div>
                      {structuredData.long_answers.map((la: any, idx: number) => (
                        <div key={`la-${idx}`} className="p-6 rounded-2xl bg-white border border-[#D6DFCC] shadow-xs space-y-3.5">
                          <div className="flex items-center justify-between border-b border-[#E6E3DA] pb-2.5">
                            <span className="text-xs font-heading font-extrabold uppercase tracking-tight text-[#556743] flex items-center gap-1.5">
                              <Layers className="w-4 h-4 text-[#556743]" /> 10–15 Mark University Comprehensive Question
                            </span>
                            <span className="text-[10px] font-heading font-bold px-2.5 py-0.5 rounded-full bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC]">
                              {la.marks || "10–15 Marks"}
                            </span>
                          </div>
                          <h4 className="text-sm sm:text-base font-heading font-bold text-slate-900 leading-snug">
                            {la.question}
                          </h4>
                          <div className="p-4 rounded-xl bg-slate-50/80 border border-slate-200/80 font-body text-xs sm:text-sm text-slate-700 leading-[1.75]">
                            <AcademicMarkdown content={la.full_answer_markdown || la.answer || ""} />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {(!structuredData?.two_mark_questions || structuredData.two_mark_questions.length === 0) &&
                   (!structuredData?.short_answers || structuredData.short_answers.length === 0) &&
                   (!structuredData?.long_answers || structuredData.long_answers.length === 0) && (
                    <div className="p-6 rounded-2xl bg-slate-50 border border-slate-200 text-center text-xs text-slate-500">
                      Click "Regenerate" above to synthesize exam questions for this topic.
                    </div>
                  )}
                </div>
              </div>

              {/* SECTION F: 5. EXAMINATION FOCUS & QUICK REVISION */}
              <div id="sec-5" className="scroll-mt-6 space-y-4">
                <div className="flex items-center gap-2 pb-2 border-b border-slate-100">
                  <div className="w-1.5 h-4 rounded-full bg-[#556743]" />
                  <h3 className="text-sm sm:text-base font-heading font-extrabold uppercase tracking-tight text-slate-900 flex items-center gap-2">
                    <Award className="w-4 h-4 text-[#556743]" /> 5. Examination Focus & Quick Revision
                  </h3>
                </div>

                {/* Important Formal Definitions */}
                {((structuredData?.important_definitions && structuredData.important_definitions.length > 0) ||
                  (structuredData?.definitions && structuredData.definitions.length > 0)) && (
                  <div className="p-5 rounded-2xl bg-[#EEF2EA]/60 border border-[#D6DFCC]/80 space-y-3">
                    <span className="text-xs font-heading font-bold uppercase tracking-wider text-[#556743] block">
                      High-Priority Academic Definitions
                    </span>
                    <div className="space-y-2">
                      {(structuredData.important_definitions || structuredData.definitions).map((def: any, di: number) => (
                        <div key={di} className="p-3 bg-white rounded-xl border border-[#E6E3DA] space-y-1">
                          <span className="text-xs font-heading font-bold text-[#556743] block">
                            {def.term}
                          </span>
                          <p className="text-xs sm:text-sm font-body text-slate-800 leading-relaxed">
                            {def.definition}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* High Scoring Strategy & Exam Tips */}
                {((structuredData?.exam_tips && structuredData.exam_tips.length > 0) ||
                  (structuredData?.exam_focus && structuredData.exam_focus.length > 0)) && (
                  <div className="p-5 rounded-2xl bg-emerald-50/50 border border-emerald-200/80 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-heading font-bold uppercase tracking-wider text-emerald-950 flex items-center gap-1.5">
                        <Award className="w-4 h-4 text-emerald-700" /> Scoring Tips & Examiner Expectations
                      </span>
                      <span className="text-[10px] font-heading font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
                        High Yield
                      </span>
                    </div>
                    <ul className="space-y-1.5 text-xs sm:text-sm font-body text-slate-800 leading-relaxed">
                      {(structuredData.exam_tips || structuredData.exam_focus).map((tip: string, ti: number) => (
                        <li key={ti} className="flex items-start gap-2">
                          <span className="text-emerald-700 font-black mt-0.5">✓</span>
                          <span className="flex-1 leading-relaxed">{tip}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Pre-Exam Memory Triggers & Arrow Flows */}
                {structuredData?.quick_recall_points && structuredData.quick_recall_points.length > 0 && (
                  <div className="p-5 rounded-2xl bg-amber-50/60 border border-amber-200/80 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-heading font-bold uppercase tracking-wider text-amber-950 flex items-center gap-1.5">
                        <Zap className="w-4 h-4 text-amber-600" /> Rapid 5-Minute Memory Triggers
                      </span>
                      <span className="text-[10px] font-heading font-bold px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-800">
                        Pre-Exam Recall
                      </span>
                    </div>

                    {structuredData.quick_recall_points[0].arrow_flow && (
                      <div className="p-3 rounded-xl bg-white border border-amber-200 font-mono text-xs text-[#556743] font-bold text-center leading-relaxed">
                        {structuredData.quick_recall_points[0].arrow_flow}
                      </div>
                    )}

                    {structuredData.quick_recall_points[0].must_remember_bullets && structuredData.quick_recall_points[0].must_remember_bullets.length > 0 && (
                      <ul className="space-y-1.5 pl-2 text-xs sm:text-sm font-body text-amber-950 leading-relaxed">
                        {structuredData.quick_recall_points[0].must_remember_bullets.map((b: string, bi: number) => (
                          <li key={bi} className="flex items-start gap-2">
                            <span className="text-amber-600 font-bold mt-0.5">•</span>
                            <span className="flex-1 leading-relaxed">{b}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="bg-white border border-slate-200 rounded-3xl p-12 text-center shadow-xs space-y-4">
              <div className="w-12 h-12 rounded-2xl bg-[#EEF2EA] text-[#556743] flex items-center justify-center mx-auto">
                <BookOpen className="w-6 h-6" />
              </div>
              <div>
                <h3 className="text-base font-heading font-bold text-slate-800">
                  {selectedTopicId ? 'No Study Notes Synthesized for this Topic Yet' : 'Select a Topic'}
                </h3>
                <p className="font-body font-normal text-xs sm:text-sm text-slate-500 max-w-md mx-auto mt-1 leading-relaxed">
                  Synthesize structured university notes containing topic overviews, key principles, detailed explanations, exam Q&As, and revision points.
                </p>
              </div>
              <button
                onClick={() => handleGenerate(false)}
                disabled={generating || !selectedTopicId}
                className="px-6 py-2.5 rounded-2xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-heading font-bold transition disabled:opacity-50 inline-flex items-center gap-2 shadow-xs"
              >
                {generating ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                {generating ? 'Synthesizing...' : 'Synthesize Study Notes'}
              </button>
            </div>
          )}
        </div>

        {/* COLUMN 3 (3 cols): Grounding Citations & Practice Actions */}
        <div className="lg:col-span-3 space-y-4 lg:sticky lg:top-4">
          {/* Grounding Citations */}
          <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <span className="text-xs font-heading font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" /> Grounding Citations
              </span>
              <span className="text-[10px] text-emerald-800 bg-emerald-50 px-2 py-0.5 rounded-full font-bold border border-emerald-200">
                {activeSummary?.source_references?.length || 0} Sources
              </span>
            </div>

            {activeSummary?.source_references && activeSummary.source_references.length > 0 ? (
              <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                {activeSummary.source_references.map((src, idx) => (
                  <div
                    key={idx}
                    onClick={() => setSelectedSourceIdx(selectedSourceIdx === idx ? null : idx)}
                    className={`p-3 rounded-xl border text-xs cursor-pointer transition ${
                      selectedSourceIdx === idx
                        ? 'border-[#556743] bg-[#F5F7F2]'
                        : 'border-slate-100 hover:border-slate-200 bg-slate-50/50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1 mb-1">
                      <span className="font-heading font-semibold text-xs text-slate-800 truncate block">
                        {src.file_name || 'Course Document'}
                      </span>
                      {src.page && (
                        <span className="px-1.5 py-0.5 rounded bg-white text-[10px] font-bold text-slate-600 border border-slate-200 flex-shrink-0">
                          p. {src.page}
                        </span>
                      )}
                    </div>
                    <div className="text-[11px] font-body text-slate-500 truncate">
                      {src.section || 'General'}
                    </div>

                    {selectedSourceIdx === idx && src.excerpt && (
                      <div className="mt-2 pt-2 border-t border-[#E6E3DA] text-[11px] font-body text-slate-600 italic leading-relaxed bg-white p-2.5 rounded-lg">
                        "{src.excerpt}"
                      </div>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-400 italic">No citations available for this view.</p>
            )}
          </div>

          {/* Quick Exam Practice Actions */}
          <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs space-y-3">
            <span className="text-xs font-heading font-bold uppercase tracking-wider text-slate-500">
              Exam Practice
            </span>
            <div className="space-y-2">
              <button
                onClick={() => setCurrentView('quizzes')}
                className="w-full px-3.5 py-2.5 rounded-xl bg-[#EEF2EA] hover:bg-[#D6DFCC] text-[#556743] text-xs font-heading font-bold transition flex items-center justify-between"
              >
                <span>Practice Topic Quiz</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => setCurrentView('flashcards')}
                className="w-full px-3.5 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-heading font-bold transition flex items-center justify-between"
              >
                <span>Review Flashcards</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      </div>
      )}
    </div>
  );
};
