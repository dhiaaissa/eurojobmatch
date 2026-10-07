"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { MatchBadge } from "@/components/MatchBadge";
import { api, type AutoApp, type AutoSettings } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { countryName } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

export default function AutopilotPage() {
  const { t } = useI18n();
  const { user, ready } = useAuth();
  const router = useRouter();
  const [settings, setSettings] = useState<AutoSettings | null>(null);
  const [apps, setApps] = useState<AutoApp[] | null>(null);
  const [tab, setTab] = useState<"pending" | "done">("pending");
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(() => {
    api<AutoApp[]>(`/autopilot?status=${tab}`).then(setApps);
  }, [tab]);

  useEffect(() => {
    if (!ready) return;
    if (!user) { router.replace("/login"); return; }
    api<AutoSettings>("/autopilot/settings").then(setSettings);
  }, [ready, user, router]);

  useEffect(() => { if (ready && user) load(); }, [ready, user, load]);

  async function saveSettings(patch: Partial<AutoSettings>) {
    const next = { ...settings!, ...patch };
    setSettings(next);
    setSettings(await api<AutoSettings>("/autopilot/settings", {
      method: "PUT",
      body: JSON.stringify({ auto_enabled: next.auto_enabled, auto_min_score: next.auto_min_score, auto_max_per_day: next.auto_max_per_day }),
    }));
  }

  async function runNow() {
    setMsg(null);
    try {
      await api("/autopilot/run", { method: "POST" });
      setMsg(t("auto.runStarted"));
      setTimeout(load, 15000);
    } catch (e) {
      setMsg((e as Error).message);
    }
  }

  if (!settings || !apps) return <p>{t("common.loading")}</p>;
  const c = settings.checks;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">🤖 {t("auto.title")}</h1>
          <p className="text-sm text-slate-600">{t("auto.subtitle", { hour: settings.autopilot_hour, tz: settings.timezone })}</p>
        </div>
        <button className="btn" onClick={runNow} disabled={!settings.auto_enabled}>{t("auto.runNow")}</button>
      </div>
      {msg && <p className="rounded-lg bg-brand-50 p-3 text-sm text-brand-700">{msg}</p>}

      <section className="card grid gap-4 sm:grid-cols-3">
        <label className="flex items-center gap-2 text-sm font-medium sm:col-span-3">
          <input type="checkbox" checked={settings.auto_enabled} onChange={(e) => saveSettings({ auto_enabled: e.target.checked })} />
          {t("auto.enabled")}
        </label>
        <div>
          <label className="label">{t("auto.minScore")}: {settings.auto_min_score}%</label>
          <input type="range" min={30} max={95} step={5} className="w-full" value={settings.auto_min_score}
            onChange={(e) => setSettings({ ...settings, auto_min_score: Number(e.target.value) })}
            onMouseUp={() => saveSettings({})} onTouchEnd={() => saveSettings({})} onKeyUp={() => saveSettings({})} />
        </div>
        <div>
          <label className="label">{t("auto.maxPerDay")}</label>
          <input type="number" min={1} max={30} className="input" value={settings.auto_max_per_day}
            onChange={(e) => setSettings({ ...settings, auto_max_per_day: Number(e.target.value) })} onBlur={() => saveSettings({})} />
        </div>
        <ul className="space-y-1 text-sm">
          <Check ok={c.cv_uploaded} label={t("auto.checkCv")} href="/profile" />
          <Check ok={c.ai_configured} label={t("auto.checkAi")} />
          <Check ok={c.smtp_configured} label={t("auto.checkSmtp")} />
          <Check ok={c.telegram_configured} label={t("auto.checkTelegram")} />
        </ul>
      </section>

      <div className="flex gap-2">
        {(["pending", "done"] as const).map((k) => (
          <button key={k} className={tab === k ? "btn" : "btn-ghost"} onClick={() => setTab(k)}>{t(`auto.tab.${k}`)}</button>
        ))}
      </div>

      {apps.length === 0 && <p className="card text-slate-500">{t(tab === "pending" ? "auto.emptyPending" : "auto.emptyDone")}</p>}
      {apps.map((a) => <AppCard key={a.id} app={a} onChange={(u) => setApps((xs) => xs!.map((x) => (x.id === u.id ? u : x)))} />)}
    </div>
  );
}

