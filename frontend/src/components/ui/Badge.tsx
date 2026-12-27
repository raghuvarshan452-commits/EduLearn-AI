import React from 'react';

export type BadgeVariant = 'sage' | 'neutral' | 'success' | 'warning' | 'danger' | 'outline';

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  icon?: React.ReactNode;
  dot?: boolean;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  sage: 'bg-[#EEF1E8] text-[#3B462F] border-[#D8DFCE]',
  success: 'bg-[#EEF1E8] text-[#3B462F] border-[#A0AD8B]/80',
  neutral: 'bg-[#F7F6F2] text-[#5A5E55] border-[#E6E5DF]',
  outline: 'bg-white text-[#5A5E55] border-[#E6E5DF]',
  warning: 'bg-[#FEF9EE] text-[#8A5A00] border-[#F0D9A8]',
  danger: 'bg-[#FDF2F0] text-[#C23522] border-[#F5C6BF]',
};

const DOT_CLASSES: Record<BadgeVariant, string> = {
  sage: 'bg-[#7D8F68]',
  success: 'bg-[#6A7B57]',
  neutral: 'bg-[#777A72]',
  outline: 'bg-[#777A72]',
  warning: 'bg-[#B7791F]',
  danger: 'bg-[#D9412C]',
};

export const Badge: React.FC<BadgeProps> = ({
  variant = 'neutral',
  icon,
  dot = false,
  className = '',
  children,
  ...props
}) => {
  return (
    <span
      className={[
        'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border leading-tight whitespace-nowrap',
        VARIANT_CLASSES[variant],
        className,
      ]
        .filter(Boolean)
        .join(' ')}
      {...props}
    >
      {dot && (
        <span
          className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${DOT_CLASSES[variant]}`}
          aria-hidden="true"
        />
      )}
      {icon && <span className="flex-shrink-0 inline-flex items-center">{icon}</span>}
      <span>{children}</span>
    </span>
  );
};
