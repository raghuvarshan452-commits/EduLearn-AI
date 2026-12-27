import React, { useState, useEffect, useMemo } from 'react';
import {
  FileText,
  Upload,
  CheckCircle2,
  AlertTriangle,
  HelpCircle,
  ShieldCheck,
  ShieldAlert,
  Layers,
  RefreshCw,
  Eye,
  X,
  ChevronRight,
  BookOpen,
  ArrowRight,
  Check,
  Trash2
} from 'lucide-react';
import { api } from '../../services/api';
import { StudyMaterial, Topic, MaterialVerificationResult } from '../../types';
import { useApp } from '../../context/AppContext';
import { Modal } from '../ui';

export const StudyMaterialsView: React.FC = () => {
  const { subjects, refreshData } = useApp();
  const [materials, setMaterials] = useState<StudyMaterial[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | null>(subjects[0]?.id || null);
  const [selectedDoc, setSelectedDoc] = useState<StudyMaterial | null>(null);
  const [showRawModal, setShowRawModal] = useState(false);
  const [topics, setTopics] = useState<Topic[]>([]);

  // Step 1: Study Details Selection
  const [selectedUnit, setSelectedUnit] = useState<string>('Unit 1');
  const [isCustomUnit, setIsCustomUnit] = useState(false);
  const [customUnitText, setCustomUnitText] = useState('');
  const [selectedTopic, setSelectedTopic] = useState<string>('');

  // Step 2 & 3: File & Verification State
  const [file, setFile] = useState<File | null>(null);
  const [isVerifying, setIsVerifying] = useState(false);
  const [verificationResult, setVerificationResult] = useState<MaterialVerificationResult | null>(null);
  const [verificationError, setVerificationError] = useState<string | null>(null);
  const [confirmOverride, setConfirmOverride] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [materialToDelete, setMaterialToDelete] = useState<StudyMaterial | null>(null);
  const [deletingMaterial, setDeletingMaterial] = useState(false);
  const [deleteNotice, setDeleteNotice] = useState<string | null>(null);

  useEffect(() => {
    if (selectedSubjectId) {
      loadMaterials();
      loadTopics();
      // Reset verification when switching subjects
      setVerificationResult(null);
      setVerificationError(null);
      setFile(null);
      setConfirmOverride(false);
    }
  }, [selectedSubjectId]);

  const loadMaterials = async () => {
    try {
      const list = await api.listMaterials(selectedSubjectId || undefined);
      setMaterials(list);
      if (list.length > 0 && !selectedDoc) {
        setSelectedDoc(list[0]);
      }
    } catch (err) {
      console.error('Failed to load materials', err);
    }
  };

  const loadTopics = async () => {
    if (!selectedSubjectId) return;
    try {
      const list = await api.listTopics(selectedSubjectId);
      setTopics(list);
    } catch (err) {
      console.error('Failed to load topics', err);
    }
  };

  // Derive unit options from existing topics + standard defaults
  const availableUnits = useMemo(() => {
    const defaultUnits = ['Unit 1', 'Unit 2', 'Unit 3', 'Unit 4', 'Unit 5', 'Complete Syllabus (All Units)'];
    const extractedUnits = topics.map(t => t.unit_name).filter(Boolean) as string[];
    const combined = Array.from(new Set([...defaultUnits, ...extractedUnits]));
    return combined;
  }, [topics]);

  const effectiveUnit = isCustomUnit ? customUnitText.trim() || 'Unit 1' : selectedUnit;
  const currentSubject = subjects.find(s => s.id === selectedSubjectId);

  // Handle file selection
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0] || null;
    setFile(selected);
    setVerificationResult(null);
    setVerificationError(null);
    setConfirmOverride(false);
  };

  // Step 5: Trigger AI-Powered Content Verification
  const handleVerify = async () => {
    if (!file || !selectedSubjectId) return;
    setIsVerifying(true);
    setVerificationError(null);
    setVerificationResult(null);
    setConfirmOverride(false);

    try {
      const formData = new FormData();
      formData.append('subject_id', selectedSubjectId.toString());
      if (effectiveUnit) formData.append('unit_name', effectiveUnit);
      if (selectedTopic.trim()) formData.append('topic_name', selectedTopic.trim());
      formData.append('file', file);

      const result = await api.verifyMaterial(formData);
      setVerificationResult(result);
    } catch (err: any) {
      console.error('Verification error:', err);
      setVerificationError(err.message || 'Verification could not be completed. Please try again.');
    } finally {
      setIsVerifying(false);
    }
  };

  // Step 8: Proceed with Final Upload & Extraction
  const handleFinalUpload = async () => {
    if (!file || !selectedSubjectId) return;
    setUploading(true);

    try {
      const formData = new FormData();
      formData.append('subject_id', selectedSubjectId.toString());
      formData.append('file', file);
      if (effectiveUnit) formData.append('unit_name', effectiveUnit);
      if (verificationResult?.verification_token) {
        formData.append('verification_token', verificationResult.verification_token);
      }
      if (confirmOverride) {
        formData.append('confirmed_override', 'true');
      }

      const newMat = await api.uploadMaterial(formData);
      setFile(null);
      setVerificationResult(null);
      setConfirmOverride(false);

      await loadMaterials();
      await loadTopics();
      await refreshData();
      setSelectedDoc(newMat);
    } catch (err: any) {
      console.error('Upload failed:', err);
      alert(err.message || 'Failed to upload study material.');
    } finally {
      setUploading(false);
    }
  };

  // Reset file selection
  const handleReplaceFile = () => {
    setFile(null);
    setVerificationResult(null);
    setVerificationError(null);
    setConfirmOverride(false);
  };

  // Delete uploaded study material safely
  const handleConfirmDeleteMaterial = async () => {
    if (!materialToDelete) return;
    setDeletingMaterial(true);
    setDeleteNotice(null);
    try {
      await api.deleteMaterial(materialToDelete.id);
      if (selectedDoc?.id === materialToDelete.id) {
        setSelectedDoc(null);
      }
      setDeleteNotice(`Deleted "${materialToDelete.file_name}".`);
      setMaterialToDelete(null);
      await loadMaterials();
      await loadTopics();
      await refreshData();
    } catch (err: any) {
      setVerificationError(err?.message || 'Unable to delete study material.');
    } finally {
      setDeletingMaterial(false);
    }
  };

  // Group topics by unit_name
  const groupedUnits = topics.reduce((acc: { [key: string]: Topic[] }, t) => {
    const uName = t.unit_name || 'Unit 1: Core Syllabus';
    if (!acc[uName]) acc[uName] = [];
    acc[uName].push(t);
    return acc;
  }, {});

  return (
    <div className="space-y-6 max-w-6xl mx-auto pb-12">
      <div>
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EEF2EA] text-figma-sidebar text-xs font-bold uppercase tracking-wider mb-2 border border-[#D6DFCC]">
          <FileText className="w-3.5 h-3.5" /> Course Materials & Syllabus
        </div>
        <h1 className="text-2xl sm:text-3xl font-black text-figma-textDark tracking-tight">Study Materials & Topic Tree</h1>
        <p className="text-figma-textMuted text-xs sm:text-sm mt-1">
          Upload textbook PDFs, lecture slides, or course notes. EduLearn AI verifies academic alignment before extracting hierarchical Units, Topics, and Subtopics.
        </p>
      </div>

      {/* Subject Tabs */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1">
        {subjects.map((s) => (
          <button
            key={s.id}
            onClick={() => { setSelectedSubjectId(s.id); setSelectedDoc(null); }}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition ${
              selectedSubjectId === s.id
                ? 'bg-figma-sidebar text-white shadow-xs'
                : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            {s.name}
          </button>
        ))}
      </div>

      {/* STEP 1 & 2: Upload Box with AI Material Verification */}
      <div className="figma-card p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <h3 className="text-sm font-bold text-figma-textDark flex items-center gap-2">
            <Upload className="w-4 h-4 text-figma-sidebar" /> Upload & Verify Study Material for {currentSubject?.name || 'Selected Subject'}
          </h3>
          <span className="text-[11px] font-semibold text-[#556743] bg-[#EEF2EA] px-2.5 py-1 rounded-lg border border-[#D6DFCC]">
            AI Content Verification Active
          </span>
        </div>

        {/* Step 1 Form: Subject, Unit & Chapter Details */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 bg-slate-50/70 p-3.5 rounded-2xl border border-slate-200/80">
          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">
              Selected Subject
            </label>
            <div className="px-3 py-2 rounded-xl bg-white border border-slate-200 text-xs font-bold text-figma-sidebar truncate">
              {currentSubject?.name || 'No subject selected'}
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">
              Target Unit / Module <span className="text-[#6E8359]">*</span>
            </label>
            {!isCustomUnit ? (
              <div className="flex gap-1.5">
                <select
                  value={selectedUnit}
                  onChange={(e) => {
                    if (e.target.value === '__custom__') {
                      setIsCustomUnit(true);
                      setCustomUnitText('');
                    } else {
                      setSelectedUnit(e.target.value);
                    }
                  }}
                  className="w-full px-3 py-2 rounded-xl bg-white border border-slate-200 text-xs text-slate-700 font-medium focus:outline-none focus:border-figma-sidebar"
                >
                  {availableUnits.map(u => (
                    <option key={u} value={u}>{u}</option>
                  ))}
                  <option value="__custom__">+ Enter Custom Unit...</option>
                </select>
              </div>
            ) : (
              <div className="flex gap-1.5">
                <input
                  type="text"
                  placeholder="e.g. Unit 3: Search"
                  value={customUnitText}
                  onChange={(e) => setCustomUnitText(e.target.value)}
                  className="flex-1 px-3 py-2 rounded-xl bg-white border border-slate-200 text-xs text-slate-700 font-medium focus:outline-none focus:border-figma-sidebar"
                />
                <button
                  type="button"
                  onClick={() => setIsCustomUnit(false)}
                  className="px-2 py-1 text-[11px] font-bold text-slate-500 hover:text-slate-700"
                >
                  List
                </button>
              </div>
            )}
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">
              Chapter / Topic <span className="text-slate-400 font-normal">(Optional)</span>
            </label>
            <input
              type="text"
              placeholder="e.g. Knowledge Representation"
              value={selectedTopic}
              onChange={(e) => setSelectedTopic(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-white border border-slate-200 text-xs text-slate-700 font-medium focus:outline-none focus:border-figma-sidebar"
            />
          </div>
        </div>

        {/* Step 2 Form: File Input & Verification Trigger */}
        {!verificationResult && (
          <div className="flex flex-col sm:flex-row items-center gap-3 pt-1">
            <input
              type="file"
              accept=".pdf,.docx,.pptx,.txt,.png,.jpg,.jpeg,.webp"
              onChange={handleFileChange}
              disabled={isVerifying || uploading}
              className="w-full sm:flex-1 text-xs text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-bold file:bg-[#EEF2EA] file:text-figma-sidebar hover:file:bg-[#D6DFCC] cursor-pointer"
            />

            <button
              type="button"
              onClick={handleVerify}
              disabled={!file || isVerifying || !selectedSubjectId}
              className="w-full sm:w-auto px-6 py-2.5 rounded-2xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-bold shadow-xs transition disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {isVerifying ? (
                <>
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Verifying Content with AI...</span>
                </>
              ) : (
                <>
                  <ShieldCheck className="w-3.5 h-3.5" />
                  <span>Verify Study Material</span>
                </>
              )}
            </button>
          </div>
        )}

        {/* Verification Error Notice */}
        {verificationError && (
          <div className="p-4 rounded-2xl bg-[#FDF0EE] border border-[#F7CFC9] text-xs text-[#E8412C] flex items-start justify-between gap-3">
            <div className="flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-[#E8412C] flex-shrink-0 mt-0.5" />
              <div>
                <p className="font-bold">Verification Error</p>
                <p className="mt-0.5 text-[#E8412C]">{verificationError}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={handleVerify}
              className="px-3 py-1.5 rounded-xl bg-rose-600 text-white font-bold text-[11px] hover:bg-rose-700 transition"
            >
              Retry
            </button>
          </div>
        )}

        {/* STEP 6: VERIFICATION RESULT CARD */}
        {verificationResult && (
          <div className={`rounded-2xl border p-5 space-y-4 transition-all ${
            verificationResult.verification_status === 'MATCH'
              ? 'bg-emerald-50/40 border-emerald-300'
              : verificationResult.verification_status === 'MISMATCH'
              ? 'bg-[#FDF0EE]/50 border-[#E8412C]/50'
              : 'bg-amber-50/50 border-amber-300'
          }`}>
            {/* Header: Status Pill & File Name */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-200/60 pb-3">
              <div className="flex items-center gap-2.5">
                {verificationResult.verification_status === 'MATCH' && (
                  <div className="w-8 h-8 rounded-xl bg-emerald-100 flex items-center justify-center text-emerald-700">
                    <CheckCircle2 className="w-5 h-5" />
                  </div>
                )}
                {verificationResult.verification_status === 'MISMATCH' && (
                  <div className="w-8 h-8 rounded-xl bg-[#FBE0DC] flex items-center justify-center text-[#E8412C]">
                    <AlertTriangle className="w-5 h-5" />
                  </div>
                )}
                {verificationResult.verification_status === 'UNCERTAIN' && (
                  <div className="w-8 h-8 rounded-xl bg-amber-100 flex items-center justify-center text-amber-700">
                    <HelpCircle className="w-5 h-5" />
                  </div>
                )}
                <div>
                  <div className="flex items-center gap-2">
                    <h4 className="text-sm font-bold text-figma-textDark">
                      {verificationResult.verification_status === 'MATCH' && 'Document Alignment Verified'}
                      {verificationResult.verification_status === 'MISMATCH' && 'Document Mismatch Detected'}
                      {verificationResult.verification_status === 'UNCERTAIN' && 'Verification Inconclusive'}
                    </h4>
                    <span className={`text-[10px] font-extrabold uppercase px-2.5 py-0.5 rounded-full border ${
                      verificationResult.verification_status === 'MATCH'
                        ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                        : verificationResult.verification_status === 'MISMATCH'
                        ? 'bg-[#FBE0DC] text-[#E8412C] border-[#E8412C]/50'
                        : 'bg-amber-100 text-amber-800 border-amber-300'
                    }`}>
                      {verificationResult.verification_status}
                    </span>
                  </div>
                  <p className="text-xs text-figma-textMuted font-medium truncate max-w-md">
                    File: <span className="font-semibold text-slate-700">{verificationResult.file_name}</span>
                  </p>
                </div>
              </div>

              <div className="text-[11px] text-slate-500 font-medium">
                Confidence: <span className="font-bold text-slate-700">{(verificationResult.confidence * 100).toFixed(0)}%</span>
                <span className="mx-1.5">•</span>
                Method: <span className="font-bold text-slate-700">{verificationResult.analysis_method}</span>
              </div>
            </div>

            {/* Comparison Grid: Selected vs Detected */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="bg-white p-3.5 rounded-xl border border-slate-200/80 space-y-1">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Your Selection</span>
                <p className="text-xs font-bold text-figma-textDark">
                  Subject: <span className="text-figma-sidebar font-semibold">{verificationResult.selected_subject}</span>
                </p>
                <p className="text-xs font-bold text-figma-textDark">
                  Target Unit: <span className="text-figma-sidebar font-semibold">{verificationResult.selected_unit || 'Not specified'}</span>
                </p>
                {verificationResult.selected_topic && (
                  <p className="text-xs font-bold text-figma-textDark">
                    Topic: <span className="text-figma-sidebar font-semibold">{verificationResult.selected_topic}</span>
                  </p>
                )}
              </div>

              <div className={`p-3.5 rounded-xl border space-y-1 ${
                verificationResult.verification_status === 'MATCH'
                  ? 'bg-emerald-50/70 border-emerald-200'
                  : verificationResult.verification_status === 'MISMATCH'
                  ? 'bg-[#FDF0EE]/70 border-[#F7CFC9]'
                  : 'bg-amber-50/70 border-amber-200'
              }`}>
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Detected from Content</span>
                <p className="text-xs font-bold text-figma-textDark">
                  Subject: <span className="font-semibold text-slate-800">{verificationResult.detected_subject || 'Not detected'}</span>
                </p>
                <p className="text-xs font-bold text-figma-textDark">
                  Unit(s): <span className="font-semibold text-slate-800">{verificationResult.detected_unit || 'No unit heading found'}</span>
                </p>
                <p className="text-xs font-bold text-figma-textDark">
                  Filename Signal: <span className="font-normal text-slate-600">
                    {verificationResult.filename_match === true ? 'Matches Unit' : verificationResult.filename_match === false ? 'Differs from Target Unit' : 'No explicit unit tag'}
                  </span>
                </p>
              </div>
            </div>

            {/* Explanation & Reasons */}
            <div className="bg-white/90 p-3.5 rounded-xl border border-slate-200/80 space-y-2">
              <p className="text-xs font-medium text-slate-700 leading-relaxed">
                {verificationResult.explanation}
              </p>
              {verificationResult.reasons.length > 0 && (
                <ul className="text-[11px] text-slate-600 space-y-1 list-disc list-inside">
                  {verificationResult.reasons.map((r, idx) => (
                    <li key={idx}>{r}</li>
                  ))}
                </ul>
              )}
            </div>

            {/* Detected Academic Topics */}
            {verificationResult.detected_topics.length > 0 && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700">Detected Topics in Document:</span>
                <div className="flex flex-wrap gap-1.5">
                  {verificationResult.detected_topics.map((t, idx) => (
                    <span key={idx} className="text-[11px] bg-white border border-slate-200 text-figma-sidebar font-semibold px-2.5 py-1 rounded-lg shadow-2xs">
                      {t}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Multi-unit Notice */}
            {verificationResult.covers_multiple_units && (
              <div className="text-[11px] bg-[#EEF2EA] border border-[#D6DFCC] text-figma-sidebar p-2.5 rounded-xl">
                <strong>Multi-Unit Document:</strong> This document contains material for multiple units ({verificationResult.detected_unit}). Proceeding will extract the full syllabus.
              </div>
            )}

            {/* Mismatch Override Confirmation Checkbox */}
            {verificationResult.verification_status === 'MISMATCH' && (
              <div className="p-3 bg-white rounded-xl border border-[#F7CFC9] space-y-2">
                <p className="text-xs font-semibold text-[#E8412C]">
                  Mismatch Notice: This document appears to cover a different unit or subject than your selection.
                </p>
                <label className="flex items-start gap-2 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={confirmOverride}
                    onChange={(e) => setConfirmOverride(e.target.checked)}
                    className="mt-0.5 rounded text-figma-sidebar focus:ring-purple-400"
                  />
                  <span className="text-xs text-slate-700">
                    I confirm this document is intentional for my study plan and wish to proceed with extracting its topics.
                  </span>
                </label>
              </div>
            )}

            {/* Action Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200/60">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleReplaceFile}
                  disabled={uploading}
                  className="px-4 py-2 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-bold transition"
                >
                  Replace Document
                </button>
                <button
                  type="button"
                  onClick={handleVerify}
                  disabled={isVerifying || uploading}
                  className="px-4 py-2 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-bold transition flex items-center gap-1.5"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${isVerifying ? 'animate-spin' : ''}`} />
                  Verify Again
                </button>
              </div>

              {/* Proceed Action Button */}
              {verificationResult.verification_status === 'MATCH' && (
                <button
                  type="button"
                  onClick={handleFinalUpload}
                  disabled={uploading}
                  className="px-6 py-2.5 rounded-2xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-xs transition flex items-center gap-2"
                >
                  {uploading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
                  {uploading ? 'Extracting Syllabus...' : 'Continue & Extract Syllabus'}
                </button>
              )}

              {verificationResult.verification_status === 'MISMATCH' && (
                <button
                  type="button"
                  onClick={handleFinalUpload}
                  disabled={!confirmOverride || uploading}
                  className="px-6 py-2.5 rounded-2xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-bold shadow-xs transition disabled:opacity-40 flex items-center gap-2"
                >
                  {uploading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <ArrowRight className="w-3.5 h-3.5" />}
                  {uploading ? 'Extracting Syllabus...' : 'Proceed with Confirmed Override'}
                </button>
              )}

              {verificationResult.verification_status === 'UNCERTAIN' && (
                <button
                  type="button"
                  onClick={handleFinalUpload}
                  disabled={uploading}
                  className="px-6 py-2.5 rounded-2xl bg-figma-sidebar hover:bg-figma-sidebarActive text-white text-xs font-bold shadow-xs transition flex items-center gap-2"
                >
                  {uploading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                  {uploading ? 'Extracting Syllabus...' : 'Proceed & Extract Anyway'}
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Main Grid: Files & Extracted Topic Tree */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Files Status */}
        <div className="space-y-3">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Uploaded Files</h3>
          {deleteNotice && (
            <div className="p-3 rounded-xl bg-[#EEF2EA] border border-[#D6DFCC] text-xs font-medium text-[#556743]">
              {deleteNotice}
            </div>
          )}
          {materials.length === 0 ? (
            <div className="p-6 rounded-2xl bg-white border border-slate-200 text-center text-xs text-slate-500">
              No files uploaded for this subject yet. Upload course notes above to extract your syllabus.
            </div>
          ) : (
            materials.map((m) => (
              <div
                key={m.id}
                onClick={() => setSelectedDoc(m)}
                className={`p-4 rounded-2xl border cursor-pointer transition ${
                  selectedDoc?.id === m.id
                    ? 'bg-[#EEF2EA]/60 border-[#9CAF88]'
                    : 'bg-white border-slate-200 hover:border-slate-300'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileText className="w-4 h-4 text-figma-sidebar flex-shrink-0" />
                    <span className="text-xs font-bold text-figma-textDark truncate max-w-[150px]">{m.file_name}</span>
                  </div>
                  <div className="flex items-center gap-1.5 flex-shrink-0">
                    <span className="text-[10px] px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-bold border border-emerald-200">
                      {m.extracted_text_status}
                    </span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setMaterialToDelete(m);
                      }}
                      className="p-1 rounded-lg text-slate-400 hover:text-[#C23522] hover:bg-[#FDF2F0] transition"
                      aria-label={`Delete material ${m.file_name}`}
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
                <div className="flex items-center justify-between text-[11px] text-figma-textMuted mt-2 font-medium">
                  <span>{(m.file_size / 1024).toFixed(0)} KB</span>
                  <span>{m.processed_doc?.page_count || 1} Page(s)</span>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Right 2 Columns: Topic Tree Hierarchy */}
        <div className="lg:col-span-2 figma-card p-6 space-y-6">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-sm font-bold text-figma-textDark">Extracted Syllabus & Topic Tree</h3>
              <p className="text-xs text-figma-textMuted mt-0.5">
                {topics.length} Topic(s) detected across {Object.keys(groupedUnits).length} Unit(s)
              </p>
            </div>
            {selectedDoc?.processed_doc && (
              <button
                onClick={() => setShowRawModal(true)}
                className="px-3.5 py-1.5 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold flex items-center gap-1.5 transition"
              >
                <Eye className="w-3.5 h-3.5 text-slate-500" /> View Extracted Text
              </button>
            )}
          </div>

          {topics.length === 0 ? (
            <div className="py-12 text-center text-slate-500 text-xs space-y-2">
              <BookOpen className="w-8 h-8 mx-auto text-[#9CAF88]" />
              <p className="font-bold text-figma-textDark">No syllabus topics extracted for {currentSubject?.name || 'this subject'} yet.</p>
              <p className="text-[11px] text-figma-textMuted">Upload course materials or lecture slides above to automatically build your topic hierarchy.</p>
            </div>
          ) : (
            <div className="space-y-4">
              {Object.entries(groupedUnits).map(([unitName, unitTopics]) => (
                <div key={unitName} className="border border-slate-200 rounded-2xl p-4 bg-slate-50/50 space-y-3">
                  <div className="flex items-center gap-2">
                    <Layers className="w-4 h-4 text-figma-sidebar" />
                    <h4 className="text-xs font-bold text-figma-textDark uppercase tracking-wide">{unitName}</h4>
                    <span className="text-[10px] text-figma-textMuted font-medium">({unitTopics.length} topics)</span>
                  </div>

                  <div className="space-y-2 pl-2 border-l-2 border-[#D6DFCC]">
                    {unitTopics.map((topic) => (
                      <div key={topic.id} className="bg-white border border-slate-200 rounded-xl p-3 space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-bold text-figma-textDark">{topic.name}</span>
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-md border ${
                            topic.status === 'Strong'
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : topic.status === 'Developing'
                              ? 'bg-[#EEF2EA] text-figma-sidebar border-[#D6DFCC]'
                              : topic.status === 'Weak'
                              ? 'bg-[#FDF0EE] text-[#E8412C] border-[#F7CFC9]'
                              : 'bg-slate-100 text-slate-600 border-slate-200'
                          }`}>
                            {topic.status === 'Not Assessed' ? 'Not Yet Assessed' : topic.status}
                          </span>
                        </div>

                        {topic.subtopics && topic.subtopics.length > 0 && (
                          <div className="flex flex-wrap gap-1 mt-1">
                            {topic.subtopics.map((sub, sIdx) => (
                              <span key={sIdx} className="text-[10px] bg-slate-100 text-slate-600 px-2 py-0.5 rounded-md font-medium">
                                • {sub}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Raw Extracted Text Modal */}
      {showRawModal && selectedDoc?.processed_doc && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-3xl border border-slate-200 max-w-3xl w-full max-h-[85vh] flex flex-col shadow-2xl">
            <div className="flex items-center justify-between p-4 border-b border-slate-100">
              <div>
                <h4 className="text-sm font-bold text-figma-textDark">{selectedDoc.file_name}</h4>
                <p className="text-xs text-figma-textMuted">Raw Extracted Text & Headings</p>
              </div>
              <button onClick={() => setShowRawModal(false)} className="p-1 hover:bg-slate-100 rounded-lg text-slate-400 hover:text-slate-700">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-4 overflow-y-auto font-mono text-xs text-slate-700 whitespace-pre-wrap leading-relaxed bg-slate-50 flex-1">
              {selectedDoc.processed_doc.extracted_text}
            </div>
          </div>
        </div>
      )}
      {/* Delete Material Confirmation Modal */}
      <Modal
        open={Boolean(materialToDelete)}
        onClose={() => !deletingMaterial && setMaterialToDelete(null)}
        title="Delete Study Material"
        subtitle={materialToDelete?.file_name}
        maxWidthClass="max-w-md"
        footer={
          <>
            <button
              type="button"
              onClick={() => setMaterialToDelete(null)}
              disabled={deletingMaterial}
              className="px-4 py-2 rounded-xl border border-slate-200 text-slate-700 text-xs font-bold hover:bg-slate-50 transition disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={deletingMaterial}
              onClick={handleConfirmDeleteMaterial}
              className="px-4 py-2 rounded-xl bg-[#C23522] hover:bg-[#A62B1A] text-white text-xs font-bold transition disabled:opacity-50"
            >
              {deletingMaterial ? 'Deleting...' : 'Delete Material'}
            </button>
          </>
        }
      >
        <p className="text-xs text-[#5A5E55] leading-relaxed">
          Remove this uploaded file? Extracted topics, summaries, flashcards, and quiz history will remain preserved.
        </p>
      </Modal>
    </div>
  );
};