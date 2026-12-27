"use client";

import { Check, CheckCheck, Circle, CircleDashed, CircleDot, RotateCcw } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { ConceptProgress, ConceptStatus, PathDetail, StudyProgress } from "@/features/learning/api";

const STATUS: Record<ConceptStatus, { label: string; icon: typeof Check; tone: string }> = {
  new: { label: "Not started", icon: Circle, tone: "text-[var(--muted-foreground)] opacity-50" },
  learning: { label: "Learning", icon: CircleDot, tone: "text-[var(--primary)]" },
  passed: { label: "Passed", icon: Check, tone: "text-emerald-600 dark:text-emerald-400" },
  mastered: { label: "Mastered", icon: CheckCheck, tone: "text-emerald-600 dark:text-emerald-400" },
  relearn: { label: "To learn again", icon: RotateCcw, tone: "text-amber-600 dark:text-amber-400" },
  later: { label: "Left for later", icon: CircleDashed, tone: "text-[var(--muted-foreground)]" },
  claimed: { label: "You said you know it", icon: CircleDashed, tone: "text-[var(--muted-foreground)]" },
  known: { label: "Already known", icon: Check, tone: "text-[var(--muted-foreground)]" },
};

export function useStatusLabel() {
  const { t } = useTranslation();
  return (status: ConceptStatus) => t(STATUS[status].label);
}

/** Where the learner stands on a concept, by shape as well as colour. */
export function StatusIcon({ status, size = 14 }: { status: ConceptStatus; size?: number }) {
  const label = useStatusLabel()(status);
  const { icon: Icon, tone } = STATUS[status];
  return (
    <span title={label} className={`inline-flex shrink-0 ${tone}`}>
      <Icon size={size} aria-label={label} role="img" />
    </span>
  );
}

const DONE = new Set<ConceptStatus>(["passed", "mastered", "known"]);

export function isDone(progress: ConceptProgress | undefined): boolean {
  return progress !== undefined && DONE.has(progress.status);
}

/** How many of these concepts are behind the learner. */
export function doneOf(study: StudyProgress, concepts: { id: string }[]): number {
  return concepts.filter((concept) => isDone(study.concepts[concept.id])).length;
}

/** Whether anything on the path was begun. */
export function begun(path: PathDetail): boolean {
  return Object.values(path.study?.concepts ?? {}).some(
    (concept) => concept.questions > 0 || (concept.status !== "new" && concept.status !== "claimed"),
  );
}

export function ProgressBar({ done, total }: { done: number; total: number }) {
  const { t } = useTranslation();
  return (
    <div
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={total}
      aria-valuenow={done}
      aria-label={t("{{done}} of {{total}} concepts done", { done, total })}
      className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--muted)]"
    >
      <div
        className="h-full rounded-full bg-[var(--primary)] transition-[width] duration-500"
        style={{ width: `${total ? (100 * done) / total : 0}%` }}
      />
    </div>
  );
}
