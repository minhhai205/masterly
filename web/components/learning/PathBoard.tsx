"use client";

import Link from "next/link";
import { BookOpen, CheckCircle2, Circle, CircleDot, MessageSquare } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useAppShell } from "@/context/AppShellContext";
import { studyPointRoute, type PathMap, type PointStatus } from "@/features/learning/api";
import { formatRelative } from "@/lib/datetime";

import { TYPE_LABEL, type PointSelection } from "./ModuleOutline";
import { PointDetail } from "./PointDetail";

const STATUS_BORDER: Record<PointStatus, string> = {
  mastered: "border-[var(--primary)]/50",
  learning: "border-amber-500/50",
  new: "border-[var(--border)]",
};

function StatusIcon({ status }: { status: PointStatus }) {
  if (status === "mastered") return <CheckCircle2 size={14} className="shrink-0 text-[var(--primary)]" />;
  if (status === "learning") return <CircleDot size={14} className="shrink-0 text-amber-500" />;
  return <Circle size={14} className="shrink-0 text-[var(--muted-foreground)]" />;
}

/**
 * The outline as a board: a column for each module, a card for each point.
 *
 * The same data as the outline, laid out to be taken in at a glance; a card
 * opens the same detail and can start a conversation that teaches that point.
 */
export function PathBoard({ map, selection }: { map: PathMap; selection: PointSelection }) {
  const { t } = useTranslation();
  const { language } = useAppShell();
  return (
    <div className="flex gap-4 overflow-x-auto pb-2">
      {map.modules.map((module, index) => (
        <div
          key={module.id}
          className="flex w-64 shrink-0 flex-col gap-2 rounded-xl border border-[var(--border)] bg-[var(--muted)]/40 p-3"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="min-w-0 truncate text-[13px] font-semibold" title={module.name}>
              <span className="mr-1 tabular-nums text-[var(--muted-foreground)]">{index + 1}.</span>
              {module.name}
            </h3>
            <span className="shrink-0 text-[11px] tabular-nums text-[var(--muted-foreground)]">
              {module.mastered}/{module.total}
            </span>
          </div>
          {module.knowledge_points.map((point) => {
            const open = selection.selectedId === point.id;
            return (
              <div key={point.id}>
                <button
                  type="button"
                  onClick={() => selection.onSelect(open ? null : point.id)}
                  aria-expanded={open}
                  className={`w-full rounded-lg border bg-[var(--card)] p-3 text-left transition hover:bg-[var(--muted)]/60 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]/40 ${STATUS_BORDER[point.status]}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-[13px] leading-snug text-[var(--foreground)]">{point.name}</span>
                    <StatusIcon status={point.status} />
                  </div>
                  <div className="mt-2 flex items-center justify-between gap-2 text-[11px]">
                    <span className="rounded-full bg-[var(--muted)] px-1.5 py-0.5 text-[var(--muted-foreground)]">
                      {t(TYPE_LABEL[point.type])}
                    </span>
                    <span className="shrink-0 tabular-nums text-[var(--muted-foreground)]">
                      {Math.round(point.mastery * 100)}%
                    </span>
                  </div>
                  {point.next_review_at !== null && (
                    <div className="mt-1.5 flex items-center gap-1 text-[11px] text-[var(--muted-foreground)]">
                      <BookOpen size={12} />
                      {t("Review {{when}}", { when: formatRelative(point.next_review_at, language) })}
                    </div>
                  )}
                </button>
                {open && (
                  <div className="mt-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3">
                    <PointDetail
                      pathId={selection.pathId}
                      pointId={point.id}
                      revision={selection.revision}
                    />
                    <Link
                      href={studyPointRoute(selection.pathId, point.id)}
                      prefetch={false}
                      className="mt-2 flex h-8 w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 text-xs font-medium text-[var(--primary-foreground)] transition hover:opacity-90"
                    >
                      <MessageSquare size={14} />
                      {t("Learn this point")}
                    </Link>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}
