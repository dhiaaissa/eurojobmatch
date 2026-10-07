"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { LOCALES, type Locale } from "@/lib/messages";

export function Nav() {
  const { user, logout } = useAuth();
  const { t, locale, setLocale } = useI18n();
  const router = useRouter();

  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-3">
        <Link href="/" className="text-lg font-bold text-brand-600">EuroJobMatch</Link>
        <nav className="flex flex-1 items-center gap-4 text-sm">
          <Link href="/jobs" className="hover:text-brand-600">{t("nav.jobs")}</Link>
          {user && <Link href="/autopilot" className="font-medium hover:text-brand-600">🤖 {t("nav.autopilot")}</Link>}
          {user && <Link href="/tracker" className="hover:text-brand-600">{t("nav.tracker")}</Link>}
          {user && <Link href="/profile" className="hover:text-brand-600">{t("nav.profile")}</Link>}
        </nav>
        <select
          aria-label="Language"
          className="rounded-md border border-slate-300 px-2 py-1 text-sm"
          value={locale}
          onChange={(e) => setLocale(e.target.value as Locale)}
        >
          {LOCALES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
        {user ? (
          <button className="btn-ghost" onClick={async () => { await logout(); router.push("/"); }}>{t("nav.logout")}</button>
        ) : (
          <div className="flex gap-2">
            <Link href="/login" className="btn-ghost">{t("nav.login")}</Link>
            <Link href="/register" className="btn">{t("nav.register")}</Link>
          </div>
        )}
      </div>
    </header>
  );
}
