import React, { useState, useRef, useEffect, useMemo } from 'react';
import {
  Search,
  ChevronDown,
  Clock,
  RefreshCw,
  Menu,
  Settings,
  LogOut,
  X,
  BookOpen,
  ClipboardCheck,
  Award,
  Calendar,
  UserCheck,
  LayoutDashboard,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useApp } from '../../context/AppContext';
import { getDaysRemaining } from '../../utils/dateUtils';

interface NavbarProps {
  onOpenMobileMenu?: () => void;
  onOpenSettings?: () => void;
}

const SCHOOL_QUICK_ITEMS = [
  { label: 'School Dashboard', category: 'Page', view: 'school_dashboard', icon: LayoutDashboard },
  { label: 'Subjects & Chapters', category: 'Page', view: 'school_subjects', icon: BookOpen },
  { label: 'Book-Back Practice', category: 'Page', view: 'school_book_back', icon: ClipboardCheck },
  { label: 'Important Questions', category: 'Page', view: 'school_important', icon: Award },
  { label: 'Study Planner', category: 'Page', view: 'school_planner', icon: Calendar },
  { label: 'Class 10 Profile', category: 'Page', view: 'school_profile', icon: UserCheck },
  { label: 'Science — Chapters', category: 'Subject', view: 'school_subjects', subject: 'Science', icon: BookOpen },
  { label: 'Mathematics — Chapters', category: 'Subject', view: 'school_subjects', subject: 'Mathematics', icon: BookOpen },
  { label: 'Social Science — Chapters', category: 'Subject', view: 'school_subjects', subject: 'Social Science', icon: BookOpen },
  { label: 'English — Chapters', category: 'Subject', view: 'school_subjects', subject: 'English', icon: BookOpen },
  { label: 'Tamil — Chapters', category: 'Subject', view: 'school_subjects', subject: 'Tamil', icon: BookOpen },
  { label: 'Science — Book-Back Practice', category: 'Practice', view: 'school_book_back', subject: 'Science', icon: ClipboardCheck },
  { label: 'Mathematics — Book-Back Practice', category: 'Practice', view: 'school_book_back', subject: 'Mathematics', icon: ClipboardCheck },
  { label: 'Mathematics — Important Questions', category: 'Exams', view: 'school_important', subject: 'Mathematics', icon: Award },
  { label: 'Science — Important Questions', category: 'Exams', view: 'school_important', subject: 'Science', icon: Award },
];

