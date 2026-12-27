import React, { useState, useEffect, useMemo } from 'react';
import {
  PlaySquare,
  Search,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Clock,
  Copy,
  Check,
  ExternalLink,
  Upload,
  Trash2,
  BookOpen,
  ShieldCheck,
  Sparkles,
  FileText,
  HelpCircle,
  Bookmark,
  Layers,
  Award,
  ArrowLeft,
  MessageSquare,
  GitBranch,
  ChevronDown,
  ChevronRight,
  Play,
  Send
} from 'lucide-react';
import { api } from '../../services/api';
import {
  YouTubeStudyRecord,
  YouTubeStudyListItem,
  YouTubeExamQuestionItem,
  YouTubeAskResponse,
  Flashcard,
  Quiz
} from '../../types';
import { useApp } from '../../context/AppContext';
import { AcademicMarkdown } from '../common/AcademicMarkdown';

type StudioTab = 'overview' | 'notes' | '2m' | '5m' | '10m' | 'ask' | 'transcript';

const PROCESSING_STAGES = [
  'Validating YouTube lecture URL...',
  'Retrieving lecture transcript & timestamps...',
  'Cleaning & chunking lecture content...',
  'Generating structured Smart Notes...',
  'Preparing 2, 5, and 10-mark exam questions...',
  'Validating content grounding & quality...'
];

function formatDuration(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return 'Duration N/A';
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = seconds % 60;
  if (hrs > 0) return `${hrs}h ${mins}m`;
  return `${mins}m ${secs}s`;
}

