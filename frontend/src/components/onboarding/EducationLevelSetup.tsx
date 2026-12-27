import React, { useState } from 'react';
import { School, GraduationCap, CheckCircle2, ArrowRight, ShieldCheck, LogOut } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { EducationLevel } from '../../types';
import { Button } from '../ui';

export const EducationLevelSetup: React.FC = () => {
  const { user, setEducationLevel, logout } = useAuth();
  const [selected, setSelected] = useState<EducationLevel | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleContinue = async () => {
    if (!selected) return;
    setSaving(true);
    setError(null);
    try {
      await setEducationLevel(selected);
    } catch (err: any) {
      setError(err.message || 'Could not save your education level. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F7F6F2] flex flex-col items-center justify-center p-4 sm:p-6">
      <div className="w-full max-w-2xl bg-white border border-[#E6E5DF] rounded-2xl p-6 sm:p-8 shadow-elevated space-y-6 animate-slide-up">
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-1.5">
            <h1 className="text-2xl font-semibold text-[#252923] tracking-tight">
              Choose your education level
            </h1>
            <p className="text-sm text-[#5A5E55] leading-relaxed">
              {user?.full_name ? `Welcome, ${user.full_name.split(' ')[0]}. ` : ''}EduLearn AI tailors your dashboard, curriculum, and practice tools to your academic stage. You can update this anytime in Account Settings.
            </p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={logout}
            leftIcon={<LogOut className="w-3.5 h-3.5" />}
          >
            Sign out
          </Button>
        </div>

        {error && (
          <div className="p-3.5 rounded-xl bg-[#FDF0EE] border border-[#F7CFC9] text-[#E8412C] text-xs font-medium">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {/* Option 1: School Student - TN Class 10 SSLC */}
          <button
            type="button"
            onClick={() => setSelected('school_class_10')}
            className={`text-left p-5 rounded-2xl border transition-all space-y-3.5 flex flex-col justify-between ${
              selected === 'school_class_10'
                ? 'border-[#7D8F68] bg-[#EEF1E8]/60 ring-2 ring-[#7D8F68]/20'
                : 'border-[#E6E5DF] bg-white hover:border-[#A0AD8B] hover:bg-[#F7F6F2]/50'
            }`}
          >
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="w-10 h-10 rounded-xl bg-[#EEF1E8] border border-[#E6E5DF] flex items-center justify-center text-[#7D8F68]">
                  <School className="w-5 h-5" />
                </div>
                {selected === 'school_class_10' && (
                  <CheckCircle2 className="w-5 h-5 text-[#7D8F68]" />
                )}
              </div>

              <div>
                <h2 className="text-base font-semibold text-[#252923]">
                  School Student
                </h2>
                <p className="text-xs font-medium text-[#7D8F68] mt-0.5">
                  Tamil Nadu Class 10 SSLC
                </p>
              </div>

              <p className="text-xs text-[#777A72] leading-relaxed">
                Samacheer Kalvi chapters, verified book-back question practice, official Public Exam priorities, and a Class 10 study planner.
              </p>
            </div>

            <div className="pt-2 border-t border-[#E6E5DF]/70 text-[11px] text-[#777A72]">
              English &amp; Tamil Medium · State Board
            </div>
          </button>

          {/* Option 2: College Student */}
          <button
            type="button"
            onClick={() => setSelected('college')}
            className={`text-left p-5 rounded-2xl border transition-all space-y-3.5 flex flex-col justify-between ${
              selected === 'college'
                ? 'border-[#7D8F68] bg-[#EEF1E8]/60 ring-2 ring-[#7D8F68]/20'
                : 'border-[#E6E5DF] bg-white hover:border-[#A0AD8B] hover:bg-[#F7F6F2]/50'
            }`}
          >
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="w-10 h-10 rounded-xl bg-[#EEF1E8] border border-[#E6E5DF] flex items-center justify-center text-[#7D8F68]">
                  <GraduationCap className="w-5 h-5" />
                </div>
                {selected === 'college' && (
                  <CheckCircle2 className="w-5 h-5 text-[#7D8F68]" />
                )}
              </div>

              <div>
                <h2 className="text-base font-semibold text-[#252923]">
                  College Student
                </h2>
                <p className="text-xs font-medium text-[#7D8F68] mt-0.5">
                  University &amp; Higher Education
                </p>
              </div>

              <p className="text-xs text-[#777A72] leading-relaxed">
                Exam timetable priority analyzer, study material uploads, smart summaries, active-recall flashcards, adaptive quizzes, and analytics.
              </p>
            </div>

            <div className="pt-2 border-t border-[#E6E5DF]/70 text-[11px] text-[#777A72]">
              Custom courses · Semester Exam Prep
            </div>
          </button>
        </div>

        <div className="p-3.5 rounded-xl bg-[#F7F6F2] border border-[#E6E5DF] flex items-start gap-2.5 text-xs text-[#777A72]">
          <ShieldCheck className="w-4 h-4 text-[#7D8F68] flex-shrink-0 mt-0.5" />
          <span>
            Your selection is saved to your account so you will not be asked on every sign-in. Any existing study records remain safely preserved if you switch later in Account Settings.
          </span>
        </div>

        <div className="flex justify-end">
          <Button
            variant="primary"
            size="lg"
            disabled={!selected}
            loading={saving}
            onClick={handleContinue}
            rightIcon={<ArrowRight className="w-4 h-4" />}
          >
            {saving ? 'Saving preference...' : 'Continue'}
          </Button>
        </div>
      </div>
    </div>
  );
};
