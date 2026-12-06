"use client";

import Link from "next/link";
import { CircleCheck, Route } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useAppShell } from "@/context/AppShellContext";
import { pathRoute, type LearningPath } from "@/features/learning/api";
import { formatRelative } from "@/lib/datetime";

import { ProgressRing } from "./ProgressRing";

/** One path in the list: name, goal, progress, when it last changed. */
export function PathCard({ path }: { path: LearningPath }) {
  const { t } = useTranslation();
  const { language } = useAppShell();
  const { mastered, total } = path.map.counts;
  return (
    <Link
      href={pathRoute(path.id)}
      prefetch={false}
      aria-label={t("Open {{name}}, {{mastered}} of {{total}} knowledge points mastered", {
        name: path.name,
        mastered,
        total,
      })}
      className="mastery-map-card group block overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]"
    >
      <div className="flex items-center gap-3 p-4">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--muted)] text-[var(--muted-foreground)]">
          {path.map.complete ? <CircleCheck size={19} /> : <Route size={19} />}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-sm font-medium">{path.name}</h3>
          <div className="mt-1 line-clamp-2 text-xs text-[var(--muted-foreground)]">{path.goal}</div>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-2">
          <ProgressRing value={total ? mastered / total : 0} />
          <time
            dateTime={new Date(path.updated_at * 1000).toISOString()}
            className="text-[11px] text-[var(--muted-foreground)]"
          >
            {formatRelative(path.updated_at, language)}
          </time>
        </div>
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-1 border-t border-[var(--border)] px-4 py-3 text-[11px] text-[var(--muted-foreground)]">
        <span>{t("{{count}} modules", { count: path.map.modules.length })}</span>
        <span>{t("{{mastered}}/{{total}} knowledge points", { mastered, total })}</span>
        <span>{t("{{count}} conversations", { count: path.session_count })}</span>
      </div>
    </Link>
  );
}
