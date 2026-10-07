"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { messages, type Locale, type MessageKey } from "./messages";

type Ctx = { locale: Locale; setLocale: (l: Locale) => void; t: (k: MessageKey, vars?: Record<string, string | number>) => string };
const I18nContext = createContext<Ctx | null>(null);

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  useEffect(() => {
    try {
      const saved = localStorage.getItem("locale") as Locale | null;
      const nav = navigator.language.slice(0, 2) as Locale;
      const initial = saved ?? (nav in messages ? nav : "en");
      setLocaleState(initial);
    } catch {}
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = locale === "ar" ? "rtl" : "ltr";
  }, [locale]);

  const setLocale = useCallback((l: Locale) => {
    setLocaleState(l);
    try { localStorage.setItem("locale", l); } catch {}
  }, []);

  const t = useCallback(
    (k: MessageKey, vars?: Record<string, string | number>) => {
      let s: string = messages[locale][k] ?? messages.en[k] ?? k;
      for (const [name, v] of Object.entries(vars ?? {})) s = s.replaceAll(`{${name}}`, String(v));
      return s;
    },
    [locale],
  );

  return <I18nContext.Provider value={{ locale, setLocale, t }}>{children}</I18nContext.Provider>;
}

export function useI18n() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n outside I18nProvider");
  return ctx;
}
