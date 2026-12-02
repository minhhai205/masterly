"use client";

import { UserRound } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { LearnerProfile } from "@/features/learning/api";

/**
 * What the tutor knows about the learner for this path. Read only: a correction
 * goes through the tutor, who may then have to reshape the outline too.
 */
export function ProfileCard({ profile }: { profile: LearnerProfile | null }) {
  const { t } = useTranslation();
  const teaching = [
    profile?.preferences?.trim(),
    profile?.teaching_strategy === "teach_first" ? t("Teach before checking") : "",
  ]
    .filter(Boolean)
    .join(" · ");
  const rows: [string, string][] = profile
    ? (
        [
          [t("Already knows"), profile.prior_knowledge],
          [t("Wants to reach"), profile.target_level],
          [t("Time available"), profile.time_budget],
          [t("How to teach it"), teaching],
          [t("Other"), profile.notes],
        ] as [string, string][]
      ).filter(([, value]) => value?.trim())
    : [];
  return (
    <section className="flex shrink-0 flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)]">
      <div className="flex items-center gap-2 border-b border-[var(--border)] bg-[var(--secondary)] px-4 py-2.5">
        <UserRound size={14} className="text-[var(--muted-foreground)]" />
        <h2 className="text-[12px] font-semibold text-[var(--foreground)]">{t("About you")}</h2>
      </div>
      {rows.length === 0 ? (
        <p className="px-4 py-3.5 text-[12px] leading-5 text-[var(--muted-foreground)]">
          {t("The tutor has not asked about you yet. It will before it designs the outline.")}
        </p>
      ) : (
        <dl className="divide-y divide-[var(--border)]">
          {rows.map(([label, value]) => (
            <div key={label} className="px-4 py-2.5">
              <dt className="text-[11px] text-[var(--muted-foreground)]">{label}</dt>
              <dd className="mt-0.5 text-[12px] leading-5 text-[var(--foreground)]">{value}</dd>
            </div>
          ))}
          <p className="px-4 py-2.5 text-[11px] leading-4 text-[var(--muted-foreground)]">
            {t("Tell the tutor in a conversation if any of this has changed.")}
          </p>
        </dl>
      )}
    </section>
  );
}
