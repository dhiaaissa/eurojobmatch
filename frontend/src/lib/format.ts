import type { JobSummary } from "./api";

export const COUNTRIES = [
  "at", "be", "bg", "hr", "cy", "cz", "dk", "ee", "fi", "fr", "de", "gr", "hu", "ie", "it", "lv", "lt", "lu", "mt",
  "nl", "pl", "pt", "ro", "sk", "si", "es", "se", "no", "ch", "is", "gb",
];
export const LANGUAGES = ["en", "de", "fr", "es", "it", "nl", "pl", "pt", "sv", "ar"];

export function countryName(code: string | null, locale: string): string | null {
  if (!code) return null;
  try {
    return new Intl.DisplayNames([locale], { type: "region" }).of(code.toUpperCase()) ?? code.toUpperCase();
  } catch {
    return code.toUpperCase();
  }
}

export function languageName(code: string, locale: string): string {
  try {
    return new Intl.DisplayNames([locale], { type: "language" }).of(code) ?? code;
  } catch {
    return code;
  }
}

export function formatSalary(job: Pick<JobSummary, "salary_min" | "salary_max" | "currency">, locale: string): string | null {
  if (!job.salary_min && !job.salary_max) return null;
  const fmt = new Intl.NumberFormat(locale, { style: "currency", currency: job.currency ?? "EUR", maximumFractionDigits: 0 });
  if (job.salary_min && job.salary_max && job.salary_min !== job.salary_max) return `${fmt.format(job.salary_min)} – ${fmt.format(job.salary_max)}`;
  return fmt.format((job.salary_max ?? job.salary_min)!);
}

export function formatDate(iso: string | null, locale: string): string | null {
  return iso ? new Date(iso).toLocaleDateString(locale, { year: "numeric", month: "short", day: "numeric" }) : null;
}
