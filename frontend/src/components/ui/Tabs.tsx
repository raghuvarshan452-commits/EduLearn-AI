import React from 'react';

export interface TabOption<T extends string = string> {
  value: T;
  label: string;
  count?: number;
  icon?: React.ReactNode;
}

interface TabsProps<T extends string = string> {
  options: TabOption<T>[];
  value: T;
  onChange: (value: T) => void;
  ariaLabel?: string;
  className?: string;
}

export function Tabs<T extends string = string>({
  options,
  value,
  onChange,
  ariaLabel = 'Tabs',
  className = '',
}: TabsProps<T>) {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={`inline-flex flex-wrap items-center gap-1.5 ${className}`}
    >
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(opt.value)}
            className={[
              'inline-flex items-center gap-1.5 h-9 px-3.5 rounded-xl text-[13px] font-medium border transition-colors duration-150',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7D8F68]/60',
              active
                ? 'bg-[#7D8F68] text-white border-[#7D8F68] shadow-xs'
                : 'bg-[#F7F6F2] text-[#252923] border-[#E6E5DF] hover:bg-[#EEF1E8] hover:border-[#A0AD8B]',
            ].join(' ')}
          >
            {opt.icon && <span className="flex-shrink-0">{opt.icon}</span>}
            <span>{opt.label}</span>
            {opt.count !== undefined && (
              <span
                className={`tabular-nums text-[11px] px-1.5 py-0.5 rounded-md ${
                  active ? 'bg-white/20 text-white' : 'bg-white text-[#5A5E55] border border-[#E6E5DF]'
                }`}
              >
                {opt.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
