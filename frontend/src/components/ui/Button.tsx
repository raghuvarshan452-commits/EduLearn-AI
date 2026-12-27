import React from 'react';
import { Loader2 } from 'lucide-react';

export type ButtonVariant = 'primary' | 'secondary' | 'subtle' | 'ghost' | 'danger' | 'warning';
export type ButtonSize = 'sm' | 'md' | 'lg';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
  fullWidth?: boolean;
}

const VARIANT_STYLES: Record<ButtonVariant, string> = {
  primary:
    'bg-[#7D8F68] text-white border border-[#7D8F68] hover:bg-[#6A7B57] hover:border-[#6A7B57] active:bg-[#5E6E4D] shadow-xs',
  secondary:
    'bg-white text-[#252923] border border-[#E6E5DF] hover:bg-[#F7F6F2] hover:border-[#A0AD8B] active:bg-[#EEF1E8]',
  subtle:
    'bg-[#EEF1E8] text-[#252923] border border-[#D8DFCE] hover:bg-[#E4E9DC] hover:border-[#A0AD8B] active:bg-[#D8DFCE]',
  ghost:
    'bg-transparent text-[#5A5E55] border border-transparent hover:bg-[#F7F6F2] hover:text-[#252923] active:bg-[#EEF1E8]',
  danger:
    'bg-white text-[#C23522] border border-[#E6E5DF] hover:bg-[#FDF2F0] hover:border-[#F5C6BF] active:bg-[#FBE0DC]',
  warning:
    'bg-white text-[#8A5A00] border border-[#E6E5DF] hover:bg-[#FEF9EE] hover:border-[#F0D9A8] active:bg-[#FEF3D7]',
};

const SIZE_STYLES: Record<ButtonSize, string> = {
  sm: 'h-8 px-3 text-xs gap-1.5 rounded-lg',
  md: 'h-9 px-4 text-[13px] gap-2 rounded-xl',
  lg: 'h-10 px-5 text-sm gap-2 rounded-xl',
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      variant = 'secondary',
      size = 'md',
      loading = false,
      leftIcon,
      rightIcon,
      fullWidth = false,
      disabled,
      className = '',
      children,
      type = 'button',
      ...props
    },
    ref
  ) => {
    return (
      <button
        ref={ref}
        type={type}
        disabled={disabled || loading}
        className={[
          'inline-flex items-center justify-center font-medium select-none',
          'transition-colors duration-150 ease-out',
          'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7D8F68]/60 focus-visible:ring-offset-1 focus-visible:ring-offset-[#F7F6F2]',
          'disabled:opacity-50 disabled:cursor-not-allowed',
          VARIANT_STYLES[variant],
          SIZE_STYLES[size],
          fullWidth ? 'w-full' : '',
          className,
        ]
          .filter(Boolean)
          .join(' ')}
        {...props}
      >
        {loading ? (
          <Loader2 className="w-3.5 h-3.5 animate-spin flex-shrink-0" aria-hidden="true" />
        ) : (
          leftIcon && <span className="flex-shrink-0 inline-flex items-center">{leftIcon}</span>
        )}
        {children && <span className="truncate">{children}</span>}
        {!loading && rightIcon && (
          <span className="flex-shrink-0 inline-flex items-center">{rightIcon}</span>
        )}
      </button>
    );
  }
);

Button.displayName = 'Button';
