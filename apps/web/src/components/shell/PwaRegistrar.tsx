"use client";

import { useEffect } from "react";

export function PwaRegistrar() {
  useEffect(() => {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {
        // Bỏ qua lỗi đăng ký SW trong môi trường HTTP không hỗ trợ hoặc dev
      });
    }
  }, []);

  return null;
}
