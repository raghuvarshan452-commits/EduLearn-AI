/**
 * Centralized date utility for EduFusion AI frontend.
 * Provides consistent date countdowns and human-readable academic date formatting.
 */

export function parseLocalDate(dateVal: string | Date | null | undefined): Date | null {
  if (!dateVal) return null;
  if (dateVal instanceof Date) return isNaN(dateVal.getTime()) ? null : dateVal;
  
  // Clean string and try parsing
  const cleanStr = String(dateVal).trim();
  const d = new Date(cleanStr);
  return isNaN(d.getTime()) ? null : d;
}

export function getDaysRemaining(examDateVal: string | Date | null | undefined): number {
  const target = parseLocalDate(examDateVal);
  if (!target) return 0;

  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const examDay = new Date(target.getFullYear(), target.getMonth(), target.getDate());

  const diffMs = examDay.getTime() - today.getTime();
  const diffDays = Math.ceil(diffMs / (1000 * 60 * 60 * 24));
  return Math.max(0, diffDays);
}

export function formatDateHuman(dateVal: string | Date | null | undefined): string {
  const d = parseLocalDate(dateVal);
  if (!d) return "Date TBD";
  return d.toLocaleDateString("en-US", {
    day: "numeric",
    month: "short",
    year: "numeric"
  });
}

export function getTodayString(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function getUrgencyBadgeColor(daysRemaining: number): { bg: string; text: string; label: string } {
  if (daysRemaining <= 3) {
    return { bg: "bg-red-50 border-red-200", text: "text-red-700", label: "Critical" };
  } else if (daysRemaining <= 7) {
    return { bg: "bg-amber-50 border-amber-200", text: "text-amber-700", label: "High Urgency" };
  } else if (daysRemaining <= 14) {
    return { bg: "bg-blue-50 border-blue-200", text: "text-blue-700", label: "Medium" };
  } else {
    return { bg: "bg-slate-50 border-slate-200", text: "text-slate-600", label: "Normal" };
  }
}

