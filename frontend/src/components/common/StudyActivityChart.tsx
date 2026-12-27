import React, { useState } from 'react';
import { ChevronDown, CheckCircle2, TrendingUp, TrendingDown, Clock } from 'lucide-react';
import { ActivityDayItem } from '../../types';

interface StudyActivityChartProps {
  dailyActivity?: ActivityDayItem[];
  totalHoursSpent?: number;
  averageScore?: number | null;
  activeTasksCount?: number;
  comparisonText?: string;
  trendText?: string;
  trendDirection?: 'up' | 'down' | 'neutral';
  className?: string;
}

export const StudyActivityChart: React.FC<StudyActivityChartProps> = ({
  dailyActivity = [],
  totalHoursSpent = 0,
  averageScore = null,
  activeTasksCount = 0,
  comparisonText = "No study activity recorded this week yet",
  trendText = "No data",
  trendDirection = "neutral",
  className = ''
}) => {
  const [filter, setFilter] = useState<'Weekly' | 'Monthly'>('Weekly');

  // If dailyActivity is empty, construct a default 7-day strip with 0s
  const displayDays: ActivityDayItem[] = dailyActivity.length === 7
    ? dailyActivity
    : ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((weekday, i) => ({
        date: `day-${i}`,
        day_label: String(i + 1).padStart(2, '0'),
        weekday,
        core_hours: 0,
        revision_hours: 0,
        total_hours: 0,
      }));

  // Determine dynamic maximum scale for chart Y-axis (minimum 3.0h)
  const maxRecorded = Math.max(
    0.5,
    ...displayDays.map(d => Math.max(d.core_hours, d.revision_hours, d.total_hours))
  );
  const maxVal = Math.max(3.0, Math.ceil(maxRecorded * 1.2));

  return (
    <div className={`figma-card p-6 ${className}`}>
      {/* Header with Title and Dropdown */}
      <div className="flex items-center justify-between pb-3">
        <h3 className="text-lg font-bold text-figma-textDark tracking-tight">
          Hours Activity
        </h3>

        <div className="relative">
          <button
            onClick={() => setFilter(filter === 'Weekly' ? 'Monthly' : 'Weekly')}
            className="flex items-center gap-1.5 px-3 py-1 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-figma-textMuted hover:text-figma-textDark transition"
          >
            <span>{filter}</span>
            <ChevronDown className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Legend Row */}
      <div className="flex items-center gap-3 sm:gap-4 flex-wrap pb-4 text-xs font-medium">
        <div className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full font-bold text-[11px] ${
          trendDirection === 'up'
            ? 'bg-figma-greenPill text-figma-greenText'
            : trendDirection === 'down'
            ? 'bg-figma-coralPill text-figma-coralText'
            : 'bg-slate-100 text-slate-600'
        }`}>
          <CheckCircle2 className="w-3.5 h-3.5" />
          <span>{comparisonText}</span>
        </div>

        <div className="flex items-center gap-1.5 text-figma-textMuted text-xs">
          <span className="w-2.5 h-2.5 rounded-full bg-figma-amberBar" />
          <span>Revision & Drills</span>
        </div>

        <div className="flex items-center gap-1.5 text-figma-textMuted text-xs">
          <span className="w-2.5 h-2.5 rounded-full bg-figma-sidebar" />
          <span>Core Concepts</span>
        </div>
      </div>

      {/* Main Chart Area + Right Stats */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-end pt-2">
        {/* Left 9 cols: Double-bar Chart */}
        <div className="md:col-span-9 flex items-end justify-between gap-2 sm:gap-4 h-48 sm:h-52 border-b border-slate-100 pb-2 relative">
          {/* Horizontal Gridlines */}
          <div className="absolute inset-0 flex flex-col justify-between pointer-events-none opacity-40">
            <div className="border-b border-dashed border-slate-200 w-full" />
            <div className="border-b border-dashed border-slate-200 w-full" />
            <div className="border-b border-dashed border-slate-200 w-full" />
            <div className="border-b border-dashed border-slate-200 w-full" />
            <div className="border-b border-dashed border-slate-200 w-full" />
          </div>

          {displayDays.map((item, idx) => {
            const amberHeight = (item.revision_hours / maxVal) * 100;
            const purpleHeight = (item.core_hours / maxVal) * 100;

            return (
              <div key={idx} className="flex-1 flex flex-col items-center justify-end h-full z-10">
                <div className="flex items-end gap-1.5 sm:gap-2 h-full justify-center">
                  {/* Amber Bar (Revision & Drills) */}
                  <div
                    style={{ height: `${Math.max(item.revision_hours > 0 ? 6 : 0, amberHeight)}%` }}
                    className={`w-2.5 sm:w-3.5 bg-figma-amberBar rounded-t-full transition-all duration-700 hover:opacity-90 ${item.revision_hours === 0 ? 'opacity-20' : ''}`}
                    title={`${item.weekday} (${item.day_label}): ${item.revision_hours}h Revision`}
                  />
                  {/* Royal Purple Bar (Core Concepts) */}
                  <div
                    style={{ height: `${Math.max(item.core_hours > 0 ? 6 : 0, purpleHeight)}%` }}
                    className={`w-2.5 sm:w-3.5 bg-figma-sidebar rounded-t-full transition-all duration-700 hover:opacity-90 ${item.core_hours === 0 ? 'opacity-20' : ''}`}
                    title={`${item.weekday} (${item.day_label}): ${item.core_hours}h Core Concepts`}
                  />
                </div>
                <div className="text-center mt-2">
                  <span className="text-[11px] font-bold text-figma-textDark block leading-none font-mono">
                    {item.day_label}
                  </span>
                  <span className="text-[9px] font-medium text-figma-textMuted block leading-tight">
                    {item.weekday}
                  </span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Right 3 cols: Stats summary */}
        <div className="md:col-span-3 space-y-4 pt-4 md:pt-0 border-t md:border-t-0 md:border-l border-slate-100 md:pl-5">
          <div>
            <p className="text-[11px] font-semibold text-figma-textMuted uppercase tracking-wider">
              Hours Spent
            </p>
            <div className="flex items-center gap-2 mt-0.5">
              <span className="text-2xl font-black text-figma-textDark font-sans">
                {totalHoursSpent}h
              </span>
              {trendText !== "No data" && (
                <span className={`inline-flex items-center gap-0.5 text-[10px] font-bold px-1.5 py-0.5 rounded-md ${
                  trendDirection === 'up'
                    ? 'bg-figma-greenPill text-figma-greenText'
                    : trendDirection === 'down'
                    ? 'bg-figma-coralPill text-figma-coralText'
                    : 'bg-slate-100 text-slate-600'
                }`}>
                  {trendDirection === 'up' && <TrendingUp className="w-3 h-3" />}
                  {trendDirection === 'down' && <TrendingDown className="w-3 h-3" />}
                  {trendText}
                </span>
              )}
            </div>
          </div>

          <div>
            <p className="text-[11px] font-semibold text-figma-textMuted uppercase tracking-wider">
              Average Score
            </p>
            <div className="flex items-center gap-2 mt-0.5">
              <span className="text-2xl font-black text-figma-textDark font-sans">
                {averageScore !== null && averageScore !== undefined ? `${Math.round(averageScore)}%` : '—'}
              </span>
              {averageScore === null && (
                <span className="text-[10px] text-slate-400 font-medium italic">
                  No quiz data
                </span>
              )}
            </div>
          </div>

          <div>
            <p className="text-[11px] font-semibold text-figma-textMuted uppercase tracking-wider">
              Active Tasks
            </p>
            <div className="flex items-center gap-2 mt-0.5">
              <span className="text-2xl font-black text-figma-textDark font-sans">
                {activeTasksCount}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
