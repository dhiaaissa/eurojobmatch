"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type TrackerEntry } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

const STATUSES = ["saved", "applied", "interview", "offer", "rejected"] as const;

export default function TrackerPage() {
  const { t } = useI18n();
  const { user, ready } = useAuth();
  const router = useRouter();
  const [entries, setEntries] = useState<TrackerEntry[] | null>(null);

  useEffect(() => {
    if (!ready) return;
    if (!user) { router.replace("/login"); return; }
    api<TrackerEntry[]>("/tracker").then(setEntries);
  }, [ready, user, router]);

  async function move(e: TrackerEntry, status: string) {
    const updated = await api<TrackerEntry>(`/tracker/${e.id}`, { method: "PATCH", body: JSON.stringify({ status }) });
    setEntries((xs) => xs!.map((x) => (x.id === e.id ? updated : x)));
  }

  async function remove(e: TrackerEntry) {
    await api(`/tracker/${e.id}`, { method: "DELETE" });
    setEntries((xs) => xs!.filter((x) => x.id !== e.id));
  }

  if (!entries) return <p>{t("common.loading")}</p>;
  return (
    <div>
      <h1 className="mb-4 text-2xl font-bold">{t("tracker.title")}</h1>
      {entries.length === 0 && <p className="card text-slate-500">{t("tracker.empty")}</p>}
      <div className="grid gap-4 overflow-x-auto md:grid-cols-5">
        {STATUSES.map((status) => (
          <section key={status} className="min-w-[200px] rounded-xl bg-slate-100 p-3">
            <h2 className="mb-2 text-sm font-semibold">
              {t(`status.${status}`)} ({entries.filter((e) => e.status === status).length})
            </h2>
            <div className="space-y-2">
              {entries.filter((e) => e.status === status).map((e) => (
                <div key={e.id} className="rounded-lg bg-white p-3 text-sm shadow-sm">
                  <Link href={`/jobs/${e.job.id}`} className="font-medium hover:text-brand-600">{e.job.title}</Link>
                  <p className="text-xs text-slate-500">{e.job.company}</p>
                  <div className="mt-2 flex gap-1">
                    <select className="flex-1 rounded border border-slate-300 px-1 py-0.5 text-xs" value={e.status} onChange={(ev) => move(e, ev.target.value)}>
                      {STATUSES.map((s) => <option key={s} value={s}>{t(`status.${s}`)}</option>)}
                    </select>
                    <button className="text-xs text-red-600" onClick={() => remove(e)} title={t("tracker.remove")}>×</button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
