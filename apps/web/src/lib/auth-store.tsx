"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

import {
  apiFetch,
  getStoredTokens,
  setStoredTokens,
  type AuthTokenOut,
  type UserProfileOut,
  type UserSummary,
} from "@/lib/api-client";

interface AuthContextValue {
  user: UserSummary | null;
  loading: boolean;
  setAuthSession: (tokens: AuthTokenOut) => void;
  refreshUser: () => Promise<void>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    const { access, refresh } = getStoredTokens();
    if (!access && !refresh) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const res = await apiFetch<UserProfileOut>("/users/me");
      if (res.success && res.data) {
        setUser({
          id: res.data.id,
          username: res.data.username,
          display_name: res.data.display_name,
          avatar_url: res.data.avatar_url,
          is_verified: res.data.is_verified,
        });
      } else {
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const setAuthSession = useCallback((tokens: AuthTokenOut) => {
    setStoredTokens(tokens.access_token, tokens.refresh_token);
    setUser(tokens.user);
  }, []);

  const logout = useCallback(async () => {
    const { refresh } = getStoredTokens();
    try {
      await apiFetch("/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: refresh }),
      });
    } catch {
      // ignore network error on logout
    }
    setStoredTokens(null, null);
    setUser(null);
  }, []);

  const logoutAll = useCallback(async () => {
    try {
      await apiFetch("/auth/logout-all", { method: "POST" });
    } catch {
      // ignore network error on logout-all
    }
    setStoredTokens(null, null);
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, setAuthSession, refreshUser, logout, logoutAll }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
