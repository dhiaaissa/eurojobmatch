"use client";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { JobCard } from "@/components/JobCard";
import { api, type JobPage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { COUNTRIES, LANGUAGES, countryName, languageName } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

const FILTER_KEYS = ["q", "country", "city", "contract_type", "seniority", "remote", "salary_min", "language", "visa", "sort", "page"];

function JobsSearch() {
  const { t, locale } = useI18n();
  const { user, ready } = useAuth();
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const [data, setData] = useState<JobPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState(params.get("q") ?? "");

  const get = (k: string) => params.get(k) ?? "";
  const setParam = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    v ? next.set(k, v) : next.delete(k);
    if (k !== "page") next.delete("page");
    router.replace(`${pathname}?${next}`);
  };

  useEffect(() => {
    if (!ready) return; // wait for session restore so match scores are included
    const qs = new URLSearchParams();
    for (const k of FILTER_KEYS) if (params.get(k)) qs.set(k, params.get(k)!);
    setData(null);
    api<JobPage>(`/jobs?${qs}`).then(setData).catch((e) => setError(e.message));
  }, [params, ready, user]);

  const page = Number(get("page") || 1);
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="grid gap-6 md:grid-cols-[260px_minmax(0,1fr)]">
      <aside className="card h-fit space-y-4">
        <form onSubmit={(e) => { e.preventDefault(); setParam("q", q); }}>
          <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search.keyword")} />
        </form>
        <Select label={t("search.country")} value={get("country")} onChange={(v) => setParam("country", v)} anyLabel={t("search.any")}
          options={COUNTRIES.map((c) => [c, countryName(c, locale)!]).sort((a, b) => a[1].localeCompare(b[1])) as [string, string][]} />
        <div>
          <label className="label">{t("search.city")}</label>
          <input className="input" defaultValue={get("city")} onBlur={(e) => setParam("city", e.target.value)} />
        </div>
        <Select label={t("search.contract")} value={get("contract_type")} onChange={(v) => setParam("contract_type", v)} anyLabel={t("search.any")}
          options={["permanent", "contract", "internship", "part_time"].map((c) => [c, t(`contract.${c}` as never)])} />
        <Select label={t("search.seniority")} value={get("seniority")} onChange={(v) => setParam("seniority", v)} anyLabel={t("search.any")}
          options={["junior", "mid", "senior", "lead"].map((c) => [c, t(`level.${c}` as never)])} />
        <Select label={t("search.language")} value={get("language")} onChange={(v) => setParam("language", v)} anyLabel={t("search.any")}
          options={LANGUAGES.map((c) => [c, languageName(c, locale)])} />
        <div>
          <label className="label">{t("search.salaryMin")}</label>
          <input className="input" type="number" step={5000} defaultValue={get("salary_min")} onBlur={(e) => setParam("salary_min", e.target.value)} />
        </div>
        <Check label={t("search.remoteOnly")} checked={get("remote") === "true"} onChange={(c) => setParam("remote", c ? "true" : "")} />
        <Check label={t("search.visa")} checked={get("visa") === "true"} onChange={(c) => setParam("visa", c ? "true" : "")} />
      </aside>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <p className="text-sm text-slate-600">{data ? t("search.results", { n: data.total }) : t("common.loading")}</p>
          {user && (
            <select className="rounded-md border border-slate-300 px-2 py-1 text-sm" value={get("sort") || "match"} onChange={(e) => setParam("sort", e.target.value)}>
              <option value="match">{t("search.sortMatch")}</option>
              <option value="date">{t("search.sortDate")}</option>
            </select>
          )}
        </div>
        {ready && !user && (
          <p className="rounded-lg bg-brand-50 p-3 text-sm text-brand-700">
            <Link href="/register" className="font-medium underline">{t("nav.register")}</Link> — {t("search.loginHint")}
          </p>
        )}
        {error && <p className="text-red-600">{error}</p>}
        {data?.items.map((job) => <JobCard key={job.id} job={job} />)}
        {data && data.items.length === 0 && <p className="card text-slate-500">{t("search.none")}</p>}
        {data && pages > 1 && (
          <div className="flex justify-center gap-2 pt-2">
            <button className="btn-ghost" disabled={page <= 1} onClick={() => setParam("page", String(page - 1))}>{t("search.prev")}</button>
            <span className="self-center text-sm">{page} / {pages}</span>
            <button className="btn-ghost" disabled={page >= pages} onClick={() => setParam("page", String(page + 1))}>{t("search.next")}</button>
          </div>
        )}
      </section>
    </div>
  );
}

function Select({ label, value, onChange, options, anyLabel }: {
  label: string; value: string; onChange: (v: string) => void; options: [string, string][]; anyLabel: string;
}) {
  return (
    <div>
      <label className="label">{label}</label>
      <select className="input" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{anyLabel}</option>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </div>
  );
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (c: boolean) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /> {label}
    </label>
  );
}

export default function JobsPage() {
  return <Suspense><JobsSearch /></Suspense>;
}