export const Navbar: React.FC<NavbarProps> = ({ onOpenMobileMenu, onOpenSettings }) => {
  const { user, logout } = useAuth();
  const { academicMode, exams, refreshData, navigateSchoolView } = useApp();
  const [searchQuery, setSearchQuery] = useState('');
  const [searchFocused, setSearchFocused] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setSearchFocused(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setMenuOpen(false);
        setSearchFocused(false);
      }
      if (
        e.key === '/' &&
        document.activeElement?.tagName !== 'INPUT' &&
        document.activeElement?.tagName !== 'TEXTAREA' &&
        document.activeElement?.tagName !== 'SELECT'
      ) {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  const quickMatches = useMemo(() => {
    if (academicMode !== 'school') return [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return SCHOOL_QUICK_ITEMS.slice(0, 6);
    return SCHOOL_QUICK_ITEMS.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
    ).slice(0, 7);
  }, [academicMode, searchQuery]);

  // Closest upcoming College exam (only displayed in College Mode)
  const sortedExams =
    academicMode === 'college'
      ? [...exams].sort((a, b) => new Date(a.exam_date).getTime() - new Date(b.exam_date).getTime())
      : [];
  const nextExam = sortedExams[0];
  const daysRemaining = nextExam ? getDaysRemaining(nextExam.exam_date) : null;

  return (
    <header className="sticky top-0 z-20 bg-[#F7F6F2]/95 backdrop-blur-sm px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3 sm:gap-6 border-b border-[#E6E5DF]">
      <div className="flex items-center gap-3 flex-1 min-w-0 max-w-md">
        {/* Mobile drawer toggle */}
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="lg:hidden w-9 h-9 rounded-xl bg-white border border-[#E6E5DF] inline-flex items-center justify-center text-[#252923] hover:border-[#A0AD8B] transition-colors flex-shrink-0"
          aria-label="Open navigation menu"
        >
          <Menu className="w-4 h-4" />
        </button>

        {/* Quick Search */}
        <div className="relative flex-1 min-w-0" ref={searchRef}>
          <Search
            className="w-4 h-4 text-[#777A72] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
            aria-hidden="true"
          />
          <input
            ref={searchInputRef}
            type="text"
            value={searchQuery}
            onFocus={() => setSearchFocused(true)}
            onChange={(e) => setSearchQuery(e.target.value)}
            aria-label={
              academicMode === 'school'
                ? 'Quick jump to Class 10 subjects or pages'
                : 'Search topics, formulas, or materials'
            }
            placeholder={
              academicMode === 'school'
                ? 'Jump to subjects, practice, or planner...'
                : 'Search topics, formulas, or materials...'
            }
            className="w-full h-9 bg-white hover:border-[#A0AD8B] focus:border-[#7D8F68] focus:ring-2 focus:ring-[#7D8F68]/20 border border-[#E6E5DF] rounded-xl pl-10 pr-14 text-[13px] text-[#252923] placeholder:text-[#777A72] focus:outline-none transition-colors"
          />
          {searchQuery ? (
            <button
              type="button"
              onClick={() => setSearchQuery('')}
              aria-label="Clear search"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 rounded-md text-[#777A72] hover:text-[#252923]"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          ) : (
            <kbd className="hidden sm:inline-flex items-center justify-center px-1.5 py-0.5 rounded bg-[#F7F6F2] border border-[#E6E5DF] text-[10px] font-mono text-[#777A72] absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none">
              /
            </kbd>
          )}

          {/* Quick Jump Dropdown for School Mode */}
          {academicMode === 'school' && searchFocused && (
            <div className="absolute left-0 right-0 mt-1.5 bg-white border border-[#E6E5DF] rounded-xl shadow-elevated py-1.5 z-40 animate-expand-in">
              {quickMatches.length === 0 ? (
                <p className="px-3.5 py-2.5 text-xs text-[#777A72]">
                  No matching subjects or pages found.
                </p>
              ) : (
                quickMatches.map((item, idx) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={`${item.view}-${item.subject || idx}`}
                      type="button"
                      onClick={() => {
                        navigateSchoolView(
                          item.view,
                          item.subject ? { subject: item.subject } : undefined
                        );
                        setSearchFocused(false);
                        setSearchQuery('');
                      }}
                      className="w-full px-3.5 py-2 text-left text-[13px] text-[#252923] hover:bg-[#F7F6F2] flex items-center justify-between gap-2 transition-colors"
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Icon className="w-4 h-4 text-[#7D8F68] flex-shrink-0" aria-hidden="true" />
                        <span className="truncate font-medium">{item.label}</span>
                      </span>
                      <span className="text-[11px] text-[#777A72] flex-shrink-0">
                        {item.category}
                      </span>
                    </button>
                  );
                })
              )}
            </div>
          )}
        </div>
      </div>

      {/* Center: Next Exam Indicator (College Mode only) */}
      {academicMode === 'college' && nextExam && (
        <div className="hidden md:flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white border border-[#E6E5DF] text-xs font-medium text-[#252923] flex-shrink-0">
          <Clock className="w-3.5 h-3.5 text-[#7D8F68]" />
          <span>
            Next: <strong className="font-semibold text-[#252923]">{nextExam.subject?.name || 'Exam'}</strong> in{' '}
            <strong
              className={`tabular-nums ${
                daysRemaining !== null && daysRemaining <= 3 ? 'text-[#C23522]' : 'text-[#4F5D3F]'
              }`}
            >
              {daysRemaining}d
            </strong>
          </span>
        </div>
      )}

      {/* Right: Refresh (College) & User Profile Menu */}
      <div className="flex items-center gap-2.5 flex-shrink-0">
        {academicMode === 'college' && (
          <button
            type="button"
            onClick={() => refreshData()}
            className="w-9 h-9 rounded-xl bg-white border border-[#E6E5DF] inline-flex items-center justify-center text-[#777A72] hover:text-[#252923] hover:border-[#A0AD8B] transition-colors"
            title="Refresh Data"
            aria-label="Refresh Data"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        )}

        {user && (
          <div className="relative" ref={menuRef}>
            <button
              type="button"
              aria-expanded={menuOpen}
              aria-haspopup="menu"
              onClick={() => setMenuOpen((v) => !v)}
              className="flex items-center gap-2.5 h-9 pl-1.5 pr-2.5 rounded-xl bg-white border border-[#E6E5DF] hover:border-[#A0AD8B] transition-colors"
            >
              <div className="w-6 h-6 rounded-full bg-[#EEF1E8] text-[#3B462F] font-semibold flex items-center justify-center text-[11px] border border-[#D8DFCE] flex-shrink-0">
                {user.full_name?.charAt(0)?.toUpperCase() || 'S'}
              </div>
              <span className="hidden sm:inline text-xs font-medium text-[#252923] max-w-[120px] truncate">
                {user.full_name?.split(' ')[0] || 'Student'}
              </span>
              <ChevronDown
                className={`w-3.5 h-3.5 text-[#777A72] transition-transform duration-150 ${
                  menuOpen ? 'rotate-180' : ''
                }`}
                aria-hidden="true"
              />
            </button>

            {menuOpen && (
              <div
                role="menu"
                className="absolute right-0 mt-1.5 w-60 bg-white border border-[#E6E5DF] rounded-xl shadow-elevated py-1.5 z-40 animate-expand-in"
              >
                <div className="px-3.5 py-2.5 border-b border-[#E6E5DF]">
                  <p className="text-xs font-semibold text-[#252923] truncate">{user.full_name}</p>
                  <p className="text-[11px] text-[#777A72] truncate mt-0.5">{user.email}</p>
                </div>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    onOpenSettings?.();
                  }}
                  className="w-full px-3.5 py-2 text-left text-xs font-medium text-[#252923] hover:bg-[#F7F6F2] flex items-center gap-2.5 transition-colors"
                >
                  <Settings className="w-3.5 h-3.5 text-[#7D8F68]" aria-hidden="true" />
                  <span>Account Settings</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    logout();
                  }}
                  className="w-full px-3.5 py-2 text-left text-xs font-medium text-[#C23522] hover:bg-[#FDF2F0] flex items-center gap-2.5 transition-colors"
                >
                  <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Sign Out</span>
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </header>
  );
};