function Check({ ok, label, href }: { ok: boolean; label: string; href?: string }) {
  const text = <span className={ok ? "text-emerald-700" : "text-amber-700"}>{ok ? "✓" : "○"} {label}</span>;
  return <li>{href && !ok ? <Link href={href} className="underline">{text}</Link> : text}</li>;
}

function AppCard({ app, onChange }: { app: AutoApp; onChange: (a: AutoApp) => void }) {
  const { t, locale } = useI18n();
  const [open, setOpen] = useState(false);
  const [subject, setSubject] = useState(app.subject);
  const [body, setBody] = useState(app.body);
  const [email, setEmail] = useState(app.apply_email ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(app.error);
  const pending = app.status === "ready" || app.status === "failed";
  const dirty = subject !== app.subject || body !== app.body || email !== (app.apply_email ?? "");

  async function act(path: string, init?: RequestInit) {
    setBusy(true);
    setError(null);
    try {
      onChange(await api<AutoApp>(`/autopilot/${app.id}${path}`, init ?? { method: "POST" }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function saveThen(path: string) {
    if (dirty) {
      await act("", { method: "PATCH", body: JSON.stringify({ subject, body, apply_email: email || null }) });
    }
    if (path) await act(path);
  }

  const j = app.job;
  return (
    <article className="card space-y-3">
      <div className="flex gap-4">
        <div className="min-w-0 flex-1">
          <Link href={`/jobs/${j.id}`} className="font-semibold hover:text-brand-600">{j.title}</Link>
          <p className="text-sm text-slate-600">{j.company} · {[j.city, countryName(j.country, locale)].filter(Boolean).join(", ") || t("job.remote")}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <span className={`chip ${app.method === "email" ? "bg-violet-50 text-violet-700" : ""}`}>
              {app.method === "email" ? `📧 ${app.apply_email}` : `🔗 ${t("auto.viaWebsite")}`}
            </span>
            {app.language && <span className="chip">{app.language.toUpperCase()}</span>}
            {!pending && <span className="chip bg-emerald-50 text-emerald-700">{t(`auto.status.${app.status}` as never)}</span>}
          </div>
          <ul className="mt-2 text-xs text-slate-500">{app.reasons.slice(0, 2).map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
        <MatchBadge score={app.score} />
      </div>

      <button className="text-sm text-brand-600 hover:underline" onClick={() => setOpen(!open)}>
        {open ? "▾" : "▸"} {t("auto.letter")}
      </button>
      {open && (
        <div className="space-y-2">
          <input className="input" value={subject} disabled={!pending} onChange={(e) => setSubject(e.target.value)} />
          <textarea className="input min-h-[260px] font-[inherit]" dir="auto" value={body} disabled={!pending} onChange={(e) => setBody(e.target.value)} />
          {pending && app.method === "website" && (
            <div>
              <label className="label">{t("auto.addEmail")}</label>
              <input className="input" type="email" placeholder="jobs@company.com" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
          )}
          <button className="btn-ghost text-xs" onClick={() => navigator.clipboard.writeText(body)}>{t("auto.copy")}</button>
        </div>
      )}

      {error && <p className="text-sm text-red-600">{error}</p>}
      {pending && (
        <div className="flex flex-wrap gap-2">
          {(app.method === "email" || email) ? (
            <button className="btn bg-violet-600 hover:bg-violet-700" disabled={busy} onClick={() => saveThen("/send")}>📤 {t("auto.send")}</button>
          ) : (
            <>
              <a href={j.id ? `/jobs/${j.id}` : "#"} className="btn-ghost">{t("auto.howToApply")}</a>
              <button className="btn" disabled={busy} onClick={() => saveThen("/applied")}>✅ {t("auto.iApplied")}</button>
            </>
          )}
          {dirty && <button className="btn-ghost" disabled={busy} onClick={() => saveThen("")}>{t("profile.save")}</button>}
          <button className="btn-ghost" disabled={busy} onClick={() => act("/skip")}>⏭ {t("auto.skip")}</button>
        </div>
      )}
    </article>
  );
}
