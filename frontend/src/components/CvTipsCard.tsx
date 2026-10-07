"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, api, type CvTipsResponse } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export function CvTipsCard({ jobId, hasCv }: { jobId: number; hasCv: boolean }) {
  const { t, locale } = useI18n();
  const [data, setData] = useState<CvTipsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Show previously generated tips for free; generating new ones is an explicit click (it costs API credits).
  useEffect(() => {
    setData(null);
    setError(null);
    if (!hasCv) return;
    api<CvTipsResponse>(`/jobs/${jobId}/cv-tips?locale=${locale}`).then(setData).catch(() => {});
  }, [jobId, locale, hasCv]);

  async function generate() {
    setLoading(true);
    setError(null);
    try {
      setData(await api<CvTipsResponse>(`/jobs/${jobId}/cv-tips?locale=${locale}`, { method: "POST" }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.error"));
    } finally {
      setLoading(false);
    }
  }

  const tips = data?.tips;
  return (
    <section className="card space-y-4 border-violet-200">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">✨ {t("tips.title")}</h2>
        {tips && <button className="text-xs text-slate-500 hover:underline" onClick={generate} disabled={loading}>{t("tips.refresh")}</button>}
      </div>

      {!hasCv && (
        <p className="text-sm text-slate-600">
          {t("tips.needCv")} <Link href="/profile" className="text-brand-600 underline">{t("nav.profile")}</Link>
        </p>
      )}
      {hasCv && !tips && (
        <>
          <p className="text-sm text-slate-600">{t("tips.intro")}</p>
          <button className="btn bg-violet-600 hover:bg-violet-700" onClick={generate} disabled={loading}>
            {loading ? t("tips.loading") : t("tips.generate")}
          </button>
        </>
      )}
      {error && <p className="text-sm text-red-600">{error}</p>}

      {tips && (
        <div className="space-y-4 text-sm" dir="auto">
          <p className="rounded-lg bg-violet-50 p-3 text-violet-900">{tips.fit_summary}</p>

          {tips.strengths_to_highlight.length > 0 && (
            <div>
              <h3 className="font-medium">{t("tips.strengths")}</h3>
              <ul className="mt-1 list-disc space-y-1 ps-5 text-slate-700">{tips.strengths_to_highlight.map((s) => <li key={s}>{s}</li>)}</ul>
            </div>
          )}

          {tips.cv_improvements.length > 0 && (
            <div>
              <h3 className="font-medium">{t("tips.improvements")}</h3>
              <ol className="mt-1 space-y-2">
                {tips.cv_improvements.map((c, i) => (
                  <li key={i} className="rounded-lg border border-slate-200 p-3">
                    <span className="chip me-2">{t(`tips.section.${c.section}` as never)}</span>
                    {c.suggestion}
                    {c.example && <blockquote className="mt-2 border-s-4 border-violet-300 ps-3 italic text-slate-600">{c.example}</blockquote>}
                  </li>
                ))}
              </ol>
            </div>
          )}

          {tips.missing_skills.length > 0 && (
            <div>
              <h3 className="font-medium">{t("tips.missing")}</h3>
              <ul className="mt-1 space-y-1.5">
                {tips.missing_skills.map((m) => (
                  <li key={m.skill}>
                    <span className={`chip me-2 ${m.importance === "must_have" ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-700"}`}>
                      {m.skill} · {t(`tips.${m.importance}` as never)}
                    </span>
                    <span className="text-slate-700">{m.how_to_address}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {tips.keywords_to_add.length > 0 && (
            <div>
              <h3 className="font-medium">{t("tips.keywords")}</h3>
              <div className="mt-1 flex flex-wrap gap-1.5">{tips.keywords_to_add.map((k) => <span key={k} className="chip">{k}</span>)}</div>
            </div>
          )}

          {tips.application_language_note && <p className="text-slate-600">🌐 {tips.application_language_note}</p>}
          <p className="text-xs text-slate-400">{t("tips.disclaimer")}</p>
        </div>
      )}
    </section>
  );
}
