export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// Access token lives in memory only; the refresh token is an httpOnly cookie set by the API.
let accessToken: string | null = null;
export const setAccessToken = (t: string | null) => { accessToken = t; };
export const getAccessToken = () => accessToken;

let refreshing: Promise<boolean> | null = null;
export function refreshSession(): Promise<boolean> {
  refreshing ??= fetch(`${API_URL}/auth/refresh`, { method: "POST", credentials: "include" })
    .then(async (r) => {
      if (!r.ok) { setAccessToken(null); return false; }
      setAccessToken((await r.json()).access_token);
      return true;
    })
    .catch(() => false)
    .finally(() => { refreshing = null; });
  return refreshing;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");

  const res = await fetch(`${API_URL}${path}`, { ...init, headers, credentials: "include" });
  if (res.status === 401 && retry && accessToken && (await refreshSession())) return api<T>(path, init, false);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail
      : Array.isArray(body.detail) ? body.detail.map((d: { msg: string }) => d.msg).join("; ") // FastAPI validation errors
      : res.statusText;
    throw new ApiError(res.status, detail);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

// ---- types (mirror backend/app/schemas.py) ----
export type Match = { score: number; matched_skills: string[]; missing_skills: string[]; explanation: string[] };
export type JobSummary = {
  id: number; title: string; company: string; country: string | null; city: string | null; remote: boolean;
  contract_type: string | null; seniority: string | null; salary_min: number | null; salary_max: number | null;
  currency: string | null; skills: string[]; visa_sponsorship: boolean | null; posted_at: string | null;
  source: string; attribution: string; match: Match | null;
};
export type JobDetail = JobSummary & {
  description: string; languages: string[]; source_url: string; apply_url: string; apply_steps: string[];
  documents: string[]; deadline: string | null; contact: string | null; is_active: boolean; tracker_status: string | null;
};
export type JobPage = { items: JobSummary[]; total: number; page: number; page_size: number };
export type Profile = {
  headline: string | null; experience_level: string; years_experience: number | null; skills: string[];
  languages: { code: string; level: string }[]; countries: string[]; salary_min: number | null;
  remote_pref: string; needs_visa: boolean; alert_frequency: string; cv_filename: string | null;
  cv_data: CvData | null;
};
// mirror backend/app/services/ai_schemas.py
export type CvData = {
  full_name: string | null; email: string | null; phone: string | null; location: string | null; links: string[];
  headline: string | null; summary: string | null; years_experience: number | null; experience_level: string;
  skills: string[]; languages: { code: string; level: string }[];
  experience: { title: string; company: string; location: string | null; start: string | null; end: string | null; highlights: string[] }[];
  education: { degree: string; field: string | null; institution: string; start: string | null; end: string | null }[];
  certifications: string[];
};
export type CvUploadResult = { ai: boolean; ai_error: string | null; skills: string[]; cv_data: CvData | null };
export type CvTips = {
  fit_summary: string; strengths_to_highlight: string[];
  missing_skills: { skill: string; importance: "must_have" | "nice_to_have"; how_to_address: string }[];
  cv_improvements: { section: string; suggestion: string; example: string | null }[];
  keywords_to_add: string[]; application_language_note: string | null;
};
export type AutoSettings = {
  auto_enabled: boolean; auto_min_score: number; auto_max_per_day: number; autopilot_hour: number; timezone: string;
  checks: { cv_uploaded: boolean; ai_configured: boolean; smtp_configured: boolean; telegram_configured: boolean };
};
export type AutoApp = {
  id: number; score: number; reasons: string[]; method: "email" | "website"; apply_email: string | null;
  language: string | null; subject: string; body: string; status: string; error: string | null; created_at: string;
  job: JobSummary;
};
export type CvTipsResponse ={ tips: CvTips; created_at: string; cached: boolean };
export type TrackerEntry = { id: number; status: string; notes: string | null; updated_at: string; job: JobSummary };
export type User = { id: number; email: string; name: string | null; locale: string };
