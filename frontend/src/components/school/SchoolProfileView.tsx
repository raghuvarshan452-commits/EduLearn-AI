import React, { useState, useEffect } from 'react';
import { Save, School, AlertCircle, CheckCircle2 } from 'lucide-react';
import { api } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import {
  Card,
  Badge,
  Button,
  Input,
  FieldLabel,
  FieldHelper,
  PageHeader,
  useToast,
} from '../ui';

const ALL_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const ALL_SUBJECTS = ['Tamil', 'English', 'Mathematics', 'Science', 'Social Science'];

interface Props {
  initialProfile: any | null;
  onSaved: (profile: any) => void;
  isFirstTime?: boolean;
}

export const SchoolProfileView: React.FC<Props> = ({
  initialProfile,
  onSaved,
  isFirstTime = false,
}) => {
  const { user } = useAuth();
  const { showToast } = useToast();
  const [studentName, setStudentName] = useState(
    initialProfile?.student_name || user?.full_name || ''
  );
  const [medium, setMedium] = useState<'English' | 'Tamil'>(
    initialProfile?.medium || 'English'
  );
  const [academicYear, setAcademicYear] = useState(
    initialProfile?.academic_year || '2025-2026'
  );
  const [preferredDays, setPreferredDays] = useState<string[]>(
    initialProfile?.preferred_study_days || ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
  );
  const [preferredSubjects, setPreferredSubjects] = useState<string[]>(
    initialProfile?.preferred_subjects || ALL_SUBJECTS
  );
  const [dailyMinutes, setDailyMinutes] = useState<number>(
    initialProfile?.daily_study_minutes || 120
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (initialProfile) {
      setStudentName(initialProfile.student_name || user?.full_name || '');
      setMedium(initialProfile.medium || 'English');
      setAcademicYear(initialProfile.academic_year || '2025-2026');
      setPreferredDays(
        initialProfile.preferred_study_days || ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
      );
      setPreferredSubjects(initialProfile.preferred_subjects || ALL_SUBJECTS);
      setDailyMinutes(initialProfile.daily_study_minutes || 120);
    }
  }, [initialProfile, user]);

  const toggleItem = (list: string[], val: string, setter: (v: string[]) => void) => {
    setter(list.includes(val) ? list.filter((x) => x !== val) : [...list, val]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!academicYear.trim()) {
      setError('Please enter your academic year (e.g. 2025-2026).');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const saved = await api.upsertSchoolProfile({
        board: 'Tamil Nadu State Board',
        class_level: '10',
        medium,
        academic_year: academicYear.trim(),
        student_name: studentName.trim() || user?.full_name || 'Student',
        preferred_study_days: preferredDays.length
          ? preferredDays
          : ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'],
        preferred_subjects: preferredSubjects.length ? preferredSubjects : ALL_SUBJECTS,
        daily_study_minutes: dailyMinutes,
      });
      showToast('Class 10 school profile saved.');
      onSaved(saved);
    } catch (err: any) {
      setError(err.message || 'Failed to save school profile.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6 pb-12 min-w-0">
      <PageHeader
        title={isFirstTime ? 'Set Up Your Class 10 Profile' : 'Class 10 Profile'}
        description="Configure your Tamil Nadu State Board (Samacheer Kalvi) medium, preferred study schedule, and daily study target."
        meta={
          <Badge variant="sage" icon={<School className="w-3.5 h-3.5 text-[#4F5D3F]" />}>
            Standard 10 / SSLC · Separate from College Mode
          </Badge>
        }
      />

      <Card padding="lg">
        {error && (
          <div
            role="alert"
            className="mb-5 p-3.5 rounded-xl bg-[#FDF2F0] border border-[#F5C6BF] text-[#C23522] text-xs font-medium flex items-center gap-2.5"
          >
            <AlertCircle className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-6">
          {/* Section 1: Student & Board Details */}
          <div className="space-y-4">
            <h2 className="text-sm font-semibold text-[#252923] pb-2 border-b border-[#E6E5DF]">
              Student &amp; Curriculum Details
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <FieldLabel htmlFor="prof-board">Board &amp; Class</FieldLabel>
                <Input
                  id="prof-board"
                  type="text"
                  disabled
                  value="Tamil Nadu State Board — Class 10"
                />
              </div>

              <div>
                <FieldLabel htmlFor="prof-name">Student Name</FieldLabel>
                <Input
                  id="prof-name"
                  type="text"
                  required
                  value={studentName}
                  onChange={(e) => setStudentName(e.target.value)}
                  placeholder="Enter your name"
                />
              </div>

              <div>
                <FieldLabel>Medium of Instruction</FieldLabel>
                <div className="grid grid-cols-2 gap-2.5">
                  {(['English', 'Tamil'] as const).map((m) => {
                    const active = medium === m;
                    return (
                      <button
                        type="button"
                        key={m}
                        aria-pressed={active}
                        onClick={() => setMedium(m)}
                        className={`h-10 px-3 rounded-xl text-[13px] font-medium border inline-flex items-center justify-center gap-1.5 transition-colors ${
                          active
                            ? 'bg-[#7D8F68] text-white border-[#7D8F68]'
                            : 'bg-[#FBFAF7] text-[#252923] border-[#E6E5DF] hover:bg-[#EEF1E8] hover:border-[#A0AD8B]'
                        }`}
                      >
                        {active && <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />}
                        <span>{m} Medium</span>
                      </button>
                    );
                  })}
                </div>
                {medium === 'Tamil' && (
                  <FieldHelper>
                    Tamil-medium textbooks (Tamil, Social Science, Science, Mathematics) are extracted from Tamil OCR; formula-heavy chapters are clearly marked for review.
                  </FieldHelper>
                )}
              </div>

              <div>
                <FieldLabel htmlFor="prof-year">Academic Year</FieldLabel>
                <Input
                  id="prof-year"
                  type="text"
                  required
                  value={academicYear}
                  onChange={(e) => setAcademicYear(e.target.value)}
                  placeholder="e.g. 2025-2026"
                />
              </div>
            </div>
          </div>

          {/* Section 2: Study Preferences */}
          <div className="space-y-4">
            <h2 className="text-sm font-semibold text-[#252923] pb-2 border-b border-[#E6E5DF]">
              Study Schedule Preferences
            </h2>

            <div>
              <FieldLabel>Preferred Study Days</FieldLabel>
              <div className="flex flex-wrap gap-2">
                {ALL_DAYS.map((d) => {
                  const active = preferredDays.includes(d);
                  return (
                    <button
                      type="button"
                      key={d}
                      aria-pressed={active}
                      onClick={() => toggleItem(preferredDays, d, setPreferredDays)}
                      className={`h-9 px-3.5 rounded-xl text-xs font-medium border transition-colors ${
                        active
                          ? 'bg-[#EEF1E8] text-[#252923] border-[#7D8F68]'
                          : 'bg-white text-[#5A5E55] border-[#E6E5DF] hover:border-[#A0AD8B]'
                      }`}
                    >
                      {d}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <FieldLabel>Preferred Subjects</FieldLabel>
              <div className="flex flex-wrap gap-2">
                {ALL_SUBJECTS.map((s) => {
                  const active = preferredSubjects.includes(s);
                  return (
                    <button
                      type="button"
                      key={s}
                      aria-pressed={active}
                      onClick={() => toggleItem(preferredSubjects, s, setPreferredSubjects)}
                      className={`h-9 px-3.5 rounded-xl text-xs font-medium border transition-colors ${
                        active
                          ? 'bg-[#EEF1E8] text-[#252923] border-[#7D8F68]'
                          : 'bg-white text-[#5A5E55] border-[#E6E5DF] hover:border-[#A0AD8B]'
                      }`}
                    >
                      {s}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="p-4 rounded-xl bg-[#FBFAF7] border border-[#E6E5DF] space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <FieldLabel htmlFor="prof-minutes" className="mb-0">
                  Daily Available Study Time
                </FieldLabel>
                <span className="text-sm font-semibold text-[#4F5D3F] tabular-nums">
                  {dailyMinutes} min ({(dailyMinutes / 60).toFixed(1)}h)
                </span>
              </div>
              <input
                id="prof-minutes"
                type="range"
                min={30}
                max={360}
                step={15}
                value={dailyMinutes}
                onChange={(e) => setDailyMinutes(Number(e.target.value))}
                className="w-full accent-[#7D8F68] cursor-pointer"
              />
              <div className="flex justify-between text-[11px] text-[#777A72] tabular-nums">
                <span>30 min</span>
                <span>3 hours</span>
                <span>6 hours</span>
              </div>
            </div>
          </div>

          <div className="pt-2 flex justify-end">
            <Button
              type="submit"
              variant="primary"
              size="lg"
              loading={saving}
              leftIcon={<Save className="w-4 h-4" />}
              className="w-full sm:w-auto"
            >
              {isFirstTime ? 'Save & Open Class 10 Dashboard' : 'Update Profile'}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
};
