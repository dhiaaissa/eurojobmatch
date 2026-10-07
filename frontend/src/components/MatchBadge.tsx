"use client";
import { useI18n } from "@/lib/i18n";

export function MatchBadge({ score, large = false }: { score: number; large?: boolean }) {
  const { t } = useI18n();
  const color = score >= 75 ? "text-emerald-600 border-emerald-200 bg-emerald-50"
    : score >= 50 ? "text-amber-600 border-amber-200 bg-amber-50"
    : "text-slate-500 border-slate-200 bg-slate-50";
  return (
    <div className={`flex shrink-0 flex-col items-center justify-center rounded-xl border ${color} ${large ? "h-24 w-24" : "h-16 w-16"}`}>
      <span className={`font-bold ${large ? "text-3xl" : "text-xl"}`}>{score}%</span>
      <span className="text-[10px] uppercase tracking-wide">{t("job.match")}</span>
    </div>
  );
}
