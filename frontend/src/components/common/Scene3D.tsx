import React from 'react';

interface Scene3DProps {
  variant: 'hero' | 'countdown' | 'node' | 'mastery' | 'student' | 'streak';
  value?: number | string;
  label?: string;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

export const Scene3D: React.FC<Scene3DProps> = ({
  variant,
  value,
  label,
  size = 'md',
  className = ''
}) => {
  // 1. 3D Student / Academic Studying Illustration for Greeting Banner
  if (variant === 'student') {
    return (
      <div className={`relative flex items-center justify-center select-none ${className}`}>
        {/* Soft Ambient Depth Glow */}
        <div className="absolute w-40 h-40 bg-purple-400/20 rounded-full blur-2xl pointer-events-none" />

        {/* 3D Student Vector Composition */}
        <div className="relative w-40 h-36 transform hover:scale-105 transition-transform duration-500 ease-out">
          <svg viewBox="0 0 200 180" className="w-full h-full drop-shadow-md">
            <defs>
              <linearGradient id="studentShirt" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#FBBF24" />
                <stop offset="100%" stopColor="#D97706" />
              </linearGradient>
              <linearGradient id="laptopBody" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#E2E8F0" />
                <stop offset="100%" stopColor="#94A3B8" />
              </linearGradient>
              <linearGradient id="laptopScreen" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#60A5FA" />
                <stop offset="100%" stopColor="#2563EB" />
              </linearGradient>
              <linearGradient id="hairGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#1E293B" />
                <stop offset="100%" stopColor="#0F172A" />
              </linearGradient>
              <linearGradient id="skinGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#FED7AA" />
                <stop offset="100%" stopColor="#FDBA74" />
              </linearGradient>
              <linearGradient id="pantsGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#475569" />
                <stop offset="100%" stopColor="#334155" />
              </linearGradient>
            </defs>

            {/* Floating Notes / Pages Behind */}
            <path d="M40,140 L70,120 L90,145 L60,165 Z" fill="#FFFFFF" opacity="0.8" />
            <path d="M55,145 L85,125 L105,150 L75,170 Z" fill="#F1F5F9" opacity="0.6" />

            {/* Torso & Yellow T-shirt */}
            <ellipse cx="120" cy="110" rx="26" ry="32" fill="url(#studentShirt)" />

            {/* Neck */}
            <rect x="115" y="65" width="10" height="15" rx="3" fill="url(#skinGrad)" />

            {/* Head */}
            <ellipse cx="120" cy="55" rx="17" ry="20" fill="url(#skinGrad)" />

            {/* Hair */}
            <path d="M103,50 C103,30 137,30 137,50 C138,58 135,70 135,70 C130,62 128,62 120,60 C112,62 110,62 105,70 C105,70 102,58 103,50 Z" fill="url(#hairGrad)" />

            {/* Glasses */}
            <rect x="109" y="52" width="9" height="7" rx="2" fill="none" stroke="#0F172A" strokeWidth="1.8" />
            <rect x="122" y="52" width="9" height="7" rx="2" fill="none" stroke="#0F172A" strokeWidth="1.8" />
            <line x1="118" y1="55" x2="122" y2="55" stroke="#0F172A" strokeWidth="1.8" />

            {/* Smiling mouth */}
            <path d="M117,66 Q120,69 123,66" fill="none" stroke="#D97706" strokeWidth="1.2" strokeLinecap="round" />

            {/* Right Arm holding pen near cheek */}
            <path d="M135,95 Q145,80 138,62" fill="none" stroke="url(#skinGrad)" strokeWidth="6.5" strokeLinecap="round" />
            <line x1="138" y1="62" x2="142" y2="48" stroke="#3B82F6" strokeWidth="2.5" strokeLinecap="round" />

            {/* Legs (Crossed / Desk pose) */}
            <path d="M95,145 Q120,135 145,145" fill="none" stroke="url(#pantsGrad)" strokeWidth="14" strokeLinecap="round" />
            <ellipse cx="90" cy="148" rx="8" ry="6" fill="#F8FAFC" />
            <ellipse cx="150" cy="148" rx="8" ry="6" fill="#F8FAFC" />

            {/* Left Arm on Laptop */}
            <path d="M105,95 Q100,115 110,125" fill="none" stroke="url(#skinGrad)" strokeWidth="6" strokeLinecap="round" />

            {/* Open Laptop on Lap */}
            <polygon points="100,130 140,130 148,142 92,142" fill="url(#laptopBody)" />
            <polygon points="102,108 138,108 140,130 100,130" fill="url(#laptopBody)" />
            <polygon points="104,110 136,110 138,128 102,128" fill="url(#laptopScreen)" />
            <circle cx="120" cy="119" r="3.5" fill="#FFFFFF" opacity="0.9" />

            {/* Trackpad */}
            <rect x="114" y="133" width="12" height="6" rx="1" fill="#CBD5E1" />
          </svg>
        </div>
      </div>
    );
  }

  // 2. 3D Rocket / Streak Character for Sidebar Bottom Card
  if (variant === 'streak') {
    return (
      <div className={`relative flex items-center justify-center select-none ${className}`}>
        <div className="relative w-20 h-24 transform hover:scale-105 transition-transform duration-300">
          <svg viewBox="0 0 100 120" className="w-full h-full drop-shadow-md">
            <defs>
              <linearGradient id="rocketBody" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#3B82F6" />
                <stop offset="100%" stopColor="#1D4ED8" />
              </linearGradient>
              <linearGradient id="rocketTip" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#EF4444" />
                <stop offset="100%" stopColor="#B91C1C" />
              </linearGradient>
              <linearGradient id="flameGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#FBBF24" />
                <stop offset="100%" stopColor="#F97316" />
              </linearGradient>
            </defs>

            {/* Flame */}
            <path d="M42,90 Q50,115 58,90 Z" fill="url(#flameGrad)" />
            <path d="M46,90 Q50,105 54,90 Z" fill="#FEF08A" />

            {/* Rocket Fins */}
            <path d="M30,85 L40,65 L40,85 Z" fill="#DC2626" />
            <path d="M70,85 L60,65 L60,85 Z" fill="#DC2626" />

            {/* Rocket Fuselage */}
            <ellipse cx="50" cy="55" rx="16" ry="32" fill="url(#rocketBody)" />

            {/* Rocket Cone Tip */}
            <path d="M36,36 Q50,12 64,36 Z" fill="url(#rocketTip)" />

            {/* Window */}
            <circle cx="50" cy="48" r="7" fill="#E0F2FE" stroke="#94A3B8" strokeWidth="1.5" />
            <circle cx="50" cy="48" r="4.5" fill="#38BDF8" />

            {/* Subtle Star Sparkles */}
            <circle cx="20" cy="30" r="2" fill="#FBBF24" />
            <circle cx="78" cy="24" r="1.5" fill="#FFFFFF" />
            <circle cx="82" cy="70" r="2" fill="#FBBF24" />
          </svg>
        </div>
      </div>
    );
  }

  // 3. Physical 3D Elevated Countdown Plaque
  if (variant === 'countdown') {
    return (
      <div className={`relative flex items-center justify-center select-none ${className}`}>
        <div className="relative w-24 h-24 rounded-2xl bg-white border border-[#EBE6FF] shadow-[0_8px_20px_-4px_rgba(67,44,129,0.12)] p-2.5 flex flex-col items-center justify-center transform hover:-translate-y-1 transition-all duration-300">
          <div className="absolute top-0 left-3 right-3 h-1.5 bg-gradient-to-r from-figma-sidebar to-figma-purple rounded-b-md" />
          <span className="text-3xl font-black text-figma-textDark tracking-tight leading-none mt-1.5 font-mono">
            {value ?? '--'}
          </span>
          <span className="text-[10px] font-bold text-figma-sidebar uppercase tracking-wider mt-1 bg-[#EEF2EA] px-2 py-0.5 rounded-full border border-[#E6E3DA]">
            {label ?? 'Days Left'}
          </span>
        </div>
      </div>
    );
  }

  // 4. Subtle 3D Isometric Academic Prism
  if (variant === 'hero') {
    return (
      <div className={`relative flex items-center justify-center select-none ${className}`}>
        <div className="absolute w-36 h-36 bg-[#EEF2EA]0/10 rounded-full blur-2xl -z-10 pointer-events-none" />
        <div className="relative w-28 h-28 transform hover:scale-105 transition-transform duration-500 ease-out">
          <svg viewBox="0 0 200 200" className="w-full h-full drop-shadow-md">
            <defs>
              <linearGradient id="prismTop" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#A78BFA" />
                <stop offset="100%" stopColor="#6366F1" />
              </linearGradient>
              <linearGradient id="prismLeft" x1="0%" y1="0%" x2="0%" y2="100%">
                <stop offset="0%" stopColor="#556743" />
                <stop offset="100%" stopColor="#2E1B68" />
              </linearGradient>
              <linearGradient id="prismRight" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#6366F1" />
                <stop offset="100%" stopColor="#556743" />
              </linearGradient>
            </defs>
            <ellipse cx="100" cy="115" rx="80" ry="28" fill="none" stroke="#D5CDE8" strokeWidth="1.5" strokeDasharray="6 4" opacity="0.7" />
            <polygon points="100,45 155,78 100,112 45,78" fill="url(#prismTop)" opacity="0.95" />
            <polygon points="45,78 100,112 100,170 45,136" fill="url(#prismLeft)" opacity="0.95" />
            <polygon points="100,112 155,78 155,136 100,170" fill="url(#prismRight)" opacity="0.90" />
            <circle cx="100" cy="45" r="3.5" fill="#FFFFFF" />
            <circle cx="155" cy="78" r="3.5" fill="#FFFFFF" />
            <circle cx="45" cy="78" r="3.5" fill="#FFFFFF" />
            <circle cx="100" cy="112" r="4" fill="#FFFFFF" />
            <circle cx="100" cy="170" r="3.5" fill="#FFFFFF" />
          </svg>
        </div>
      </div>
    );
  }

  // 5. 3D Decision Node
  if (variant === 'node') {
    return (
      <div className={`relative flex items-center justify-center select-none ${className}`}>
        <div className="relative w-14 h-14 transform hover:scale-105 transition-transform duration-300">
          <svg viewBox="0 0 100 100" className="w-full h-full drop-shadow-sm">
            <defs>
              <linearGradient id="nodeGradPrimary" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#6366F1" />
                <stop offset="100%" stopColor="#556743" />
              </linearGradient>
            </defs>
            <line x1="50" y1="20" x2="20" y2="70" stroke="#CBD5E1" strokeWidth="2" strokeDasharray="3 3" />
            <line x1="50" y1="20" x2="80" y2="70" stroke="#CBD5E1" strokeWidth="2" strokeDasharray="3 3" />
            <line x1="20" y1="70" x2="80" y2="70" stroke="#CBD5E1" strokeWidth="2" strokeDasharray="3 3" />
            <circle cx="50" cy="20" r="11" fill="url(#nodeGradPrimary)" />
            <circle cx="50" cy="20" r="4.5" fill="#FFFFFF" />
            <circle cx="20" cy="70" r="9" fill="#F59E0B" />
            <circle cx="20" cy="70" r="3.5" fill="#FFFFFF" />
            <circle cx="80" cy="70" r="9" fill="#00C58D" />
            <circle cx="80" cy="70" r="3.5" fill="#FFFFFF" />
          </svg>
        </div>
      </div>
    );
  }

  // 6. Concentric Mastery Gauge Ring
  if (variant === 'mastery') {
    const pct = typeof value === 'number' ? Math.min(100, Math.max(0, value)) : 0;
    const radius = 38;
    const circum = 2 * Math.PI * radius;
    const strokeDashoffset = circum - (pct / 100) * circum;

    return (
      <div className={`relative flex items-center justify-center select-none ${className}`}>
        <div className="relative w-28 h-28 flex items-center justify-center">
          <svg viewBox="0 0 100 100" className="w-full h-full transform -rotate-90 drop-shadow-xs">
            <circle cx="50" cy="50" r={radius} fill="none" stroke="#F1F3F7" strokeWidth="8" />
            <circle
              cx="50"
              cy="50"
              r={radius}
              fill="none"
              stroke="#556743"
              strokeWidth="8"
              strokeDasharray={circum}
              strokeDashoffset={strokeDashoffset}
              strokeLinecap="round"
              className="transition-all duration-1000 ease-out"
            />
          </svg>
          <div className="absolute flex flex-col items-center justify-center">
            <span className="text-xl font-black text-figma-textDark leading-none font-mono">
              {pct > 0 ? `${pct.toFixed(0)}%` : 'N/A'}
            </span>
            <span className="text-[9px] font-bold text-figma-textMuted uppercase tracking-wider mt-0.5">
              {label ?? 'Mastery'}
            </span>
          </div>
        </div>
      </div>
    );
  }

  return null;
};
