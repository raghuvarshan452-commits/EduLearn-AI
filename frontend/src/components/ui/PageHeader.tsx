import React from 'react';

interface PageHeaderProps {
  title: string;
  description?: string;
  meta?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  description,
  meta,
  actions,
  className = '',
}) => (
  <div
    className={`flex flex-col sm:flex-row sm:items-end justify-between gap-4 ${className}`}
  >
    <div className="space-y-1 min-w-0">
      <h1 className="text-[22px] sm:text-2xl font-semibold text-[#252923] tracking-[-0.02em] leading-tight">
        {title}
      </h1>
      {description && (
        <p className="text-[13px] sm:text-sm text-[#5A5E55] leading-relaxed max-w-2xl">
          {description}
        </p>
      )}
      {meta && <div className="pt-1 flex flex-wrap items-center gap-2">{meta}</div>}
    </div>
    {actions && (
      <div className="flex flex-wrap items-center gap-2.5 flex-shrink-0">{actions}</div>
    )}
  </div>
);
