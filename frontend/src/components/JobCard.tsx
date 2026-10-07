"use client";
import Link from "next/link";
import type { JobSummary } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { countryName, formatSalary } from "@/lib/format";
import { MatchBadge } from "./MatchBadge";

export function JobCard({ job }: { job: JobSummary }) {
  const { t, locale } = useI18n();
  const salary = formatSalary(job, locale);
  return (
    <Link href={`/jobs/${job.id}`} className="card flex gap-4 transition hover:border-brand-500">
      <div className="min-w-0 flex-1">
        <h3 className="truncate font-semibold">{job.title}</h3>
        <p className="text-sm text-slate-600">
          {job.company} · {[job.city, countryName(job.country, locale)].filter(Boolean).join(", ") || t("job.remote")}
        </p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {job.remote && <span className="chip bg-emerald-50 text-emerald-700">{t("job.remote")}</span>}
          {job.visa_sponsorship && <span className="chip bg-amber-50 text-amber-700">{t("job.visaYes")}</span>}
          {job.contract_type && <span className="chip">{t(`contract.${job.contract_type}` as never)}</span>}
          {salary && <span className="chip">{salary}</span>}
          {job.skills.slice(0, 5).map((s) => (
            <span key={s} className={`chip ${job.match?.matched_skills.includes(s) ? "bg-brand-50 text-brand-700" : ""}`}>{s}</span>
          ))}
        </div>
        {job.match && <p className="mt-2 text-xs text-slate-500">{job.match.explanation[0]}</p>}
      </div>
      {job.match && <MatchBadge score={job.match.score} />}
    </Link>
  );
}
