import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  Circle,
  AlertTriangle,
  Award,
  ClipboardCheck,
  ArrowRight,
  Layers,
  BookMarked,
  FileText,
} from 'lucide-react';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';
import {
  Card,
  Badge,
  Button,
  Tabs,
  ProgressBar,
  PageHeader,
  CardSkeleton,
  EmptyState,
  ErrorState,
  useToast,
} from '../ui';

const SUBJECTS = ['Tamil', 'English', 'Mathematics', 'Science', 'Social Science'];

function formatLabel(raw: string): string {
  if (!raw) return '';
  return raw
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export const SchoolSubjectsView: React.FC<{ initialSubject?: string }> = ({ initialSubject }) => {
  const { navigateSchoolView } = useApp();
  const { showToast } = useToast();
  const [subject, setSubject] = useState(initialSubject || 'Science');
  const [chapterPayload, setChapterPayload] = useState<any | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (initialSubject && SUBJECTS.includes(initialSubject)) {
      setSubject(initialSubject);
    }
  }, [initialSubject]);

  const openChapter = async (chId: string) => {
    setDetailLoading(true);
    try {
      const det = await api.getSchoolChapterDetail(chId);
      setSelectedDetail(det);
    } catch (err) {
      console.error('Failed to load chapter detail:', err);
    } finally {
      setDetailLoading(false);
    }
  };

  const loadChapters = async (subj: string, preserveSelectedId?: string) => {
    setLoading(true);
    setError(null);
    if (!preserveSelectedId) {
      setSelectedDetail(null);
    }
    try {
      const res = await api.getSchoolChapters(subj);
      setChapterPayload(res);
      const list = res?.chapters || [];
      if (preserveSelectedId && list.some((c: any) => c.chapter_id === preserveSelectedId)) {
        await openChapter(preserveSelectedId);
      } else if (list.length > 0 && !preserveSelectedId) {
        await openChapter(list[0].chapter_id);
      }
    } catch (err: any) {
      console.error('Failed to load chapters:', err);
      setError(err.message || 'Unable to load chapters for this subject.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadChapters(subject);
  }, [subject]);

  const toggleComplete = async (ch: any) => {
    const nextStatus = ch.student_status === 'completed' ? 'in_progress' : 'completed';
    try {
      await api.updateSchoolChapterProgress(ch.chapter_id, {
        subject: ch.subject,
        medium: ch.medium,
        status: nextStatus,
      });
      showToast(
        nextStatus === 'completed'
          ? `Marked Chapter ${ch.chapter_number} as completed.`
          : `Marked Chapter ${ch.chapter_number} as in progress.`
      );
      await loadChapters(subject, selectedDetail?.chapter_id);
    } catch (err: any) {
      showToast(err.message || 'Could not update chapter status.', 'error');
    }
  };

  const chapters: any[] = chapterPayload?.chapters || [];
  const completedCount = chapters.filter((c) => c.student_status === 'completed').length;
  const selectedListMeta = chapters.find(
    (c: any) => c.chapter_id === selectedDetail?.chapter_id
  );

  return (
    <div className="space-y-6 pb-12 min-w-0">
      <PageHeader
        title="Subjects & Chapters"
        description="Browse verified Tamil Nadu Class 10 Samacheer Kalvi chapters, topic indexes, and direct practice links."
      />

      {/* Subject Navigation & Metadata Bar */}
      <Card padding="md" className="space-y-4">
        <Tabs
          ariaLabel="Class 10 subjects"
          value={subject}
          onChange={(val) => setSubject(val)}
          options={SUBJECTS.map((s) => ({ value: s, label: s }))}
        />

        {chapterPayload && (
          <div className="space-y-3 pt-3.5 border-t border-[#E6E5DF]">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs text-[#5A5E55]">
                <span>
                  Medium: <strong className="font-semibold text-[#252923]">{chapterPayload.medium}</strong>
                </span>
                <span>
                  Edition: <strong className="font-semibold text-[#252923]">{chapterPayload.textbook_edition}</strong>
                </span>
                <span className="tabular-nums">
                  Chapters: <strong className="font-semibold text-[#252923]">{chapters.length}</strong>
                  {typeof chapterPayload.verified_chapters_count === 'number' && chapters.length > 0 && (
                    <span className="text-[#777A72]">
                      {' '}({chapterPayload.verified_chapters_count} validated
                      {chapterPayload.review_chapters_count > 0
                        ? `, ${chapterPayload.review_chapters_count} awaiting review`
                        : ''})
                    </span>
                  )}
                </span>
              </div>

              {chapters.length > 0 && (
                <div className="w-full sm:w-56">
                  <ProgressBar
                    value={completedCount}
                    max={chapters.length}
                    label={`${completedCount}/${chapters.length} completed`}
                    showValue
                  />
                </div>
              )}
            </div>

            {chapterPayload.notice && chapters.length > 0 && (
              <div className="p-3 rounded-xl bg-[#FEF9EE] border border-[#F0D9A8] flex items-start gap-2.5 text-xs text-[#6E4700] leading-relaxed">
                <AlertTriangle className="w-4 h-4 text-[#8A5A00] flex-shrink-0 mt-0.5" aria-hidden="true" />
                <span>{chapterPayload.notice}</span>
              </div>
            )}
          </div>
        )}
      </Card>

      {error ? (
        <ErrorState message={error} onRetry={() => loadChapters(subject)} />
      ) : loading ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div className="lg:col-span-5 space-y-3">
            {[1, 2, 3, 4].map((i) => (
              <CardSkeleton key={i} lines={2} />
            ))}
          </div>
          <div className="lg:col-span-7">
            <CardSkeleton lines={6} />
          </div>
        </div>
      ) : chapterPayload && chapters.length === 0 ? (
        <EmptyState
          icon={<AlertTriangle className="w-5 h-5 text-[#8A5A00]" />}
          title={`${subject} (${chapterPayload.medium} Medium) — ${formatLabel(
            chapterPayload.availability_status || 'Unavailable'
          )}`}
          description={
            chapterPayload.notice ||
            'Verified chapter records for this medium are currently being validated.'
          }
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Chapter List */}
          <div className="lg:col-span-5 space-y-2.5 min-w-0" role="list" aria-label={`${subject} chapters`}>
            {chapters.map((ch: any) => {
              const isSelected = selectedDetail?.chapter_id === ch.chapter_id;
              const isCompleted = ch.student_status === 'completed';
              return (
                <div
                  key={ch.chapter_id}
                  role="listitem"
                  onClick={() => openChapter(ch.chapter_id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      openChapter(ch.chapter_id);
                    }
                  }}
                  tabIndex={0}
                  className={`p-4 rounded-2xl border cursor-pointer transition-all duration-150 space-y-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7D8F68] ${
                    isSelected
                      ? 'bg-[#EEF1E8]/60 border-[#7D8F68] shadow-card'
                      : 'bg-white border-[#E6E5DF] hover:border-[#A0AD8B] hover:shadow-card'
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant={isSelected ? 'success' : 'sage'} className="tabular-nums">
                          Chapter {ch.chapter_number}
                        </Badge>
                        {ch.subdivision && (
                          <span className="text-xs text-[#5A5E55] font-medium">
                            {ch.subdivision}
                          </span>
                        )}
                        {ch.verification_status === 'NEEDS_REVIEW' && (
                          <Badge variant="warning">Review</Badge>
                        )}
                      </div>
                      <h3 className="text-[14px] font-semibold text-[#252923] leading-snug break-words">
                        {ch.chapter_title}
                      </h3>
                    </div>

                    <button
                      type="button"
                      aria-pressed={isCompleted}
                      aria-label={
                        isCompleted
                          ? `Mark Chapter ${ch.chapter_number} as in progress`
                          : `Mark Chapter ${ch.chapter_number} as completed`
                      }
                      onClick={(e) => {
                        e.stopPropagation();
                        toggleComplete(ch);
                      }}
                      title={isCompleted ? 'Completed' : 'Mark completed'}
                      className="p-1 rounded-lg text-[#7D8F68] hover:bg-[#EEF1E8] transition-colors flex-shrink-0"
                    >
                      {isCompleted ? (
                        <CheckCircle2 className="w-5 h-5 fill-[#EEF1E8] text-[#4F5D3F]" />
                      ) : (
                        <Circle className="w-5 h-5 text-[#A0AD8B]" />
                      )}
                    </button>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2.5 border-t border-[#E6E5DF]/70 text-xs text-[#5A5E55] tabular-nums">
                    <div className="flex items-center gap-3.5">
                      <span>
                        <strong className="font-semibold text-[#252923]">{ch.book_back_count}</strong> Book-Back
                      </span>
                      <span>
                        <strong className="font-semibold text-[#252923]">{ch.public_exam_count}</strong> Public Qs
                      </span>
                    </div>
                    <span className="text-[#777A72]">
                      pp. {ch.pdf_start_page}–{ch.pdf_end_page}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Structured Chapter Details Panel (No Raw Textbook Content Preview) */}
          <Card
            padding="md"
            className="lg:col-span-7 space-y-6 min-w-0 lg:sticky lg:top-20"
          >
            {detailLoading ? (
              <div className="space-y-4 py-2">
                <CardSkeleton lines={4} />
              </div>
            ) : !selectedDetail ? (
              <EmptyState
                icon={<BookOpen className="w-5 h-5" />}
                title="Select a chapter"
                description="Choose a chapter from the list to review verified topics, textbook source metadata, and practice resources."
              />
            ) : (
              <>
                {/* Chapter Header & Source Reference */}
                <div className="pb-5 border-b border-[#E6E5DF] space-y-2.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="sage">{selectedDetail.subject}</Badge>
                    <Badge variant="outline">{selectedDetail.medium} Medium</Badge>
                    {selectedDetail.subdivision && (
                      <Badge variant="outline">{selectedDetail.subdivision}</Badge>
                    )}
                    <Badge variant="outline">{selectedDetail.edition}</Badge>
                    {selectedDetail.verification_status === 'NEEDS_REVIEW' && (
                      <Badge variant="warning" icon={<AlertTriangle className="w-3 h-3" />}>
                        Review Flagged
                      </Badge>
                    )}
                    {selectedDetail.verification_status === 'OCR_VALIDATED' && (
                      <Badge variant="success">OCR Validated</Badge>
                    )}
                  </div>

                  <h2 className="text-lg sm:text-xl font-semibold text-[#252923] leading-snug break-words">
                    Chapter {selectedDetail.chapter_number}: {selectedDetail.chapter_title}
                  </h2>

                  <div className="flex items-start gap-2 text-xs text-[#5A5E55] leading-relaxed">
                    <FileText className="w-3.5 h-3.5 text-[#7D8F68] flex-shrink-0 mt-0.5" aria-hidden="true" />
                    <span className="break-words">
                      Textbook Source: <strong className="font-medium text-[#252923]">{selectedDetail.source_document}</strong>{' '}
                      <span className="tabular-nums text-[#777A72]">
                        (Pages {selectedDetail.pdf_start_page}–{selectedDetail.pdf_end_page})
                      </span>
                    </span>
                  </div>
                </div>

                {/* Key Resource Counts */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div className="p-3.5 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF]">
                    <div className="flex items-center gap-1.5 text-xs text-[#5A5E55]">
                      <Layers className="w-3.5 h-3.5 text-[#7D8F68]" aria-hidden="true" />
                      <span>Verified Topics</span>
                    </div>
                    <p className="text-lg font-semibold text-[#252923] tabular-nums mt-1">
                      {selectedDetail.topics?.length || 0}
                    </p>
                  </div>

                  <div className="p-3.5 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF]">
                    <div className="flex items-center gap-1.5 text-xs text-[#5A5E55]">
                      <ClipboardCheck className="w-3.5 h-3.5 text-[#7D8F68]" aria-hidden="true" />
                      <span>Book-Back Questions</span>
                    </div>
                    <p className="text-lg font-semibold text-[#252923] tabular-nums mt-1">
                      {selectedListMeta?.book_back_count ?? selectedDetail.book_back_questions?.length ?? 0}
                    </p>
                  </div>

                  <div className="p-3.5 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF]">
                    <div className="flex items-center gap-1.5 text-xs text-[#5A5E55]">
                      <Award className="w-3.5 h-3.5 text-[#7D8F68]" aria-hidden="true" />
                      <span>Public Exam Questions</span>
                    </div>
                    <p className="text-lg font-semibold text-[#252923] tabular-nums mt-1">
                      {selectedListMeta?.public_exam_count ?? selectedDetail.public_exam_questions?.length ?? 0}
                    </p>
                  </div>
                </div>

                {/* Verified Topics */}
                <div className="space-y-3">
                  <h3 className="text-sm font-semibold text-[#252923]">Verified Topics</h3>
                  {selectedDetail.topics?.length > 0 ? (
                    <div className="flex flex-wrap gap-2">
                      {selectedDetail.topics.map((t: any) => (
                        <span
                          key={t.topic_id}
                          className="inline-flex items-baseline gap-1.5 px-3 py-1.5 rounded-xl bg-[#EEF1E8]/80 border border-[#D8DFCE] text-[13px] text-[#252923] leading-snug max-w-full break-words"
                        >
                          {t.topic_number && (
                            <span className="font-semibold text-[#4F5D3F] tabular-nums flex-shrink-0 text-xs">
                              {t.topic_number}
                            </span>
                          )}
                          <span className="break-words">{t.topic_title}</span>
                        </span>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-[#5A5E55] bg-[#FBFAF7] border border-[#E6E5DF] rounded-xl p-3.5 leading-relaxed">
                      Topic index for this chapter is being verified against the textbook table of contents.
                    </p>
                  )}
                </div>

                {/* Practice & Revision Actions */}
                <div className="p-4 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF] space-y-3">
                  <div className="flex items-center gap-2 text-sm font-semibold text-[#252923]">
                    <BookMarked className="w-4 h-4 text-[#7D8F68]" aria-hidden="true" />
                    <span>Chapter Practice &amp; Revision</span>
                  </div>
                  <div className="flex flex-wrap gap-2.5">
                    <Button
                      variant="primary"
                      onClick={() =>
                        navigateSchoolView('school_book_back', {
                          subject: selectedDetail.subject,
                          chapterId: selectedDetail.chapter_id,
                        })
                      }
                      leftIcon={<ClipboardCheck className="w-3.5 h-3.5" />}
                      rightIcon={<ArrowRight className="w-3.5 h-3.5" />}
                    >
                      Practice Book-Back Questions
                    </Button>

                    <Button
                      variant="secondary"
                      onClick={() =>
                        navigateSchoolView('school_important', {
                          subject: selectedDetail.subject,
                          chapterId: selectedDetail.chapter_id,
                        })
                      }
                      leftIcon={<Award className="w-3.5 h-3.5 text-[#7D8F68]" />}
                    >
                      Explore Important Questions
                    </Button>
                  </div>
                </div>

                {/* Mapped Official Public Exam Questions */}
                {selectedDetail.public_exam_questions?.length > 0 && (
                  <div className="space-y-3">
                    <h3 className="text-sm font-semibold text-[#252923]">
                      Recent Official Public Exam Questions
                    </h3>
                    <div className="space-y-2.5 max-h-64 overflow-y-auto pr-1">
                      {selectedDetail.public_exam_questions
                        .filter((pq: any) => pq.content_quality_status !== 'NEEDS_REVIEW')
                        .slice(0, 6)
                        .map((pq: any) => (
                          <div
                            key={pq.question_id}
                            className="p-3.5 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF] space-y-2"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <Badge variant="sage">{formatLabel(pq.priority_category)}</Badge>
                              <span className="text-xs text-[#5A5E55] tabular-nums">
                                Public Exam {pq.exam_year} · {pq.marks} Marks · Page {pq.source_page}
                              </span>
                            </div>
                            <p className="text-[14px] text-[#252923] academic-prose">
                              {pq.question_text}
                            </p>
                          </div>
                        ))}
                    </div>
                  </div>
                )}
              </>
            )}
          </Card>
        </div>
      )}
    </div>
  );
};
