import React, { useState, useEffect } from 'react';
import {
  Layers,
  Upload,
  CheckCircle2,
  AlertCircle,
  Plus,
  Trash2,
  Calendar,
  FileText,
  RefreshCw,
  ArrowRight
} from 'lucide-react';
import { api } from '../../services/api';
import { SubjectPriorityScore, TimetableItem, TimetableConfirmResponse } from '../../types';
import { useApp } from '../../context/AppContext';
import { formatDateHuman } from '../../utils/dateUtils';

export const SubjectsView: React.FC = () => {
  const { refreshData, setCurrentView } = useApp();
  const [priorities, setPriorities] = useState<SubjectPriorityScore[]>([]);

  // Timetable Upload & Review State
  const [showUploadPanel, setShowUploadPanel] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [semester, setSemester] = useState('');
  const [rawText, setRawText] = useState('');
  const [extractedExams, setExtractedExams] = useState<TimetableItem[]>([]);
  const [extracting, setExtracting] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [confirmResult, setConfirmResult] = useState<TimetableConfirmResponse | null>(null);

  const loadPriorities = () => {
    api.getPriorities().then(setPriorities).catch(console.error);
  };

  useEffect(() => {
    loadPriorities();
  }, []);

  const handleExtractTimetable = async () => {
    if (!file && !rawText.trim()) {
      setUploadError('Please upload an examination timetable PDF or paste your timetable text.');
      return;
    }
    setExtracting(true);
    setUploadError(null);
    setConfirmResult(null);
    try {
      const formData = new FormData();
      if (file) formData.append('file', file);
      if (rawText.trim()) formData.append('raw_text', rawText.trim());
      const res = await api.uploadTimetable(formData);
      if (res.extracted_exams && res.extracted_exams.length > 0) {
        setExtractedExams(res.extracted_exams);
      } else {
        setUploadError(res.message || 'No examinations could be extracted. You can add them manually below.');
        setExtractedExams([
          { subject_name: '', subject_code: '', exam_date: '', day: '', notes: '', syllabus_workload: 12 }
        ]);
      }
    } catch (err: any) {
      setUploadError(err?.message || 'Failed to read timetable file. Please check the PDF and try again.');
    } finally {
      setExtracting(false);
    }
  };

  const handleUpdateRow = (idx: number, field: keyof TimetableItem, val: any) => {
    setExtractedExams((prev) => {
      const next = [...prev];
      next[idx] = { ...next[idx], [field]: val };
      if (field === 'exam_date' && val) {
        const dt = new Date(`${val}T00:00:00`);
        if (!Number.isNaN(dt.getTime())) {
          next[idx].day = dt.toLocaleDateString('en-US', { weekday: 'long' });
        }
      }
      return next;
    });
  };

  const handleAddRow = () => {
    setExtractedExams((prev) => [
      ...prev,
      { subject_name: '', subject_code: '', exam_date: '', day: '', notes: '', syllabus_workload: 12 }
    ]);
  };

  const handleRemoveRow = (idx: number) => {
    setExtractedExams((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleConfirmAndSchedule = async () => {
    const valid = extractedExams.filter((e) => e.subject_name.trim() && e.exam_date.trim());
    if (valid.length === 0) {
      setUploadError('Please ensure at least one subject has a valid name and examination date.');
      return;
    }
    setConfirming(true);
    setUploadError(null);
    try {
      const res: TimetableConfirmResponse = await api.confirmTimetable(valid);
      setConfirmResult(res);
      setShowUploadPanel(false);
      setExtractedExams([]);
      setFile(null);
      setRawText('');
      await refreshData();
      loadPriorities();
    } catch (err: any) {
      setUploadError(err?.message || 'Unable to save timetable and generate study schedule.');
    } finally {
      setConfirming(false);
    }
  };

  return (
    <div className="space-y-6 max-w-5xl mx-auto pb-12">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#E6E3DA] pb-5">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EEF2EA] text-figma-sidebar text-xs font-bold uppercase tracking-wider mb-2 border border-[#D6DFCC]">
            <Layers className="w-3.5 h-3.5" /> Exam Priorities &amp; Timetable
          </div>
          <h1 className="text-2xl sm:text-3xl font-black text-figma-textDark tracking-tight">
            Exam Schedule &amp; Priority Engine
          </h1>
          <p className="text-figma-textMuted text-xs sm:text-sm mt-1">
            Dynamic multi-factor priority formula: <strong>P = 0.40(Urgency) + 0.25(Workload) + 0.25(Weakness) + 0.10(Revision)</strong>.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setShowUploadPanel((prev) => !prev);
            setUploadError(null);
          }}
          className="px-4 py-2.5 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition inline-flex items-center gap-2 self-start sm:self-center shadow-xs"
        >
          <Upload className="w-4 h-4" />
          {showUploadPanel ? 'Close Timetable Upload' : 'Upload / Update Timetable'}
        </button>
      </div>

      {/* Success Banner After Timetable Confirmation */}
      {confirmResult && (
        <div className="p-5 rounded-2xl bg-[#E8EFE3] border border-[#D6DFCC] flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2 text-sm font-bold text-[#252820]">
              <CheckCircle2 className="w-5 h-5 text-[#4E633D]" />
              <span>{confirmResult.message}</span>
            </div>
            <p className="text-xs text-[#4E633D]">
              <strong>{confirmResult.exams_count}</strong> examination(s) saved •{' '}
              <strong>{confirmResult.sessions_generated}</strong> study sessions scheduled in your Study Calendar.
            </p>
            {confirmResult.capacity_warning && (
              <p className="text-xs text-[#B45309] font-medium pt-0.5">{confirmResult.capacity_warning}</p>
            )}
          </div>
          <button
            type="button"
            onClick={() => setCurrentView('calendar')}
            className="px-4 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition inline-flex items-center gap-1.5 flex-shrink-0"
          >
            <Calendar className="w-3.5 h-3.5" /> View Study Calendar <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Upload / Update Timetable Panel */}
      {showUploadPanel && (
        <div className="figma-card p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E6E3DA] pb-3">
            <div>
              <h2 className="text-base font-bold text-[#252820]">Upload Examination Timetable (PDF)</h2>
              <p className="text-xs text-[#5C6155]">
                Extract examination dates, review them in the preview table, and automatically generate your Study Calendar.
              </p>
            </div>
            {priorities.length > 0 && (
              <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-[#FFF2DD] text-[#B45309] border border-[#FDE2B8]">
                Existing completed sessions, notes &amp; analytics will be preserved
              </span>
            )}
          </div>

          {uploadError && (
            <div className="p-3.5 rounded-xl bg-[#FCEBE8] border border-[#F7CFC9] text-[#D93824] text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{uploadError}</span>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[#252820] mb-1.5">
                Timetable File (PDF, Image, CSV)
              </label>
              <input
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.webp,.csv,.xlsx,.xls,.txt"
                onChange={(e) => {
                  setFile(e.target.files?.[0] || null);
                  setUploadError(null);
                }}
                className="w-full text-xs text-[#5C6155] file:mr-3 file:py-2 file:px-3 file:rounded-xl file:border file:border-[#D6DFCC] file:bg-[#EEF2EA] file:text-[#556743] file:font-semibold bg-[#FBFAF7] border border-[#E6E3DA] rounded-xl p-1.5"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#252820] mb-1.5">
                Academic Semester (Optional)
              </label>
              <input
                type="text"
                value={semester}
                onChange={(e) => setSemester(e.target.value)}
                placeholder="e.g. Semester 5 / Nov–Dec 2026"
                className="w-full bg-[#FBFAF7] border border-[#E6E3DA] rounded-xl px-3.5 py-2 text-xs text-[#252820] focus:outline-none focus:border-[#6E8359]"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#252820] mb-1.5">
              Or Paste Timetable Text (Optional)
            </label>
            <textarea
              rows={3}
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              placeholder="e.g. Mathematics | MA2301 | 24-11-2026 | Tuesday | 10 AM - 1 PM"
              className="w-full bg-[#FBFAF7] border border-[#E6E3DA] rounded-xl px-3.5 py-2 text-xs text-[#252820] focus:outline-none focus:border-[#6E8359]"
            />
          </div>

          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={handleExtractTimetable}
              disabled={extracting}
              className="px-5 py-2 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50 inline-flex items-center gap-1.5"
            >
              {extracting ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <FileText className="w-3.5 h-3.5" />}
              {extracting ? 'Extracting Timetable...' : 'Extract & Preview'}
            </button>
          </div>

          {/* Extraction Preview & Confirmation Table */}
          {extractedExams.length > 0 && (
            <div className="pt-4 border-t border-[#E6E3DA] space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-[#252820]">
                  Preview &amp; Confirm Extracted Examinations ({extractedExams.length})
                </h3>
                <button
                  type="button"
                  onClick={handleAddRow}
                  className="px-3 py-1.5 rounded-lg bg-[#EEF2EA] text-[#556743] border border-[#D6DFCC] text-xs font-semibold inline-flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" /> Add Subject
                </button>
              </div>

              <div className="overflow-x-auto rounded-xl border border-[#E6E3DA]">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-[#EEF2EA] border-b border-[#D6DFCC] text-[#252820]">
                      <th className="p-2.5 font-semibold">Subject</th>
                      <th className="p-2.5 font-semibold">Subject Code</th>
                      <th className="p-2.5 font-semibold">Examination Date</th>
                      <th className="p-2.5 font-semibold">Day</th>
                      <th className="p-2.5 font-semibold">Time / Session</th>
                      <th className="p-2.5 font-semibold text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E6E3DA] bg-white">
                    {extractedExams.map((row, idx) => (
                      <tr key={idx}>
                        <td className="p-2">
                          <input
                            type="text"
                            value={row.subject_name}
                            onChange={(e) => handleUpdateRow(idx, 'subject_name', e.target.value)}
                            placeholder="Subject Name"
                            className="w-full bg-[#FBFAF7] border border-[#E6E3DA] rounded-lg px-2.5 py-1.5 text-xs text-[#252820]"
                          />
                        </td>
                        <td className="p-2">
                          <input
                            type="text"
                            value={row.subject_code || ''}
                            onChange={(e) => handleUpdateRow(idx, 'subject_code', e.target.value)}
                            placeholder="e.g. CS2304"
                            className="w-28 bg-[#FBFAF7] border border-[#E6E3DA] rounded-lg px-2.5 py-1.5 text-xs font-mono text-[#252820]"
                          />
                        </td>
                        <td className="p-2">
                          <input
                            type="date"
                            value={row.exam_date}
                            onChange={(e) => handleUpdateRow(idx, 'exam_date', e.target.value)}
                            className="bg-[#FBFAF7] border border-[#E6E3DA] rounded-lg px-2.5 py-1.5 text-xs text-[#252820]"
                          />
                        </td>
                        <td className="p-2 text-[#5C6155] font-medium">
                          {row.day ||
                            (row.exam_date
                              ? new Date(`${row.exam_date}T00:00:00`).toLocaleDateString('en-US', { weekday: 'long' })
                              : '—')}
                        </td>
                        <td className="p-2">
                          <input
                            type="text"
                            value={
                              row.notes ||
                              (row.start_time && row.end_time ? `${row.start_time} – ${row.end_time}` : '')
                            }
                            onChange={(e) => handleUpdateRow(idx, 'notes', e.target.value)}
                            placeholder="e.g. 10 AM – 1 PM"
                            className="w-36 bg-[#FBFAF7] border border-[#E6E3DA] rounded-lg px-2.5 py-1.5 text-xs text-[#252820]"
                          />
                        </td>
                        <td className="p-2 text-right">
                          <button
                            type="button"
                            onClick={() => handleRemoveRow(idx)}
                            className="p-1.5 rounded-lg text-[#8A8F82] hover:text-[#E8412C] hover:bg-[#FCEBE8]"
                            title="Remove row"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                <p className="text-[11px] text-[#5C6155]">
                  {priorities.length > 0
                    ? 'Confirming will update changed exam dates and regenerate future study sessions while keeping completed sessions.'
                    : 'Confirming will save your examinations and automatically generate your Study Calendar.'}
                </p>
                <button
                  type="button"
                  onClick={handleConfirmAndSchedule}
                  disabled={confirming}
                  className="px-5 py-2.5 rounded-xl bg-[#6E8359] hover:bg-[#556743] text-white text-xs font-semibold transition disabled:opacity-50 inline-flex items-center gap-1.5"
                >
                  {confirming ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                  {confirming ? 'Saving & Generating Schedule...' : 'Confirm & Save Timetable'}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Priority Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {priorities.map((p) => (
          <div key={p.subject_id} className="figma-card p-6 space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-base font-bold text-figma-textDark">{p.subject_name}</h3>
                <p className="text-xs text-figma-textMuted mt-0.5">
                  Exam Date: <strong>{formatDateHuman(p.exam_date)}</strong> ({p.days_remaining} days left)
                </p>
              </div>
              <div className="text-right">
                <span className="text-2xl font-black text-figma-sidebar font-mono">{p.total_priority_score}</span>
                <span className="block text-[10px] text-slate-400 uppercase tracking-wider font-bold">Priority Score</span>
              </div>
            </div>

            <p className="text-xs text-figma-textMuted p-3.5 rounded-2xl bg-slate-50 border border-slate-200 leading-relaxed font-medium">
              {p.rationale}
            </p>

            <div className="space-y-3 pt-2 text-xs">
              <div>
                <div className="flex justify-between text-[11px] text-figma-textMuted mb-1 font-medium">
                  <span>Exam Urgency Factor (40%)</span>
                  <span className="font-bold text-figma-textDark">{p.urgency_score}/100</span>
                </div>
                <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div className="h-full bg-figma-sidebar rounded-full" style={{ width: `${p.urgency_score}%` }} />
                </div>
              </div>

              <div>
                <div className="flex justify-between text-[11px] text-figma-textMuted mb-1 font-medium">
                  <span>Syllabus Workload Factor (25%)</span>
                  <span className="font-bold text-figma-textDark">{p.workload_score}/100</span>
                </div>
                <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div className="h-full bg-amber-500 rounded-full" style={{ width: `${p.workload_score}%` }} />
                </div>
              </div>

              <div>
                <div className="flex justify-between text-[11px] text-figma-textMuted mb-1 font-medium">
                  <span>Weakness Factor (25%)</span>
                  <span className="font-bold text-figma-textDark">{p.weakness_score}/100</span>
                </div>
                <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div className="h-full bg-[#E8412C] rounded-full" style={{ width: `${p.weakness_score}%` }} />
                </div>
              </div>

              <div>
                <div className="flex justify-between text-[11px] text-figma-textMuted mb-1 font-medium">
                  <span>Revision Phase Factor (10%)</span>
                  <span className="font-bold text-figma-textDark">{p.revision_score}/100</span>
                </div>
                <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${p.revision_score}%` }} />
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
