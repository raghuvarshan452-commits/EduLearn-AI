import React from 'react';
import { ChevronRight, CheckCircle2, Circle } from 'lucide-react';

interface TaskPillProps {
  title: string;
  durationMin?: number;
  isActive?: boolean;
  isCompleted?: boolean;
  onToggleStatus?: () => void;
  onClick?: () => void;
}

export const TaskPill: React.FC<TaskPillProps> = ({
  title,
  durationMin,
  isActive = false,
  isCompleted = false,
  onToggleStatus,
  onClick
}) => {
  return (
    <div
      onClick={onClick}
      className={`group w-full p-3.5 rounded-2xl flex items-center justify-between gap-3 transition-all duration-200 cursor-pointer ${
        isActive
          ? 'bg-figma-greenPill text-figma-greenText font-bold shadow-xs'
          : isCompleted
          ? 'bg-slate-50 text-slate-400 opacity-60'
          : 'bg-[#F6F7FA] text-[#374151] font-semibold hover:bg-slate-100'
      }`}
    >
      <div className="flex items-center gap-2.5 min-w-0">
        {onToggleStatus && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onToggleStatus();
            }}
            className="flex-shrink-0 text-current hover:opacity-80 transition"
          >
            {isCompleted ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            ) : (
              <Circle className="w-4 h-4 opacity-40" />
            )}
          </button>
        )}

        <span className={`text-xs sm:text-sm truncate ${isCompleted ? 'line-through' : ''}`}>
          {title}
        </span>
      </div>

      <div className="flex items-center gap-2 flex-shrink-0">
        {durationMin && (
          <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-white/60 border border-current/10">
            {durationMin}m
          </span>
        )}
        <ChevronRight className="w-4 h-4 opacity-60 group-hover:translate-x-0.5 transition-transform" />
      </div>
    </div>
  );
};

