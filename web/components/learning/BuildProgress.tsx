"use client";

import { Check, Loader2, Square } from "lucide-react";
import { useTranslation } from "react-i18next";

import { BUILD_STAGES, type PathDetail } from "@/features/learning/api";
import { usePathText } from "./path-text";

/** Building as it goes: the stages, the one under way and how far it is. */
export function BuildProgress({
  path,
  onStop,
  stopping,
}: {
  path: PathDetail;
  onStop: () => void;
  stopping: boolean;
}) {
  const { t } = useTranslation();
  const text = usePathText();
  const fromWeb = path.stage === "searching" || path.documents.some((document) => document.source_url);
  const stages = BUILD_STAGES.filter((stage) =>
    stage === "searching"
      ? fromWeb
      : stage === "documents" || stage === "merging"
        ? path.documents.length > 0 || path.stage === "searching"
        : true,
  );
  const now = path.stage ? stages.indexOf(path.stage) : -1;
  return (
    <section
      aria-live="polite"
      className="mx-auto mt-8 w-full max-w-xl rounded-xl border border-[var(--border)] bg-[var(--card)] p-6"
    >
      <h2 className="text-base font-semibold">{t("Building the path")}</h2>
      <p className="mt-1 text-[13px] leading-6 text-[var(--muted-foreground)]">
        {t("Long documents take several minutes. You can leave this page: building goes on.")}
      </p>
      <ol className="mt-5 space-y-3">
        {stages.map((stage, index) => {
          const done = index < now;
          const active = index === now;
          return (
            <li key={stage} className="flex items-center gap-3 text-[13px]">
              <span
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full ${
                  done
                    ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
                    : active
                      ? "bg-[var(--primary)]/10 text-[var(--primary)]"
                      : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                }`}
              >
                {done ? (
                  <Check size={13} />
                ) : active ? (
                  <Loader2 size={13} className="animate-spin" />
                ) : (
                  <span className="text-[11px] tabular-nums">{index + 1}</span>
                )}
              </span>
              <span className={`min-w-0 flex-1 ${active ? "font-medium" : done ? "" : "text-[var(--muted-foreground)]"}`}>
                {text.stage(stage)}
              </span>
              {active && path.progress > 0 && (
                <span className="flex items-center gap-2">
                  <span className="h-1 w-24 overflow-hidden rounded-full bg-[var(--muted)]">
                    <span
                      className="block h-full rounded-full bg-[var(--primary)] transition-[width] duration-500"
                      style={{ width: `${path.progress}%` }}
                    />
                  </span>
                  <span className="w-9 text-right text-[12px] tabular-nums text-[var(--muted-foreground)]">
                    {path.progress}%
                  </span>
                </span>
              )}
            </li>
          );
        })}
      </ol>
      <div className="mt-6 flex justify-end">
        <button
          type="button"
          onClick={onStop}
          disabled={stopping}
          className="inline-flex h-9 items-center gap-2 rounded-lg border border-[var(--border)] px-3 text-[13px] text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-50"
        >
          <Square size={12} />
          {t("Stop building")}
        </button>
      </div>
    </section>
  );
}
