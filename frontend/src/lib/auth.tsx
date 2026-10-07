"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, refreshSession, setAccessToken, type User } from "./api";

type AuthCtx = {
  user: User | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, name?: string) => Promise<void>;
  loginWithGoogle: (idToken: string) => Promise<void>;
  logout: () => Promise<void>;
};
const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  const loadMe = useCallback(async () => setUser(await api<User>("/auth/me")), []);

  useEffect(() => {
    // restore session from the refresh cookie on page load
    refreshSession().then((ok) => (ok ? loadMe() : undefined)).catch(() => {}).finally(() => setReady(true));
  }, [loadMe]);

  const withToken = useCallback(async (path: string, body: object) => {
    const { access_token } = await api<{ access_token: string }>(path, { method: "POST", body: JSON.stringify(body) });
    setAccessToken(access_token);
    await loadMe();
  }, [loadMe]);

  const value: AuthCtx = {
    user, ready,
    login: (email, password) => withToken("/auth/login", { email, password }),
    register: (email, password, name) => withToken("/auth/register", { email, password, name }),
    loginWithGoogle: (id_token) => withToken("/auth/google", { id_token }),
    logout: async () => {
      await api("/auth/logout", { method: "POST" }).catch(() => {});
      setAccessToken(null);
      setUser(null);
    },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
