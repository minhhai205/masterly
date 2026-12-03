"use client";

import { useTranslation } from "react-i18next";

import { LEARNING_MODES, UNAVAILABLE_MODES, type LearningMode } from "@/features/learning/api";

export const MODE_LABELS: Record<LearningMode, string> = {
  outline: "Outline mode",
  study: "Study mode",
  review: "Review mode",
};

/**
 * The three things a path's conversation can be doing, the live one marked.
 *
 * All three are shown: the mode decides which tools the tutor may use, and the
 * learner can only ask for another if they can see it exists.
 */
export function ModeSwitch({
  mode,
  onSelect,
  disabled = false,
  className = "",
}: {
  mode: LearningMode;
  onSelect: (next: LearningMode) => void;
  /** A turn is running: its tools were decided when it started. */
  disabled?: boolean;
  className?: string;
}) {
  const { t } = useTranslation();
  return (
    <div
      role="group"
      aria-label={t("Conversation mode")}
      className={`flex items-center gap-0.5 rounded-lg bg-[var(--muted)] p-0.5 ${className}`}
    >
      {LEARNING_MODES.map((candidate) => {
        const active = candidate === mode;
        const unavailable = UNAVAILABLE_MODES.has(candidate);
        const hint = unavailable
          ? t("Review comes with the review plan")
          : disabled && !active
            ? t("Wait for the tutor to finish before changing mode")
            : t(MODE_LABELS[candidate]);
        return (
          <button
            key={candidate}
            type="button"
            title={hint}
            aria-pressed={active}
            onClick={() => !active && onSelect(candidate)}
            disabled={active || disabled || unavailable}
            className={`flex h-7 items-center gap-1.5 rounded-md px-2 text-[12px] font-medium transition disabled:cursor-default ${
              active
                ? "bg-[var(--background)] text-[var(--foreground)] shadow-sm"
                : "text-[var(--muted-foreground)] enabled:hover:text-[var(--foreground)]"
            } ${unavailable ? "opacity-50" : ""}`}
          >
            <span
              aria-hidden="true"
              className={`h-[7px] w-[7px] rounded-full border transition-colors ${
                active
                  ? "border-[var(--primary)] bg-[var(--primary)]"
                  : "border-[var(--muted-foreground)]"
              }`}
            />
            {t(MODE_LABELS[candidate])}
          </button>
        );
      })}
    </div>
  );
}
