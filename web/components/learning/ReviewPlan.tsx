"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, Clock3, Loader2, Play } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useAppShell } from "@/context/AppShellContext";
import { continueRoute, RECALL_TARGETS, type PathReview } from "@/features/learning/api";
import { formatRelative } from "@/lib/datetime";
import Tooltip from "@/shared/ui/Tooltip";

const VISIBLE = 5;

/**
 * When each mastered point comes back, and how much the learner wants to keep.
 *
 * Due points lead, the one most likely to be forgotten first; the rest follow
 * by date. A name opens the point's detail; the play button asks the path's
 * conversation to review it.
 */
export function ReviewPlan({
  pathId,
  reviews,
  desiredRetention,
  saving,
  error,
  onRetentionChange,
  onOpenPoint,
}: {
  pathId: string;
  reviews: PathReview[];
  desiredRetention: number;
  saving: boolean;
  error: string;
  onRetentionChange: (value: number) => void;
  onOpenPoint: (pointId: string) => void;
}) {
  const { t } = useTranslation();
  const { language } = useAppShell();
  const [expanded, setExpanded] = useState(false);
  const due = reviews.filter((review) => review.due);
  const ordered = [...reviews].sort(
    (left, right) =>
      Number(right.due) - Number(left.due) ||
      (left.due ? right.forgetting_risk - left.forgetting_risk : left.due_at - right.due_at),
  );
  const visible = expanded ? ordered : ordered.slice(0, VISIBLE);
  const targets = RECALL_TARGETS.includes(desiredRetention)
    ? RECALL_TARGETS
    : [...RECALL_TARGETS, desiredRetention].sort((a, b) => a - b);

  return (
    <section className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] lg:max-h-[min(30vh,260px)] lg:shrink-0">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--secondary)] px-4 py-2.5">
        <Tooltip label={t("Scheduled by your forgetting curve")} as="div" side="top">
          <h2 tabIndex={0} className="text-[12px] font-semibold text-[var(--foreground)]">
            {t("Review plan")}
          </h2>
        </Tooltip>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-1.5 text-[11px] text-[var(--muted-foreground)]">
            <span>{t("Recall target")}</span>
            <select
              value={desiredRetention}
              onChange={(event) => onRetentionChange(Number(event.target.value))}
              disabled={saving}
              aria-describedby="review-retention-hint"
              className="h-7 rounded-md border border-[var(--border)] bg-[var(--card)] px-1.5 text-[11px] font-medium tabular-nums text-[var(--foreground)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]/40 disabled:opacity-60"
            >
              {targets.map((target) => (
                <option key={target} value={target}>
                  {Math.round(target * 1000) / 10}%
                </option>
              ))}
            </select>
          </label>
          {saving && (
            <span className="inline-flex items-center text-[var(--muted-foreground)]">
              <Loader2 size={12} className="animate-spin" aria-hidden="true" />
              <span className="sr-only">{t("Saving…")}</span>
            </span>
          )}
          <span className="text-[11px] tabular-nums text-[var(--muted-foreground)]">
            {t("{{count}} due", { count: due.length })}
          </span>
        </div>
      </div>
      <p
        id="review-retention-hint"
        className="shrink-0 px-4 pt-2 text-[10px] text-[var(--muted-foreground)]"
      >
        {t("Higher targets schedule reviews sooner.")}
      </p>
      {error && (
        <p role="alert" className="px-4 pt-1 text-[11px] text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
      {reviews.length === 0 ? (
        <div className="flex items-start gap-2 px-4 py-3.5 text-[12px] leading-5 text-[var(--muted-foreground)]">
          <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-[var(--primary)]" />
          {t("Nothing is due today. Keep going — reviews will resurface at the right time.")}
        </div>
      ) : (
        <div className="min-h-0 overflow-y-auto p-2">
          {visible.map((review) => (
            <div
              key={review.knowledge_point_id}
              className="group flex items-center gap-2 rounded-lg px-2.5 py-2 transition hover:bg-[var(--muted)]"
            >
              <Clock3
                size={14}
                className={`shrink-0 ${review.due ? "text-[var(--primary)]" : "text-[var(--muted-foreground)]"}`}
              />
              <button
                type="button"
                onClick={() => onOpenPoint(review.knowledge_point_id)}
                title={t("Show the details of {{name}}", { name: review.knowledge_point_name })}
                className="min-w-0 flex-1 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]/40"
              >
                <span className="block truncate text-xs font-medium text-[var(--foreground)]">
                  {review.knowledge_point_name}
                </span>
                <span className="text-[10px] text-[var(--muted-foreground)]">
                  {review.due ? t("Ready now") : formatRelative(review.due_at, language)}
                  <span className="ml-2">
                    {t("risk {{risk}}%", { risk: Math.round(review.forgetting_risk * 100) })}
                  </span>
                  {review.recent_failure && (
                    <span className="ml-2 text-red-600 dark:text-red-400">{t("recent failure")}</span>
                  )}
                </span>
                <span className="block truncate text-[10px] text-[var(--muted-foreground)]">
                  {t("Recall {{recall}}% against a {{target}}% target", {
                    recall: Math.round(review.retrievability * 100),
                    target: Math.round(review.desired_retention * 100),
                  })}
                  {review.lapse_count > 0 &&
                    ` · ${t("forgotten {{count}} times", { count: review.lapse_count })}`}
                </span>
              </button>
              <Link
                href={continueRoute(pathId, "review", review.knowledge_point_id)}
                prefetch={false}
                aria-label={t("Start review for {{name}}", { name: review.knowledge_point_name })}
                title={t("Start review for {{name}}", { name: review.knowledge_point_name })}
                className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]/40"
              >
                <Play size={12} />
              </Link>
              <ArrowRight
                size={12}
                className="hidden text-[var(--muted-foreground)] transition-transform group-hover:translate-x-0.5 sm:block"
              />
            </div>
          ))}
          {reviews.length > VISIBLE && (
            <button
              type="button"
              onClick={() => setExpanded((value) => !value)}
              className="mt-1 w-full rounded-md px-2.5 py-2 text-left text-[11px] font-medium text-[var(--primary)] hover:bg-[var(--muted)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]/40"
            >
              {expanded ? t("Show fewer") : t("Show all {{count}} reviews", { count: reviews.length })}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
