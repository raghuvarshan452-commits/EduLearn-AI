import React, { useEffect, useState } from 'react';
import {
  Award,
  Info,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  ShieldAlert,
  FileText,
} from 'lucide-react';
import { api } from '../../services/api';
import {
  Card,
  Badge,
  Tabs,
  Select,
  FieldLabel,
  PageHeader,
  CardSkeleton,
  EmptyState,
  ErrorState,
} from '../ui';
import type { BadgeVariant } from '../ui';

const SUBJECTS = ['all', 'Mathematics', 'Science', 'English', 'Social Science', 'Tamil'];
const PRIORITIES = ['HIGH PRIORITY', 'MEDIUM PRIORITY', 'ADDITIONAL PRACTICE', 'all'];
const MARKS_OPTS = ['all', '1', '2', '4', '5', '7', '8'];

const PRIORITY_META: Record<string, { label: string; variant: BadgeVariant }> = {
  'HIGH PRIORITY': {
    label: 'High Priority',
    variant: 'success',
  },
  'MEDIUM PRIORITY': {
    label: 'Medium Priority',
    variant: 'sage',
  },
  'ADDITIONAL PRACTICE': {
    label: 'Additional Practice',
    variant: 'neutral',
  },
};

function formatSourcePath(sourceDoc: string): string {
  if (!sourceDoc) return 'Official TN DGE Paper';
  const parts = sourceDoc.split(/[\\/]/);
  return parts[parts.length - 1] || sourceDoc;
}

interface ImportantProps {
  initialSubject?: string;
}

