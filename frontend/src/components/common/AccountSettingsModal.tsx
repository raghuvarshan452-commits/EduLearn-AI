import React, { useState } from 'react';
import { School, GraduationCap, ShieldCheck, CheckCircle2, Info } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { EducationLevel } from '../../types';
import { Modal, Button, useToast } from '../ui';

interface Props {
  onClose: () => void;
}

export const AccountSettingsModal: React.FC<Props> = ({ onClose }) => {
  const { user, setEducationLevel } = useAuth();
  const { showToast } = useToast();
  const currentLevel: EducationLevel =
    user?.education_level === 'school_class_10' ? 'school_class_10' : 'college';
  const [selected, setSelected] = useState<EducationLevel>(currentLevel);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const hasChanged = selected !== currentLevel;

  const handleSave = async () => {
    if (!hasChanged) {
      onClose();
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await setEducationLevel(selected);
      showToast(
        selected === 'school_class_10'
          ? 'Switched to Class 10 SSLC School Mode.'
          : 'Switched to College Mode.'
      );
      onClose();
    } catch (err: any) {
      setError(err.message || 'Failed to update education level.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      onClose={onClose}
      title="Account Settings"
      subtitle={user?.email}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={saving} onClick={handleSave}>
            {hasChanged ? 'Switch Education Level' : 'Done'}
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        <div className="space-y-2">
          <p className="text-sm font-medium text-[#252923]">Education Level</p>
          <p className="text-xs text-[#5A5E55] leading-relaxed">
            Your workspace navigation, curriculum, and practice tools adapt to your selected academic stage.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1.5">
            <button
              type="button"
              aria-pressed={selected === 'school_class_10'}
              onClick={() => setSelected('school_class_10')}
              className={`p-4 rounded-xl border text-left transition-all space-y-2.5 ${
                selected === 'school_class_10'
                  ? 'border-[#7D8F68] bg-[#EEF1E8]/70 ring-1 ring-[#7D8F68]/30'
                  : 'border-[#E6E5DF] bg-white hover:border-[#A0AD8B]'
              }`}
            >
              <div className="flex items-center justify-between">
                <div className="w-8 h-8 rounded-lg bg-[#EEF1E8] border border-[#D8DFCE] flex items-center justify-center text-[#4F5D3F]">
                  <School className="w-4 h-4" />
                </div>
                {selected === 'school_class_10' && (
                  <CheckCircle2 className="w-4 h-4 text-[#7D8F68]" />
                )}
              </div>
              <div>
                <div className="text-sm font-semibold text-[#252923]">School Student</div>
                <div className="text-xs text-[#5A5E55] mt-0.5">Tamil Nadu Class 10 SSLC</div>
              </div>
            </button>

            <button
              type="button"
              aria-pressed={selected === 'college'}
              onClick={() => setSelected('college')}
              className={`p-4 rounded-xl border text-left transition-all space-y-2.5 ${
                selected === 'college'
                  ? 'border-[#7D8F68] bg-[#EEF1E8]/70 ring-1 ring-[#7D8F68]/30'
                  : 'border-[#E6E5DF] bg-white hover:border-[#A0AD8B]'
              }`}
            >
              <div className="flex items-center justify-between">
                <div className="w-8 h-8 rounded-lg bg-[#EEF1E8] border border-[#D8DFCE] flex items-center justify-center text-[#4F5D3F]">
                  <GraduationCap className="w-4 h-4" />
                </div>
                {selected === 'college' && (
                  <CheckCircle2 className="w-4 h-4 text-[#7D8F68]" />
                )}
              </div>
              <div>
                <div className="text-sm font-semibold text-[#252923]">College Student</div>
                <div className="text-xs text-[#5A5E55] mt-0.5">University &amp; Higher Ed</div>
              </div>
            </button>
          </div>
        </div>

        <div className="p-4 rounded-xl bg-[#F7F6F2] border border-[#E6E5DF] space-y-2 text-xs text-[#5A5E55]">
          <div className="flex items-center gap-2 font-medium text-[#252923]">
            <ShieldCheck className="w-4 h-4 text-[#7D8F68] flex-shrink-0" />
            <span>Your academic progress is always preserved</span>
          </div>
          <p className="leading-relaxed">
            Switching education levels never deletes or overwrites your existing subjects, exam schedules, chapter progress, or practice history.
          </p>
          {hasChanged && (
            <p className="flex items-start gap-2 pt-1.5 border-t border-[#E6E5DF] text-[#252923]">
              <Info className="w-3.5 h-3.5 text-[#7D8F68] flex-shrink-0 mt-0.5" />
              <span>
                {selected === 'school_class_10'
                  ? 'If you have not set up a Class 10 profile yet, you will be prompted to select your medium and study days.'
                  : 'If you have not configured your College exam schedule yet, you will be guided through quick onboarding.'}
              </span>
            </p>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="p-3 rounded-xl bg-[#FDF2F0] border border-[#F5C6BF] text-[#C23522] text-xs font-medium"
          >
            {error}
          </div>
        )}
      </div>
    </Modal>
  );
};
