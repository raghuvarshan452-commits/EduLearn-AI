import React, { useState } from 'react';
import { Calendar, Upload, Clock, CheckCircle, ArrowRight, Sparkles, AlertCircle, Plus, Trash2, ShieldAlert, FileText } from 'lucide-react';
import { api } from '../../services/api';
import { TimetableItem } from '../../types';
import { useAuth } from '../../context/AuthContext';
import { useApp } from '../../context/AppContext';

export const OnboardingWizard: React.FC = () => {
  const { updateUser, refreshUser } = useAuth();
  const { refreshData, setCurrentView } = useApp();

  const [step, setStep] = useState<number>(1);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [manualText, setManualText] = useState<string>('');
  const [extractedExams, setExtractedExams] = useState<TimetableItem[]>([]);

  // Persistent Capacity Settings
  const [weekdayHours, setWeekdayHours] = useState<number>(3.0);
  const [weekendHours, setWeekendHours] = useState<number>(5.0);
  const [sessionDurationMin, setSessionDurationMin] = useState<number>(45);
  const [breakDurationMin, setBreakDurationMin] = useState<number>(10);

  const handleParseTimetable = async () => {
    if (!file && !manualText.trim()) {
      setError('Please upload a timetable file or enter your exam schedule.');
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const formData = new FormData();
      if (file) formData.append('file', file);
      if (manualText) formData.append('raw_text', manualText);

      const res = await api.uploadTimetable(formData);
      if (res.extracted_exams && res.extracted_exams.length > 0) {
        setExtractedExams(res.extracted_exams);
        setStep(2);
      } else {
        setError('No exams could be extracted. Please add your subjects manually below.');
        setExtractedExams([
          { subject_name: '', subject_code: '', exam_date: '', syllabus_workload: 12, confidence: 1.0, is_uncertain: false }
        ]);
        setStep(2);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to extract timetable');
    } finally {
      setLoading(false);
    }
  };

  const handleAddRow = () => {
    setExtractedExams([
      ...extractedExams,
      {
        subject_name: '',
        subject_code: '',
        exam_date: '',
        syllabus_workload: 12,
        confidence: 1.0,
        is_uncertain: false
      }
    ]);
  };

  const handleRemoveRow = (index: number) => {
    setExtractedExams(extractedExams.filter((_, i) => i !== index));
  };

  const handleUpdateRow = (index: number, field: keyof TimetableItem, value: any) => {
    const updated = [...extractedExams];
    updated[index] = { ...updated[index], [field]: value };
    // If user edits date or name, mark as confirmed
    if (field === 'exam_date' || field === 'subject_name') {
      updated[index].is_uncertain = false;
      updated[index].confidence = 1.0;
    }
    setExtractedExams(updated);
  };

  const handleConfirmTimetable = async () => {
    // Validate rows
    const validExams = extractedExams.filter(e => e.subject_name.trim() && e.exam_date.trim());
    if (validExams.length === 0) {
      setError('Please add at least one subject with a valid exam date.');
      return;
    }

    setLoading(true);
    setError(null);
    try {
      await updateUser({
        daily_hours_weekday: weekdayHours,
        daily_hours_weekend: weekendHours,
        preferred_session_duration_min: sessionDurationMin,
        break_duration_min: breakDurationMin,
        is_onboarded: true,
      });
      await api.confirmTimetable(validExams);
      await refreshUser();
      await refreshData();
      setStep(4);
    } catch (err: any) {
      setError(err.message || 'Failed to confirm timetable and save preferences');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto py-8 px-4">
      <div className="text-center mb-8">
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-blue-50 text-blue-700 text-xs font-semibold uppercase tracking-wider mb-2 border border-blue-200">
          <Sparkles className="w-3.5 h-3.5" /> EduLearn AI Setup
        </div>
        <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">Adaptive Study System Initialization</h1>
        <p className="text-slate-600 text-sm mt-2 max-w-xl mx-auto">
          Set up your real exam schedule and study capacity. EduLearn AI will calibrate priorities and structure a personalized daily plan.
        </p>
      </div>

      {/* Step Indicator */}
      <div className="flex items-center justify-center gap-2 sm:gap-4 mb-8">
        {[
          { num: 1, label: 'Upload Timetable' },
          { num: 2, label: 'Review Schedule' },
          { num: 3, label: 'Study Capacity' },
          { num: 4, label: 'Next: Notes' },
        ].map((s) => (
          <div key={s.num} className="flex items-center gap-2">
            <div className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold transition ${
              step >= s.num ? 'bg-blue-600 text-white shadow-xs' : 'bg-slate-200 text-slate-500'
            }`}>
              {step > s.num ? <CheckCircle className="w-4 h-4" /> : s.num}
            </div>
            <span className={`text-xs font-medium hidden sm:inline ${step >= s.num ? 'text-slate-900' : 'text-slate-500'}`}>
              {s.label}
            </span>
            {s.num < 4 && <div className="w-6 sm:w-10 h-0.5 bg-slate-200" />}
          </div>
        ))}
      </div>

      {error && (
        <div className="mb-6 p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-center gap-3">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* STEP 1: Upload Timetable */}
      {step === 1 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-6">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Upload Examination Timetable</h2>
            <p className="text-xs text-slate-500 mt-1">
              Upload your official timetable document or image. Supported: PDF, Images (PNG, JPG), Excel (.xlsx), CSV, or plain text.
            </p>
          </div>

          <div className="border-2 border-dashed border-slate-300 hover:border-blue-500 rounded-xl p-8 text-center transition bg-slate-50/50 cursor-pointer relative">
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,.webp,.csv,.xlsx,.xls,.txt"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
            />
            <Upload className="w-10 h-10 text-slate-400 mx-auto mb-3" />
            {file ? (
              <div>
                <p className="text-sm font-semibold text-blue-600">{file.name}</p>
                <p className="text-xs text-slate-500 mt-1">{(file.size / 1024).toFixed(1)} KB — Ready to parse</p>
              </div>
            ) : (
              <div>
                <p className="text-sm font-semibold text-slate-700">Click to upload or drag and drop your timetable</p>
                <p className="text-xs text-slate-500 mt-1">PDF, Scanned Image (OCR), Excel Sheet, or CSV</p>
              </div>
            )}
          </div>

          <div className="space-y-2">
            <label className="text-xs font-semibold text-slate-700">Or Paste / Type Schedule Directly:</label>
            <textarea
              rows={4}
              value={manualText}
              onChange={(e) => setManualText(e.target.value)}
              placeholder="Format: Subject Name | YYYY-MM-DD&#10;e.g.&#10;Calculus III | 2026-11-15&#10;Data Structures | 2026-11-20"
              className="w-full bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs text-slate-800 focus:outline-hidden focus:ring-2 focus:ring-blue-500 font-mono"
            />
          </div>

          <div className="flex justify-end">
            <button
              onClick={handleParseTimetable}
              disabled={loading}
              className="px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-2 shadow-xs transition disabled:opacity-50"
            >
              {loading ? 'Processing Timetable...' : 'Extract Exam Schedule'} <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* STEP 2: Editable Review Table with OCR Confidence Flags */}
      {step === 2 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Review & Confirm Exam Schedule</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Verify dates and subject names. Yellow highlights indicate entries that need manual check.
              </p>
            </div>
            <button
              onClick={handleAddRow}
              className="px-3 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-medium flex items-center gap-1.5 self-start"
            >
              <Plus className="w-3.5 h-3.5" /> Add Subject
            </button>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-xl">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <th className="p-3">#</th>
                  <th className="p-3">Subject Name</th>
                  <th className="p-3">Course Code</th>
                  <th className="p-3">Exam Date (YYYY-MM-DD)</th>
                  <th className="p-3">Workload (Hrs)</th>
                  <th className="p-3">Confidence</th>
                  <th className="p-3 text-center">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {extractedExams.map((exam, idx) => {
                  const isLowConf = exam.is_uncertain || (exam.confidence !== undefined && exam.confidence < 0.85);
                  return (
                    <tr key={idx} className={isLowConf ? 'bg-amber-50/60' : 'hover:bg-slate-50/50'}>
                      <td className="p-3 text-slate-400 font-mono">{idx + 1}</td>
                      <td className="p-3">
                        <input
                          type="text"
                          value={exam.subject_name}
                          onChange={(e) => handleUpdateRow(idx, 'subject_name', e.target.value)}
                          placeholder="e.g. Algorithms"
                          className="w-full bg-white border border-slate-200 rounded-md px-2.5 py-1 text-xs text-slate-900 focus:outline-hidden focus:ring-1 focus:ring-blue-500"
                        />
                      </td>
                      <td className="p-3">
                        <input
                          type="text"
                          value={exam.subject_code || ''}
                          onChange={(e) => handleUpdateRow(idx, 'subject_code', e.target.value)}
                          placeholder="e.g. CS201"
                          className="w-24 bg-white border border-slate-200 rounded-md px-2 py-1 text-xs text-slate-700 focus:outline-hidden font-mono"
                        />
                      </td>
                      <td className="p-3">
                        <input
                          type="date"
                          value={exam.exam_date}
                          onChange={(e) => handleUpdateRow(idx, 'exam_date', e.target.value)}
                          className="bg-white border border-slate-200 rounded-md px-2.5 py-1 text-xs text-slate-900 focus:outline-hidden"
                        />
                      </td>
                      <td className="p-3">
                        <input
                          type="number"
                          value={exam.syllabus_workload || 12}
                          onChange={(e) => handleUpdateRow(idx, 'syllabus_workload', parseFloat(e.target.value))}
                          className="w-16 bg-white border border-slate-200 rounded-md px-2 py-1 text-xs text-slate-700 focus:outline-hidden"
                        />
                      </td>
                      <td className="p-3">
                        {isLowConf ? (
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-amber-700 bg-amber-100/80 px-2 py-0.5 rounded">
                            <ShieldAlert className="w-3 h-3" /> Check
                          </span>
                        ) : (
                          <span className="text-[11px] text-emerald-700 font-medium bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                            Verified
                          </span>
                        )}
                      </td>
                      <td className="p-3 text-center">
                        <button
                          onClick={() => handleRemoveRow(idx)}
                          className="p-1 hover:bg-red-50 text-slate-400 hover:text-red-600 rounded transition"
                          title="Remove row"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="flex justify-between items-center pt-2">
            <button
              onClick={() => setStep(1)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50 text-xs font-medium"
            >
              Back
            </button>
            <button
              onClick={() => setStep(3)}
              disabled={extractedExams.length === 0}
              className="px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-2 shadow-xs transition"
            >
              Next: Configure Study Capacity <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: Study Capacity Persistence */}
      {step === 3 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-6">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Study Capacity & Habits</h2>
            <p className="text-xs text-slate-500 mt-1">
              EduLearn AI enforces these capacity limits. The calendar will never schedule more study time than you configure here.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <label className="text-xs font-semibold text-slate-700 flex items-center justify-between">
                <span>Weekday Daily Study Limit</span>
                <span className="text-blue-600 font-bold">{weekdayHours} Hours / day</span>
              </label>
              <input
                type="range"
                min={1.0}
                max={8.0}
                step={0.5}
                value={weekdayHours}
                onChange={(e) => setWeekdayHours(parseFloat(e.target.value))}
                className="w-full accent-blue-600 cursor-pointer"
              />
              <p className="text-[11px] text-slate-500">Monday to Friday study budget.</p>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <label className="text-xs font-semibold text-slate-700 flex items-center justify-between">
                <span>Weekend Daily Study Limit</span>
                <span className="text-blue-600 font-bold">{weekendHours} Hours / day</span>
              </label>
              <input
                type="range"
                min={1.0}
                max={12.0}
                step={0.5}
                value={weekendHours}
                onChange={(e) => setWeekendHours(parseFloat(e.target.value))}
                className="w-full accent-blue-600 cursor-pointer"
              />
              <p className="text-[11px] text-slate-500">Saturday & Sunday study budget.</p>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <label className="text-xs font-semibold text-slate-700 flex items-center justify-between">
                <span>Preferred Session Duration</span>
                <span className="text-blue-600 font-bold">{sessionDurationMin} Minutes</span>
              </label>
              <select
                value={sessionDurationMin}
                onChange={(e) => setSessionDurationMin(parseInt(e.target.value))}
                className="w-full bg-white border border-slate-200 rounded-lg p-2 text-xs text-slate-800 focus:outline-hidden"
              >
                <option value={25}>25 Minutes (Pomodoro Short)</option>
                <option value={30}>30 Minutes</option>
                <option value={45}>45 Minutes (Recommended)</option>
                <option value={60}>60 Minutes (Deep Focus)</option>
                <option value={90}>90 Minutes (Intensive)</option>
              </select>
              <p className="text-[11px] text-slate-500">Target duration for each individual study block.</p>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <label className="text-xs font-semibold text-slate-700 flex items-center justify-between">
                <span>Break Duration</span>
                <span className="text-blue-600 font-bold">{breakDurationMin} Minutes</span>
              </label>
              <select
                value={breakDurationMin}
                onChange={(e) => setBreakDurationMin(parseInt(e.target.value))}
                className="w-full bg-white border border-slate-200 rounded-lg p-2 text-xs text-slate-800 focus:outline-hidden"
              >
                <option value={5}>5 Minutes (Quick Refresh)</option>
                <option value={10}>10 Minutes (Standard)</option>
                <option value={15}>15 Minutes</option>
              </select>
              <p className="text-[11px] text-slate-500">Interval allocated between study sessions.</p>
            </div>
          </div>

          <div className="flex justify-between items-center pt-2">
            <button
              onClick={() => setStep(2)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50 text-xs font-medium"
            >
              Back
            </button>
            <button
              onClick={handleConfirmTimetable}
              disabled={loading}
              className="px-6 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-2 shadow-xs transition disabled:opacity-50"
            >
              {loading ? 'Finalizing Setup...' : 'Confirm Schedule & Complete Setup'} <CheckCircle className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* STEP 4: Next Step — Upload Study Materials Prompt */}
      {step === 4 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-8 shadow-sm text-center space-y-6">
          <div className="w-14 h-14 bg-emerald-50 text-emerald-600 rounded-full flex items-center justify-center mx-auto border border-emerald-200">
            <CheckCircle className="w-8 h-8" />
          </div>

          <div className="max-w-md mx-auto space-y-2">
            <h2 className="text-xl font-bold text-slate-900">Exam Schedule Successfully Created</h2>
            <p className="text-xs text-slate-600 leading-relaxed">
              Your subjects, exam dates, and daily study capacity are saved. To generate topic-level tasks, smart summaries, and adaptive quizzes:
            </p>
          </div>

          <div className="p-4 rounded-xl bg-blue-50 border border-blue-200 max-w-md mx-auto text-left flex items-start gap-3">
            <FileText className="w-5 h-5 text-blue-600 flex-shrink-0 mt-0.5" />
            <div>
              <p className="text-xs font-bold text-blue-900">Upload Study Materials</p>
              <p className="text-[11px] text-blue-700 mt-0.5">
                Upload your course lecture slides or textbook chapters. EduLearn AI will extract real Units, Topics, and Subtopics to populate your schedule.
              </p>
            </div>
          </div>

          <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-3">
            <button
              onClick={() => setCurrentView('materials')}
              className="w-full sm:w-auto px-6 py-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center justify-center gap-2 shadow-sm transition"
            >
              Upload Study Materials <ArrowRight className="w-4 h-4" />
            </button>
            <button
              onClick={() => setCurrentView('dashboard')}
              className="w-full sm:w-auto px-5 py-3 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold transition"
            >
              Go to Dashboard
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
