import React, { useEffect } from 'react';
import {
  LayoutDashboard,
  Calendar,
  Layers,
  FileText,
  FileCode,
  Sparkles,
  HelpCircle,
  BarChart3,
  Network,
  LogOut,
  PlaySquare,
  BookOpen,
  Award,
  ClipboardCheck,
  UserCheck,
  Settings,
  X,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { useAuth } from '../../context/AuthContext';
import { Tooltip } from '../ui';

interface SidebarProps {
  mobileOpen?: boolean;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
  onCloseMobile?: () => void;
  onOpenSettings?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  mobileOpen = false,
  collapsed = false,
  onToggleCollapse,
  onCloseMobile,
  onOpenSettings,
}) => {
  const {
    academicMode,
    currentView,
    setCurrentView,
    devPreviewEnabled,
    devPreviewMode,
    setDevPreviewMode,
  } = useApp();
  const { user, logout } = useAuth();

  useEffect(() => {
    if (!mobileOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCloseMobile?.();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [mobileOpen, onCloseMobile]);

  const collegeSections = [
    {
      group: 'Overview',
      items: [{ id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard }],
    },
    {
      group: 'Plan',
      items: [
        { id: 'subjects', label: 'Exam Schedule', icon: Layers },
        { id: 'calendar', label: 'Study Calendar', icon: Calendar },
      ],
    },
    {
      group: 'Learn',
      items: [
        { id: 'materials', label: 'Study Materials', icon: FileText },
        { id: 'summaries', label: 'Smart Summaries', icon: FileCode },
        { id: 'youtube', label: 'YouTube Studio', icon: PlaySquare },
        { id: 'flashcards', label: 'Flashcards', icon: Sparkles },
      ],
    },
    {
      group: 'Practice',
      items: [{ id: 'quizzes', label: 'Adaptive Quizzes', icon: HelpCircle }],
    },
    {
      group: 'Analyze',
      items: [
        { id: 'analytics', label: 'Learning Analytics', icon: BarChart3 },
        { id: 'knowledge_map', label: 'Knowledge Map', icon: Network },
      ],
    },
  ];

  const schoolSections = [
    {
      group: 'Class 10 SSLC',
      items: [
        { id: 'school_dashboard', label: 'School Dashboard', icon: LayoutDashboard },
        { id: 'school_subjects', label: 'Subjects & Chapters', icon: BookOpen },
      ],
    },
    {
      group: 'Practice & Exams',
      items: [
        { id: 'school_book_back', label: 'Book-Back Practice', icon: ClipboardCheck },
        { id: 'school_important', label: 'Important Questions', icon: Award },
      ],
    },
    {
      group: 'Plan & Profile',
      items: [
        { id: 'school_planner', label: 'Study Planner', icon: Calendar },
        { id: 'school_profile', label: 'Class 10 Profile', icon: UserCheck },
      ],
    },
  ];

  const sections = academicMode === 'school' ? schoolSections : collegeSections;

  const handleSelectView = (viewId: string) => {
    setCurrentView(viewId);
    onCloseMobile?.();
  };

  const renderSidebar = (isMobileDrawer: boolean) => {
    const isCompact = !isMobileDrawer && collapsed;

    return (
      <aside
        aria-label="Primary navigation"
        className={`${
          isCompact ? 'w-[72px]' : 'w-64'
        } bg-[#FBFAF7] border-r border-[#E6E5DF] text-[#252923] flex flex-col justify-between h-full overflow-y-auto select-none transition-[width] duration-200 ease-out`}
      >
        <div className={`${isCompact ? 'px-2.5 py-4' : 'px-3.5 py-4'} space-y-6`}>
          {/* Brand Header */}
          <div
            className={`flex items-center ${
              isCompact ? 'justify-center' : 'justify-between px-1.5'
            } min-h-[40px]`}
          >
            <button
              type="button"
              onClick={() =>
                handleSelectView(academicMode === 'school' ? 'school_dashboard' : 'dashboard')
              }
              className="flex items-center gap-2.5 text-left rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7D8F68] group"
              aria-label="Go to dashboard"
            >
              <div className="w-9 h-9 rounded-xl bg-[#EEF1E8] border border-[#D8DFCE] flex items-center justify-center flex-shrink-0 transition-colors group-hover:border-[#A0AD8B]">
                <svg viewBox="0 0 32 32" className="w-5 h-5" aria-hidden="true">
                  <rect x="6" y="6" width="5" height="15" rx="2.5" fill="#7D8F68" />
                  <rect x="13.5" y="4" width="5" height="17" rx="2.5" fill="#A0AD8B" />
                  <rect x="21" y="7" width="5" height="14" rx="2.5" fill="#7D8F68" />
                  <polygon points="8,22.5 24,22.5 16,28.5" fill="#252923" />
                </svg>
              </div>

              {!isCompact && (
                <div className="min-w-0">
                  <div className="flex items-center gap-1 leading-none">
                    <span className="text-[15px] font-semibold tracking-tight text-[#252923]">
                      EduLearn
                    </span>
                    <span className="text-[15px] font-semibold text-[#7D8F68]">AI</span>
                  </div>
                  <p className="text-[11px] text-[#777A72] mt-1 leading-none truncate">
                    {academicMode === 'school' ? 'TN Class 10 SSLC' : 'College Workspace'}
                  </p>
                </div>
              )}
            </button>

            {isMobileDrawer ? (
              <button
                type="button"
                onClick={onCloseMobile}
                className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-[#777A72] hover:text-[#252923] hover:bg-[#EEF1E8] transition-colors"
                aria-label="Close navigation menu"
              >
                <X className="w-4 h-4" />
              </button>
            ) : (
              !isCompact && (
                <Tooltip content="Collapse sidebar" position="right">
                  <button
                    type="button"
                    onClick={onToggleCollapse}
                    className="w-7 h-7 rounded-lg inline-flex items-center justify-center text-[#777A72] hover:text-[#252923] hover:bg-[#EEF1E8] transition-colors"
                    aria-label="Collapse sidebar"
                  >
                    <PanelLeftClose className="w-4 h-4" />
                  </button>
                </Tooltip>
              )
            )}
          </div>

          {isCompact && (
            <div className="flex justify-center">
              <Tooltip content="Expand sidebar" position="right">
                <button
                  type="button"
                  onClick={onToggleCollapse}
                  className="w-9 h-8 rounded-lg inline-flex items-center justify-center text-[#777A72] hover:text-[#252923] hover:bg-[#EEF1E8] transition-colors"
                  aria-label="Expand sidebar"
                >
                  <PanelLeftOpen className="w-4 h-4" />
                </button>
              </Tooltip>
            </div>
          )}

          {/* Navigation Sections */}
          <nav className="space-y-5">
            {sections.map((sec) => (
              <div key={sec.group} className="space-y-1">
                {!isCompact && (
                  <p className="px-2.5 text-[11px] font-medium text-[#777A72] mb-1.5">
                    {sec.group}
                  </p>
                )}

                {sec.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = currentView === item.id;
                  const navButton = (
                    <button
                      key={item.id}
                      type="button"
                      aria-current={isActive ? 'page' : undefined}
                      onClick={() => handleSelectView(item.id)}
                      className={`w-full flex items-center ${
                        isCompact ? 'justify-center px-0 py-2.5' : 'gap-2.5 px-2.5 py-2'
                      } rounded-xl text-[13px] transition-colors duration-150 ${
                        isActive
                          ? 'bg-[#EEF1E8] text-[#252923] font-semibold border border-[#D8DFCE]'
                          : 'text-[#5A5E55] hover:bg-[#F7F6F2] hover:text-[#252923] font-medium border border-transparent'
                      }`}
                    >
                      <Icon
                        className={`w-[18px] h-[18px] flex-shrink-0 ${
                          isActive ? 'text-[#4F5D3F]' : 'text-[#777A72]'
                        }`}
                        aria-hidden="true"
                      />
                      {!isCompact && <span className="truncate">{item.label}</span>}
                    </button>
                  );

                  return isCompact ? (
                    <Tooltip key={item.id} content={item.label} position="right">
                      {navButton}
                    </Tooltip>
                  ) : (
                    navButton
                  );
                })}
              </div>
            ))}
          </nav>
        </div>

        {/* Bottom Area: Profile Summary + Settings & Sign Out */}
        <div className={`${isCompact ? 'px-2.5 py-3.5' : 'px-3.5 py-4'} space-y-3 border-t border-[#E6E5DF]`}>
          {/* Development-only preview switcher (invisible to normal students) */}
          {devPreviewEnabled && !isCompact && (
            <div className="p-2.5 rounded-xl bg-[#FEF9EE] border border-[#F0D9A8] space-y-1.5">
              <p className="text-[11px] font-medium text-[#8A5A00]">
                Dev Preview ({devPreviewMode ? `Previewing ${devPreviewMode}` : 'Default'})
              </p>
              <div className="grid grid-cols-2 gap-1.5">
                <button
                  type="button"
                  onClick={() => setDevPreviewMode('school')}
                  className={`py-1 rounded-lg text-[11px] font-medium border transition-colors ${
                    academicMode === 'school'
                      ? 'bg-[#7D8F68] text-white border-[#7D8F68]'
                      : 'bg-white text-[#252923] border-[#E6E5DF]'
                  }`}
                >
                  School
                </button>
                <button
                  type="button"
                  onClick={() => setDevPreviewMode('college')}
                  className={`py-1 rounded-lg text-[11px] font-medium border transition-colors ${
                    academicMode === 'college'
                      ? 'bg-[#7D8F68] text-white border-[#7D8F68]'
                      : 'bg-white text-[#252923] border-[#E6E5DF]'
                  }`}
                >
                  College
                </button>
              </div>
            </div>
          )}

          {/* Compact Student Identity Row */}
          {user && !isCompact && (
            <div className="flex items-center gap-2.5 px-2 py-1.5 rounded-xl bg-[#F7F6F2] border border-[#E6E5DF]">
              <div className="w-8 h-8 rounded-full bg-[#EEF1E8] text-[#3B462F] font-semibold flex items-center justify-center text-xs border border-[#D8DFCE] flex-shrink-0">
                {user.full_name?.charAt(0)?.toUpperCase() || 'S'}
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold text-[#252923] truncate leading-tight">
                  {user.full_name || 'Student'}
                </p>
                <p className="text-[11px] text-[#777A72] truncate leading-tight mt-0.5">
                  {academicMode === 'school' ? 'Class 10 SSLC' : 'College Mode'}
                </p>
              </div>
            </div>
          )}

          {/* Settings & Sign Out Controls */}
          <div
            className={`flex ${
              isCompact ? 'flex-col items-center gap-1.5' : 'items-center justify-between gap-1.5'
            }`}
          >
            {isCompact ? (
              <>
                <Tooltip content="Settings" position="right">
                  <button
                    type="button"
                    onClick={() => {
                      onCloseMobile?.();
                      onOpenSettings?.();
                    }}
                    className="w-9 h-9 rounded-xl inline-flex items-center justify-center text-[#5A5E55] hover:bg-[#F7F6F2] hover:text-[#252923] transition-colors"
                    aria-label="Account settings"
                  >
                    <Settings className="w-4 h-4" />
                  </button>
                </Tooltip>
                <Tooltip content="Sign out" position="right">
                  <button
                    type="button"
                    onClick={logout}
                    className="w-9 h-9 rounded-xl inline-flex items-center justify-center text-[#777A72] hover:bg-[#FDF2F0] hover:text-[#C23522] transition-colors"
                    aria-label="Sign out"
                  >
                    <LogOut className="w-4 h-4" />
                  </button>
                </Tooltip>
              </>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => {
                    onCloseMobile?.();
                    onOpenSettings?.();
                  }}
                  className="flex-1 flex items-center gap-2 px-2.5 py-2 rounded-xl text-xs font-medium text-[#5A5E55] hover:bg-[#F7F6F2] hover:text-[#252923] transition-colors"
                >
                  <Settings className="w-4 h-4 text-[#777A72]" aria-hidden="true" />
                  <span>Settings</span>
                </button>

                <button
                  type="button"
                  onClick={logout}
                  className="flex items-center gap-1.5 px-2.5 py-2 rounded-xl text-xs font-medium text-[#777A72] hover:bg-[#FDF2F0] hover:text-[#C23522] transition-colors"
                  title="Sign out"
                >
                  <LogOut className="w-4 h-4" aria-hidden="true" />
                  <span>Sign out</span>
                </button>
              </>
            )}
          </div>
        </div>
      </aside>
    );
  };

  return (
    <>
      {/* Desktop persistent sidebar */}
      <div className="hidden lg:block h-screen sticky top-0 flex-shrink-0 z-30">
        {renderSidebar(false)}
      </div>

      {/* Mobile / Tablet slide-over drawer */}
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-40 flex animate-fade-in">
          <div
            className="fixed inset-0 bg-[#252923]/40 backdrop-blur-[2px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-50 h-full max-w-[82vw] shadow-elevated">
            {renderSidebar(true)}
          </div>
        </div>
      )}
    </>
  );
};
