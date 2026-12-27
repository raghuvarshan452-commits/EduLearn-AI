import React from 'react';
import { Sparkles, Calendar, BookOpen, AlertCircle, ArrowRight, CheckCircle2 } from 'lucide-react';
import { useApp } from '../../context/AppContext';

export const DemoWalkthroughBar: React.FC = () => {
  const { currentView, setCurrentView } = useApp();

  const steps = [
    { id: 'dashboard', label: '1. Exam Timetable & Status', icon: Calendar },
    { id: 'materials', label: '2. DBMS Notes Upload', icon: BookOpen },
    { id: 'quizzes', label: '3. Adaptive Quiz (Simulate 42%)', icon: AlertCircle },
    { id: 'calendar', label: '4. Adapted Study Plan', icon: Sparkles },
    { id: 'analytics', label: '5. Learning Analytics', icon: CheckCircle2 },
  ];

  return (
    <div className="bg-gradient-to-r from-slate-900 via-brand-950 to-slate-900 border-b border-brand-500/20 px-4 py-2.5">
      <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-2 font-semibold text-brand-300">
          <span className="flex h-2 w-2 relative">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-brand-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2 w-2 bg-brand-500"></span>
          </span>
          <span>GUIDED EXAM PREPARATION WORKFLOW:</span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
          {steps.map((s, idx) => {
            const Icon = s.icon;
            const isActive = currentView === s.id;
            return (
              <button
                key={s.id}
                onClick={() => setCurrentView(s.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-medium transition ${
                  isActive
                    ? 'bg-brand-500 text-white shadow-md shadow-brand-500/30'
                    : 'bg-slate-800/80 text-slate-300 hover:bg-slate-700 hover:text-white'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{s.label}</span>
                {idx < steps.length - 1 && <ArrowRight className="w-3 h-3 text-slate-500 hidden md:inline ml-1" />}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
