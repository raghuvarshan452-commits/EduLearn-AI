import React from 'react';
import { ChevronDown } from 'lucide-react';

export const FieldLabel: React.FC<React.LabelHTMLAttributes<HTMLLabelElement>> = ({
  className = '',
  children,
  ...props
}) => (
  <label
    className={`block text-xs font-medium text-[#252923] mb-1.5 ${className}`}
    {...props}
  >
    {children}
  </label>
);

export const FieldHelper: React.FC<React.HTMLAttributes<HTMLParagraphElement>> = ({
  className = '',
  children,
  ...props
}) => (
  <p className={`text-xs text-[#5A5E55] mt-1.5 leading-relaxed ${className}`} {...props}>
    {children}
  </p>
);

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  hasError?: boolean;
  leftIcon?: React.ReactNode;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ hasError = false, leftIcon, className = '', ...props }, ref) => {
    return (
      <div className="relative w-full">
        {leftIcon && (
          <span
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#777A72] inline-flex items-center"
            aria-hidden="true"
          >
            {leftIcon}
          </span>
        )}
        <input
          ref={ref}
          className={[
            'w-full h-10 rounded-xl bg-white border text-[13px] text-[#252923] placeholder:text-[#777A72]',
            'transition-colors duration-150 ease-out',
            'focus:outline-none focus:border-[#7D8F68] focus:ring-2 focus:ring-[#7D8F68]/20',
            'disabled:bg-[#F7F6F2] disabled:text-[#777A72] disabled:cursor-not-allowed',
            hasError ? 'border-[#D9412C] focus:border-[#D9412C] focus:ring-[#D9412C]/20' : 'border-[#E6E5DF] hover:border-[#A0AD8B]',
            leftIcon ? 'pl-9 pr-3.5' : 'px-3.5',
            className,
          ]
            .filter(Boolean)
            .join(' ')}
          {...props}
        />
      </div>
    );
  }
);
Input.displayName = 'Input';

export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  hasError?: boolean;
}

export const Select = React.forwardRef<HTMLSelectElement, SelectProps>(
  ({ hasError = false, className = '', children, ...props }, ref) => {
    return (
      <div className="relative w-full">
        <select
          ref={ref}
          className={[
            'w-full h-10 appearance-none rounded-xl bg-white border pl-3.5 pr-9 text-[13px] text-[#252923]',
            'transition-colors duration-150 ease-out cursor-pointer',
            'focus:outline-none focus:border-[#7D8F68] focus:ring-2 focus:ring-[#7D8F68]/20',
            'disabled:bg-[#F7F6F2] disabled:text-[#777A72] disabled:cursor-not-allowed',
            hasError ? 'border-[#D9412C]' : 'border-[#E6E5DF] hover:border-[#A0AD8B]',
            className,
          ]
            .filter(Boolean)
            .join(' ')}
          {...props}
        >
          {children}
        </select>
        <ChevronDown
          className="pointer-events-none w-4 h-4 text-[#777A72] absolute right-3 top-1/2 -translate-y-1/2"
          aria-hidden="true"
        />
      </div>
    );
  }
);
Select.displayName = 'Select';
