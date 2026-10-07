"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { CvSummary } from "@/components/CvSummary";
import { api, type CvUploadResult, type Profile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { COUNTRIES, LANGUAGES, countryName, languageName } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

const CEFR = ["A1", "A2", "B1", "B2", "C1", "C2", "native"];

export default function ProfilePage() {
  const { t, locale } = useI18n();
  const { user, ready } = useAuth();
  const router = useRouter();
  const [p, setP] = useState<Profile | null>(null);
  const [skillInput, setSkillInput] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [cvMsg, setCvMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!ready) return;
    if (!user) { router.replace("/login"); return; }
    api<Profile>("/profile").then(setP);
  }, [ready, user, router]);

  if (!p) return <p>{t("common.loading")}</p>;
  const set = <K extends keyof Profile>(k: K, v: Profile[K]) => setP({ ...p, [k]: v });

  async function uploadCv(file: File) {
    setUploading(true);
    setCvMsg(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await api<CvUploadResult>("/profile/cv", { method: "POST", body: form });
      setP(await api<Profile>("/profile"));
      setCvMsg(t(res.ai ? "profile.cvDoneAi" : "profile.cvDone", { n: res.skills.length, file: file.name })
        + (res.ai_error ? ` (${t("profile.cvAiUnavailable")})` : ""));
    } catch (e) {
      setCvMsg((e as Error).message);
    } finally {
      setUploading(false);
    }
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const { cv_filename, ...body } = p!;
    const pending = skillInput.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
    body.skills = Array.from(new Set([...body.skills, ...pending]));
    setSkillInput("");
    setP(await api<Profile>("/profile", { method: "PUT", body: JSON.stringify({ ...body, locale }) }));
    setMsg(t("profile.saved"));
  }

  function addSkill() {
    // accepts a single skill or a pasted comma-separated list
    const added = skillInput.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
    if (added.length) setP((prev) => prev && { ...prev, skills: Array.from(new Set([...prev.skills, ...added])) });
    setSkillInput("");
  }

  return (
    <form onSubmit={save} className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-bold">{t("profile.title")}</h1>

      <section className="card">
        <label className="label">{t("profile.cv")}</label>
        <input type="file" accept="application/pdf" disabled={uploading}
          onChange={(e) => e.target.files?.[0] && uploadCv(e.target.files[0])} />
        <p className="mt-1 text-xs text-slate-500">{t("profile.cvHint")} {p.cv_filename && `(${p.cv_filename})`}</p>
        {uploading && <p className="mt-2 text-sm text-violet-700">âœ¨ {t("profile.cvReading")}</p>}
        {cvMsg && !uploading && <p className="mt-2 text-sm text-slate-700">{cvMsg}</p>}
      </section>

      {p.cv_data && <CvSummary cv={p.cv_data} />}

      <section className="card grid gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label className="label">{t("profile.headline")}</label>
          <input className="input" value={p.headline ?? ""} onChange={(e) => set("headline", e.target.value)} />
        </div>
        <div>
          <label className="label">{t("profile.level")}</label>
          <select className="input" value={p.experience_level} onChange={(e) => set("experience_level", e.target.value)}>
            {["junior", "mid", "senior", "lead"].map((l) => <option key={l} value={l}>{t(`level.${l}` as never)}</option>)}
          </select>
        </div>
        <div>
          <label className="label">{t("profile.years")}</label>
          <input className="input" type="number" min={0} value={p.years_experience ?? ""}
            onChange={(e) => set("years_experience", e.target.value ? Number(e.target.value) : null)} />
        </div>

        <div className="sm:col-span-2">
          <label className="label">{t("profile.skills")}</label>
          <div className="mb-2 flex flex-wrap gap-1.5">
            {p.skills.map((s) => (
              <button type="button" key={s} className="chip hover:bg-red-50" onClick={() => set("skills", p.skills.filter((x) => x !== s))}>{s} Ã—</button>
            ))}
          </div>
          <input className="input" value={skillInput} placeholder={t("profile.skillsHint")} onChange={(e) => setSkillInput(e.target.value)}
            onBlur={addSkill}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); addSkill(); } }} />
        </div>

        <div className="sm:col-span-2">
          <label className="label">{t("profile.languages")}</label>
          <div className="space-y-2">
            {p.languages.map((l, i) => (
              <div key={i} className="flex gap-2">
                <select className="input" value={l.code} onChange={(e) => set("languages", p.languages.map((x, j) => j === i ? { ...x, code: e.target.value } : x))}>
                  {LANGUAGES.map((c) => <option key={c} value={c}>{languageName(c, locale)}</option>)}
                </select>
                <select className="input w-32" value={l.level} onChange={(e) => set("languages", p.languages.map((x, j) => j === i ? { ...x, level: e.target.value } : x))}>
                  {CEFR.map((c) => <option key={c}>{c}</option>)}
                </select>
                <button type="button" className="btn-ghost" onClick={() => set("languages", p.languages.filter((_, j) => j !== i))}>Ã—</button>
              </div>
            ))}
            <button type="button" className="btn-ghost" onClick={() => set("languages", [...p.languages, { code: "en", level: "B2" }])}>+</button>
          </div>
        </div>

        <div className="sm:col-span-2">
          <label className="label">{t("profile.countries")}</label>
          <div className="grid grid-cols-2 gap-1 sm:grid-cols-4">
            {COUNTRIES.map((c) => (
              <label key={c} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={p.countries.includes(c)}
                  onChange={(e) => set("countries", e.target.checked ? [...p.countries, c] : p.countries.filter((x) => x !== c))} />
                {countryName(c, locale)}
              </label>
            ))}
          </div>
        </div>

        <div>
          <label className="label">{t("profile.salary")}</label>
          <input className="input" type="number" step={1000} value={p.salary_min ?? ""}
            onChange={(e) => set("salary_min", e.target.value ? Number(e.target.value) : null)} />
        </div>
        <div>
          <label className="label">{t("profile.remote")}</label>
          <select className="input" value={p.remote_pref} onChange={(e) => set("remote_pref", e.target.value)}>
            {["any", "remote", "hybrid", "onsite"].map((r) => <option key={r} value={r}>{t(`remote.${r}` as never)}</option>)}
          </select>
        </div>
        <label className="flex items-center gap-2 text-sm sm:col-span-2">
          <input type="checkbox" checked={p.needs_visa} onChange={(e) => set("needs_visa", e.target.checked)} /> {t("profile.visa")}
        </label>
        <div>
          <label className="label">{t("profile.alerts")}</label>
          <select className="input" value={p.alert_frequency} onChange={(e) => set("alert_frequency", e.target.value)}>
            {["none", "daily", "weekly"].map((a) => <option key={a} value={a}>{t(`alerts.${a}` as never)}</option>)}
          </select>
        </div>
      </section>

      <div className="flex items-center gap-4">
        <button className="btn">{t("profile.save")}</button>
        {msg && <p className="text-sm text-slate-600">{msg}</p>}
      </div>
    </form>
  );
}
