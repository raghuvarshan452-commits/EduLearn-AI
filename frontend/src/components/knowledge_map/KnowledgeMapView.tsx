import React, { useEffect, useState } from 'react';
import {
  Network,
  BookOpen,
  FileText,
  Sparkles,
  HelpCircle,
  PlaySquare,
  ShieldCheck,
  AlertCircle,
  RefreshCw,
} from 'lucide-react';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';

export const KnowledgeMapView: React.FC = () => {
  const { subjects } = useApp();
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | undefined>(undefined);
  const [mapData, setMapData] = useState<any | null>(null);
  const [selectedTopicDetail, setSelectedTopicDetail] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadMap = async (subId?: number) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getKnowledgeMap(subId);
      setMapData(data);
      setSelectedTopicDetail(null);
    } catch (err: any) {
      setError(err?.message || 'Unable to load Knowledge Map.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMap(selectedSubjectId);
  }, [selectedSubjectId]);

  const handleSelectTopic = async (topicId: number) => {
    setLoadingDetail(true);
    try {
      const detail = await api.getKnowledgeMapTopic(topicId);
      setSelectedTopicDetail(detail);
    } catch (err: any) {
      setError(err?.message || 'Unable to load topic details.');
    } finally {
      setLoadingDetail(false);
    }
  };

  const masteryBadge = (status: string, pct: number | null) => {
    if (pct === null || status === 'Not Assessed') {
      return 'bg-[#F7F6F2] text-[#777A72] border-[#E6E5DF]';
    }
    if (status === 'Strong' || pct >= 75) {
      return 'bg-[#EEF1E8] text-[#4E633D] border-[#D6DFCC]';
    }
    if (status === 'Developing' || pct >= 50) {
      return 'bg-amber-50 text-amber-800 border-amber-200';
    }
    return 'bg-[#FDF2F0] text-[#C23522] border-[#F5C6BF]';
  };

  return (
    <div className="space-y-6 max-w-6xl mx-auto pb-12">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#E6E5DF] pb-5">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EEF1E8] text-[#4E633D] text-xs font-semibold border border-[#D6DFCC] mb-2">
            <Network className="w-3.5 h-3.5" /> Data-Grounded Knowledge Map
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-[#252923] tracking-tight">
            Knowledge Map
          </h1>
          <p className="text-xs sm:text-sm text-[#777A72] mt-0.5">
            Topics, source materials, YouTube lectures, flashcards, and quiz mastery derived strictly from your actual study records.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={selectedSubjectId ?? ''}
            onChange={(e) => setSelectedSubjectId(e.target.value ? Number(e.target.value) : undefined)}
            className="px-3 py-2 rounded-xl bg-white border border-[#E6E5DF] text-xs font-medium text-[#252923] focus:outline-none focus:border-[#7D8F68]"
            aria-label="Filter Knowledge Map by Subject"
          >
            <option value="">All Subjects</option>
            {subjects.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => loadMap(selectedSubjectId)}
            className="px-3 py-2 rounded-xl bg-white border border-[#E6E5DF] hover:border-[#7D8F68] text-xs font-semibold text-[#252923] inline-flex items-center gap-1.5 transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-[#7D8F68] ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-[#FDF2F0] border border-[#F5C6BF] text-[#C23522] text-xs font-medium flex items-center gap-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="bg-white border border-[#E6E5DF] rounded-2xl p-10 text-center text-xs text-[#777A72]">
          Loading Knowledge Map from your study records...
        </div>
      ) : !mapData || mapData.subjects.length === 0 ? (
        <div className="bg-white border border-[#E6E5DF] rounded-2xl p-10 text-center space-y-2">
          <Network className="w-8 h-8 text-[#A0AD8B] mx-auto" />
          <p className="text-sm font-semibold text-[#252923]">No learning data mapped yet</p>
          <p className="text-xs text-[#777A72] max-w-md mx-auto">
            Add subjects, upload course materials, or analyze YouTube lectures to populate your verified Knowledge Map.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left 2 Columns: Subject -> Unit -> Topic Nodes */}
          <div className="lg:col-span-2 space-y-5">
            {mapData.subjects.map((sub: any) => (
              <div key={sub.subject_id} className="bg-white border border-[#E6E5DF] rounded-2xl p-5 space-y-4">
                <div className="flex items-center justify-between border-b border-[#E6E5DF] pb-3">
                  <div>
                    <h2 className="text-base font-semibold text-[#252923]">{sub.subject_name}</h2>
                    <p className="text-[11px] text-[#777A72]">
                      {sub.topics_count} topic(s) · {sub.materials_count} uploaded material(s)
                    </p>
                  </div>
                </div>

                {sub.units.length === 0 ? (
                  <p className="text-xs text-[#777A72] italic">
                    No extracted topics for this subject yet. Upload study notes to extract topics.
                  </p>
                ) : (
                  <div className="space-y-4">
                    {sub.units.map((unit: any) => (
                      <div key={unit.unit_name} className="space-y-2">
                        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#777A72]">
                          {unit.unit_name}
                        </h3>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                          {unit.topics.map((node: any) => {
                            const isSelected = selectedTopicDetail?.topic?.topic_id === node.topic_id;
                            return (
                              <button
                                key={node.node_id}
                                type="button"
                                onClick={() => handleSelectTopic(node.topic_id)}
                                className={`text-left p-3.5 rounded-xl border transition space-y-2 ${
                                  isSelected
                                    ? 'bg-[#EEF1E8] border-[#7D8F68]'
                                    : 'bg-[#F7F6F2]/60 border-[#E6E5DF] hover:border-[#A0AD8B] hover:bg-white'
                                }`}
                              >
                                <div className="flex items-start justify-between gap-2">
                                  <span className="text-xs font-semibold text-[#252923] leading-snug">
                                    {node.name}
                                  </span>
                                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border whitespace-nowrap ${masteryBadge(node.mastery_status, node.quiz_mastery_pct)}`}>
                                    {node.quiz_mastery_pct !== null ? `${node.quiz_mastery_pct}%` : 'Not Assessed'}
                                  </span>
                                </div>
                                <div className="flex flex-wrap items-center gap-2 text-[10px] text-[#777A72]">
                                  <span className="inline-flex items-center gap-1" title="Summaries"><FileText className="w-3 h-3" /> {node.resources.summaries_count}</span>
                                  <span className="inline-flex items-center gap-1" title="Question Bank"><BookOpen className="w-3 h-3" /> {node.resources.questions_count ?? 0}</span>
                                  <span className="inline-flex items-center gap-1" title="Flashcards"><Sparkles className="w-3 h-3" /> {node.resources.flashcards_count}</span>
                                  <span className="inline-flex items-center gap-1" title="Quizzes"><HelpCircle className="w-3 h-3" /> {node.resources.quizzes_count}</span>
                                  <span className="inline-flex items-center gap-1" title="YouTube"><PlaySquare className="w-3 h-3" /> {node.resources.youtube_count}</span>
                                </div>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {sub.unassigned_youtube_records?.length > 0 && (
                  <div className="pt-2 border-t border-[#E6E5DF]">
                    <p className="text-[11px] font-semibold text-[#777A72] mb-1.5">
                      Unassigned YouTube Lectures ({sub.unassigned_youtube_records.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {sub.unassigned_youtube_records.map((y: any) => (
                        <span key={y.id} className="text-[11px] px-2.5 py-1 rounded-lg bg-[#F7F6F2] border border-[#E6E5DF] text-[#252923]">
                          {y.title}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>

          {/* Right Column: Selected Topic Details */}
          <div className="bg-white border border-[#E6E5DF] rounded-2xl p-5 h-fit space-y-4">
            <h2 className="text-sm font-semibold text-[#252923] border-b border-[#E6E5DF] pb-2.5 flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-[#7D8F68]" /> Topic Details
            </h2>

            {loadingDetail ? (
              <p className="text-xs text-[#777A72]">Loading topic details...</p>
            ) : !selectedTopicDetail ? (
              <p className="text-xs text-[#777A72]">
                Select any topic card to inspect quiz mastery, separate flashcard review accuracy, source materials, and verified relationships.
              </p>
            ) : (
              <div className="space-y-4 text-xs">
                <div>
                  <p className="text-sm font-bold text-[#252923]">{selectedTopicDetail.topic.name}</p>
                  <p className="text-[11px] text-[#777A72]">
                    {selectedTopicDetail.topic.subject_name} · {selectedTopicDetail.topic.unit_name}
                  </p>
                </div>

                {/* Progress (strictly separating Quiz Mastery vs Flashcard Review Accuracy) */}
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="p-3 rounded-xl bg-[#F7F6F2] border border-[#E6E5DF]">
                    <p className="text-[10px] text-[#777A72] font-medium">Quiz Mastery</p>
                    <p className="text-sm font-bold text-[#252923] mt-0.5">
                      {selectedTopicDetail.topic.quiz_mastery_pct !== null
                        ? `${selectedTopicDetail.topic.quiz_mastery_pct}%`
                        : 'Not Assessed'}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl bg-[#F7F6F2] border border-[#E6E5DF]">
                    <p className="text-[10px] text-[#777A72] font-medium">Flashcard Accuracy</p>
                    <p className="text-sm font-bold text-[#252923] mt-0.5">
                      {selectedTopicDetail.topic.flashcard_stats.review_accuracy_pct !== null
                        ? `${selectedTopicDetail.topic.flashcard_stats.review_accuracy_pct}%`
                        : 'No reviews'}
                    </p>
                  </div>
                </div>

                {/* Associated Stored Resources (Summaries, Question Bank, Materials) */}
                <div className="space-y-2 p-3 rounded-xl bg-[#F7F6F2] border border-[#E6E5DF]">
                  <p className="text-[11px] font-semibold text-[#252923]">
                    Associated Resources
                  </p>
                  <div className="flex flex-wrap gap-1.5 text-[10px] text-[#5A5E55]">
                    <span className="px-2 py-0.5 rounded-md bg-white border border-[#E6E5DF]">
                      Summaries: {selectedTopicDetail.topic.resources.summaries_count}
                    </span>
                    <span className="px-2 py-0.5 rounded-md bg-white border border-[#E6E5DF]">
                      Questions: {selectedTopicDetail.topic.resources.questions_count ?? 0}
                    </span>
                    <span className="px-2 py-0.5 rounded-md bg-white border border-[#E6E5DF]">
                      Flashcards: {selectedTopicDetail.topic.resources.flashcards_count}
                    </span>
                    <span className="px-2 py-0.5 rounded-md bg-white border border-[#E6E5DF]">
                      Quizzes: {selectedTopicDetail.topic.resources.quizzes_count}
                    </span>
                  </div>
                  {selectedTopicDetail.topic.resources.questions_by_marks &&
                    Object.keys(selectedTopicDetail.topic.resources.questions_by_marks).length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-0.5">
                        {Object.entries(selectedTopicDetail.topic.resources.questions_by_marks).map(([mLabel, cnt]: [string, any]) => (
                          <span key={mLabel} className="text-[10px] px-2 py-0.5 rounded-full bg-[#EEF1E8] text-[#4E633D] border border-[#D6DFCC]">
                            {mLabel}: {cnt}
                          </span>
                        ))}
                      </div>
                    )}
                </div>

                {/* Structural Relationships (Hierarchy / Unit Grouping — Not Prerequisites) */}
                <div className="space-y-1.5">
                  <p className="text-[11px] font-semibold text-[#4E633D] flex items-center gap-1">
                    <ShieldCheck className="w-3.5 h-3.5" /> Structural Relationships ({(selectedTopicDetail.structural_relationships || selectedTopicDetail.verified_relationships || []).length})
                  </p>
                  {(selectedTopicDetail.structural_relationships || selectedTopicDetail.verified_relationships || []).length === 0 ? (
                    <p className="text-[11px] text-[#777A72]">No structural hierarchy links.</p>
                  ) : (
                    <ul className="space-y-1">
                      {(selectedTopicDetail.structural_relationships || selectedTopicDetail.verified_relationships || []).slice(0, 6).map((e: any, i: number) => (
                        <li key={i} className="text-[11px] text-[#252923] px-2.5 py-1.5 rounded-lg bg-[#EEF1E8]/70 border border-[#D6DFCC]">
                          {e.label || e.relationship.replace(/_/g, ' ')}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* Explicit Resource Associations (Linked Lectures — Not Semantic Verification) */}
                {(selectedTopicDetail.explicit_associations || []).length > 0 && (
                  <div className="space-y-1.5">
                    <p className="text-[11px] font-semibold text-[#252923] flex items-center gap-1">
                      <PlaySquare className="w-3.5 h-3.5 text-[#7D8F68]" /> Explicit Resource Associations ({selectedTopicDetail.explicit_associations.length})
                    </p>
                    <ul className="space-y-1">
                      {selectedTopicDetail.explicit_associations.slice(0, 6).map((e: any, i: number) => (
                        <li key={i} className="text-[11px] text-[#252923] px-2.5 py-1.5 rounded-lg bg-white border border-[#E6E5DF]">
                          Linked lecture: {e.label}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* AI-Suggested Relationships */}
                {selectedTopicDetail.ai_suggested_relationships.length > 0 && (
                  <div className="space-y-1.5">
                    <p className="text-[11px] font-semibold text-[#777A72]">
                      AI-Suggested Concepts ({selectedTopicDetail.ai_suggested_relationships.length})
                    </p>
                    <ul className="space-y-1">
                      {selectedTopicDetail.ai_suggested_relationships.slice(0, 6).map((e: any, i: number) => (
                        <li key={i} className="text-[11px] text-[#5A5E55] px-2.5 py-1.5 rounded-lg bg-[#F7F6F2] border border-[#E6E5DF]">
                          {e.label}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
