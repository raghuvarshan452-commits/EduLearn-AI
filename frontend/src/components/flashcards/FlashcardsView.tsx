import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  Sparkles,
  RotateCw,
  Check,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Bookmark,
  Layers,
  RefreshCw,
  BookOpen,
  ShieldCheck,
  HelpCircle,
  CheckCircle2,
  Clock,
  Brain,
  Zap,
  BarChart2,
  ArrowRight,
  FolderOpen
} from 'lucide-react';
import { api } from '../../services/api';
import { Flashcard, Topic } from '../../types';
import { useApp } from '../../context/AppContext';
import { AcademicMarkdown } from '../common/AcademicMarkdown';

type FilterStatus = 'all' | 'due' | 'learning' | 'mastered';
type SourceFilter = 'all' | 'document' | 'youtube';
type DifficultyFilter = 'all' | 'easy' | 'medium' | 'hard';

export const FlashcardsView: React.FC = () => {
  const { subjects, refreshData, setCurrentView } = useApp();
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | null>(subjects[0]?.id || null);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [selectedTopicId, setSelectedTopicId] = useState<number | null>(null);
  const [cards, setCards] = useState<Flashcard[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isFlipped, setIsFlipped] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<FilterStatus>('all');
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>(() => {
    try {
      const saved = sessionStorage.getItem('edufusion_flashcard_source') as SourceFilter | null;
      if (saved) sessionStorage.removeItem('edufusion_flashcard_source');
      return saved || 'all';
    } catch {
      return 'all';
    }
  });
  const [difficultyFilter, setDifficultyFilter] = useState<DifficultyFilter>('all');
  const [isSubmittingRating, setIsSubmittingRating] = useState(false);

  // 1. Load topics and cards whenever selectedSubjectId changes
  useEffect(() => {
    if (selectedSubjectId) {
      loadTopics();
    }
  }, [selectedSubjectId]);

  // 2. Load cards whenever subject, topic, source, or difficulty filter changes
  useEffect(() => {
    if (selectedSubjectId || sourceFilter === 'youtube') {
      loadCards();
    }
  }, [selectedSubjectId, selectedTopicId, sourceFilter, difficultyFilter]);

  const loadTopics = async () => {
    if (!selectedSubjectId) return;
    try {
      const tList = await api.listTopics(selectedSubjectId);
      setTopics(tList || []);
      // If selected topic doesn't belong to new subject, reset it
      if (selectedTopicId && !tList.some(t => t.id === selectedTopicId)) {
        setSelectedTopicId(null);
      }
    } catch (err) {
      console.error('Failed to load topics:', err);
    }
  };

  const loadCards = async () => {
    if (!selectedSubjectId && sourceFilter !== 'youtube') return;
    try {
      const list = await api.listFlashcards(
        sourceFilter === 'youtube' ? undefined : (selectedSubjectId || undefined),
        selectedTopicId || undefined,
        sourceFilter,
        difficultyFilter
      );
      setCards(list || []);
      setCurrentIndex(0);
      setIsFlipped(false);
      setError(null);
    } catch (err) {
      console.error('Failed to load flashcards:', err);
    }
  };

  // Group topics by unit_name for structured topic dropdown
  const groupedUnits = useMemo(() => {
    return topics.reduce((acc: { [key: string]: Topic[] }, t) => {
      const uName = t.unit_name || 'Unit 1: Core Syllabus';
      if (!acc[uName]) acc[uName] = [];
      acc[uName].push(t);
      return acc;
    }, {});
  }, [topics]);

  // Compute deck statistics
  const now = new Date();
  const cardStats = useMemo(() => {
    let dueCount = 0;
    let masteredCount = 0;
    let learningCount = 0;

    cards.forEach(c => {
      const isDue = !c.next_review_at || new Date(c.next_review_at) <= now;
      if (isDue) dueCount++;
      if (c.repetitions >= 3 && c.is_known) masteredCount++;
      else if (c.repetitions > 0 && !c.is_known) learningCount++;
    });

    return {
      total: cards.length,
      due: dueCount,
      mastered: masteredCount,
      learning: learningCount,
    };
  }, [cards, now]);

  // Filter cards by status
  const filteredCards = useMemo(() => {
    if (statusFilter === 'all') return cards;
    return cards.filter(c => {
      const isDue = !c.next_review_at || new Date(c.next_review_at) <= now;
      if (statusFilter === 'due') return isDue;
      if (statusFilter === 'mastered') return c.repetitions >= 3 && c.is_known;
      if (statusFilter === 'learning') return c.repetitions > 0 && !c.is_known;
      return true;
    });
  }, [cards, statusFilter, now]);

  const currentCard = filteredCards[currentIndex];

  // Handle deck generation (regenerate: true generates fresh questions without duplicates)
  const handleGenerate = async (forceRegenerate: boolean = false) => {
    if (!selectedSubjectId) return;
    setGenerating(true);
    setError(null);

    try {
      await api.generateFlashcards({
        subject_id: selectedSubjectId,
        topic_id: selectedTopicId || undefined,
        count: 8,
        regenerate: forceRegenerate
      });
      await loadCards();
      await refreshData();
    } catch (err: any) {
      console.error('Failed to generate flashcards:', err);
      const msg = err.response?.data?.detail || err.message || 'Failed to synthesize flashcards for this topic.';
      setError(msg);
    } finally {
      setGenerating(false);
    }
  };

  // Handle SM-2 review rating
  const handleRateCard = async (rating: 'again' | 'hard' | 'good' | 'easy') => {
    if (!currentCard || isSubmittingRating) return;
    setIsSubmittingRating(true);

    try {
      const updated = await api.reviewFlashcard(currentCard.id, rating);
      // Update local card list with updated SM-2 attributes
      setCards(prev => prev.map(c => c.id === updated.id ? updated : c));
      await refreshData();

      // Smoothly advance to next card
      if (currentIndex < filteredCards.length - 1) {
        setCurrentIndex(prev => prev + 1);
        setIsFlipped(false);
      } else {
        // End of deck or reset
        setIsFlipped(false);
      }
    } catch (err) {
      console.error('Failed to submit review:', err);
    } finally {
      setIsSubmittingRating(false);
    }
  };

  // Keyboard navigation & flip shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Ignore if user is typing in an input/select
      if (['INPUT', 'SELECT', 'TEXTAREA'].includes((e.target as HTMLElement)?.tagName)) {
        return;
      }

      if (e.code === 'Space' || e.code === 'Enter') {
        e.preventDefault();
        setIsFlipped(prev => !prev);
      } else if (e.code === 'ArrowRight') {
        e.preventDefault();
        if (currentIndex < filteredCards.length - 1) {
          setCurrentIndex(prev => prev + 1);
          setIsFlipped(false);
        }
      } else if (e.code === 'ArrowLeft') {
        e.preventDefault();
        if (currentIndex > 0) {
          setCurrentIndex(prev => prev - 1);
          setIsFlipped(false);
        }
      } else if (isFlipped) {
        // Quick ratings via 1, 2, 3, 4
        if (e.key === '1') handleRateCard('again');
        else if (e.key === '2') handleRateCard('hard');
        else if (e.key === '3') handleRateCard('good');
        else if (e.key === '4') handleRateCard('easy');
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [currentIndex, filteredCards.length, isFlipped, isSubmittingRating]);

  // Interval estimations for SM-2 buttons
  const intervals = useMemo(() => {
    if (!currentCard) return { again: '1d', hard: '1d', good: '3d', easy: '4d' };
    const curInterval = currentCard.interval_days || 1;
    const ef = currentCard.ease_factor || 2.5;

    const hardDays = Math.max(1, Math.round(curInterval * 1.2));
    const goodDays = Math.max(2, Math.round(curInterval * ef));
    const easyDays = Math.max(4, Math.round(curInterval * ef * 1.3));

    return {
      again: '1d',
      hard: `${hardDays}d`,
      good: `${goodDays}d`,
      easy: `${easyDays}d`
    };
  }, [currentCard]);

  // Clean topic name helper
  const cleanTopicName = (name: string = '') => {
    return name
      .replace(/^(?:so,\s*we\s*can\s*define|we\s*can\s*define|definition\s*of|introduction\s*to)\s*/i, '')
      .replace(/[:\-–—\s]+$/, '')
      .trim();
  };

  const currentSubject = subjects.find(s => s.id === selectedSubjectId);
  const activeTopic = topics.find(t => t.id === selectedTopicId);

  // Category label and color helper
  const getCategoryBadge = (cardType: string) => {
    switch (cardType?.toLowerCase()) {
      case 'definition':
        return { label: 'Academic Definition', color: 'bg-[#D6DFCC] text-[#556743] border-[#D6DFCC]' };
      case 'concept':
        return { label: 'Conceptual Understanding', color: 'bg-[#F5F7F2] text-[#556743] border-[#D6DFCC]' };
      case 'technical':
        return { label: 'Technical Architecture', color: 'bg-blue-50 text-blue-700 border-blue-200' };
      case 'comparison':
        return { label: 'Comparative Distinction', color: 'bg-emerald-50 text-emerald-800 border-emerald-200' };
      case 'application':
        return { label: 'Scenario Application', color: 'bg-amber-50 text-amber-800 border-amber-200' };
      case 'process':
        return { label: 'Process & Algorithm', color: 'bg-teal-50 text-teal-800 border-teal-200' };
      default:
        return { label: 'Active Recall', color: 'bg-[#EEF2EA] text-figma-sidebar border-[#D6DFCC]' };
    }
  };

  const currentBadge = getCategoryBadge(currentCard?.card_type);

  return (
    <div className="space-y-6 max-w-4xl mx-auto pb-16">
      {/* Top Banner / Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EEF2EA] text-[#556743] text-xs font-heading font-bold uppercase tracking-wider mb-2 border border-[#D6DFCC]">
            <Brain className="w-3.5 h-3.5" /> Active Recall • SM-2 Spaced Repetition
          </div>
          <h1 className="text-2xl sm:text-3xl font-heading font-extrabold text-[#252821] tracking-tight">
            Academic Topic Flashcards
          </h1>
          <p className="font-body font-normal text-slate-500 text-xs sm:text-sm mt-1 leading-relaxed">
            University-level active recall cards strictly grounded in your syllabus. Reviews are dynamically scheduled to maximize long-term retention.
          </p>
        </div>

        {/* Action Button */}
        <div className="flex items-center gap-2 self-start sm:self-center">
          {cards.length > 0 && (
            <button
              onClick={() => handleGenerate(true)}
              disabled={generating}
              className="px-4 py-2 rounded-2xl border border-[#D6DFCC] bg-[#F5F7F2] hover:bg-[#EEF2EA] text-[#556743] text-xs font-heading font-bold transition disabled:opacity-50 flex items-center gap-1.5 shadow-2xs"
              title="Generate fresh, non-duplicate questions for this topic"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${generating ? 'animate-spin' : ''}`} />
              Generate Fresh Deck
            </button>
          )}
          {cards.length === 0 && (
            <button
              onClick={() => handleGenerate(false)}
              disabled={generating || !selectedSubjectId}
              className="flex items-center gap-2 px-5 py-2.5 rounded-2xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-heading font-bold shadow-xs transition disabled:opacity-50"
            >
              {generating ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              {generating ? 'Synthesizing...' : 'Synthesize Topic Deck'}
            </button>
          )}
        </div>
      </div>

      {/* Error Alert */}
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
            Upload Notes
          </button>
        </div>
      )}

      {/* Control Strip: Subject Tabs, Topic Selector, Deck Status */}
      <div className="figma-card p-5 space-y-4">
        {/* Subject Tabs */}
        <div>
          <span className="text-[11px] font-heading font-extrabold uppercase tracking-wider text-slate-400 block mb-2">
            Select Course:
          </span>
          <div className="flex items-center gap-2 overflow-x-auto pb-1">
            {subjects.map((s) => (
              <button
                key={s.id}
                onClick={() => { setSelectedSubjectId(s.id); setSelectedTopicId(null); }}
                className={`px-4 py-2 rounded-xl text-xs font-heading font-semibold whitespace-nowrap transition ${
                  selectedSubjectId === s.id
                    ? 'bg-figma-sidebar text-white shadow-xs font-bold'
                    : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
                }`}
              >
                {s.name}
              </button>
            ))}
          </div>
        </div>

        {/* Source & Difficulty Filters */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mr-1">Source:</span>
            {([
              { id: 'all', label: 'All Sources' },
              { id: 'document', label: 'Uploaded Study Materials' },
              { id: 'youtube', label: 'YouTube Studio' }
            ] as const).map((src) => (
              <button
                key={src.id}
                type="button"
                onClick={() => setSourceFilter(src.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition ${
                  sourceFilter === src.id
                    ? 'bg-[#6E8359] text-white'
                    : 'bg-[#F7F5EF] text-[#5C6155] border border-[#E6E3DA] hover:text-[#252821]'
                }`}
              >
                {src.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1.5">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mr-1">Difficulty:</span>
            {(['all', 'easy', 'medium', 'hard'] as const).map((diff) => (
              <button
                key={diff}
                type="button"
                onClick={() => setDifficultyFilter(diff)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold capitalize transition ${
                  difficultyFilter === diff
                    ? 'bg-[#EEF2EA] text-[#556743] border border-[#9CAF88]'
                    : 'bg-white text-[#5C6155] border border-[#E6E3DA]'
                }`}
              >
                {diff}
              </button>
            ))}
          </div>
        </div>

        {/* Topic Selector & Status Filters */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-3 border-t border-slate-100">
          <div className="flex items-center gap-2 flex-1 max-w-md">
            <FolderOpen className="w-4 h-4 text-[#556743] flex-shrink-0" />
            <select
              value={selectedTopicId || ''}
              onChange={(e) => setSelectedTopicId(e.target.value ? parseInt(e.target.value) : null)}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-figma-textDark font-heading font-semibold focus:outline-none focus:border-figma-sidebar"
            >
              <option value="">All Topics ({topics.length} topics available)</option>
              {Object.entries(groupedUnits).map(([uName, uTopics]) => (
                <optgroup key={uName} label={uName}>
                  {uTopics.map((t) => (
                    <option key={t.id} value={t.id}>
                      {cleanTopicName(t.name)}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>

          {/* Status Pills */}
          <div className="flex items-center gap-1.5 overflow-x-auto">
            {[
              { id: 'all', label: `All (${cardStats.total})` },
              { id: 'due', label: `Due (${cardStats.due})` },
              { id: 'learning', label: `Learning (${cardStats.learning})` },
              { id: 'mastered', label: `Mastered (${cardStats.mastered})` },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => { setStatusFilter(tab.id as FilterStatus); setCurrentIndex(0); setIsFlipped(false); }}
                className={`px-3 py-1.5 rounded-lg text-xs font-heading font-semibold transition ${
                  statusFilter === tab.id
                    ? 'bg-[#EEF2EA] text-[#556743] font-bold border border-[#D6DFCC]'
                    : 'text-slate-500 hover:bg-slate-100 border border-transparent'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* FLASHCARD INTERACTIVE STUDY CONTAINER */}
      {filteredCards.length > 0 && currentCard ? (
        <div className="space-y-4">
          {/* Progress Header & Keyboard Navigation Notice */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-1 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-heading font-bold text-slate-800">
                Card {currentIndex + 1} of {filteredCards.length}
              </span>
              <span className="text-slate-300">•</span>
              <span className="text-slate-500 font-medium">
                {activeTopic ? cleanTopicName(activeTopic.name) : currentSubject?.name}
              </span>
            </div>

            <div className="flex items-center gap-2 text-slate-400 font-mono text-[11px]">
              <span className="hidden sm:inline bg-slate-100 px-2 py-0.5 rounded border border-slate-200">Space to Flip</span>
              <span className="hidden sm:inline bg-slate-100 px-2 py-0.5 rounded border border-slate-200">← / → to Navigate</span>
            </div>
          </div>

          {/* Progress Bar */}
          <div className="w-full bg-slate-100 rounded-full h-1.5 overflow-hidden">
            <div
              className="bg-[#556743] h-1.5 rounded-full transition-all duration-300"
              style={{ width: `${((currentIndex + 1) / filteredCards.length) * 100}%` }}
            />
          </div>

          {/* The Flashcard itself */}
          <div
            onClick={() => setIsFlipped(prev => !prev)}
            className={`w-full min-h-[340px] sm:min-h-[380px] bg-white rounded-3xl p-8 sm:p-10 border transition-all duration-300 cursor-pointer flex flex-col justify-between shadow-figma-card select-none relative hover:border-[#9CAF88] ${
              isFlipped ? 'bg-gradient-to-b from-purple-50/20 to-white border-[#D6DFCC]' : 'border-slate-200'
            }`}
          >
            {/* Card Header */}
            <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-4">
              <div className="flex items-center gap-2">
                <span className={`text-[10px] sm:text-[11px] font-heading font-extrabold px-3 py-1 rounded-full border uppercase tracking-wider ${currentBadge.color}`}>
                  {currentBadge.label}
                </span>
                <span className="text-[10px] sm:text-[11px] font-medium text-slate-500 bg-slate-100 px-2.5 py-0.5 rounded-full capitalize">
                  {currentCard.difficulty} • {currentCard.cognitive_level}
                </span>
                {currentCard.source_type === 'youtube' && (
                  <span className="text-[10px] sm:text-[11px] font-semibold text-[#4E633D] bg-[#E8EFE3] border border-[#D6DFCC] px-2.5 py-0.5 rounded-full">
                    YouTube Studio
                  </span>
                )}
                {currentCard.source_video_url && currentCard.timestamp_start != null && (
                  <a
                    href={`${currentCard.source_video_url}&t=${currentCard.timestamp_start}s`}
                    target="_blank"
                    rel="noopener noreferrer"
                    onClick={(e) => e.stopPropagation()}
                    className="text-[10px] sm:text-[11px] font-semibold text-[#556743] underline hover:text-[#252821]"
                  >
                    Watch @ {currentCard.timestamp_label || `${currentCard.timestamp_start}s`}
                  </a>
                )}
              </div>

              <div className="flex items-center gap-1.5 text-xs text-slate-400 font-medium">
                <RotateCw className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">{isFlipped ? 'Click to see prompt' : 'Click to flip'}</span>
              </div>
            </div>

            {/* Card Center Content */}
            <div className="my-auto py-6">
              {!isFlipped ? (
                /* FRONT SIDE: Prompt / Question */
                <div className="space-y-4">
                  <span className="text-xs font-heading font-bold uppercase tracking-wider text-[#556743] block">
                    Active Recall Question
                  </span>
                  <p className="text-lg sm:text-2xl font-heading font-bold text-[#252821] leading-snug">
                    {currentCard.question}
                  </p>
                </div>
              ) : (
                /* BACK SIDE: Structured Answer & Technical Explanation */
                <div className="space-y-4">
                  <span className="text-xs font-heading font-bold uppercase tracking-wider text-emerald-700 flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" /> Model Answer & Explanation
                  </span>
                  <div className="font-body text-sm sm:text-base text-slate-800 leading-[1.75] max-h-64 overflow-y-auto pr-1">
                    <AcademicMarkdown content={currentCard.answer} />
                  </div>
                </div>
              )}
            </div>

            {/* Card Footer: Source Citation & Spaced Repetition Indicator */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-4 border-t border-slate-100 text-xs text-slate-500 font-medium">
              <span className="truncate max-w-xs sm:max-w-md italic text-slate-600">
                Source: {currentCard.source_reference || `${currentSubject?.name || 'Course'} Notes`}
              </span>
              <div className="flex items-center gap-2">
                <span className="text-[11px] bg-slate-100 px-2 py-0.5 rounded text-slate-600">
                  Repetition: {currentCard.repetitions}
                </span>
                <span className="text-[11px] bg-[#EEF2EA] text-[#556743] font-semibold px-2 py-0.5 rounded">
                  Next: {currentCard.interval_days}d
                </span>
              </div>
            </div>
          </div>

          {/* SM-2 ACTIVE RECALL RATING BUTTONS (Shown when card is flipped) */}
          {isFlipped && (
            <div className="figma-card p-5 space-y-3 bg-white border border-slate-200">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <span className="text-xs font-heading font-bold uppercase tracking-wider text-slate-600">
                  Rate Your Active Recall (SM-2 Spaced Repetition)
                </span>
                <span className="text-[11px] text-slate-400 font-mono hidden sm:inline">
                  Keys 1-4
                </span>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                {/* 1: Again */}
                <button
                  onClick={() => handleRateCard('again')}
                  disabled={isSubmittingRating}
                  className="p-3 rounded-2xl bg-[#FDF0EE] hover:bg-[#FBE0DC] text-[#E8412C] border border-[#F7CFC9] font-heading font-bold text-xs transition flex flex-col items-center justify-center gap-0.5 shadow-2xs"
                >
                  <span className="text-sm">Again</span>
                  <span className="text-[10px] font-normal text-[#E8412C] font-mono">Repeat in {intervals.again}</span>
                </button>

                {/* 2: Hard */}
                <button
                  onClick={() => handleRateCard('hard')}
                  disabled={isSubmittingRating}
                  className="p-3 rounded-2xl bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 font-heading font-bold text-xs transition flex flex-col items-center justify-center gap-0.5 shadow-2xs"
                >
                  <span className="text-sm">Hard</span>
                  <span className="text-[10px] font-normal text-amber-700 font-mono">Repeat in {intervals.hard}</span>
                </button>

                {/* 3: Good */}
                <button
                  onClick={() => handleRateCard('good')}
                  disabled={isSubmittingRating}
                  className="p-3 rounded-2xl bg-[#F5F7F2] hover:bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC] font-heading font-bold text-xs transition flex flex-col items-center justify-center gap-0.5 shadow-2xs"
                >
                  <span className="text-sm">Good</span>
                  <span className="text-[10px] font-normal text-[#556743] font-mono">Repeat in {intervals.good}</span>
                </button>

                {/* 4: Easy */}
                <button
                  onClick={() => handleRateCard('easy')}
                  disabled={isSubmittingRating}
                  className="p-3 rounded-2xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 font-heading font-bold text-xs transition flex flex-col items-center justify-center gap-0.5 shadow-2xs"
                >
                  <span className="text-sm">Easy</span>
                  <span className="text-[10px] font-normal text-emerald-700 font-mono">Repeat in {intervals.easy}</span>
                </button>
              </div>
            </div>
          )}

          {/* Navigation Controls */}
          <div className="flex items-center justify-between px-2 pt-2">
            <button
              onClick={() => { setCurrentIndex(prev => Math.max(0, prev - 1)); setIsFlipped(false); }}
              disabled={currentIndex === 0}
              className="px-5 py-2.5 rounded-2xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-heading font-bold disabled:opacity-40 transition flex items-center gap-2 shadow-2xs"
            >
              <ChevronLeft className="w-4 h-4" /> Previous Card
            </button>

            <button
              onClick={() => setIsFlipped(prev => !prev)}
              className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-heading font-semibold transition hidden sm:inline-flex items-center gap-1.5"
            >
              <RotateCw className="w-3.5 h-3.5 text-slate-500" />
              <span>Flip Card</span>
            </button>

            <button
              onClick={() => { setCurrentIndex(prev => Math.min(filteredCards.length - 1, prev + 1)); setIsFlipped(false); }}
              disabled={currentIndex === filteredCards.length - 1}
              className="px-5 py-2.5 rounded-2xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-heading font-bold disabled:opacity-40 transition flex items-center gap-2 shadow-2xs"
            >
              Next Card <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      ) : (
        /* Empty State */
        <div className="figma-card p-12 text-center text-slate-400 text-xs space-y-4">
          <div className="w-12 h-12 rounded-2xl bg-[#EEF2EA] text-[#556743] flex items-center justify-center mx-auto">
            <BookOpen className="w-6 h-6" />
          </div>
          <div>
            <h3 className="text-base font-heading font-bold text-slate-800">
              {cards.length === 0
                ? 'No Flashcards Synthesized for this Selection Yet'
                : `No Flashcards Match Filter '${statusFilter.toUpperCase()}'`}
            </h3>
            <p className="font-body text-xs sm:text-sm text-slate-500 max-w-md mx-auto mt-1 leading-relaxed">
              {cards.length === 0
                ? 'Synthesize active recall flashcards categorized across definitions, conceptual understanding, comparisons, and algorithmic processes.'
                : 'Switch filters or synthesize fresh cards for this syllabus topic.'}
            </p>
          </div>

          {cards.length === 0 && (
            <button
              onClick={() => handleGenerate(false)}
              disabled={generating || !selectedSubjectId}
              className="px-6 py-2.5 rounded-2xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-heading font-bold shadow-xs transition disabled:opacity-50 inline-flex items-center gap-2"
            >
              {generating ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              {generating ? 'Synthesizing...' : 'Synthesize Topic Flashcards'}
            </button>
          )}

          {cards.length > 0 && statusFilter !== 'all' && (
            <button
              onClick={() => setStatusFilter('all')}
              className="px-4 py-2 rounded-xl bg-[#EEF2EA] text-[#556743] font-heading font-bold text-xs transition hover:bg-[#D6DFCC]"
            >
              View All Cards ({cards.length})
            </button>
          )}
        </div>
      )}
    </div>
  );
};
