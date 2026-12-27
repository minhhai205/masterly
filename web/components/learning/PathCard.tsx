"use client";

import Link from "next/link";
import { Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useAppShell } from "@/context/AppShellContext";
import { pathRoute, type LearningPath, type ListedPath } from "@/features/learning/api";
import { formatRelative } from "@/lib/datetime";

import { Emblem } from "./emblems";
import { usePathText } from "./path-text";

/** Where the path stands: being built, stopped, waiting for the learner, or agreed. */
export function PathStatus({ path }: { path: LearningPath }) {
  const { t } = useTranslation();
  const text = usePathText();
  const [label, tone] = path.stage
    ? [text.stage(path.stage), "bg-sky-100 text-sky-700 dark:bg-sky-950/40 dark:text-sky-300"]
    : path.error
      ? [t("Building stopped"), "bg-red-100 text-red-700 dark:bg-red-950/40 dark:text-red-300"]
      : path.status === "active"
        ? [t("Approved"), "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300"]
        : path.concepts
          ? [t("Waiting for your review"), "bg-amber-100 text-amber-700 dark:bg-amber-950/40 dark:text-amber-300"]
          : [t("Not built yet"), "bg-[var(--muted)] text-[var(--muted-foreground)]"];
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10.5px] font-medium ${tone}`}>
      {path.stage && <Loader2 size={10} className="animate-spin" />}
      {label}
    </span>
  );
}

/** One path in the list: name, goal, where it stands, when it last changed. */
export function PathCard({ path }: { path: ListedPath }) {
  const { t } = useTranslation();
  const { language } = useAppShell();
  return (
    <Link
      href={pathRoute(path.id)}
      prefetch={false}
      className="mastery-map-card group block overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]"
    >
      <div className="flex items-start gap-3 p-4">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--muted)] text-[var(--muted-foreground)]">
          <Emblem value={path.emoji} size={19} />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-sm font-medium">{path.name}</h3>
          <div className="mt-1 line-clamp-2 min-h-8 text-xs text-[var(--muted-foreground)]">{path.goal}</div>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-[var(--border)] px-4 py-3 text-[11px] text-[var(--muted-foreground)]">
        <PathStatus path={path} />
        {path.study && !path.stage ? (
          <span>
            {t("{{done}} of {{total}} concepts done", {
              done: path.study.passed + path.study.known,
              total: path.study.total,
            })}
            {path.study.due > 0 && ` · ${t("{{n}} to review", { n: path.study.due })}`}
          </span>
        ) : path.concepts > 0 && (
          <span>{t("{{parts}} parts · {{concepts}} concepts", { parts: path.parts, concepts: path.concepts })}</span>
        )}
        <time dateTime={new Date(path.updated_at * 1000).toISOString()} className="ml-auto">
          {formatRelative(path.updated_at, language)}
        </time>
      </div>
    </Link>
  );
}
