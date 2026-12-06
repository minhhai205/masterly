"use client";

import { useTranslation } from "react-i18next";

import type { LearningMode } from "@/features/learning/api";

export const MODE_LABELS: Record<LearningMode, string> = {
  outline: "Outline mode",
  study: "Study mode",
};

/**
 * What a path's conversation is doing, shown, not chosen.
 *
 * The conversation moves to study through "Start learning" once the outline is
 * ready, and the tutor moves it whenever the learner asks to change the outline.
 */
export function ModeLabel({ mode, className = "" }: { mode: LearningMode; className?: string }) {
  const { t } = useTranslation();
  return (
    <span
      title={t("Conversation mode")}
      className={`flex h-7 items-center gap-1.5 rounded-lg bg-[var(--muted)] px-2.5 text-[12px] font-medium text-[var(--foreground)] ${className}`}
    >
      <span aria-hidden="true" className="h-[7px] w-[7px] rounded-full bg-[var(--primary)]" />
      {t(MODE_LABELS[mode])}
    </span>
  );
}
