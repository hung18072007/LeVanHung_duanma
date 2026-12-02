"use client";

import { MotionConfig } from "framer-motion";

import { ToastProvider } from "@/components/ui/Toast";
import { AuthProvider } from "@/lib/auth-store";
import { RealtimeProvider } from "@/lib/realtime-store";
import { ThemeProvider } from "@/lib/theme-store";

export function ClientProviders({ children }: { children: React.ReactNode }) {
  return (
    <MotionConfig reducedMotion="user">
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <RealtimeProvider>{children}</RealtimeProvider>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MotionConfig>
  );
}
