import React, { useState, useEffect } from 'react';
import { Play, Pause, RotateCcw, CheckCircle, X, Sparkles } from 'lucide-react';
import { StudyTask } from '../../types';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';

interface FocusTimerModalProps {
  task: StudyTask;
  onClose: () => void;
}

export const FocusTimerModal: React.FC<FocusTimerModalProps> = ({ task, onClose }) => {
  const { refreshData } = useApp();
  const initialSeconds = task.estimated_duration_min * 60;
  const [timeLeft, setTimeLeft] = useState(initialSeconds);
  const [isRunning, setIsRunning] = useState(false);
  const [isCompleted, setIsCompleted] = useState(false);

  useEffect(() => {
    let timer: any;
    if (isRunning && timeLeft > 0) {
      timer = setInterval(() => setTimeLeft(prev => prev - 1), 1000);
    } else if (timeLeft === 0 && !isCompleted) {
      handleComplete();
    }
    return () => clearInterval(timer);
  }, [isRunning, timeLeft]);

  const handleComplete = async () => {
    setIsRunning(false);
    setIsCompleted(true);
    try {
      await api.updateTask(task.id, { status: 'Completed' });
      await refreshData();
    } catch (err) {
      console.error(err);
    }
  };

  const formatTime = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  };

  const progressPct = ((initialSeconds - timeLeft) / initialSeconds) * 100;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
      <div className="bg-slate-900 border border-slate-700/80 rounded-2xl p-6 max-w-md w-full shadow-2xl relative text-center">
        <button onClick={onClose} className="absolute top-4 right-4 text-slate-400 hover:text-white">
          <X className="w-5 h-5" />
        </button>

        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-brand-500/10 text-brand-400 text-xs font-semibold uppercase tracking-wider mb-3">
          <Sparkles className="w-3.5 h-3.5" /> Adaptive Focus Session
        </div>

        <h3 className="text-xl font-bold text-white mb-1">{task.title}</h3>
        <p className="text-sm text-slate-400 mb-6">{task.adaptive_reason || 'Personalized study block'}</p>

        {/* Circular / Large Timer Display */}
        <div className="relative w-48 h-48 mx-auto flex items-center justify-center mb-6">
          <svg className="w-full h-full transform -rotate-90" viewBox="0 0 100 100">
            <circle cx="50" cy="50" r="44" stroke="currentColor" strokeWidth="6" className="text-slate-800" fill="transparent" />
            <circle
              cx="50" cy="50" r="44" stroke="currentColor" strokeWidth="6"
              strokeDasharray={276}
              strokeDashoffset={276 - (276 * progressPct) / 100}
              strokeLinecap="round"
              className="text-brand-500 transition-all duration-500"
              fill="transparent"
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-4xl font-extrabold text-white font-mono">{formatTime(timeLeft)}</span>
            <span className="text-xs text-slate-400 mt-1">{task.task_type.toUpperCase()}</span>
          </div>
        </div>

        {/* Controls */}
        <div className="flex items-center justify-center gap-3">
          <button
            onClick={() => setIsRunning(!isRunning)}
            className={`flex items-center gap-2 px-6 py-2.5 rounded-xl font-semibold text-white shadow-lg transition ${
              isRunning ? 'bg-amber-600 hover:bg-amber-500' : 'bg-brand-600 hover:bg-brand-500'
            }`}
          >
            {isRunning ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
            {isRunning ? 'Pause' : 'Start Focus'}
          </button>
          <button
            onClick={() => { setTimeLeft(initialSeconds); setIsRunning(false); }}
            className="p-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 transition"
            title="Reset"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
          <button
            onClick={handleComplete}
            className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold transition"
          >
            <CheckCircle className="w-4 h-4" /> Mark Complete
          </button>
        </div>
      </div>
    </div>
  );
};
