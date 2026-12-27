"use client";

import { useTranslation } from "react-i18next";

const FIELD =
  "mt-2 w-full resize-none rounded-lg border border-[var(--input)] bg-[var(--background)] px-3.5 py-3 text-sm font-normal leading-6 outline-none transition focus:border-[var(--ring)] focus:ring-2 focus:ring-[var(--ring)]/15";

/** The learner's goal and what they know already: what a path is built for. */
export function GoalFields({
  goal,
  onGoal,
  prior,
  onPrior,
}: {
  goal: string;
  onGoal: (value: string) => void;
  prior: string;
  onPrior: (value: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      <label className="block text-xs font-medium">
        {t("Learning goal")}
        <textarea
          data-autofocus
          value={goal}
          onChange={(event) => onGoal(event.target.value)}
          maxLength={2000}
          rows={4}
          placeholder={t(
            "I want to understand derivatives well enough to solve the exercises in my calculus course on my own.",
          )}
          className={FIELD}
        />
      </label>
      <label className="block text-xs font-medium">
        {t("What you already know (optional)")}
        <textarea
          value={prior}
          onChange={(event) => onPrior(event.target.value)}
          maxLength={2000}
          rows={2}
          placeholder={t("I know limits and can work with functions; I have never learned integrals.")}
          className={FIELD}
        />
      </label>
    </div>
  );
}
