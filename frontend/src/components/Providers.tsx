"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import { MotionConfig } from "framer-motion";
import { apiFetch, getToken, setToken, clearToken } from "../lib/api";

interface UserInfo {
  id: number;
  email: string;
  full_name: string;
  role: string;
}

interface BusinessInfo {
  id: number;
  name: string;
  gstin?: string | null;
  industry?: string;
  city?: string;
  is_demo?: boolean;
}

interface AppContextType {
  user: UserInfo | null;
  business: BusinessInfo | null;
  loadingAuth: boolean;
  dark: boolean;
  toggleDark: () => void;
  refreshAuth: () => Promise<void>;
  startDemoSession: () => Promise<void>;
  logout: () => void;
  setSession: (token: string, user: UserInfo, business: BusinessInfo) => void;
}

const AppContext = createContext<AppContextType>({
  user: null,
  business: null,
  loadingAuth: true,
  dark: false,
  toggleDark: () => {},
  refreshAuth: async () => {},
  startDemoSession: async () => {},
  logout: () => {},
  setSession: () => {},
});

export function Providers({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [business, setBusiness] = useState<BusinessInfo | null>(null);
  const [loadingAuth, setLoadingAuth] = useState(true);
  const [dark, setDark] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem("lg_theme");
    if (saved === "dark") {
      setDark(true);
      document.documentElement.classList.add("dark");
    }
  }, []);

  const toggleDark = useCallback(() => {
    setDark((prev) => {
      const next = !prev;
      document.documentElement.classList.toggle("dark", next);
      localStorage.setItem("lg_theme", next ? "dark" : "light");
      return next;
    });
  }, []);

  const refreshAuth = useCallback(async () => {
    const tok = getToken();
    if (!tok) {
      setUser(null);
      setBusiness(null);
      setLoadingAuth(false);
      return;
    }
    try {
      const data = await apiFetch("/api/auth/me");
      if (tok !== getToken()) return;
      setUser(data.user);
      setBusiness(data.business);
    } catch {
      // An offline server cannot invalidate a session. A 401 is handled by apiFetch.
      if (tok !== getToken()) return;
      if (window.location.pathname !== "/" && window.location.pathname !== "/login") {
        window.location.replace("/?session=offline");
      }
    } finally {
      setLoadingAuth(false);
    }
  }, []);

  useEffect(() => {
    refreshAuth();
    const onStorage = (event: StorageEvent) => {
      if (event.key === "lg_token" && event.oldValue !== event.newValue) window.location.reload();
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [refreshAuth]);

  const startDemoSession = useCallback(async () => {
    const data = await apiFetch("/api/auth/demo-session", { method: "POST" });
    setToken(data.access_token);
    setUser(data.user);
    setBusiness(data.business);
  }, []);

  const setSession = useCallback((token: string, u: UserInfo, b: BusinessInfo) => {
    setToken(token);
    setUser(u);
    setBusiness(b);
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
    setBusiness(null);
  }, []);

  return (
    <MotionConfig reducedMotion="user">
      <AppContext.Provider
        value={{
          user,
          business,
          loadingAuth,
          dark,
          toggleDark,
          refreshAuth,
          startDemoSession,
          logout,
          setSession,
        }}
      >
        {children}
      </AppContext.Provider>
    </MotionConfig>
  );
}

export function useApp() {
  return useContext(AppContext);
}
