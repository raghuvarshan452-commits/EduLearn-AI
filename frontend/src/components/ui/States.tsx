import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { Button } from './Button';

export const Skeleton: React.FC<{ className?: string }> = ({ className = '' }) => (
  <div
    aria-hidden="true"
    className={`rounded-lg bg-[#E6E5DF]/70 animate-pulse ${className}`}
  />
);

export const CardSkeleton: React.FC<{ lines?: number }> = ({ lines = 3 }) => (
  <div className="bg-white border border-[#E6E5DF] rounded-2xl p-5 sm:p-6 space-y-4">
    <div className="flex items-center justify-between gap-3">
      <Skeleton className="h-4 w-40" />
      <Skeleton className="h-5 w-20 rounded-full" />
    </div>
    <div className="space-y-2.5">
      {Array.from({ length: lines }).map((_, idx) => (
        <Skeleton
          key={idx}
          className={`h-3.5 ${idx === lines - 1 ? 'w-2/3' : 'w-full'}`}
        />
      ))}
    </div>
  </div>
);

export const DashboardSkeleton: React.FC = () => (
  <div className="space-y-6 pb-12" aria-busy="true" aria-label="Loading workspace">
    <div className="bg-white border border-[#E6E5DF] rounded-2xl p-6 space-y-3">
      <Skeleton className="h-6 w-56" />
      <Skeleton className="h-4 w-96 max-w-full" />
    </div>
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {[1, 2, 3, 4].map((i) => (
        <div key={i} className="bg-white border border-[#E6E5DF] rounded-2xl p-5 space-y-3">
          <Skeleton className="h-3.5 w-28" />
          <Skeleton className="h-7 w-16" />
          <Skeleton className="h-3 w-36" />
        </div>
      ))}
    </div>
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
      {[1, 2, 3].map((i) => (
        <CardSkeleton key={i} lines={2} />
      ))}
    </div>
  </div>
);

interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
  compact?: boolean;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon,
  title,
  description,
  action,
  compact = false,
}) => (
  <div
    className={`rounded-2xl border border-[#E6E5DF] bg-[#FBFAF7] text-center flex flex-col items-center justify-center ${
      compact ? 'px-4 py-6 space-y-2' : 'px-6 py-12 space-y-3'
    }`}
  >
    {icon && (
      <div className="w-10 h-10 rounded-xl bg-[#EEF1E8] border border-[#D8DFCE] text-[#7D8F68] flex items-center justify-center">
        {icon}
      </div>
    )}
    <div className="space-y-1 max-w-md">
      <h3 className={`${compact ? 'text-xs' : 'text-sm'} font-semibold text-[#252923]`}>
        {title}
      </h3>
      <p className="text-xs text-[#5A5E55] leading-relaxed">{description}</p>
    </div>
    {action && <div className="pt-1">{action}</div>}
  </div>
);

interface ErrorStateProps {
  title?: string;
  message: string;
  onRetry?: () => void;
}

export const ErrorState: React.FC<ErrorStateProps> = ({
  title = 'Unable to load content',
  message,
  onRetry,
}) => (
  <div
    role="alert"
    className="rounded-2xl border border-[#F5C6BF] bg-[#FDF2F0] p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
  >
    <div className="flex items-start gap-3">
      <AlertCircle className="w-5 h-5 text-[#C23522] flex-shrink-0 mt-0.5" />
      <div className="space-y-0.5">
        <p className="text-sm font-semibold text-[#252923]">{title}</p>
        <p className="text-xs text-[#5A5E55] leading-relaxed">{message}</p>
      </div>
    </div>
    {onRetry && (
      <Button
        variant="secondary"
        size="sm"
        onClick={onRetry}
        leftIcon={<RefreshCw className="w-3.5 h-3.5" />}
      >
        Try again
      </Button>
    )}
  </div>
);
