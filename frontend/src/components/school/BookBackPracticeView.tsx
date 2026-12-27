import React, { useEffect, useState } from 'react';
import {
  Bookmark,
  CheckCircle2,
  Eye,
  EyeOff,
  ShieldAlert,
  ShieldCheck,
  XCircle,
  AlertTriangle,
  Sparkles,
  RefreshCw,
  BookOpen,
  RotateCcw,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { api } from '../../services/api';
import {
  Card,
  Badge,
  Button,
  Select,
  FieldLabel,
  PageHeader,
  CardSkeleton,
  EmptyState,
  ErrorState,
  useToast,
  MathText,
} from '../ui';
import type { BadgeVariant } from '../ui';

const SUBJECTS = ['Science', 'Mathematics', 'Social Science', 'English', 'Tamil'];
const Q_TYPES = [
  'all',
  'multiple_choice',
  'fill_in_the_blanks',
  'short_answer',
  'long_answer',
  'mathematical_problem',
  'true_or_false',
  'match_the_following',
];

const PROVENANCE_META: Record<
  string,
  { label: string; variant: BadgeVariant; verified: boolean; isAi: boolean }
> = {
  TEXTBOOK_VERIFIED: {
    label: 'Academically Validated',
    variant: 'success',
    verified: true,
    isAi: false,
  },
  ANSWER_GUIDE_VERIFIED: {
    label: 'Academically Validated',
    variant: 'success',
    verified: true,
    isAi: false,
  },
  AI_ENRICHED: {
    label: 'AI Answer (Guide-Backed)',
    variant: 'sage',
    verified: false,
    isAi: true,
  },
  AI_GENERATED: {
    label: 'AI Answer (Unverified)',
    variant: 'neutral',
    verified: false,
    isAi: true,
  },
  AI_GENERATED_WITH_GUIDE_SUPPORT: {
    label: 'AI Answer (Guide-Backed)',
    variant: 'sage',
    verified: false,
    isAi: true,
  },
  NEEDS_REVIEW: {
    label: 'Requires Review',
    variant: 'warning',
    verified: false,
    isAi: false,
  },
  ANSWER_UNAVAILABLE: {
    label: 'Answer Unavailable',
    variant: 'neutral',
    verified: false,
    isAi: false,
  },
  NONE: {
    label: 'Answer Unavailable',
    variant: 'neutral',
    verified: false,
    isAi: false,
  },
};

function formatQuestionType(raw: string): string {
  if (!raw) return 'Question';
  return raw
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

interface ParsedAnswerBlock {
  type: 'heading' | 'equation' | 'point' | 'paragraph';
  label?: string;
  text: string;
}

/**
 * Formats an exam-ready answer into structured headings, points, equations, and paragraphs
 * while strictly preserving all mathematical symbols, Tamil Unicode, and wording.
 */
function parseStructuredAnswer(raw: string): ParsedAnswerBlock[] {
  if (!raw) return [];
  const normalized = raw
    .replace(/\r\n/g, '\n')
    .replace(/\s+(?=\(\s*[ivx]+\s*\)\s)/gi, '\n')
    .replace(/\s+(?=\d+\.\s+[A-Z\u0B80-\u0BFF])/g, '\n');

  const lines = normalized
    .split('\n')
    .map((ln) => ln.trim())
    .filter(Boolean);

  return lines.map((line) => {
    // Markdown heading (## or ###) or bold-only heading (**Heading:**)
    const mdHeading = line.match(/^#{2,4}\s+(.+)$/);
    if (mdHeading) {
      return { type: 'heading', text: mdHeading[1].replace(/\*\*/g, '').trim() };
    }

    const boldHeading = line.match(/^\*\*([^*]{2,60})\*\*:?\s*$/);
    if (boldHeading) {
      return { type: 'heading', text: boldHeading[1].replace(/:$/, '').trim() };
    }

    // Labeled academic sections like "Given:", "Formula:", "Step 1:", "Answer:", "Conclusion:"
    const labeled = line.match(
      /^(?:\*\*)?(Given|To Find|Formula|Equation|Step\s+\d+|Solution|Calculation|Result|Final Answer|Answer|Conclusion|Definition|Key Points?|Explanation|Proof)(?:\*\*)?\s*:\s*(.*)$/i
    );
    if (labeled) {
      const rest = labeled[2].replace(/\*\*/g, '').trim();
      if (!rest) {
        return { type: 'heading', text: labeled[1] };
      }
      return { type: 'point', label: `${labeled[1]}:`, text: rest };
    }

    // Standalone mathematical equation line
    const looksLikeEquation =
      line.length <= 90 &&
      /[=≈≤≥≠±×÷√∑∫→⇌]/.test(line) &&
      !/^(The|This|A|An|In|It|When|Where|Because|Since)\s/i.test(line) &&
      (line.match(/\s+/g) || []).length <= 10;
    if (looksLikeEquation) {
      return { type: 'equation', text: line.replace(/\*\*/g, '') };
    }

    // Bullet or numbered list item
    const bulletMatch = line.match(/^([-•*]|\d+\.|\([a-z0-9ivx]+\))\s+(.+)$/i);
    if (bulletMatch) {
      return {
        type: 'point',
        label: bulletMatch[1],
        text: bulletMatch[2].replace(/\*\*/g, ''),
      };
    }

    return { type: 'paragraph', text: line.replace(/\*\*/g, '') };
  });
}

interface BookBackProps {
  initialSubject?: string;
  initialChapterId?: string;
}

export const BookBackPracticeView: React.FC<BookBackProps> = ({
  initialSubject,
  initialChapterId,
}) => {
  const { showToast } = useToast();
  const [subject, setSubject] = useState(initialSubject || 'Science');
  const [chapters, setChapters] = useState<any[]>([]);
  const [chapterId, setChapterId] = useState(initialChapterId || 'all');
  const [questionType, setQuestionType] = useState('all');
  const [practiceFilter, setPracticeFilter] = useState<
    'all' | 'unanswered' | 'revision' | 'incorrect'
  >('all');
  const [items, setItems] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [resolvedAnswers, setResolvedAnswers] = useState<Record<string, any>>({});
  const [generatingMap, setGeneratingMap] = useState<Record<string, boolean>>({});
  const [genErrorMap, setGenErrorMap] = useState<Record<string, string | null>>({});
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [showReviewQueue, setShowReviewQueue] = useState(false);

  useEffect(() => {
    if (initialSubject && initialSubject !== subject) {
      setSubject(initialSubject);
    }
  }, [initialSubject]);

  useEffect(() => {
    let active = true;
    api.getSchoolChapters(subject).then((res) => {
      if (!active) return;
      const list = res.chapters || [];
      setChapters(list);
      if (initialChapterId && list.some((c: any) => c.chapter_id === initialChapterId)) {
        setChapterId(initialChapterId);
      } else {
        setChapterId('all');
      }
    });
    return () => {
      active = false;
    };
  }, [subject, initialChapterId]);

  const loadQuestions = async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await api.getSchoolBookBack({
        subject,
        chapter_id: chapterId,
        question_type: questionType,
        only_incorrect: practiceFilter === 'incorrect' ? 'true' : undefined,
        unanswered_only: practiceFilter === 'unanswered' ? 'true' : undefined,
        for_revision: practiceFilter === 'revision' ? 'true' : undefined,
        limit: 40,
      });
      setItems(res.items || []);
      setTotal(res.total || 0);
    } catch (err: any) {
      setLoadError(err.message || 'Could not load book-back exercises.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadQuestions();
  }, [subject, chapterId, questionType, practiceFilter]);

  const fetchIntelligentAnswer = async (
    q: any,
    opts: { force_regenerate?: boolean; improve_verified?: boolean } = {}
  ) => {
    const qid = q.question_id;
    setGeneratingMap((prev) => ({ ...prev, [qid]: true }));
    setGenErrorMap((prev) => ({ ...prev, [qid]: null }));
    try {
      const data = await api.resolveSchoolBookBackAnswer(qid, opts);
      setResolvedAnswers((prev) => ({ ...prev, [qid]: data }));
    } catch (err: any) {
      setGenErrorMap((prev) => ({
        ...prev,
        [qid]: err.message || 'Unable to generate an exam-ready answer right now.',
      }));
    } finally {
      setGeneratingMap((prev) => ({ ...prev, [qid]: false }));
    }
  };

  const handleToggleReveal = (q: any) => {
    const qid = q.question_id;
    const nextRevealed = !revealed[qid];
    setRevealed((prev) => ({ ...prev, [qid]: nextRevealed }));

    // AI-First: automatically fetch cached or freshly generated exam-ready answer on reveal
    if (nextRevealed && !resolvedAnswers[qid] && !generatingMap[qid]) {
      fetchIntelligentAnswer(q, { improve_verified: true });
    }
  };

  const markPractice = async (q: any, statusVal: 'completed' | 'incorrect' | 'revision') => {
    try {
      await api.recordSchoolQuestionPractice(q.question_id, {
        subject: q.subject,
        chapter_id: q.chapter_id,
        question_source: 'book_back',
        status: statusVal,
      });
      const label =
        statusVal === 'completed'
          ? 'Marked as practiced'
          : statusVal === 'revision'
          ? 'Saved for revision'
          : 'Marked incorrect for review';
      showToast(`Q${q.question_number}: ${label}.`);
      await loadQuestions();
    } catch (err: any) {
      showToast(err.message || 'Could not save practice status.', 'error');
    }
  };

  const hasActiveFilters =
    chapterId !== 'all' || questionType !== 'all' || practiceFilter !== 'all';

  const resetFilters = () => {
    setChapterId('all');
    setQuestionType('all');
    setPracticeFilter('all');
  };

  return (
    <div className="space-y-6 pb-12 min-w-0">
      <PageHeader
        title="Book-Back Practice"
        description="Practice Class 10 Samacheer Kalvi textbook exercises with textbook-faithful questions, verified guide solutions, and structured exam-ready answers."
      />

      {/* Filter Bar */}
      <Card padding="md" className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          <div>
            <FieldLabel htmlFor="bb-subject">Subject</FieldLabel>
            <Select
              id="bb-subject"
              aria-label="Subject"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
            >
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <FieldLabel htmlFor="bb-chapter">Chapter</FieldLabel>
            <Select
              id="bb-chapter"
              aria-label="Chapter"
              value={chapterId}
              onChange={(e) => setChapterId(e.target.value)}
            >
              <option value="all">All Chapters ({chapters.length})</option>
              {chapters.map((c) => (
                <option key={c.chapter_id} value={c.chapter_id}>
                  Ch {c.chapter_number}: {c.chapter_title}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <FieldLabel htmlFor="bb-type">Question Type</FieldLabel>
            <Select
              id="bb-type"
              aria-label="Question type"
              value={questionType}
              onChange={(e) => setQuestionType(e.target.value)}
            >
              {Q_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t === 'all' ? 'All Question Types' : formatQuestionType(t)}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <FieldLabel htmlFor="bb-status">Practice Status</FieldLabel>
            <Select
              id="bb-status"
              aria-label="Practice filter"
              value={practiceFilter}
              onChange={(e) => setPracticeFilter(e.target.value as any)}
            >
              <option value="all">All Practice Statuses</option>
              <option value="unanswered">Unanswered Only</option>
              <option value="revision">Marked for Revision</option>
              <option value="incorrect">Marked Incorrect</option>
            </Select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-[#E6E5DF] text-xs text-[#5A5E55]">
          <span className="tabular-nums">
            Showing <strong className="font-semibold text-[#252923]">{items.length}</strong> of{' '}
            <strong className="font-semibold text-[#252923]">{total}</strong> matching book-back questions
          </span>
          {hasActiveFilters && (
            <Button
              variant="ghost"
              size="sm"
              onClick={resetFilters}
              leftIcon={<RotateCcw className="w-3.5 h-3.5" />}
            >
              Reset filters
            </Button>
          )}
        </div>
      </Card>

      {/* Question Cards (Verified Practice vs. Collapsible Review Queue) */}
      {loadError ? (
        <ErrorState message={loadError} onRetry={loadQuestions} />
      ) : loading ? (
        <div className="space-y-4">
          {[1, 2, 3].map((i) => (
            <CardSkeleton key={i} lines={4} />
          ))}
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<BookOpen className="w-5 h-5" />}
          title="No matching book-back questions"
          description="Try selecting a different chapter, question type, or practice status filter."
          action={
            hasActiveFilters ? (
              <Button variant="secondary" size="sm" onClick={resetFilters}>
                Clear filters
              </Button>
            ) : undefined
          }
        />
      ) : (() => {
        const isGatedForReview = (q: any) =>
          q.eligible_for_ai_answer === false ||
          q.question_verification_status === 'NEEDS_REVIEW' ||
          q.question_verification_status === 'REJECTED';

        const verifiedItems = items.filter((q) => !isGatedForReview(q));
        const reviewItems = items.filter((q) => isGatedForReview(q));

        const renderCard = (q: any) => {
            const qid = q.question_id;
            const resolved = resolvedAnswers[qid];
            const isGenerating = !!generatingMap[qid];
            const genError = genErrorMap[qid];
            const gated = isGatedForReview(q);

            const effectiveProvKey =
              resolved?.provenance ||
              q.cached_provenance ||
              q.answer_provenance ||
              'ANSWER_UNAVAILABLE';
            const prov = PROVENANCE_META[effectiveProvKey] || PROVENANCE_META.ANSWER_UNAVAILABLE;

            const qVerStatus = q.question_verification_status || 'AUTO_VERIFIED';
            const qVerBadge =
              qVerStatus === 'STRUCTURE_VERIFIED' || qVerStatus === 'OCR_VERIFIED' || qVerStatus === 'AUTO_VERIFIED'
                ? { label: 'Question Verified', variant: 'success' as BadgeVariant }
                : qVerStatus === 'OCR_EXTRACTED'
                ? { label: 'OCR Extracted', variant: 'neutral' as BadgeVariant }
                : qVerStatus === 'REJECTED'
                ? { label: 'Rejected', variant: 'danger' as BadgeVariant }
                : { label: 'Requires Review', variant: 'warning' as BadgeVariant };

            const isRevealed = !!revealed[qid];
            const needsQualityReview =
              gated ||
              q.content_quality_status === 'NEEDS_REVIEW' ||
              q.question_fidelity_status === 'NEEDS_REVIEW';
            const displayQuestionText = q.formatted_question_text || q.question_text || '';
            const displayAnswerText = resolved?.answer_text ?? '';
            const answerBlocks = parseStructuredAnswer(displayAnswerText);

            return (
              <article
                key={qid}
                className="bg-white border border-[#E6E5DF] rounded-2xl p-5 sm:p-6 shadow-card space-y-5 transition-colors hover:border-[#D6D4CC]"
              >
                {/* Card Header Metadata */}
                <div className="flex flex-wrap items-center justify-between gap-2.5 pb-3.5 border-b border-[#E6E5DF]/80">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="px-2.5 py-1 rounded-lg bg-[#EEF1E8] border border-[#D8DFCE] text-[#252923] font-semibold tabular-nums">
                      Q{q.question_number}
                    </span>
                    <span className="font-medium text-[#4F5D3F]">
                      {formatQuestionType(q.question_type)}
                    </span>
                    {q.marks && (
                      <>
                        <span className="text-[#A0AD8B]" aria-hidden="true">·</span>
                        <span className="text-[#5A5E55] tabular-nums">{q.marks} Marks</span>
                      </>
                    )}
                    <span className="text-[#A0AD8B]" aria-hidden="true">·</span>
                    <span className="text-[#5A5E55] break-words">{q.chapter_title}</span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <Badge variant={qVerBadge.variant}>{qVerBadge.label}</Badge>
                    {!gated && (
                      <Badge
                        variant={
                          !resolved && effectiveProvKey === 'ANSWER_UNAVAILABLE'
                            ? 'neutral'
                            : prov.variant
                        }
                        icon={
                          prov.verified ? (
                            <ShieldCheck className="w-3 h-3 text-[#4F5D3F]" />
                          ) : prov.isAi || (!resolved && effectiveProvKey === 'ANSWER_UNAVAILABLE') ? (
                            <Sparkles className="w-3 h-3 text-[#7D8F68]" />
                          ) : undefined
                        }
                      >
                        {!resolved && effectiveProvKey === 'ANSWER_UNAVAILABLE'
                          ? 'AI Answer Ready'
                          : prov.label}
                      </Badge>
                    )}
                    <span className="text-[#777A72] tabular-nums">Page {q.source_page}</span>
                  </div>
                </div>

                {/* Quality Review Flag if Corrupted Symbols or Incomplete Options Detected */}
                {needsQualityReview && (
                  <div className="p-3.5 rounded-xl bg-[#FEF9EE] border border-[#F0D9A8] flex items-start gap-2.5 text-xs text-[#8A5A00] leading-relaxed">
                    <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" aria-hidden="true" />
                    <div className="space-y-1">
                      <p className="font-medium">
                        Flagged for OCR / Structure Review (Textbook Page {q.source_page}).
                      </p>
                      {q.validation_issues?.length > 0 ? (
                        <p>{q.validation_issues.join(' · ')}</p>
                      ) : (
                        <p>
                          Source extraction contains symbols or formatting artefacts. Cross-check with your printed textbook.
                        </p>
                      )}
                    </div>
                  </div>
                )}

                {/* Question Text (exact textbook wording preserved, KaTeX math rendering) */}
                <div className="text-[15px] text-[#252923] leading-[1.75] whitespace-pre-line academic-prose font-normal">
                  <MathText text={displayQuestionText} />
                </div>

                {/* Multiple Choice Options */}
                {q.options?.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                    {q.options.map((opt: string, i: number) => (
                      <div
                        key={i}
                        className="px-4 py-3 rounded-xl bg-[#FBFAF7] text-[14px] text-[#252923] border border-[#E6E5DF] leading-relaxed break-words"
                      >
                        <MathText text={opt} />
                      </div>
                    ))}
                  </div>
                )}

                {/* Revealed Answer Panel */}
                {isRevealed && (
                  <div className="p-4 sm:p-5 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF] space-y-4 animate-expand-in">
                    {isGenerating ? (
                      <div className="py-6 flex items-center justify-center gap-3 text-[13px] text-[#5A5E55]">
                        <div className="w-4 h-4 border-2 border-[#7D8F68] border-t-transparent rounded-full animate-spin" />
                        <span>Preparing structured exam-ready answer...</span>
                      </div>
                    ) : (
                      <>
                        {/* Answer Header with Provenance & Retry */}
                        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#E6E5DF]">
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge
                              variant={prov.variant}
                              icon={
                                prov.verified ? (
                                  <ShieldCheck className="w-3.5 h-3.5 text-[#4F5D3F]" />
                                ) : prov.isAi ? (
                                  <Sparkles className="w-3.5 h-3.5 text-[#7D8F68]" />
                                ) : (
                                  <ShieldAlert className="w-3.5 h-3.5 text-[#8A5A00]" />
                                )
                              }
                            >
                              {prov.label}
                            </Badge>
                            {resolved?.cached && (
                              <Badge variant="outline">Cached</Badge>
                            )}
                          </div>

                          {!gated && (genError ||
                            resolved?.diagnostic ||
                            resolved?.provenance === 'ANSWER_UNAVAILABLE') && (
                            <Button
                              variant="secondary"
                              size="sm"
                              onClick={() =>
                                fetchIntelligentAnswer(q, {
                                  force_regenerate: true,
                                  improve_verified: true,
                                })
                              }
                              leftIcon={<RefreshCw className="w-3 h-3" />}
                            >
                              Retry
                            </Button>
                          )}
                        </div>

                        {/* Error or Diagnostic Notice */}
                        {(genError || resolved?.diagnostic) && (
                          <div className="p-3 rounded-xl bg-[#FEF9EE] border border-[#F0D9A8] text-xs text-[#8A5A00] flex items-start gap-2.5 leading-relaxed">
                            <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" aria-hidden="true" />
                            <span>{genError || resolved.diagnostic}</span>
                          </div>
                        )}

                        {/* Structured Exam-Ready Answer Body */}
                        {answerBlocks.length > 0 ? (
                          <div className="space-y-3 academic-prose">
                            {effectiveProvKey === 'NEEDS_REVIEW' && (
                              <p className="text-xs text-[#8A5A00] bg-[#FEF9EE] border border-[#F0D9A8] rounded-xl px-3.5 py-2.5 leading-relaxed">
                                This answer is marked for review — verify key steps, formulas, and facts against your textbook.
                              </p>
                            )}
                            <div className="space-y-2.5 text-[14px] text-[#252923] leading-[1.75]">
                              {answerBlocks.map((block, idx) => {
                                if (block.type === 'heading') {
                                  return (
                                    <h4
                                      key={idx}
                                      className="text-[13px] font-semibold text-[#4F5D3F] pt-2 first:pt-0"
                                    >
                                      {block.text}
                                    </h4>
                                  );
                                }
                                if (block.type === 'equation') {
                                  return (
                                    <div
                                      key={idx}
                                      className="px-3.5 py-2 rounded-lg bg-white border border-[#E6E5DF] font-mono text-[13px] text-[#252923] overflow-x-auto"
                                    >
                                      {block.text}
                                    </div>
                                  );
                                }
                                if (block.type === 'point') {
                                  return (
                                    <div key={idx} className="flex items-baseline gap-2 pl-1">
                                      {block.label && (
                                        <span className="font-semibold text-[#252923] flex-shrink-0">
                                          {block.label}
                                        </span>
                                      )}
                                      <MathText text={block.text} />
                                    </div>
                                  );
                                }
                                return (
                                  <p key={idx}>
                                    <MathText text={block.text} />
                                  </p>
                                );
                              })}
                            </div>
                          </div>
                        ) : (
                          <p className="text-[13px] text-[#5A5E55]">
                            {gated
                              ? 'AI answer generation is paused until this question passes OCR and structure verification.'
                              : 'Unable to produce an answer right now. Click Retry above once the AI service is configured and available.'}
                          </p>
                        )}

                        {/* Supplementary Explanation */}
                        {resolved?.supplementary_explanation && (
                          <div className="p-3.5 rounded-xl bg-white border border-[#E6E5DF] space-y-1.5 text-xs">
                            <p className="font-semibold text-[#252923]">
                              Supplementary Syllabus Explanation (AI)
                            </p>
                            <p className="text-[#5A5E55] leading-relaxed whitespace-pre-line academic-prose">
                              {resolved.supplementary_explanation}
                            </p>
                          </div>
                        )}

                        {/* Source References & AI Contributions Footer */}
                        <div className="pt-3.5 border-t border-[#E6E5DF] grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                          <div className="space-y-1.5">
                            <p className="font-semibold text-[#252923] flex items-center gap-1.5">
                              <BookOpen className="w-3.5 h-3.5 text-[#7D8F68]" aria-hidden="true" />
                              <span>Source References</span>
                            </p>
                            {resolved?.source_references?.length > 0 ? (
                              <ul className="list-disc pl-4 space-y-1 text-[#5A5E55]">
                                {resolved.source_references.map((src: any, idx: number) => (
                                  <li key={idx}>{src.label}</li>
                                ))}
                              </ul>
                            ) : (
                              <ul className="list-disc pl-4 space-y-1 text-[#5A5E55]">
                                <li>
                                  Class 10 {q.subject} Textbook, Page {q.source_page}
                                </li>
                                {q.answer_source_page && (
                                  <li>Answer Guide, Page {q.answer_source_page}</li>
                                )}
                              </ul>
                            )}
                          </div>

                          {resolved?.ai_contributions?.length > 0 && (
                            <div className="space-y-1.5">
                              <p className="font-semibold text-[#252923] flex items-center gap-1.5">
                                <Sparkles className="w-3.5 h-3.5 text-[#7D8F68]" aria-hidden="true" />
                                <span>AI Contribution</span>
                              </p>
                              <ul className="list-disc pl-4 space-y-1 text-[#5A5E55]">
                                {resolved.ai_contributions.map((c: string, idx: number) => (
                                  <li key={idx}>{c}</li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                )}

                {/* Action Bar */}
                <div className="flex flex-wrap items-center justify-between gap-3 pt-3.5 border-t border-[#E6E5DF]/80">
                  <Button
                    variant={isRevealed ? 'subtle' : 'secondary'}
                    size="sm"
                    disabled={gated}
                    onClick={() => handleToggleReveal(q)}
                    aria-expanded={isRevealed}
                    leftIcon={
                      gated ? (
                        <ShieldAlert className="w-3.5 h-3.5" />
                      ) : isRevealed ? (
                        <EyeOff className="w-3.5 h-3.5" />
                      ) : (
                        <Eye className="w-3.5 h-3.5" />
                      )
                    }
                  >
                    {gated
                      ? 'Verification Required'
                      : isRevealed
                      ? 'Hide Answer'
                      : 'Reveal Answer'}
                  </Button>

                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      variant={q.student_status === 'completed' ? 'primary' : 'secondary'}
                      size="sm"
                      aria-pressed={q.student_status === 'completed'}
                      onClick={() => markPractice(q, 'completed')}
                      leftIcon={<CheckCircle2 className="w-3.5 h-3.5" />}
                    >
                      {q.student_status === 'completed' ? 'Practiced' : 'Mark Practiced'}
                    </Button>

                    <Button
                      variant="warning"
                      size="sm"
                      aria-pressed={q.student_status === 'revision'}
                      onClick={() => markPractice(q, 'revision')}
                      className={
                        q.student_status === 'revision'
                          ? '!bg-[#FEF9EE] !border-[#F0D9A8] !text-[#8A5A00]'
                          : ''
                      }
                      leftIcon={<Bookmark className="w-3.5 h-3.5" />}
                    >
                      {q.student_status === 'revision' ? 'For Revision' : 'Mark for Revision'}
                    </Button>

                    <Button
                      variant="danger"
                      size="sm"
                      aria-pressed={q.student_status === 'incorrect'}
                      onClick={() => markPractice(q, 'incorrect')}
                      className={
                        q.student_status === 'incorrect'
                          ? '!bg-[#FDF2F0] !border-[#F5C6BF] !text-[#C23522]'
                          : ''
                      }
                      leftIcon={<XCircle className="w-3.5 h-3.5" />}
                    >
                      {q.student_status === 'incorrect' ? 'Incorrect' : 'Mark Incorrect'}
                    </Button>
                  </div>
                </div>
              </article>
            );
        };

        return (
          <div className="space-y-4">
            {verifiedItems.length === 0 && reviewItems.length > 0 && (
              <div className="p-4 rounded-2xl bg-[#FEF9EE] border border-[#F0D9A8] flex items-start gap-3 text-xs text-[#8A5A00] leading-relaxed">
                <ShieldAlert className="w-4 h-4 flex-shrink-0 mt-0.5" aria-hidden="true" />
                <span>
                  All {reviewItems.length} matching question{reviewItems.length === 1 ? '' : 's'} in this view require OCR or structure verification before standard practice and AI answer generation. Expand the review queue below to inspect them alongside their textbook page references.
                </span>
              </div>
            )}

            {verifiedItems.map(renderCard)}

            {reviewItems.length > 0 && (
              <div className="pt-2 space-y-3">
                <button
                  type="button"
                  aria-expanded={showReviewQueue}
                  onClick={() => setShowReviewQueue((v) => !v)}
                  className="w-full p-4 rounded-2xl bg-[#FEF9EE] border border-[#F0D9A8] flex items-center justify-between gap-3 text-left transition-colors hover:bg-[#FEF3D7]"
                >
                  <div className="flex items-center gap-2.5 text-[13px] text-[#8A5A00] font-medium">
                    <ShieldAlert className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
                    <span>
                      {reviewItems.length} question{reviewItems.length === 1 ? '' : 's'} routed to OCR &amp; Structure Review Queue (AI answer generation paused)
                    </span>
                  </div>
                  {showReviewQueue ? (
                    <ChevronUp className="w-4 h-4 text-[#8A5A00] flex-shrink-0" />
                  ) : (
                    <ChevronDown className="w-4 h-4 text-[#8A5A00] flex-shrink-0" />
                  )}
                </button>

                {showReviewQueue && (
                  <div className="space-y-4 animate-expand-in">
                    {reviewItems.map(renderCard)}
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })()}
    </div>
  );
};
