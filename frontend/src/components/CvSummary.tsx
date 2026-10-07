"use client";
import type { CvData } from "@/lib/api";
import { languageName } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

const period = (start: string | null, end: string | null, present: string) =>
  [start, end ?? (start ? present : null)].filter(Boolean).join(" – ");

/** Read-only view of the structured data Claude extracted from the uploaded CV. */
export function CvSummary({ cv }: { cv: CvData }) {
  const { t, locale } = useI18n();
  const contact = [cv.email, cv.phone, cv.location].filter(Boolean);

  return (
    <section className="card space-y-4" dir="auto">
      <div>
        <h2 className="font-semibold">✨ {t("cv.extracted")}</h2>
        <p className="text-xs text-slate-500">{t("cv.extractedHint")}</p>
      </div>

      <div>
        {cv.full_name && <p className="text-lg font-semibold">{cv.full_name}</p>}
        {cv.headline && <p className="text-slate-700">{cv.headline}</p>}
        {contact.length > 0 && <p className="text-sm text-slate-500">{contact.join(" · ")}</p>}
        {cv.links.length > 0 && (
          <p className="mt-1 flex flex-wrap gap-3 text-sm">
            {cv.links.map((l) => (
              <a key={l} href={l.startsWith("http") ? l : `https://${l}`} target="_blank" rel="noopener noreferrer" className="text-brand-600 underline">{l}</a>
            ))}
          </p>
        )}
        {cv.summary && <p className="mt-2 text-sm text-slate-700">{cv.summary}</p>}
      </div>

      {cv.experience.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-medium">{t("cv.experience")}{cv.years_experience != null && ` · ${t("cv.years", { n: cv.years_experience })}`}</h3>
          <ol className="space-y-3 border-s-2 border-slate-200 ps-4">
            {cv.experience.map((e, i) => (
              <li key={i}>
                <p className="text-sm font-medium">{e.title} — {e.company}</p>
                <p className="text-xs text-slate-500">{[period(e.start, e.end, t("cv.present")), e.location].filter(Boolean).join(" · ")}</p>
                {e.highlights.length > 0 && (
                  <ul className="mt-1 list-disc ps-5 text-sm text-slate-700">{e.highlights.map((h, j) => <li key={j}>{h}</li>)}</ul>
                )}
              </li>
            ))}
          </ol>
        </div>
      )}

      {cv.education.length > 0 && (
        <div>
          <h3 className="mb-1 text-sm font-medium">{t("cv.education")}</h3>
          <ul className="space-y-1 text-sm">
            {cv.education.map((ed, i) => (
              <li key={i}>
                <span className="font-medium">{ed.degree}{ed.field && `, ${ed.field}`}</span> — {ed.institution}
                {(ed.start || ed.end) && <span className="text-slate-500"> ({period(ed.start, ed.end, t("cv.present"))})</span>}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {cv.languages.length > 0 && (
          <div>
            <h3 className="mb-1 text-sm font-medium">{t("profile.languages")}</h3>
            <div className="flex flex-wrap gap-1.5">
              {cv.languages.map((l) => <span key={l.code} className="chip">{languageName(l.code, locale)} · {l.level}</span>)}
            </div>
          </div>
        )}
        {cv.certifications.length > 0 && (
          <div>
            <h3 className="mb-1 text-sm font-medium">{t("cv.certifications")}</h3>
            <ul className="list-disc ps-5 text-sm">{cv.certifications.map((c) => <li key={c}>{c}</li>)}</ul>
          </div>
        )}
      </div>
    </section>
  );
}
