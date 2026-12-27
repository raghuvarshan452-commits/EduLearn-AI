import React from 'react';

interface EventDateCardProps {
  dayNum: string | number;
  dayLabel: string;
  title: string;
  timeSlot: string;
  actionText?: string;
  onAction?: () => void;
}

export const EventDateCard: React.FC<EventDateCardProps> = ({
  dayNum,
  dayLabel,
  title,
  timeSlot,
  actionText = 'View Plan',
  onAction
}) => {
  return (
    <div className="p-4 rounded-2xl border border-slate-100 bg-white hover:border-[#D6DFCC] transition-all duration-200 flex items-center justify-between gap-4 shadow-xs">
      <div className="flex items-center gap-3.5 min-w-0">
        {/* Yellow Date Container matching Figma reference */}
        <div className="w-12 h-14 rounded-2xl bg-figma-yellowBlock border border-[#FEF3C7] flex flex-col items-center justify-center flex-shrink-0 text-figma-yellowText">
          <span className="text-base font-black leading-none font-mono">
            {dayNum}
          </span>
          <span className="text-[10px] font-bold uppercase tracking-wider mt-0.5">
            {dayLabel}
          </span>
        </div>

        {/* Details */}
        <div className="space-y-0.5 min-w-0">
          <h4 className="text-xs sm:text-sm font-bold text-figma-textDark truncate">
            {title}
          </h4>
          <p className="text-[11px] text-figma-textMuted font-medium">
            {timeSlot}
          </p>
          {actionText && (
            <button
              onClick={onAction}
              className="text-[11px] font-bold text-figma-sidebar hover:text-figma-purple transition inline-block pt-0.5"
            >
              {actionText} →
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

