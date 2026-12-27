import React from 'react';

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  interactive?: boolean;
  padding?: 'none' | 'sm' | 'md' | 'lg';
  tone?: 'default' | 'subtle' | 'sage';
}

const PADDING_MAP = {
  none: '',
  sm: 'p-4',
  md: 'p-5 sm:p-6',
  lg: 'p-6 sm:p-7',
};

const TONE_MAP = {
  default: 'bg-white border-[#E6E5DF]',
  subtle: 'bg-[#F7F6F2] border-[#E6E5DF]',
  sage: 'bg-[#EEF1E8] border-[#D8DFCE]',
};

export const Card: React.FC<CardProps> = ({
  interactive = false,
  padding = 'md',
  tone = 'default',
  className = '',
  children,
  ...props
}) => {
  return (
    <div
      className={[
        'rounded-2xl border shadow-card transition-all duration-150 ease-out',
        TONE_MAP[tone],
        PADDING_MAP[padding],
        interactive
          ? 'cursor-pointer hover:border-[#A0AD8B] hover:shadow-card-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7D8F68]'
          : '',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
      {...props}
    >
      {children}
    </div>
  );
};

export const CardHeader: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({
  className = '',
  children,
  ...props
}) => (
  <div
    className={`flex items-start justify-between gap-3 pb-4 border-b border-[#E6E5DF]/80 ${className}`}
    {...props}
  >
    {children}
  </div>
);

export const CardTitle: React.FC<React.HTMLAttributes<HTMLHeadingElement>> = ({
  className = '',
  children,
  ...props
}) => (
  <h2
    className={`text-[15px] font-semibold text-[#252923] tracking-[-0.01em] leading-snug ${className}`}
    {...props}
  >
    {children}
  </h2>
);

export const CardDescription: React.FC<React.HTMLAttributes<HTMLParagraphElement>> = ({
  className = '',
  children,
  ...props
}) => (
  <p className={`text-xs text-[#5A5E55] leading-relaxed mt-0.5 ${className}`} {...props}>
    {children}
  </p>
);
