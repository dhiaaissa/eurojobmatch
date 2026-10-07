"use client";
import Link from "next/link";
import Script from "next/script";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

declare global {
  interface Window { google?: any }
}
const GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID;

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { t } = useI18n();
  const { login, register, loginWithGoogle } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [gisLoaded, setGisLoaded] = useState(false);
  const googleBtn = useRef<HTMLDivElement>(null);
  const next = mode === "register" ? "/profile" : "/jobs";

  useEffect(() => {
    if (!gisLoaded || !GOOGLE_CLIENT_ID || !window.google || !googleBtn.current) return;
    window.google.accounts.id.initialize({
      client_id: GOOGLE_CLIENT_ID,
      callback: async ({ credential }: { credential: string }) => {
        try { await loginWithGoogle(credential); router.push(next); } catch (e) { setError((e as Error).message); }
      },
    });
    window.google.accounts.id.renderButton(googleBtn.current, { theme: "outline", size: "large", width: 320 });
  }, [gisLoaded, loginWithGoogle, router, next]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await login(email, password);
      else await register(email, password, name || undefined);
      router.push(next);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-sm py-10">
      {GOOGLE_CLIENT_ID && <Script src="https://accounts.google.com/gsi/client" onLoad={() => setGisLoaded(true)} />}
      <h1 className="mb-6 text-2xl font-bold">{t(mode === "login" ? "auth.login" : "auth.register")}</h1>
      <form onSubmit={submit} className="card space-y-4">
        {mode === "register" && (
          <div><label className="label">{t("auth.name")}</label><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></div>
        )}
        <div><label className="label">{t("auth.email")}</label><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div><label className="label">{t("auth.password")}</label><input className="input" type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} /></div>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <button className="btn w-full" disabled={busy}>{t(mode === "login" ? "auth.login" : "auth.register")}</button>
        {GOOGLE_CLIENT_ID && (
          <>
            <p className="text-center text-xs text-slate-400">{t("auth.or")}</p>
            <div ref={googleBtn} className="flex justify-center" />
          </>
        )}
      </form>
      <p className="mt-4 text-center text-sm text-slate-600">
        {mode === "login"
          ? <>{t("auth.noAccount")} <Link className="text-brand-600" href="/register">{t("nav.register")}</Link></>
          : <>{t("auth.haveAccount")} <Link className="text-brand-600" href="/login">{t("nav.login")}</Link></>}
      </p>
    </div>
  );
}
