import React from 'react';
import { LucideIcon } from 'lucide-react';

interface MetricPillCardProps {
  title: string;
  value: string | number;
  icon: LucideIcon;
  variant: 'coral' | 'cyan' | 'lilac';
  subtitle?: string;
  onClick?: () => void;
}

export const MetricPillCard: React.FC<MetricPillCardProps> = ({
  title,
  value,
  icon: Icon,
  variant,
  subtitle,
  onClick
}) => {
  const badgeStyles = {
    coral: {
      container: 'bg-[#FDF0EE] border-[#F7CFC9] text-[#E8412C]',
      iconColor: 'text-[#E8412C]'
    },
    cyan: {
      container: 'bg-[#EEF2EA] border-[#D6DFCC] text-[#556743]',
      iconColor: 'text-[#556743]'
    },
    lilac: {
      container: 'bg-[#9CAF88]/20 border-[#9CAF88]/50 text-[#252821]',
      iconColor: 'text-[#6E8359]'
    }
  }[variant];

  return (
    <div
      onClick={onClick}
      className={`figma-card p-5 flex items-center gap-4 transition-all duration-200 ${
        onClick ? 'cursor-pointer hover:border-[#9CAF88]' : ''
      }`}
    >
      <div className={`w-12 h-12 rounded-xl flex items-center justify-center border ${badgeStyles.container} flex-shrink-0`}>
        <Icon className={`w-5 h-5 ${badgeStyles.iconColor}`} />
      </div>

      <div className="space-y-0.5 min-w-0">
        <p className="text-[11px] font-semibold text-figma-textMuted uppercase tracking-wider truncate">
          {title}
        </p>
        <p className="text-2xl sm:text-3xl font-black text-figma-textDark tracking-tight font-sans">
          {value}
        </p>
        {subtitle && (
          <p className="text-[10px] text-figma-textCaption font-medium truncate">
            {subtitle}
          </p>
        )}
      </div>
    </div>
  );
};

