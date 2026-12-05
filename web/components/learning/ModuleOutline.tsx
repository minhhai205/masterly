"use client";

import { ChevronRight } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { MapPoint, PathMap } from "@/features/learning/api";

import { PointDetail } from "./PointDetail";

export const TYPE_LABEL: Record<MapPoint["type"], string> = {
  memory: "Memory",
  procedure: "Procedure",
  concept: "Concept",
  design: "Design",
};

/** Filled = mastered, ring = next, outlined = being learned, hollow = new. */
function PointMark({ point, next }: { point: MapPoint; next: boolean }) {
  if (point.status === "mastered") {
    return <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--primary)]" />;
  }
  if (next) {
    return (
      <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--background)] ring-2 ring-[var(--primary)]" />
    );
  }
  return (
    <span
      className={`h-2 w-2 shrink-0 rounded-full border ${
        point.status === "learning"
          ? "border-[var(--primary)]/70"
          : "border-[var(--muted-foreground)]/40"
      }`}
    />
  );
}

/** What opening a point needs: whose it is, which is open, and the path's revision. */
export interface PointSelection {
  pathId: string;
  revision: number;
  selectedId: string | null;
  onSelect: (pointId: string | null) => void;
}

export const pointAnchor = (pointId: string) => `outline-point-${pointId}`;

/**
 * The outline: modules in order with what each is for, and their knowledge
 * points with their state. `compact` is the rail beside a conversation. With
 * *selection*, a point opens its detail right below it.
 */
export function ModuleOutline({
  map,
  nextId,
  compact = false,
  selection,
}: {
  map: PathMap;
  nextId?: string;
  compact?: boolean;
  selection?: PointSelection;
}) {
  const { t } = useTranslation();
  return (
    <ol className={compact ? "space-y-4" : "space-y-3"}>
      {map.modules.map((module, index) => (
        <li
          key={module.id}
          className={
            compact
              ? ""
              : "rounded-xl border border-[var(--border)] bg-[var(--card)] px-4 py-3.5"
          }
        >
          <div className="flex items-baseline justify-between gap-3">
            <h3
              className={`min-w-0 font-semibold text-[var(--foreground)] ${
                compact ? "text-[12.5px]" : "text-sm"
              }`}
            >
              <span className="mr-1.5 tabular-nums text-[var(--muted-foreground)]">{index + 1}.</span>
              {module.name}
            </h3>
            <span className="shrink-0 text-[11px] tabular-nums text-[var(--muted-foreground)]">
              {module.mastered}/{module.total}
            </span>
          </div>
          {module.objective && !compact && (
            <p className="mt-1 text-[13px] leading-5 text-[var(--muted-foreground)]">
              {module.objective}
            </p>
          )}
          <ul
            className={`border-l border-[var(--border)] ${compact ? "mt-1.5 ml-1 space-y-1 pl-3" : "mt-2.5 ml-1 space-y-1.5 pl-3.5"}`}
          >
            {module.knowledge_points.map((point) => {
              const name = (
                <span
                  className={`min-w-0 flex-1 truncate ${compact ? "text-[12px]" : "text-[13px]"} ${
                    point.status === "mastered"
                      ? "text-[var(--muted-foreground)]"
                      : "text-[var(--foreground)]"
                  }`}
                  title={point.name}
                >
                  {point.name}
                </span>
              );
              const type = !compact && (
                <span className="shrink-0 rounded-full bg-[var(--muted)] px-2 py-0.5 text-[10.5px] text-[var(--muted-foreground)]">
                  {t(TYPE_LABEL[point.type])}
                </span>
              );
              if (!selection) {
                return (
                  <li key={point.id} className="flex items-center gap-2">
                    <PointMark point={point} next={point.id === nextId} />
                    {name}
                    {type}
                  </li>
                );
              }
              const open = selection.selectedId === point.id;
              return (
                <li key={point.id} id={pointAnchor(point.id)} className="scroll-mt-6">
                  <button
                    type="button"
                    onClick={() => selection.onSelect(open ? null : point.id)}
                    aria-expanded={open}
                    className="-mx-1.5 flex w-[calc(100%+0.75rem)] items-center gap-2 rounded-md px-1.5 py-0.5 text-left transition hover:bg-[var(--muted)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]/40"
                  >
                    <PointMark point={point} next={point.id === nextId} />
                    {name}
                    {type}
                    <ChevronRight
                      size={13}
                      className={`shrink-0 text-[var(--muted-foreground)] transition-transform ${open ? "rotate-90" : ""}`}
                      aria-hidden="true"
                    />
                  </button>
                  {open && (
                    <PointDetail
                      pathId={selection.pathId}
                      pointId={point.id}
                      revision={selection.revision}
                    />
                  )}
                </li>
              );
            })}
          </ul>
        </li>
      ))}
    </ol>
  );
}
