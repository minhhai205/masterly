"use client";

import { useState } from "react";
import { Loader2, Pin, TriangleAlert, X, type LucideIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

/** One thing chosen for the question: a file, or a knowledge base. */
export interface SelectedResource {
  key: string;
  icon: LucideIcon;
  /** What kind of resource it is, already translated. */
  kind: string;
  label: string;
  /** A thumbnail for an image, in place of the icon. */
  thumbnailUrl?: string;
  /** Kept for the next questions too, not only this one. */
  everyTurn: boolean;
  /** Still being uploaded. */
  busy?: boolean;
  /** Why it could not be attached. */
  problem?: string;
  onRemove: () => void;
}

/** The chips above the composer's input: everything the question goes with. */
export function SelectedResources({ items }: { items: SelectedResource[] }) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  if (!items.length) return null;
  const visible = expanded ? items : items.slice(0, 4);
  return (
    <div className="px-3 pt-2.5 pb-1" aria-label={t("Selected resources")}>
      <div className="flex flex-wrap gap-1.5">
        {visible.map((item) => (
          <div
            key={item.key}
            role={item.problem ? "alert" : undefined}
            className={`inline-flex max-w-[240px] items-center gap-1 rounded-lg border bg-[var(--muted)]/35 px-2 py-1 text-[11px] ${
              item.problem
                ? "border-[color-mix(in_srgb,var(--destructive)_45%,var(--border))]"
                : "border-[var(--border)]"
            }`}
          >
            <span
              aria-label={`${item.kind} · ${item.label}`}
              title={item.problem}
              className="flex min-w-0 items-center gap-1.5"
            >
              {item.busy ? (
                <Loader2 size={12} className="shrink-0 animate-spin text-[var(--muted-foreground)]" />
              ) : item.problem ? (
                <TriangleAlert size={12} className="shrink-0 text-[var(--destructive)]" />
              ) : item.thumbnailUrl ? (
                // eslint-disable-next-line @next/next/no-img-element -- private, served by the API
                <img src={item.thumbnailUrl} alt="" className="h-4 w-4 rounded object-cover" />
              ) : (
                <item.icon size={12} className="shrink-0 text-[var(--primary)]" />
              )}
              <span className="truncate">
                {item.label}
                {item.problem && <span className="text-[var(--destructive)]"> · {item.problem}</span>}
              </span>
            </span>
            {!item.problem && (
              <span
                role="img"
                title={t(item.everyTurn ? "Every turn" : "This turn only")}
                aria-label={t(item.everyTurn ? "Every turn" : "This turn only")}
                className="shrink-0 text-[var(--muted-foreground)]"
              >
                {item.everyTurn ? (
                  <Pin size={11} aria-hidden="true" />
                ) : (
                  <span className="text-[10px]">{t("This turn only")}</span>
                )}
              </span>
            )}
            <button
              type="button"
              aria-label={t("Remove {{name}}", { name: item.label })}
              title={t("Remove {{name}}", { name: item.label })}
              onClick={item.onRemove}
              className="rounded p-0.5 text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
            >
              <X size={12} />
            </button>
          </div>
        ))}
        {items.length > 4 && (
          <button
            type="button"
            onClick={() => setExpanded(!expanded)}
            className="rounded-lg px-2 text-[11px] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
          >
            {expanded ? t("Collapse") : `+${items.length - 4}`}
          </button>
        )}
      </div>
    </div>
  );
}
