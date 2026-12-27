import React, { createContext, useCallback, useContext, useState } from 'react';
import { CheckCircle2, AlertCircle, Info, X } from 'lucide-react';

export type ToastTone = 'success' | 'error' | 'info';

interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

interface ToastContextValue {
  showToast: (message: string, tone?: ToastTone) => void;
}

const ToastContext = createContext<ToastContextValue>({
  showToast: () => {},
});

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    (message: string, tone: ToastTone = 'success') => {
      const id = Date.now() + Math.floor(Math.random() * 1000);
      setToasts((prev) => [...prev.slice(-2), { id, message, tone }]);
      window.setTimeout(() => dismiss(id), 3600);
    },
    [dismiss]
  );

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="true"
        className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 max-w-sm w-[calc(100vw-2rem)] pointer-events-none"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            role="status"
            className={[
              'pointer-events-auto flex items-center justify-between gap-3 px-4 py-3 rounded-xl border shadow-elevated text-xs font-medium animate-slide-up',
              t.tone === 'error'
                ? 'bg-[#FDF2F0] border-[#F5C6BF] text-[#9F291A]'
                : t.tone === 'info'
                ? 'bg-white border-[#E6E5DF] text-[#252923]'
                : 'bg-[#EEF1E8] border-[#A0AD8B] text-[#252923]',
            ].join(' ')}
          >
            <div className="flex items-center gap-2.5 min-w-0">
              {t.tone === 'error' ? (
                <AlertCircle className="w-4 h-4 text-[#C23522] flex-shrink-0" />
              ) : t.tone === 'info' ? (
                <Info className="w-4 h-4 text-[#7D8F68] flex-shrink-0" />
              ) : (
                <CheckCircle2 className="w-4 h-4 text-[#6A7B57] flex-shrink-0" />
              )}
              <span className="leading-snug break-words">{t.message}</span>
            </div>
            <button
              type="button"
              onClick={() => dismiss(t.id)}
              className="p-1 rounded-md text-[#777A72] hover:text-[#252923] transition-colors flex-shrink-0"
              aria-label="Dismiss notification"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
};

export const useToast = () => useContext(ToastContext);