export const YouTubeStudioView: React.FC = () => {
  const { subjects, setCurrentView, refreshData } = useApp();
  const [urlInput, setUrlInput] = useState('');
  const [savedVideos, setSavedVideos] = useState<YouTubeStudyListItem[]>([]);
  const [activeRecord, setActiveRecord] = useState<YouTubeStudyRecord | null>(null);
  const [activeTab, setActiveTab] = useState<StudioTab>('overview');
  const [loadingList, setLoadingList] = useState(false);

  // Subject & Topic association state (Phase 2E.4)
  const [assocTopics, setAssocTopics] = useState<Array<{ id: number; name: string }>>([]);
  const [savingAssoc, setSavingAssoc] = useState(false);

  // Flashcards & Quiz integration state
  const [ytFlashcards, setYtFlashcards] = useState<Flashcard[]>([]);
  const [generatingCards, setGeneratingCards] = useState(false);
  const [ytQuizzes, setYtQuizzes] = useState<Quiz[]>([]);
  const [showQuizBuilder, setShowQuizBuilder] = useState(false);
  const [quizSelectedTopics, setQuizSelectedTopics] = useState<string[]>([]);
  const [quizCount, setQuizCount] = useState(5);
  const [quizDifficulty, setQuizDifficulty] = useState<'easy' | 'medium' | 'hard'>('medium');
  const [quizFormat, setQuizFormat] = useState<'mixed' | 'mcq' | 'multiple_correct' | 'true_false' | 'assertion_reason'>('mixed');
  const [generatingQuiz, setGeneratingQuiz] = useState(false);

  // Ask Your Lecture state
  const [askInput, setAskInput] = useState('');
  const [askMode, setAskMode] = useState<'standard' | 'simple' | 'exam_5mark'>('standard');
  const [asking, setAsking] = useState(false);
  const [askHistory, setAskHistory] = useState<Array<{ role: 'student' | 'assistant'; content: string; meta?: YouTubeAskResponse }>>([]);

  // Knowledge Map (integrated into Smart Notes) state
  const [expandedMapTopics, setExpandedMapTopics] = useState<Record<string, boolean>>({});
  const [selectedMapTopicId, setSelectedMapTopicId] = useState<string | null>(null);
  const [showMobileNav, setShowMobileNav] = useState(false);
  const [showMobileActions, setShowMobileActions] = useState(false);

  // Processing & validation state
  const [processing, setProcessing] = useState(false);
  const [stageIndex, setStageIndex] = useState(0);

  useEffect(() => {
    const sid = activeRecord?.subject_id;
    if (!sid) {
      setAssocTopics([]);
      return;
    }
    api.listTopics(sid).then((tList) => {
      setAssocTopics((tList || []).map((t: any) => ({ id: t.id, name: t.name })));
    }).catch(() => setAssocTopics([]));
  }, [activeRecord?.subject_id]);

  const handleUpdateAssociation = async (subjectId: number | null, topicId: number | null) => {
    if (!activeRecord) return;
    setSavingAssoc(true);
    setError(null);
    try {
      const updated = await api.updateYoutubeAssociation(activeRecord.id, {
        subject_id: subjectId,
        topic_id: topicId,
      });
      setActiveRecord(updated);
      refreshData();
    } catch (err: any) {
      setError(err?.message || 'Unable to update subject/topic association.');
    } finally {
      setSavingAssoc(false);
    }
  };
  const [error, setError] = useState<string | null>(null);
  const [duplicateNotice, setDuplicateNotice] = useState<{ recordId: number; message: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [showEmbed, setShowEmbed] = useState(false);
  const [transcriptQuery, setTranscriptQuery] = useState('');

  // Fallback upload state
  const [showUploadFallback, setShowUploadFallback] = useState(false);
  const [fallbackFile, setFallbackFile] = useState<File | null>(null);
  const [fallbackTitle, setFallbackTitle] = useState('');

  useEffect(() => {
    loadSavedVideos();
  }, []);

  useEffect(() => {
    if (!activeRecord) {
      setYtFlashcards([]);
      setYtQuizzes([]);
      setAskHistory([]);
      return;
    }
    api.listYoutubeFlashcards(activeRecord.id).then((cards) => setYtFlashcards(cards || [])).catch(() => {});
    api.listYoutubeQuizzes(activeRecord.id).then((qs) => setYtQuizzes(qs || [])).catch(() => {});
    const firstTopic = activeRecord.knowledge_map?.topics?.[0]?.id;
    if (firstTopic) {
      setExpandedMapTopics({ [firstTopic]: true });
    }
  }, [activeRecord?.id]);

  const handleGenerateFlashcards = async (topicFilter?: string) => {
    if (!activeRecord || generatingCards) return;
    setGeneratingCards(true);
    setError(null);
    try {
      const cards = await api.generateYoutubeFlashcards(activeRecord.id, {
        subject_id: activeRecord.subject_id || undefined,
        count: 8,
        difficulty: 'medium',
        topic_filter: topicFilter,
        regenerate: Boolean(topicFilter)
      });
      setYtFlashcards(cards || []);
      await refreshData();
    } catch (err: any) {
      setError(err?.message || 'Failed to generate flashcards from lecture.');
    } finally {
      setGeneratingCards(false);
    }
  };

  const handlePracticeFlashcards = () => {
    try {
      sessionStorage.setItem('edufusion_flashcard_source', 'youtube');
    } catch {
      // ignore
    }
    setCurrentView('flashcards');
  };

  const handleGenerateQuiz = async (overrideTopics?: string[]) => {
    if (!activeRecord || generatingQuiz) return;
    setGeneratingQuiz(true);
    setError(null);
    try {
      const qz = await api.generateYoutubeQuiz(activeRecord.id, {
        subject_id: activeRecord.subject_id || undefined,
        selected_topics: overrideTopics ?? quizSelectedTopics,
        num_questions: quizCount,
        difficulty: quizDifficulty,
        question_format: quizFormat
      });
      setYtQuizzes((prev) => [qz, ...prev]);
      setShowQuizBuilder(false);
      await refreshData();
    } catch (err: any) {
      setError(err?.message || 'Failed to generate quiz from lecture.');
    } finally {
      setGeneratingQuiz(false);
    }
  };

  const handleStartQuiz = (quizId: number) => {
    try {
      sessionStorage.setItem('edufusion_start_quiz_id', String(quizId));
      sessionStorage.setItem('edufusion_quiz_source', 'youtube');
    } catch {
      // ignore
    }
    setCurrentView('quizzes');
  };

  const handleAskLecture = async (e?: React.FormEvent, customQuestion?: string) => {
    if (e) e.preventDefault();
    const q = (customQuestion ?? askInput).trim();
    if (!activeRecord || !q || asking) return;
    setAskInput('');
    setAsking(true);
    const nextHistory = [...askHistory, { role: 'student' as const, content: q }];
    setAskHistory(nextHistory);
    try {
      const res: YouTubeAskResponse = await api.askYoutubeLecture(activeRecord.id, {
        question: q,
        mode: askMode,
        history: nextHistory.map((m) => ({ role: m.role, content: m.content }))
      });
      setAskHistory((prev) => [...prev, { role: 'assistant', content: res.answer, meta: res }]);
    } catch (err: any) {
      setAskHistory((prev) => [
        ...prev,
        { role: 'assistant', content: err?.message || 'Unable to answer your question right now.' }
      ]);
    } finally {
      setAsking(false);
    }
  };

  const loadSavedVideos = async () => {
    setLoadingList(true);
    try {
      const list = await api.listYoutubeVideos();
      setSavedVideos(list || []);
    } catch (err) {
      console.error('Failed to load saved YouTube lectures:', err);
    } finally {
      setLoadingList(false);
    }
  };

  const handleAnalyze = async (e?: React.FormEvent, forceRegenerate: boolean = false) => {
    if (e) e.preventDefault();
    const targetUrl = urlInput.trim() || activeRecord?.video_url || '';
    if (!targetUrl) {
      setError('Please paste a valid YouTube lecture URL.');
      return;
    }

    setError(null);
    setDuplicateNotice(null);
    setProcessing(true);
    setStageIndex(0);

    const interval = setInterval(() => {
      setStageIndex(prev => (prev < PROCESSING_STAGES.length - 1 ? prev + 1 : prev));
    }, 1800);

    try {
      // Step 1: Validate URL & check if already saved (unless regenerating)
      if (!forceRegenerate) {
        const val = await api.validateYoutubeUrl(targetUrl);
        if (!val.valid) {
          setError(val.message);
          setProcessing(false);
          clearInterval(interval);
          return;
        }
        if (val.already_processed && val.existing_record_id) {
          const existing = await api.getYoutubeVideo(val.existing_record_id);
          setActiveRecord(existing);
          setActiveTab('overview');
          setDuplicateNotice({
            recordId: val.existing_record_id,
            message: 'Loaded previously processed lecture from your studio.'
          });
          setProcessing(false);
          clearInterval(interval);
          return;
        }
      }

      // Step 2: Run full extraction + synthesis pipeline
      setStageIndex(1);
      const record = await api.analyzeYoutubeVideo(targetUrl, forceRegenerate);
      setActiveRecord(record);
      setActiveTab('overview');
      setUrlInput('');
      await loadSavedVideos();
    } catch (err: any) {
      const msg = err.message || 'Unable to process this YouTube video.';
      setError(msg);
      if (msg.toLowerCase().includes('transcript') || msg.toLowerCase().includes('caption')) {
        setShowUploadFallback(true);
      }
    } finally {
      clearInterval(interval);
      setProcessing(false);
    }
  };

  const handleUploadFallback = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fallbackFile) return;

    setError(null);
    setProcessing(true);
    setStageIndex(2);

    try {
      const fd = new FormData();
      fd.append('file', fallbackFile);
      if (fallbackTitle.trim()) fd.append('title', fallbackTitle.trim());
      if (urlInput.trim()) fd.append('youtube_url', urlInput.trim());

      const record = await api.uploadYoutubeMedia(fd);
      setActiveRecord(record);
      setActiveTab('overview');
      setFallbackFile(null);
      setFallbackTitle('');
      setShowUploadFallback(false);
      await loadSavedVideos();
    } catch (err: any) {
      setError(err.message || 'Failed to process uploaded lecture media.');
    } finally {
      setProcessing(false);
    }
  };

  const handleOpenSaved = async (id: number) => {
    setError(null);
    setDuplicateNotice(null);
    try {
      const rec = await api.getYoutubeVideo(id);
      setActiveRecord(rec);
      setActiveTab('overview');
      setShowEmbed(false);
    } catch (err: any) {
      setError(err.message || 'Failed to open saved lecture.');
    }
  };

  const handleDeleteSaved = async (id: number, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await api.deleteYoutubeVideo(id);
      if (activeRecord?.id === id) setActiveRecord(null);
      await loadSavedVideos();
    } catch (err: any) {
      console.error('Delete failed:', err);
      setError(err?.message || 'Failed to delete saved lecture.');
    }
  };

  const handleCopyNotes = () => {
    if (!activeRecord) return;
    const notes = activeRecord.smart_notes;
    const text = [
      `# ${activeRecord.title}`,
      notes.overview ? `## Overview\n${notes.overview}` : '',
      notes.detailed_notes_markdown || '',
      notes.key_takeaways?.length ? `## Key Takeaways\n${notes.key_takeaways.map(t => `- ${t}`).join('\n')}` : ''
    ].filter(Boolean).join('\n\n');
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const openAtTimestamp = (seconds: number) => {
    if (!activeRecord?.video_id || activeRecord.video_id === 'uploaded') return;
    window.open(`https://www.youtube.com/watch?v=${activeRecord.video_id}&t=${Math.max(0, Math.floor(seconds))}s`, '_blank', 'noopener,noreferrer');
  };

  const filteredTranscript = useMemo(() => {
    if (!activeRecord?.transcript_segments) return [];
    const q = transcriptQuery.trim().toLowerCase();
    if (!q) return activeRecord.transcript_segments;
    return activeRecord.transcript_segments.filter(s => s.text.toLowerCase().includes(q));
  }, [activeRecord, transcriptQuery]);

  const renderQuestionList = (items: YouTubeExamQuestionItem[] = [], marksLabel: string, insufficientMsg?: string) => {
    if (!items || items.length === 0) {
      return (
        <div className="figma-card p-8 text-center text-xs text-[#5C6155] space-y-2">
          <HelpCircle className="w-7 h-7 mx-auto text-[#9CAF88]" />
          <p className="font-semibold text-[#252821]">No {marksLabel} Questions Available</p>
          <p>{insufficientMsg || 'The lecture transcript did not contain sufficient content for this mark category.'}</p>
        </div>
      );
    }

    return (
      <div className="space-y-4">
        <div className="px-4 py-2.5 rounded-xl bg-[#EEF2EA] border border-[#D6DFCC] text-[11px] text-[#556743] font-medium flex items-center gap-2">
          <Sparkles className="w-3.5 h-3.5 text-[#6E8359] flex-shrink-0" />
          <span>{activeRecord?.exam_questions?.disclaimer || 'AI-generated exam-oriented practice questions based on the lecture transcript.'}</span>
        </div>

        {items.map((item, idx) => (
          <div key={idx} className="figma-card p-5 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <h4 className="text-sm font-bold text-[#252821] leading-snug flex items-start gap-2">
                <span className="text-[#556743]">Q{idx + 1}.</span>
                <span>{item.question}</span>
              </h4>
              <div className="flex items-center gap-1.5 flex-shrink-0">
                {item.timestamp && (
                  <span className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded-md bg-[#F7F5EF] text-[#5C6155] border border-[#E6E3DA]">
                    {item.timestamp}
                  </span>
                )}
                <span className="text-[10px] font-semibold px-2.5 py-0.5 rounded-md bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC]">
                  {item.marks} Marks
                </span>
              </div>
            </div>

            <div className="pl-3 border-l-2 border-[#9CAF88] text-xs sm:text-sm text-[#252821] leading-relaxed">
              <AcademicMarkdown content={item.answer} />
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-[#E6E3DA]/60 text-[10px] text-[#5C6155]">
              <span className="inline-flex items-center gap-1 font-medium text-[#556743]">
                <ShieldCheck className="w-3 h-3 text-[#6E8359]" /> {item.grounding || 'Transcript Grounded'}
              </span>
            </div>
          </div>
        ))}
      </div>
    );
  };

  return (
    <div className="space-y-6 max-w-6xl mx-auto pb-14">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#E6E3DA] pb-5">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EEF2EA] text-[#556743] text-xs font-semibold uppercase tracking-wider mb-2 border border-[#D6DFCC]">
            <PlaySquare className="w-3.5 h-3.5" /> Lecture Video Intelligence
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-[#252821] tracking-tight">
            YouTube Learning Studio
          </h1>
          <p className="text-[#5C6155] text-xs sm:text-sm mt-1">
            Turn video lectures into exam-ready learning materials.
          </p>
        </div>

        {activeRecord && (
          <button
            onClick={() => { setActiveRecord(null); setDuplicateNotice(null); setError(null); }}
            className="px-4 py-2 rounded-xl bg-white border border-[#E6E3DA] hover:border-[#9CAF88] text-[#252821] text-xs font-semibold transition inline-flex items-center gap-1.5 self-start sm:self-center"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Analyze Another Video
          </button>
        )}
      </div>

      {/* URL Input & Fallback Upload Section */}
      {!activeRecord && (
        <div className="figma-card p-6 space-y-4">
          <form onSubmit={(e) => handleAnalyze(e, false)} className="space-y-3">
            <label className="block text-xs font-semibold text-[#252821]">
              YouTube Lecture URL
            </label>
            <div className="flex flex-col sm:flex-row gap-3">
              <input
                type="url"
                value={urlInput}
                onChange={(e) => { setUrlInput(e.target.value); setError(null); }}
                placeholder="https://www.youtube.com/watch?v=... or https://youtu.be/..."
                disabled={processing}
                className="flex-1 bg-[#FBFAF7] border border-[#E6E3DA] focus:border-[#6E8359] focus:bg-white rounded-xl px-4 py-2.5 text-xs sm:text-sm text-[#252821] placeholder:text-[#8A8F82] focus:outline-none transition"
              />
              <button
                type="submit"
                disabled={processing || !urlInput.trim()}
                className="px-6 py-2.5 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50 flex items-center justify-center gap-2 whitespace-nowrap"
              >
                {processing ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
                {processing ? 'Analyzing Lecture...' : 'Analyze Video'}
              </button>
            </div>
            <p className="text-[11px] text-[#5C6155]">
              Supports standard <code className="text-[#556743]">youtube.com/watch?v=</code>, <code className="text-[#556743]">youtu.be/</code>, Shorts, and embed links.
            </p>
          </form>

          {/* Toggle Upload Fallback */}
          <div className="pt-2 border-t border-[#E6E3DA] flex items-center justify-between">
            <span className="text-xs text-[#5C6155]">
              Video has disabled captions or private audio?
            </span>
            <button
              type="button"
              onClick={() => setShowUploadFallback(prev => !prev)}
              className="text-xs font-semibold text-[#556743] hover:underline flex items-center gap-1"
            >
              <Upload className="w-3.5 h-3.5" />
              {showUploadFallback ? 'Hide Media Upload' : 'Upload Lecture File / Transcript'}
            </button>
          </div>

          {showUploadFallback && (
            <form onSubmit={handleUploadFallback} className="p-4 rounded-xl bg-[#F7F5EF] border border-[#E6E3DA] space-y-3">
              <p className="text-xs font-semibold text-[#252821]">
                Upload Lecture Transcript or Media (.txt, .srt, .vtt, .mp3, .wav, .m4a, .mp4, .webm — max 25 MB)
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <input
                  type="text"
                  value={fallbackTitle}
                  onChange={(e) => setFallbackTitle(e.target.value)}
                  placeholder="Lecture Title (optional)"
                  className="bg-white border border-[#E6E3DA] rounded-xl px-3 py-2 text-xs text-[#252821] focus:outline-none focus:border-[#6E8359]"
                />
                <input
                  type="file"
                  accept=".txt,.srt,.vtt,.mp3,.wav,.m4a,.mp4,.webm"
                  onChange={(e) => setFallbackFile(e.target.files?.[0] || null)}
                  className="text-xs text-[#5C6155] file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-[#EEF2EA] file:text-[#556743] hover:file:bg-[#D6DFCC] cursor-pointer"
                />
              </div>
              <button
                type="submit"
                disabled={!fallbackFile || processing}
                className="px-4 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50"
              >
                Process Uploaded Lecture
              </button>
            </form>
          )}
        </div>
      )}

      {/* Real Processing Stages Banner */}
      {processing && (
        <div className="p-4 rounded-2xl bg-[#EEF2EA] border border-[#D6DFCC] text-[#252821] text-xs flex items-center justify-between">
          <div className="flex items-center gap-3">
            <RefreshCw className="w-4 h-4 animate-spin text-[#556743]" />
            <span className="font-semibold">{PROCESSING_STAGES[stageIndex]}</span>
          </div>
          <span className="text-[11px] font-mono text-[#556743] bg-white px-2.5 py-0.5 rounded-full border border-[#D6DFCC]">
            Stage {stageIndex + 1} / {PROCESSING_STAGES.length}
          </span>
        </div>
      )}

      {/* Error Alert */}
      {error && (
        <div className="p-4 rounded-2xl bg-[#FDF0EE] border border-[#F7CFC9] text-[#E8412C] text-xs flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
          <span className="font-medium leading-relaxed">{error}</span>
        </div>
      )}

      {/* Duplicate Notice */}
      {duplicateNotice && (
        <div className="p-3.5 rounded-xl bg-[#EEF2EA] border border-[#D6DFCC] text-[#556743] text-xs flex items-center justify-between">
          <span className="font-medium">{duplicateNotice.message}</span>
          <button
            onClick={() => handleAnalyze(undefined, true)}
            className="text-xs font-semibold underline hover:text-[#252821]"
          >
            Regenerate Fresh Notes
          </button>
        </div>
      )}

      {/* PROCESSED VIDEO WORKSPACE */}
      {activeRecord ? (
        <div className="space-y-6">
          {/* Video Information Card */}
          <div className="figma-card p-5 sm:p-6">
            <div className="flex flex-col md:flex-row gap-5">
              {/* Thumbnail or Embedded Preview */}
              <div className="w-full md:w-72 flex-shrink-0 space-y-2">
                {showEmbed && activeRecord.video_id !== 'uploaded' ? (
                  <div className="aspect-video rounded-xl overflow-hidden border border-[#E6E3DA] bg-black">
                    <iframe
                      className="w-full h-full"
                      src={`https://www.youtube.com/embed/${activeRecord.video_id}`}
                      title={activeRecord.title}
                      allowFullScreen
                    />
                  </div>
                ) : activeRecord.thumbnail_url ? (
                  <div
                    onClick={() => activeRecord.video_id !== 'uploaded' && setShowEmbed(true)}
                    className="aspect-video rounded-xl overflow-hidden border border-[#E6E3DA] relative group cursor-pointer bg-[#F7F5EF]"
                  >
                    <img
                      src={activeRecord.thumbnail_url}
                      alt={activeRecord.title}
                      className="w-full h-full object-cover"
                    />
                    {activeRecord.video_id !== 'uploaded' && (
                      <div className="absolute inset-0 bg-black/30 flex items-center justify-center opacity-0 group-hover:opacity-100 transition">
                        <span className="px-3 py-1.5 rounded-full bg-white text-[#252821] text-xs font-semibold">
                          Load Video Player
                        </span>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="aspect-video rounded-xl border border-[#E6E3DA] bg-[#F7F5EF] flex items-center justify-center text-[#8A8F82]">
                    <PlaySquare className="w-10 h-10" />
                  </div>
                )}
              </div>

              {/* Metadata & Actions */}
              <div className="flex-1 flex flex-col justify-between space-y-4">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[10px] font-semibold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC]">
                      {activeRecord.smart_notes?.grounding_summary || 'Transcript Grounded'}
                    </span>
                    <span className="text-[10px] font-semibold px-2.5 py-0.5 rounded-full bg-[#F7F5EF] text-[#5C6155] border border-[#E6E3DA]">
                      Status: {activeRecord.status}
                    </span>
                  </div>

                  <h2 className="text-xl sm:text-2xl font-bold text-[#252821] leading-snug">
                    {activeRecord.title}
                  </h2>

                  <div className="flex flex-wrap items-center gap-3 text-xs text-[#5C6155]">
                    {activeRecord.channel_name && <span>Channel: <strong className="text-[#252821]">{activeRecord.channel_name}</strong></span>}
                    <span>•</span>
                    <span className="inline-flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5 text-[#6E8359]" /> {formatDuration(activeRecord.duration_seconds)}
                    </span>
                    {activeRecord.transcript_language && (
                      <>
                        <span>•</span>
                        <span>Language: <strong className="uppercase">{activeRecord.transcript_language}</strong></span>
                      </>
                    )}
                  </div>

                  {/* Subject & Topic Association Controls (Phase 2E.4) */}
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <select
                      value={activeRecord.subject_id ?? ''}
                      disabled={savingAssoc}
                      onChange={(e) => handleUpdateAssociation(e.target.value ? Number(e.target.value) : null, null)}
                      className="px-2.5 py-1 rounded-lg bg-[#F7F6F2] border border-[#E6E5DF] text-[11px] font-medium text-[#252923] focus:outline-none focus:border-[#7D8F68]"
                      aria-label="Associate lecture with subject"
                    >
                      <option value="">Subject: Unassigned</option>
                      {subjects.map((s) => (
                        <option key={s.id} value={s.id}>{s.name}</option>
                      ))}
                    </select>

                    <select
                      value={activeRecord.topic_id ?? ''}
                      disabled={savingAssoc || !activeRecord.subject_id}
                      onChange={(e) =>
                        handleUpdateAssociation(
                          activeRecord.subject_id ?? null,
                          e.target.value ? Number(e.target.value) : null
                        )
                      }
                      className="px-2.5 py-1 rounded-lg bg-[#F7F6F2] border border-[#E6E5DF] text-[11px] font-medium text-[#252923] focus:outline-none focus:border-[#7D8F68] disabled:opacity-50"
                      aria-label="Associate lecture with topic"
                    >
                      <option value="">Topic: Unassigned</option>
                      {assocTopics.map((t) => (
                        <option key={t.id} value={t.id}>{t.name}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2.5 pt-2 border-t border-[#E6E3DA]">
                  <button
                    onClick={handleCopyNotes}
                    className="px-3.5 py-1.5 rounded-xl bg-white border border-[#E6E3DA] hover:border-[#9CAF88] text-[#252821] text-xs font-semibold transition inline-flex items-center gap-1.5"
                  >
                    {copied ? <Check className="w-3.5 h-3.5 text-[#6E8359]" /> : <Copy className="w-3.5 h-3.5" />}
                    {copied ? 'Copied Notes' : 'Copy Notes'}
                  </button>

                  {activeRecord.source_type === 'youtube_transcript' && (
                    <button
                      onClick={() => handleAnalyze(undefined, true)}
                      disabled={processing}
                      className="px-3.5 py-1.5 rounded-xl bg-[#EEF2EA] hover:bg-[#D6DFCC] text-[#556743] text-xs font-semibold border border-[#D6DFCC] transition inline-flex items-center gap-1.5"
                    >
                      <RefreshCw className={`w-3.5 h-3.5 ${processing ? 'animate-spin' : ''}`} />
                      Regenerate Notes
                    </button>
                  )}

                  {activeRecord.video_id !== 'uploaded' && (
                    <a
                      href={activeRecord.video_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="px-3.5 py-1.5 rounded-xl bg-[#F7F5EF] hover:bg-[#EEF2EA] text-[#252821] text-xs font-semibold border border-[#E6E3DA] transition inline-flex items-center gap-1.5"
                    >
                      Watch on YouTube <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              </div>
            </div>

            {/* Integrated Learning Actions Bar */}
            <div className="pt-4 border-t border-[#E6E3DA] flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => handleGenerateFlashcards()}
                  disabled={generatingCards}
                  className="px-3.5 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition inline-flex items-center gap-1.5 disabled:opacity-50"
                >
                  {generatingCards ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                  {generatingCards ? 'Generating Flashcards...' : ytFlashcards.length > 0 ? `Flashcards Ready (${ytFlashcards.length})` : 'Generate Flashcards'}
                </button>

                {ytFlashcards.length > 0 && (
                  <button
                    type="button"
                    onClick={handlePracticeFlashcards}
                    className="px-3.5 py-2 rounded-xl bg-[#EEF2EA] hover:bg-[#D6DFCC] text-[#556743] border border-[#D6DFCC] text-xs font-semibold transition inline-flex items-center gap-1.5"
                  >
                    <Layers className="w-3.5 h-3.5" /> Practice Flashcards
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => setShowQuizBuilder((prev) => !prev)}
                  className="px-3.5 py-2 rounded-xl bg-white hover:bg-[#F7F5EF] text-[#252821] border border-[#E6E3DA] text-xs font-semibold transition inline-flex items-center gap-1.5"
                >
                  <HelpCircle className="w-3.5 h-3.5 text-[#6E8359]" />
                  {showQuizBuilder ? 'Close Quiz Builder' : 'Generate Adaptive Quiz'}
                </button>

                {ytQuizzes.length > 0 && (
                  <button
                    type="button"
                    onClick={() => handleStartQuiz(ytQuizzes[0].id)}
                    className="px-3.5 py-2 rounded-xl bg-[#EEF2EA] hover:bg-[#D6DFCC] text-[#556743] border border-[#D6DFCC] text-xs font-semibold transition inline-flex items-center gap-1.5"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" /> Start Quiz ({ytQuizzes[0].total_questions} Qs)
                  </button>
                )}
              </div>
            </div>

            {/* Inline Quiz Builder */}
            {showQuizBuilder && (
              <div className="p-4 rounded-xl bg-[#F7F5EF] border border-[#E6E3DA] space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-bold text-[#252821]">Configure Lecture Quiz</span>
                  <span className="text-[11px] text-[#5C6155]">
                    {quizSelectedTopics.length === 0 ? 'Scope: Entire Lecture' : `Selected: ${quizSelectedTopics.join(', ')}`}
                  </span>
                </div>

                {(activeRecord.knowledge_map?.topics || []).length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {(activeRecord.knowledge_map?.topics || []).map((t) => {
                      const active = quizSelectedTopics.includes(t.title);
                      return (
                        <button
                          key={t.id}
                          type="button"
                          onClick={() =>
                            setQuizSelectedTopics((prev) =>
                              active ? prev.filter((x) => x !== t.title) : [...prev, t.title]
                            )
                          }
                          className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition ${
                            active
                              ? 'bg-[#6E8359] text-white border-[#6E8359]'
                              : 'bg-white text-[#5C6155] border-[#E6E3DA]'
                          }`}
                        >
                          {t.title}
                        </button>
                      );
                    })}
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <select
                    value={quizCount}
                    onChange={(e) => setQuizCount(parseInt(e.target.value, 10))}
                    className="bg-white border border-[#E6E3DA] rounded-xl px-3 py-2 text-xs text-[#252821]"
                  >
                    <option value={5}>5 Questions</option>
                    <option value={10}>10 Questions</option>
                    <option value={15}>15 Questions</option>
                  </select>
                  <select
                    value={quizDifficulty}
                    onChange={(e) => setQuizDifficulty(e.target.value as any)}
                    className="bg-white border border-[#E6E3DA] rounded-xl px-3 py-2 text-xs text-[#252821]"
                  >
                    <option value="easy">Easy</option>
                    <option value="medium">Medium</option>
                    <option value="hard">Hard</option>
                  </select>
                  <select
                    value={quizFormat}
                    onChange={(e) => setQuizFormat(e.target.value as any)}
                    className="bg-white border border-[#E6E3DA] rounded-xl px-3 py-2 text-xs text-[#252821]"
                  >
                    <option value="mixed">Mixed Formats</option>
                    <option value="mcq">Single-Choice MCQ</option>
                    <option value="multiple_correct">Multiple Select</option>
                    <option value="true_false">True / False</option>
                    <option value="assertion_reason">Assertion & Reason</option>
                  </select>
                </div>

                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => handleGenerateQuiz()}
                    disabled={generatingQuiz}
                    className="px-4 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50 inline-flex items-center gap-1.5"
                  >
                    {generatingQuiz ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                    {generatingQuiz ? 'Creating Quiz...' : 'Create Lecture Quiz'}
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* 7 Organized Tabs (Knowledge Map integrated into Smart Notes) */}
          <div className="bg-white border border-[#E6E3DA] rounded-2xl p-1.5 flex items-center gap-1 overflow-x-auto">
            {([
              { id: 'overview', label: 'Overview' },
              { id: 'notes', label: 'Smart Notes' },
              { id: '2m', label: `2 Marks (${activeRecord.exam_questions?.two_marks?.length || 0})` },
              { id: '5m', label: `5 Marks (${activeRecord.exam_questions?.five_marks?.length || 0})` },
              { id: '10m', label: `10 Marks (${activeRecord.exam_questions?.ten_marks?.length || 0})` },
              { id: 'ask', label: 'Ask Your Lecture' },
              { id: 'transcript', label: 'Transcript' },
            ] as const).map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`px-4 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition ${
                  activeTab === tab.id
                    ? 'bg-[#6E8359] text-white'
                    : 'text-[#5C6155] hover:bg-[#F7F5EF] hover:text-[#252821]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* TAB 1: OVERVIEW */}
          {activeTab === 'overview' && (
            <div className="space-y-6">
              <div className="p-6 rounded-2xl bg-[#EEF2EA]/70 border border-[#D6DFCC] space-y-3">
                <h3 className="text-sm font-bold text-[#252821] flex items-center gap-2 uppercase tracking-wide">
                  <Sparkles className="w-4 h-4 text-[#6E8359]" /> A. Lecture Overview
                </h3>
                <p className="text-sm text-[#252821] leading-relaxed">
                  {activeRecord.smart_notes?.overview}
                </p>
                {activeRecord.smart_notes?.learning_objectives && activeRecord.smart_notes.learning_objectives.length > 0 && (
                  <div className="pt-2">
                    <span className="text-xs font-semibold text-[#556743] block mb-1.5">Learning Objectives:</span>
                    <ul className="space-y-1 text-xs sm:text-sm text-[#252821]">
                      {activeRecord.smart_notes.learning_objectives.map((obj, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <CheckCircle2 className="w-3.5 h-3.5 text-[#6E8359] flex-shrink-0 mt-0.5" />
                          <span>{obj}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {/* Core Concepts */}
              {activeRecord.smart_notes?.core_concepts && activeRecord.smart_notes.core_concepts.length > 0 && (
                <div className="space-y-3">
                  <h3 className="text-sm font-bold text-[#252821] flex items-center gap-2 uppercase tracking-wide">
                    <Bookmark className="w-4 h-4 text-[#6E8359]" /> B. Core Concepts & Theoretical Foundations
                  </h3>
                  <div className="grid grid-cols-1 gap-3">
                    {activeRecord.smart_notes.core_concepts.map((c, idx) => (
                      <div key={idx} className="figma-card p-5 space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <h4 className="text-sm font-bold text-[#252821]">{c.title}</h4>
                          <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC]">
                            {c.grounding || 'Transcript Grounded'}
                          </span>
                        </div>
                        <p className="text-xs sm:text-sm text-[#5C6155] leading-relaxed">{c.explanation}</p>
                        {c.points && c.points.length > 0 && (
                          <ul className="space-y-1 pl-3 pt-1 text-xs sm:text-sm text-[#252821]">
                            {c.points.map((pt, pi) => (
                              <li key={pi} className="flex items-start gap-2">
                                <span className="text-[#6E8359] font-bold">•</span>
                                <span>{pt}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Key Takeaways */}
              {activeRecord.smart_notes?.key_takeaways && activeRecord.smart_notes.key_takeaways.length > 0 && (
                <div className="figma-card p-5 space-y-2.5">
                  <h3 className="text-sm font-bold text-[#252821] flex items-center gap-2 uppercase tracking-wide">
                    <Award className="w-4 h-4 text-[#6E8359]" /> Key Takeaways for Revision
                  </h3>
                  <ul className="space-y-1.5 text-xs sm:text-sm text-[#252821]">
                    {activeRecord.smart_notes.key_takeaways.map((t, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <span className="text-[#6E8359] font-bold">✓</span>
                        <span>{t}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* TAB 2: SMART NOTES (3-PANEL DIGITAL TEXTBOOK WORKSPACE) */}
          {activeTab === 'notes' && (() => {
            const mapTopics = activeRecord.knowledge_map?.topics || [];
            const activeTopic =
              mapTopics.find((t) => t.id === selectedMapTopicId) ||
              mapTopics[0] ||
              null;
            const totalSubtopics = mapTopics.reduce((sum, t) => sum + (t.subtopics?.length || 0), 0);

            const renderNavPanel = () => (
              <div className="bg-white border border-[#E6E3DA] rounded-2xl p-4 space-y-3">
                <div className="border-b border-[#E6E3DA] pb-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#252821] flex items-center gap-1.5">
                      <GitBranch className="w-3.5 h-3.5 text-[#6E8359]" /> Lecture Contents
                    </h3>
                    <span className="text-[10px] font-semibold text-[#5C6155] bg-[#F7F5EF] px-2 py-0.5 rounded-full border border-[#E6E3DA]">
                      {mapTopics.length} topics • {totalSubtopics} subtopics
                    </span>
                  </div>
                  <p className="text-[11px] font-semibold text-[#556743] mt-1 truncate">
                    {activeRecord.knowledge_map?.root || activeRecord.smart_notes?.subject_area || activeRecord.title}
                  </p>
                </div>

                {mapTopics.length === 0 ? (
                  <p className="text-xs text-[#5C6155] py-3">Topic hierarchy unavailable for this lecture.</p>
                ) : (
                  <div className="space-y-1.5 max-h-[520px] overflow-y-auto pr-0.5">
                    {mapTopics.map((topic, tIdx) => {
                      const isSelected = activeTopic?.id === topic.id;
                      const isOpen = !!expandedMapTopics[topic.id] || isSelected;
                      return (
                        <div
                          key={topic.id}
                          className={`rounded-xl border transition ${
                            isSelected ? 'bg-[#EEF2EA]/70 border-[#9CAF88]' : 'bg-[#FBFAF7] border-[#E6E3DA]'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-1 px-2.5 py-2">
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedMapTopicId(topic.id);
                                setExpandedMapTopics((prev) => ({ ...prev, [topic.id]: !prev[topic.id] }));
                                const el = document.getElementById(`smart-concept-${tIdx}`);
                                el?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                              }}
                              className="flex items-center gap-1.5 text-left min-w-0 flex-1"
                            >
                              {isOpen ? (
                                <ChevronDown className="w-3.5 h-3.5 text-[#556743] flex-shrink-0" />
                              ) : (
                                <ChevronRight className="w-3.5 h-3.5 text-[#8A8F82] flex-shrink-0" />
                              )}
                              <span className={`text-xs truncate ${isSelected ? 'font-bold text-[#252821]' : 'font-semibold text-[#252821]'}`}>
                                {tIdx + 1}. {topic.title}
                              </span>
                            </button>
                            {topic.timestamp && topic.start_seconds != null && (
                              <button
                                type="button"
                                onClick={() => openAtTimestamp(topic.start_seconds!)}
                                className="text-[10px] font-mono text-[#556743] hover:underline flex-shrink-0"
                                title="Watch topic in video"
                              >
                                {topic.timestamp}
                              </button>
                            )}
                          </div>

                          {isOpen && topic.subtopics && topic.subtopics.length > 0 && (
                            <ul className="px-4 pb-2.5 pt-0.5 space-y-1 border-t border-[#E6E3DA]/60">
                              {topic.subtopics.map((st) => (
                                <li key={st.id} className="flex items-center justify-between gap-2 text-[11px] text-[#5C6155]">
                                  <span className="truncate">• {st.title}</span>
                                  {st.timestamp && st.start_seconds != null && (
                                    <button
                                      type="button"
                                      onClick={() => openAtTimestamp(st.start_seconds!)}
                                      className="text-[10px] font-mono text-[#556743] hover:underline flex-shrink-0"
                                    >
                                      {st.timestamp}
                                    </button>
                                  )}
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );

            const renderActionsPanel = () => (
              <div className="bg-white border border-[#E6E3DA] rounded-2xl p-4 space-y-3">
                <div className="border-b border-[#E6E3DA] pb-2.5">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#252821]">
                    Learning Actions
                  </h3>
                  <p className="text-[11px] text-[#556743] font-medium mt-0.5 truncate">
                    {activeTopic ? `Topic: ${activeTopic.title}` : 'Full Lecture'}
                  </p>
                </div>

                <div className="space-y-2">
                  <button
                    type="button"
                    onClick={() => handleGenerateFlashcards(activeTopic?.title)}
                    disabled={generatingCards}
                    className="w-full px-3 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition text-left flex items-center justify-between disabled:opacity-50"
                  >
                    <span>{generatingCards ? 'Generating...' : 'Generate Flashcards'}</span>
                    <Sparkles className="w-3.5 h-3.5" />
                  </button>

                  {ytFlashcards.length > 0 && (
                    <button
                      type="button"
                      onClick={handlePracticeFlashcards}
                      className="w-full px-3 py-2 rounded-xl bg-[#EEF2EA] hover:bg-[#D6DFCC] text-[#556743] border border-[#D6DFCC] text-xs font-semibold transition text-left flex items-center justify-between"
                    >
                      <span>Practice Flashcards ({ytFlashcards.length})</span>
                      <Layers className="w-3.5 h-3.5" />
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={() => handleGenerateQuiz(activeTopic ? [activeTopic.title] : undefined)}
                    disabled={generatingQuiz}
                    className="w-full px-3 py-2 rounded-xl bg-white hover:bg-[#F7F5EF] text-[#252821] border border-[#E6E3DA] text-xs font-semibold transition text-left flex items-center justify-between disabled:opacity-50"
                  >
                    <span>{generatingQuiz ? 'Creating Quiz...' : 'Generate Adaptive Quiz'}</span>
                    <HelpCircle className="w-3.5 h-3.5 text-[#6E8359]" />
                  </button>

                  {ytQuizzes.length > 0 && (
                    <button
                      type="button"
                      onClick={() => handleStartQuiz(ytQuizzes[0].id)}
                      className="w-full px-3 py-2 rounded-xl bg-[#EEF2EA] hover:bg-[#D6DFCC] text-[#556743] border border-[#D6DFCC] text-xs font-semibold transition text-left flex items-center justify-between"
                    >
                      <span>Start Quiz ({ytQuizzes[0].total_questions} Qs)</span>
                      <Play className="w-3.5 h-3.5 fill-current" />
                    </button>
                  )}

                  <div className="pt-2 border-t border-[#E6E3DA] space-y-1.5">
                    <button
                      type="button"
                      onClick={() => setActiveTab('2m')}
                      className="w-full px-3 py-1.5 rounded-lg bg-[#F7F5EF] hover:bg-[#EEF2EA] text-xs font-semibold text-[#252821] text-left"
                    >
                      View 2-Mark Questions ({activeRecord.exam_questions?.two_marks?.length || 0})
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveTab('5m')}
                      className="w-full px-3 py-1.5 rounded-lg bg-[#F7F5EF] hover:bg-[#EEF2EA] text-xs font-semibold text-[#252821] text-left"
                    >
                      View 5-Mark Questions ({activeRecord.exam_questions?.five_marks?.length || 0})
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveTab('10m')}
                      className="w-full px-3 py-1.5 rounded-lg bg-[#F7F5EF] hover:bg-[#EEF2EA] text-xs font-semibold text-[#252821] text-left"
                    >
                      View 10-Mark Questions ({activeRecord.exam_questions?.ten_marks?.length || 0})
                    </button>
                  </div>

                  {activeTopic?.start_seconds != null && activeRecord.video_id !== 'uploaded' && (
                    <button
                      type="button"
                      onClick={() => openAtTimestamp(activeTopic.start_seconds!)}
                      className="w-full px-3 py-2 rounded-xl bg-[#FBFAF7] hover:bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC] text-xs font-semibold transition text-left flex items-center justify-between"
                    >
                      <span>Watch Lecture @ {activeTopic.timestamp}</span>
                      <ExternalLink className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
            );

            return (
              <div className="space-y-4">
                {/* Mobile / Tablet Collapsible Drawers */}
                <div className="flex flex-wrap gap-2 lg:hidden">
                  <button
                    type="button"
                    onClick={() => setShowMobileNav((p) => !p)}
                    className="px-3.5 py-2 rounded-xl bg-white border border-[#E6E3DA] text-xs font-semibold text-[#252821] inline-flex items-center gap-1.5"
                  >
                    <GitBranch className="w-3.5 h-3.5 text-[#6E8359]" />
                    {showMobileNav ? 'Hide Topic Navigation' : `Topic Navigation (${mapTopics.length})`}
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowMobileActions((p) => !p)}
                    className="px-3.5 py-2 rounded-xl bg-white border border-[#E6E3DA] text-xs font-semibold text-[#252821] inline-flex items-center gap-1.5"
                  >
                    <Sparkles className="w-3.5 h-3.5 text-[#6E8359]" />
                    {showMobileActions ? 'Hide Learning Actions' : 'Learning Actions'}
                  </button>
                </div>

                {showMobileNav && <div className="lg:hidden">{renderNavPanel()}</div>}
                {showMobileActions && <div className="lg:hidden">{renderActionsPanel()}</div>}

                {/* Desktop 3-Panel Digital Textbook Layout */}
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
                  {/* Left Panel: Topic Navigation */}
                  <aside className="hidden lg:block lg:col-span-3 sticky top-20">
                    {renderNavPanel()}
                  </aside>

                  {/* Center Panel: Structured Smart Notes */}
                  <div className="lg:col-span-6 space-y-5">
                    {activeRecord.smart_notes?.overview && (
                      <div className="figma-card p-6 space-y-2.5">
                        <div className="flex items-center justify-between gap-2 border-b border-[#E6E3DA] pb-2.5">
                          <h3 className="text-sm font-bold text-[#252821] uppercase tracking-wide">
                            A. Topic Overview & Academic Scope
                          </h3>
                          <span className="text-[10px] font-semibold text-[#556743] bg-[#EEF2EA] px-2.5 py-0.5 rounded-full border border-[#D6DFCC]">
                            {activeRecord.smart_notes?.grounding_summary || 'Transcript Grounded'}
                          </span>
                        </div>
                        <p className="text-xs sm:text-sm text-[#252821] leading-relaxed">
                          {activeRecord.smart_notes.overview}
                        </p>
                      </div>
                    )}

                    {activeRecord.smart_notes?.core_concepts && activeRecord.smart_notes.core_concepts.length > 0 && (
                      <div className="figma-card p-6 space-y-4">
                        <h3 className="text-sm font-bold text-[#252821] uppercase tracking-wide border-b border-[#E6E3DA] pb-2.5">
                          B. Key Concepts & Core Principles
                        </h3>
                        <div className="space-y-4">
                          {activeRecord.smart_notes.core_concepts.map((c, idx) => (
                            <div
                              key={idx}
                              id={`smart-concept-${idx}`}
                              className="p-4 rounded-xl bg-[#FBFAF7] border border-[#E6E3DA] space-y-2 scroll-mt-24"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <h4 className="text-sm font-bold text-[#252821]">{idx + 1}. {c.title}</h4>
                                <div className="flex items-center gap-2">
                                  {c.timestamp && c.start_seconds != null && activeRecord.video_id !== 'uploaded' && (
                                    <button
                                      type="button"
                                      onClick={() => openAtTimestamp(c.start_seconds!)}
                                      className="px-2 py-0.5 rounded bg-[#EEF2EA] text-[#556743] font-mono text-[10px] font-semibold border border-[#D6DFCC]"
                                    >
                                      @ {c.timestamp}
                                    </button>
                                  )}
                                  <span className="text-[10px] text-[#5C6155]">{c.grounding || 'Transcript Grounded'}</span>
                                </div>
                              </div>
                              <p className="text-xs sm:text-sm text-[#252821] leading-relaxed">{c.explanation}</p>
                              {c.technical_terms && c.technical_terms.length > 0 && (
                                <div className="flex flex-wrap gap-1.5 pt-1">
                                  {c.technical_terms.map((term, ti) => (
                                    <span key={ti} className="text-[10px] font-semibold px-2 py-0.5 rounded bg-white border border-[#E6E3DA] text-[#556743]">
                                      {term}
                                    </span>
                                  ))}
                                </div>
                              )}
                              {c.points && c.points.length > 0 && (
                                <ul className="space-y-1 text-xs text-[#5C6155] pt-1">
                                  {c.points.map((pt, pi) => (
                                    <li key={pi} className="flex items-start gap-2">
                                      <span className="text-[#6E8359] font-bold">•</span>
                                      <span>{pt}</span>
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="figma-card p-6 space-y-3">
                      <h3 className="text-sm font-bold text-[#252821] uppercase tracking-wide border-b border-[#E6E3DA] pb-2.5">
                        C. Detailed Academic Explanation
                      </h3>
                      <AcademicMarkdown content={activeRecord.smart_notes?.detailed_notes_markdown || ''} />
                    </div>

                    {activeRecord.smart_notes?.important_definitions && activeRecord.smart_notes.important_definitions.length > 0 && (
                      <div className="figma-card p-6 space-y-3">
                        <h3 className="text-sm font-bold text-[#252821] uppercase tracking-wide border-b border-[#E6E3DA] pb-2.5">
                          D. Important Definitions
                        </h3>
                        <div className="space-y-2.5">
                          {activeRecord.smart_notes.important_definitions.map((d, i) => (
                            <div key={i} className="p-3.5 rounded-xl bg-[#F7F5EF] border border-[#E6E3DA] space-y-1">
                              <div className="flex items-center justify-between">
                                <span className="text-xs font-bold text-[#556743]">{d.term}</span>
                                <span className="text-[10px] text-[#5C6155]">{d.grounding || 'Transcript Grounded'}</span>
                              </div>
                              <p className="text-xs sm:text-sm text-[#252821] leading-relaxed">{d.definition}</p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {(activeRecord.smart_notes?.examples_and_applications?.length || activeRecord.smart_notes?.formulas_and_procedures?.length) ? (
                      <div className="figma-card p-6 space-y-4">
                        <h3 className="text-sm font-bold text-[#252821] uppercase tracking-wide border-b border-[#E6E3DA] pb-2.5">
                          E. Examples, Applications & Procedures
                        </h3>
                        {activeRecord.smart_notes.examples_and_applications && activeRecord.smart_notes.examples_and_applications.length > 0 && (
                          <ul className="space-y-1.5 text-xs sm:text-sm text-[#252821]">
                            {activeRecord.smart_notes.examples_and_applications.map((ex, i) => (
                              <li key={i} className="flex items-start gap-2">
                                <span className="text-[#6E8359] font-bold">•</span>
                                <span>{ex}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                        {activeRecord.smart_notes.formulas_and_procedures && activeRecord.smart_notes.formulas_and_procedures.length > 0 && (
                          <ul className="space-y-1.5 text-xs sm:text-sm text-[#5C6155] pt-2 border-t border-[#E6E3DA]">
                            {activeRecord.smart_notes.formulas_and_procedures.map((fp, i) => (
                              <li key={i} className="flex items-start gap-2">
                                <span className="text-[#6E8359] font-bold">→</span>
                                <span>{fp}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ) : null}

                    {(activeRecord.smart_notes?.key_takeaways?.length || activeRecord.smart_notes?.quick_revision?.keywords?.length || activeRecord.smart_notes?.quick_revision?.confused_concepts?.length) ? (
                      <div className="figma-card p-6 bg-[#EEF2EA]/50 border-[#D6DFCC] space-y-3">
                        <h3 className="text-sm font-bold text-[#252821] uppercase tracking-wide">
                          F. Quick Revision Sheet
                        </h3>
                        {activeRecord.smart_notes.quick_revision?.keywords && activeRecord.smart_notes.quick_revision.keywords.length > 0 && (
                          <div className="flex flex-wrap gap-1.5">
                            {activeRecord.smart_notes.quick_revision.keywords.map((kw, i) => (
                              <span key={i} className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-white border border-[#D6DFCC] text-[#556743]">
                                {kw}
                              </span>
                            ))}
                          </div>
                        )}
                        {activeRecord.smart_notes.key_takeaways && activeRecord.smart_notes.key_takeaways.length > 0 && (
                          <ul className="space-y-1 text-xs sm:text-sm text-[#252821]">
                            {activeRecord.smart_notes.key_takeaways.map((kt, i) => (
                              <li key={i} className="flex items-start gap-2">
                                <span className="text-[#6E8359] font-bold">✓</span>
                                <span>{kt}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                        {activeRecord.smart_notes.quick_revision?.confused_concepts && activeRecord.smart_notes.quick_revision.confused_concepts.length > 0 && (
                          <div className="p-3 rounded-xl bg-white border border-[#E6E3DA] text-xs space-y-1">
                            <span className="font-bold text-[#B45309] block">Frequently Confused Concepts:</span>
                            {activeRecord.smart_notes.quick_revision.confused_concepts.map((cc, i) => (
                              <p key={i} className="text-[#252821]">• {cc}</p>
                            ))}
                          </div>
                        )}
                      </div>
                    ) : null}

                    {/* Timestamped Video References */}
              {activeRecord.smart_notes?.video_references && activeRecord.smart_notes.video_references.length > 0 && (
                <div className="figma-card p-6 space-y-3">
                  <h3 className="text-sm font-bold text-[#252821] uppercase tracking-wide flex items-center gap-2">
                    <Clock className="w-4 h-4 text-[#6E8359]" /> H. Timestamped Video References
                  </h3>
                  <div className="overflow-x-auto rounded-xl border border-[#E6E3DA]">
                    <table className="w-full text-left border-collapse text-xs">
                      <thead>
                        <tr className="bg-[#EEF2EA] border-b border-[#D6DFCC]">
                          <th className="p-3 font-semibold text-[#252821]">Lecture Topic</th>
                          <th className="p-3 font-semibold text-[#252821] text-right">Timestamp</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E6E3DA] bg-white">
                        {activeRecord.smart_notes.video_references.map((ref, idx) => (
                          <tr key={idx} className="hover:bg-[#F7F5EF] transition">
                            <td className="p-3 font-medium text-[#252821]">{ref.topic}</td>
                            <td className="p-3 text-right">
                              <button
                                onClick={() => openAtTimestamp(ref.start_seconds)}
                                disabled={activeRecord.video_id === 'uploaded'}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#EEF2EA] hover:bg-[#9CAF88]/40 text-[#556743] font-mono font-semibold text-xs border border-[#D6DFCC] transition disabled:opacity-50"
                              >
                                {ref.timestamp}
                                {activeRecord.video_id !== 'uploaded' && <ExternalLink className="w-3 h-3" />}
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
                  </div>

                  {/* Right Panel: Learning Actions */}
                  <aside className="hidden lg:block lg:col-span-3 sticky top-20">
                    {renderActionsPanel()}
                  </aside>
                </div>
              </div>
            );
          })()}

          {/* TAB 3: 2 MARKS */}
          {activeTab === '2m' && renderQuestionList(
            activeRecord.exam_questions?.two_marks,
            '2-Mark',
            activeRecord.exam_questions?.insufficient_notes?.two_marks
          )}

          {/* TAB 4: 5 MARKS */}
          {activeTab === '5m' && renderQuestionList(
            activeRecord.exam_questions?.five_marks,
            '5-Mark',
            activeRecord.exam_questions?.insufficient_notes?.five_marks
          )}

          {/* TAB 5: 10 MARKS */}
          {activeTab === '10m' && renderQuestionList(
            activeRecord.exam_questions?.ten_marks,
            '10-Mark',
            activeRecord.exam_questions?.insufficient_notes?.ten_marks
          )}

          {/* TAB 6: ASK YOUR LECTURE */}
          {activeTab === 'ask' && (
            <div className="figma-card p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E6E3DA] pb-3">
                <div>
                  <h3 className="text-sm font-bold text-[#252821] flex items-center gap-2">
                    <MessageSquare className="w-4 h-4 text-[#6E8359]" /> Ask Your Lecture — AI Doubt Clarification
                  </h3>
                  <p className="text-xs text-[#5C6155] mt-0.5">
                    Answers are grounded in this lecture&apos;s transcript and Smart Notes, with timestamp citations.
                  </p>
                </div>

                <div className="flex items-center gap-1.5">
                  {([
                    { id: 'standard', label: 'Standard' },
                    { id: 'simple', label: 'Simple Language' },
                    { id: 'exam_5mark', label: '5-Mark Answer' }
                  ] as const).map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setAskMode(m.id)}
                      className={`px-3 py-1.5 rounded-lg text-[11px] font-semibold border transition ${
                        askMode === m.id
                          ? 'bg-[#6E8359] text-white border-[#6E8359]'
                          : 'bg-[#F7F5EF] text-[#5C6155] border-[#E6E3DA]'
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>

              {askHistory.length === 0 && (
                <div className="flex flex-wrap gap-2">
                  {[
                    'Summarize the core takeaways in simple language.',
                    'Give a real-world example of the main concept.',
                    'Write a 5-mark university answer for the main topic.'
                  ].map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleAskLecture(undefined, prompt)}
                      className="px-3 py-1.5 rounded-xl bg-[#F7F5EF] hover:bg-[#EEF2EA] border border-[#E6E3DA] text-xs text-[#252821] transition"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              )}

              <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
                {askHistory.map((msg, idx) => (
                  <div
                    key={idx}
                    className={`p-4 rounded-2xl text-xs sm:text-sm space-y-2 ${
                      msg.role === 'student'
                        ? 'bg-[#EEF2EA] border border-[#D6DFCC] ml-6'
                        : 'bg-[#FBFAF7] border border-[#E6E3DA] mr-6'
                    }`}
                  >
                    <div className="flex items-center justify-between text-[11px] font-semibold text-[#556743]">
                      <span>{msg.role === 'student' ? 'You' : 'Lecture AI Assistant'}</span>
                      {msg.meta?.grounding && (
                        <span className="px-2 py-0.5 rounded-full bg-white border border-[#D6DFCC]">
                          {msg.meta.grounding}
                        </span>
                      )}
                    </div>
                    <AcademicMarkdown content={msg.content} />
                    {msg.meta?.ai_enriched_note && (
                      <div className="p-2.5 rounded-xl bg-[#FFF2DD]/60 border border-[#FDE2B8] text-xs text-[#252821]">
                        <strong className="text-[#B45309]">AI-Enriched Context:</strong> {msg.meta.ai_enriched_note}
                      </div>
                    )}
                    {msg.meta?.citations && msg.meta.citations.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {msg.meta.citations.map((cit, cIdx) => (
                          <button
                            key={cIdx}
                            type="button"
                            onClick={() => openAtTimestamp(cit.start_seconds)}
                            className="px-2 py-0.5 rounded bg-[#EEF2EA] hover:bg-[#D6DFCC] text-[#556743] font-mono text-[11px] font-semibold border border-[#D6DFCC]"
                          >
                            @ {cit.timestamp}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <form onSubmit={(e) => handleAskLecture(e)} className="flex gap-2.5">
                <input
                  type="text"
                  value={askInput}
                  onChange={(e) => setAskInput(e.target.value)}
                  placeholder="Ask a doubt, request a 5-mark answer, or ask about a timestamp (e.g. 08:30)..."
                  className="flex-1 bg-[#FBFAF7] border border-[#E6E3DA] focus:border-[#6E8359] focus:bg-white rounded-xl px-4 py-2.5 text-xs sm:text-sm text-[#252821] focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={asking || !askInput.trim()}
                  className="px-5 py-2.5 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50 inline-flex items-center gap-1.5"
                >
                  {asking ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                  Ask
                </button>
              </form>
            </div>
          )}

          {/* TAB 7: TRANSCRIPT */}
          {activeTab === 'transcript' && (
            <div className="figma-card p-6 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#E6E3DA] pb-3">
                <h3 className="text-sm font-bold text-[#252821] flex items-center gap-2">
                  <FileText className="w-4 h-4 text-[#6E8359]" /> Full Lecture Transcript
                </h3>
                <div className="relative w-full sm:w-64">
                  <Search className="w-3.5 h-3.5 text-[#8A8F82] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={transcriptQuery}
                    onChange={(e) => setTranscriptQuery(e.target.value)}
                    placeholder="Filter transcript..."
                    className="w-full bg-[#F7F5EF] border border-[#E6E3DA] rounded-xl pl-8 pr-3 py-1.5 text-xs text-[#252821] focus:outline-none focus:border-[#6E8359]"
                  />
                </div>
              </div>

              <div className="max-h-[500px] overflow-y-auto space-y-2 pr-1">
                {filteredTranscript.map((seg, idx) => (
                  <div key={idx} className="flex items-start gap-3 p-2.5 rounded-xl hover:bg-[#F7F5EF] transition text-xs">
                    <button
                      onClick={() => openAtTimestamp(seg.start)}
                      disabled={activeRecord.video_id === 'uploaded'}
                      className="px-2 py-0.5 rounded bg-[#EEF2EA] text-[#556743] font-mono font-semibold text-[11px] flex-shrink-0 border border-[#D6DFCC] hover:bg-[#9CAF88]/40 disabled:opacity-60"
                    >
                      {seg.timestamp}
                    </button>
                    <p className="text-[#252821] leading-relaxed">{seg.text}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : (
        /* PREVIOUSLY PROCESSED VIDEOS LIST */
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#5C6155]">
              Previously Processed Lectures
            </h2>
            <span className="text-xs text-[#8A8F82]">{savedVideos.length} saved</span>
          </div>

          {loadingList ? (
            <div className="figma-card p-8 text-center text-xs text-[#5C6155]">
              Loading saved lectures...
            </div>
          ) : savedVideos.length === 0 ? (
            <div className="figma-card p-10 text-center space-y-2">
              <BookOpen className="w-8 h-8 mx-auto text-[#9CAF88]" />
              <p className="text-sm font-semibold text-[#252821]">No lectures processed yet</p>
              <p className="text-xs text-[#5C6155] max-w-md mx-auto">
                Paste a YouTube university lecture URL above and click Analyze Video to generate Smart Notes and 2/5/10-mark exam questions.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {savedVideos.map((v) => (
                <div
                  key={v.id}
                  onClick={() => handleOpenSaved(v.id)}
                  className="figma-card overflow-hidden cursor-pointer hover:border-[#9CAF88] transition flex flex-col justify-between group"
                >
                  <div>
                    <div className="aspect-video bg-[#F7F5EF] relative overflow-hidden border-b border-[#E6E3DA]">
                      {v.thumbnail_url ? (
                        <img src={v.thumbnail_url} alt={v.title} className="w-full h-full object-cover group-hover:scale-105 transition duration-300" />
                      ) : (
                        <div className="w-full h-full flex items-center justify-center text-[#8A8F82]">
                          <PlaySquare className="w-8 h-8" />
                        </div>
                      )}
                      {v.duration_seconds && (
                        <span className="absolute bottom-2 right-2 px-2 py-0.5 rounded bg-black/75 text-white text-[10px] font-mono">
                          {formatDuration(v.duration_seconds)}
                        </span>
                      )}
                    </div>

                    <div className="p-4 space-y-1.5">
                      <h3 className="text-xs sm:text-sm font-bold text-[#252821] line-clamp-2 leading-snug">
                        {v.title}
                      </h3>
                      <p className="text-[11px] text-[#5C6155] truncate">
                        {v.channel_name || 'YouTube Lecture'}
                      </p>
                    </div>
                  </div>

                  <div className="px-4 py-2.5 border-t border-[#E6E3DA] bg-[#FBFAF7] flex items-center justify-between text-[11px] text-[#5C6155]">
                    <span className="font-medium text-[#556743]">Open Study Notes</span>
                    <button
                      onClick={(e) => handleDeleteSaved(v.id, e)}
                      className="p-1 rounded hover:bg-[#FDF0EE] text-[#8A8F82] hover:text-[#E8412C] transition"
                      title="Delete saved lecture"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

