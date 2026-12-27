import React, { useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

interface MiniCalendarStripProps {
  onSelectDate?: (dateStr: string) => void;
  onSeeAll?: () => void;
  className?: string;
}

export const MiniCalendarStrip: React.FC<MiniCalendarStripProps> = ({
  onSelectDate,
  onSeeAll,
  className = ''
}) => {
  const [currentDate, setCurrentDate] = useState<Date>(new Date());
  const [selectedDate, setSelectedDate] = useState<Date>(new Date());

  // Generate 7 days around current selected week
  const startOfWeek = new Date(selectedDate);
  const dayOfWeek = startOfWeek.getDay(); // 0 is Sunday
  startOfWeek.setDate(startOfWeek.getDate() - dayOfWeek);

  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(startOfWeek);
    d.setDate(d.getDate() + i);
    return d;
  });

  const monthNames = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'
  ];

  const handlePrevWeek = () => {
    const prev = new Date(selectedDate);
    prev.setDate(prev.getDate() - 7);
    setSelectedDate(prev);
    if (onSelectDate) onSelectDate(prev.toISOString().split('T')[0]);
  };

  const handleNextWeek = () => {
    const next = new Date(selectedDate);
    next.setDate(next.getDate() + 7);
    setSelectedDate(next);
    if (onSelectDate) onSelectDate(next.toISOString().split('T')[0]);
  };

  const isSameDay = (d1: Date, d2: Date) => {
    return d1.getFullYear() === d2.getFullYear() &&
           d1.getMonth() === d2.getMonth() &&
           d1.getDate() === d2.getDate();
  };

  return (
    <div className={`space-y-4 ${className}`}>
      {/* Month Navigation Row matching Figma reference */}
      <div className="flex items-center justify-between pb-1">
        <button
          onClick={handlePrevWeek}
          className="w-8 h-8 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-center text-slate-500 hover:text-slate-900 transition"
          title="Previous week"
        >
          <ChevronLeft className="w-4 h-4" />
        </button>

        <span className="text-sm font-extrabold text-figma-textDark">
          {monthNames[selectedDate.getMonth()]} {selectedDate.getFullYear()}
        </span>

        <button
          onClick={handleNextWeek}
          className="w-8 h-8 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-center text-slate-500 hover:text-slate-900 transition"
          title="Next week"
        >
          <ChevronRight className="w-4 h-4" />
        </button>
      </div>

      {/* Horizontal Day Strip */}
      <div className="grid grid-cols-7 gap-1.5 sm:gap-2">
        {days.map((d, i) => {
          const isSelected = isSameDay(d, selectedDate);
          const dayName = d.toLocaleDateString('en-US', { weekday: 'short' });
          const dayNum = d.getDate();

          return (
            <button
              key={i}
              onClick={() => {
                setSelectedDate(d);
                if (onSelectDate) onSelectDate(d.toISOString().split('T')[0]);
              }}
              className={`py-2.5 px-1 rounded-xl flex flex-col items-center justify-center transition-all duration-150 ${
                isSelected
                  ? 'bg-[#6E8359] text-white shadow-xs'
                  : 'bg-transparent text-[#5C6155] hover:bg-[#F7F5EF]'
              }`}
            >
              <span className={`text-base font-black leading-none ${isSelected ? 'text-white' : 'text-figma-textDark'}`}>
                {dayNum}
              </span>
              <span className={`text-[10px] font-semibold mt-1 uppercase tracking-wider ${isSelected ? 'text-purple-200' : 'text-slate-400'}`}>
                {dayName}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
};

