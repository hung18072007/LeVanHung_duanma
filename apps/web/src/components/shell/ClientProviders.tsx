"use client";

import { MotionConfig } from "framer-motion";

import { ToastProvider } from "@/components/ui/Toast";
import { AuthProvider } from "@/lib/auth-store";
import { ThemeProvider } from "@/lib/theme-store";

export function ClientProviders({ children }: { children: React.ReactNode }) {
  return (
    <MotionConfig reducedMotion="user">
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>{children}</AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MotionConfig>
  );
}