export const ImportantQuestionsView: React.FC<ImportantProps> = ({ initialSubject }) => {
  const [subject, setSubject] = useState(initialSubject || 'all');
  const [priority, setPriority] = useState('HIGH PRIORITY');
  const [marks, setMarks] = useState('all');
  const [payload, setPayload] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedWhy, setExpandedWhy] = useState<Record<string, boolean>>({});
  const [showReviewQueue, setShowReviewQueue] = useState(false);

  useEffect(() => {
    if (initialSubject && SUBJECTS.includes(initialSubject)) {
      setSubject(initialSubject);
    }
  }, [initialSubject]);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getSchoolImportantQuestions({
        subject,
        priority_category: priority,
        marks,
        limit: 50,
      });
      setPayload(res);
    } catch (err: any) {
      setError(err.message || 'Unable to load prioritized exam questions.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [subject, priority, marks]);

  const allItems: any[] = payload?.items || [];
  const cleanItems = allItems.filter((q) => q.content_quality_status !== 'NEEDS_REVIEW');
  const reviewItems = allItems.filter((q) => q.content_quality_status === 'NEEDS_REVIEW');

  const toggleWhy = (qid: string) => {
    setExpandedWhy((prev) => ({ ...prev, [qid]: !prev[qid] }));
  };

  const renderQuestionCard = (q: any, isReviewItem: boolean) => {
    const prioMeta = PRIORITY_META[q.priority_category] || {
      label: q.priority_category,
      variant: 'neutral' as BadgeVariant,
    };
    const isExpanded = !!expandedWhy[q.question_id];

    return (
      <article
        key={q.question_id}
        className="bg-white border border-[#E6E5DF] rounded-2xl p-5 sm:p-6 shadow-card space-y-4 transition-colors hover:border-[#D6D4CC]"
      >
        {/* Top Metadata Row */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 pb-3.5 border-b border-[#E6E5DF]/80">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge variant={prioMeta.variant} dot className="tabular-nums">
              {prioMeta.label} · {q.priority_score}
            </Badge>
            <span className="font-semibold text-[#252923]">{q.subject}</span>
            <span className="text-[#A0AD8B]" aria-hidden="true">·</span>
            <span className="text-[#5A5E55] tabular-nums">{q.marks} Marks</span>
            <span className="text-[#A0AD8B]" aria-hidden="true">·</span>
            <span className="text-[#5A5E55] tabular-nums">Public Exam {q.exam_year}</span>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs text-[#5A5E55]">
            {isReviewItem && <Badge variant="warning">Needs Review</Badge>}
            <span className="break-words tabular-nums">
              {q.mapped_chapter_title || 'Unmapped Chapter'} · Page {q.source_page}
            </span>
          </div>
        </div>

        {/* Review Notice for Flagged OCR Artefacts */}
        {isReviewItem && (
          <div className="p-3.5 rounded-xl bg-[#FEF9EE] border border-[#F0D9A8] flex items-start gap-2.5 text-xs text-[#8A5A00] leading-relaxed">
            <ShieldAlert className="w-4 h-4 flex-shrink-0 mt-0.5" aria-hidden="true" />
            <span>
              Routed to Needs Review due to source OCR symbol artefacts. Original text is shown unmodified; verify directly against the official question paper (Page {q.source_page}, Q{q.question_number}).
            </span>
          </div>
        )}

        {/* Question Text */}
        <div className="text-[15px] text-[#252923] leading-[1.75] whitespace-pre-line academic-prose">
          {q.question_text}
        </div>

        {/* Expandable Prioritization Rationale & Source */}
        <div className="pt-1">
          <button
            type="button"
            aria-expanded={isExpanded}
            onClick={() => toggleWhy(q.question_id)}
            className="text-xs font-medium text-[#4F5D3F] hover:text-[#252923] inline-flex items-center gap-1.5 py-1 rounded-lg transition-colors"
          >
            {isExpanded ? (
              <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" />
            ) : (
              <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
            )}
            <span>
              {isExpanded
                ? 'Hide prioritization rationale & source'
                : 'Why prioritized & source citation'}
            </span>
          </button>

          {isExpanded && (
            <div className="mt-2.5 p-4 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF] space-y-2.5 text-xs animate-expand-in">
              {(q.ranking_explanation?.factors || []).length > 0 && (
                <ul className="list-disc pl-4 space-y-1.5 text-[#252923] leading-relaxed">
                  {q.ranking_explanation.factors.map((f: string, idx: number) => (
                    <li key={idx}>{f}</li>
                  ))}
                </ul>
              )}
              <div className="flex items-start gap-2 text-[#5A5E55] pt-2 border-t border-[#E6E5DF]">
                <FileText className="w-3.5 h-3.5 text-[#7D8F68] flex-shrink-0 mt-0.5" aria-hidden="true" />
                <span className="break-words tabular-nums">
                  Source:{' '}
                  <strong className="text-[#252923] font-medium">
                    {formatSourcePath(q.source_document)}
                  </strong>{' '}
                  (Page {q.source_page}, Q{q.question_number})
                </span>
              </div>
            </div>
          )}
        </div>
      </article>
    );
  };

  return (
    <div className="space-y-6 pb-12 min-w-0">
      <PageHeader
        title="Important Questions"
        description="Evidence-based preparation priorities derived from official TN DGE Class 10 Public Examinations (2021–2026)."
      />

      {/* Filters & Methodology Notice */}
      <Card padding="md" className="space-y-4">
        <div className="p-3.5 rounded-xl bg-[#EEF1E8]/80 border border-[#D8DFCE] flex items-start gap-2.5 text-xs text-[#252923] leading-relaxed">
          <Info className="w-4 h-4 text-[#4F5D3F] flex-shrink-0 mt-0.5" aria-hidden="true" />
          <span>
            {payload?.disclaimer ||
              'Preparation priorities are derived strictly from historical Tamil Nadu State Board Public Examination papers. Historical trends do not guarantee future examination questions.'}
          </span>
        </div>

        <Tabs
          ariaLabel="Priority categories"
          value={priority}
          onChange={(val) => setPriority(val)}
          options={PRIORITIES.map((p) => ({
            value: p,
            label: p === 'all' ? 'All Priorities' : PRIORITY_META[p]?.label || p,
          }))}
        />

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div>
            <FieldLabel htmlFor="imp-subject">Subject</FieldLabel>
            <Select
              id="imp-subject"
              aria-label="Filter by subject"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
            >
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>
                  {s === 'all' ? 'All Subjects' : s}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <FieldLabel htmlFor="imp-marks">Marks Weightage</FieldLabel>
            <Select
              id="imp-marks"
              aria-label="Filter by marks"
              value={marks}
              onChange={(e) => setMarks(e.target.value)}
            >
              {MARKS_OPTS.map((m) => (
                <option key={m} value={m}>
                  {m === 'all' ? 'All Marks' : `${m} Marks`}
                </option>
              ))}
            </Select>
          </div>
        </div>

        <div className="pt-3 border-t border-[#E6E5DF] text-xs text-[#5A5E55] tabular-nums">
          Showing <strong className="font-semibold text-[#252923]">{cleanItems.length}</strong>{' '}
          verified clean questions
          {reviewItems.length > 0 && (
            <> ({reviewItems.length} routed to review queue due to OCR artefacts)</>
          )}
          {' · '}Total matching in corpus: {payload?.total || 0}
        </div>
      </Card>

      {payload?.tamil_notice && (
        <div className="p-4 rounded-2xl bg-[#FEF9EE] border border-[#F0D9A8] flex items-start gap-3 text-xs text-[#6E4700] leading-relaxed">
          <AlertTriangle className="w-4 h-4 text-[#8A5A00] flex-shrink-0 mt-0.5" aria-hidden="true" />
          <span>{payload.tamil_notice}</span>
        </div>
      )}

      {/* Clean Prioritized Questions */}
      {error ? (
        <ErrorState message={error} onRetry={load} />
      ) : loading ? (
        <div className="space-y-4">
          {[1, 2, 3].map((i) => (
            <CardSkeleton key={i} lines={3} />
          ))}
        </div>
      ) : cleanItems.length === 0 && reviewItems.length === 0 ? (
        <EmptyState
          icon={<Award className="w-5 h-5" />}
          title="No matching Public Exam questions"
          description="Try broadening your priority level, subject, or marks filter."
        />
      ) : (
        <div className="space-y-4">
          {cleanItems.map((q) => renderQuestionCard(q, false))}

          {/* Separate Collapsible Review Queue for OCR-Flagged Questions */}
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
                    {reviewItems.length} question{reviewItems.length === 1 ? '' : 's'} routed to
                    Needs Review (OCR symbol artefacts)
                  </span>
                </div>
                {showReviewQueue ? (
                  <ChevronUp className="w-4 h-4 text-[#8A5A00] flex-shrink-0" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-[#8A5A00] flex-shrink-0" />
                )}
              </button>

              {showReviewQueue && (
                <div className="space-y-3 animate-expand-in">
                  {reviewItems.map((q) => renderQuestionCard(q, true))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
