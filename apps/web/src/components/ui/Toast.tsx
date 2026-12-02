"use client";

import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Info, X, XCircle } from "lucide-react";
import { createContext, useCallback, useContext, useState } from "react";

type ToastVariant = "info" | "success" | "error";

interface ToastItem {
  id: string;
  title: string;
  description?: string;
  variant: ToastVariant;
}

interface ToastContextValue {
  showToast: (input: { title: string; description?: string; variant?: ToastVariant }) => void;
  pushToast: (title: string, variant?: ToastVariant) => void;
}

const ToastContext = createContext<ToastContextValue>({
  showToast: () => {},
  pushToast: () => {},
});

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const showToast = useCallback(
    ({
      title,
      description,
      variant = "info",
    }: {
      title: string;
      description?: string;
      variant?: ToastVariant;
    }) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { id, title, description, variant }]);
      setTimeout(() => dismiss(id), 4000);
    },
    [dismiss]
  );

  const pushToast = useCallback(
    (title: string, variant: ToastVariant = "info") => {
      showToast({ title, variant });
    },
    [showToast]
  );

  return (
    <ToastContext.Provider value={{ showToast, pushToast }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-20 md:bottom-5 right-4 z-[60] flex flex-col gap-2 max-w-sm w-[calc(100vw-2rem)] pointer-events-none"
      >
        <AnimatePresence>
          {toasts.map((t) => {
            const Icon =
              t.variant === "success" ? CheckCircle2 : t.variant === "error" ? XCircle : Info;
            const accent =
              t.variant === "success"
                ? "text-emerald-400"
                : t.variant === "error"
                  ? "text-brand-coral"
                  : "text-brand-pulse";
            return (
              <motion.div
                key={t.id}
                initial={{ opacity: 0, y: 12, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 8, scale: 0.96 }}
                className="pointer-events-auto flex items-start gap-3 rounded-2xl border vyro-border bg-elevated p-3.5 shadow-2xl"
              >
                <Icon className={`h-4 w-4 mt-0.5 shrink-0 ${accent}`} />
                <div className="flex-1 min-w-0 text-xs">
                  <p className="font-semibold text-ink-primary">{t.title}</p>
                  {t.description && (
                    <p className="mt-0.5 text-ink-secondary">{t.description}</p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => dismiss(t.id)}
                  aria-label="Đóng thông báo"
                  className="text-ink-secondary hover:text-ink-primary"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
