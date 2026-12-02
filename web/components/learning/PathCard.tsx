"use client";

import Link from "next/link";
import { useTranslation } from "react-i18next";

import { pathRoute, type LearningPath } from "@/features/learning/api";
import { Emblem } from "./emblems";

/** One path in the list: name, goal, progress. */
export function PathCard({ path }: { path: LearningPath }) {
  const { t } = useTranslation();
  const { mastered, total } = path.map.counts;
  const progress = total ? Math.round((mastered / total) * 100) : 0;
  return (
    <Link
      href={pathRoute(path.id)}
      prefetch={false}
      aria-label={t("Open {{name}}, {{mastered}} of {{total}} knowledge points mastered", {
        name: path.name,
        mastered,
        total,
      })}
      className="group block overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] transition-colors hover:border-[var(--ring)]/40 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]"
    >
      <div className="flex items-start gap-3 p-4">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--primary)]/10 text-[var(--primary)]">
          <Emblem value={path.emoji} done={path.map.complete} size={19} />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-[15px] font-semibold text-[var(--foreground)]">{path.name}</h3>
          <p className="mt-0.5 line-clamp-2 text-[13px] leading-5 text-[var(--muted-foreground)]">
            {path.goal}
          </p>
          <div className="mt-3 flex items-center gap-2">
            <div className="h-1 flex-1 overflow-hidden rounded-full bg-[var(--muted)]">
              <div
                className="h-full rounded-full bg-[var(--primary)]"
                style={{ width: `${progress}%` }}
              />
            </div>
            <span className="text-xs tabular-nums text-[var(--muted-foreground)]">{progress}%</span>
          </div>
        </div>
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-1 border-t border-[var(--border)] px-4 py-2.5 text-[11px] text-[var(--muted-foreground)]">
        <span>{t("{{count}} modules", { count: path.map.modules.length })}</span>
        <span>{t("{{mastered}}/{{total}} knowledge points", { mastered, total })}</span>
        <span>{t("{{count}} conversations", { count: path.session_count })}</span>
      </div>
    </Link>
  );
}
