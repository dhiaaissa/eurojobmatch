"use client";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CvTipsCard } from "@/components/CvTipsCard";
import { MatchBadge } from "@/components/MatchBadge";
import { api, type JobDetail, type Profile, type TrackerEntry } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { countryName, formatDate, formatSalary, languageName } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { t, locale } = useI18n();
  const { user, ready } = useAuth();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [hasCv, setHasCv] = useState(false);

  useEffect(() => {
    if (!ready) return;
    api<JobDetail>(`/jobs/${id}`).then(setJob).catch((e) => setError(e.message));
    if (user) api<Profile>("/profile").then((p) => setHasCv(!!p.cv_filename)).catch(() => {});
  }, [id, ready, user]);

  async function save() {
    const entry = await api<TrackerEntry>("/tracker", { method: "POST", body: JSON.stringify({ job_id: job!.id }) });
    setJob({ ...job!, tracker_status: entry.status });
  }

  if (error) return <p className="text-red-600">{error}</p>;
  if (!job) return <p>{t("common.loading")}</p>;

  const salary = formatSalary(job, locale);
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
      <article className="space-y-6">
        <header className="card flex gap-4">
          <div className="flex-1">
            <h1 className="text-2xl font-bold">{job.title}</h1>
            <p className="mt-1 text-slate-600">
              {job.company} · {[job.city, countryName(job.country, locale)].filter(Boolean).join(", ")}
              {job.remote && ` · ${t("job.remote")}`}
            </p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {job.contract_type && <span className="chip">{t(`contract.${job.contract_type}` as never)}</span>}
              {job.seniority && <span className="chip">{t(`level.${job.seniority}` as never)}</span>}
              {salary && <span className="chip">{salary}</span>}
              {job.visa_sponsorship && <span className="chip bg-amber-50 text-amber-700">{t("job.visaYes")}</span>}
              {job.languages.map((l) => <span key={l} className="chip">{languageName(l, locale)}</span>)}
            </div>
          </div>
          {job.match && <MatchBadge score={job.match.score} large />}
        </header>

        {!job.is_active && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{t("job.expired")}</p>}

        {job.match && (
          <section className="card">
            <h2 className="mb-2 font-semibold">{t("job.whyMatch")}</h2>
            <ul className="list-disc space-y-1 ps-5 text-sm text-slate-700">
              {job.match.explanation.map((e) => <li key={e} dir="auto">{e}</li>)}
            </ul>
          </section>
        )}

        {user && <CvTipsCard jobId={job.id} hasCv={hasCv} />}

        <section className="card">
          <h2 className="mb-2 font-semibold">{t("job.requiredSkills")}</h2>
          <div className="flex flex-wrap gap-1.5">
            {job.skills.map((s) => {
              const has = job.match?.matched_skills.includes(s);
              const missing = job.match?.missing_skills.includes(s);
              return (
                <span key={s} className={`chip ${has ? "bg-emerald-50 text-emerald-700" : missing ? "bg-red-50 text-red-700" : ""}`}>
                  {has ? "✓ " : missing ? "✗ " : ""}{s}
                </span>
              );
            })}
          </div>
        </section>

        <section className="card">
          <h2 className="mb-2 font-semibold">{t("job.description")}</h2>
          <div className="whitespace-pre-line text-sm leading-relaxed text-slate-700" dir="auto">{job.description}</div>
        </section>
      </article>

      <aside className="space-y-4 lg:sticky lg:top-4 lg:h-fit">
        <section className="card space-y-4">
          <h2 className="text-lg font-semibold">{t("job.howToApply")}</h2>
          <a href={job.apply_url} target="_blank" rel="noopener noreferrer nofollow" className="btn w-full">
            {t("job.applyOfficial")} ↗
          </a>
          {user && (
            <button className="btn-ghost w-full" onClick={save} disabled={!!job.tracker_status}>
              {job.tracker_status ? `✓ ${t(`status.${job.tracker_status}` as never)}` : t("job.save")}
            </button>
          )}
          <div>
            <h3 className="text-sm font-medium">{t("job.steps")}</h3>
            <ol className="mt-1 list-decimal space-y-1 ps-5 text-sm text-slate-700">
              {job.apply_steps.map((s) => <li key={s} dir="auto">{s}</li>)}
            </ol>
          </div>
          <div>
            <h3 className="text-sm font-medium">{t("job.documents")}</h3>
            <ul className="mt-1 list-disc ps-5 text-sm text-slate-700">{job.documents.map((d) => <li key={d} dir="auto">{d}</li>)}</ul>
          </div>
          {job.deadline && <p className="text-sm"><b>{t("job.deadline")}:</b> {formatDate(job.deadline, locale)}</p>}
          {job.contact && <p className="text-sm"><b>{t("job.contact")}:</b> <a className="text-brand-600" href={`mailto:${job.contact}`}>{job.contact}</a></p>}
          <p className="text-xs text-slate-500">{t("job.disclaimer")}</p>
        </section>
        <p className="text-xs text-slate-500">
          {t("job.source")}: <a href={job.source_url} target="_blank" rel="noopener noreferrer nofollow" className="underline">{job.attribution}</a>
          {job.posted_at && ` · ${formatDate(job.posted_at, locale)}`}
        </p>
      </aside>
    </div>
  );
}
