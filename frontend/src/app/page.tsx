"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

export default function Home() {
  const { t } = useI18n();
  const { user } = useAuth();
  const router = useRouter();
  const [q, setQ] = useState("");

  return (
    <section className="mx-auto max-w-3xl py-16 text-center">
      <h1 className="text-4xl font-bold tracking-tight">{t("home.title")}</h1>
      <p className="mt-4 text-lg text-slate-600">{t("home.subtitle")}</p>
      <form
        className="mt-8 flex gap-2"
        onSubmit={(e) => { e.preventDefault(); router.push(`/jobs${q ? `?q=${encodeURIComponent(q)}` : ""}`); }}
      >
        <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search.keyword")} />
        <button className="btn shrink-0">{t("home.search")}</button>
      </form>
      {!user && <Link href="/register" className="btn-ghost mt-6">{t("home.cta")}</Link>}
    </section>
  );
}
