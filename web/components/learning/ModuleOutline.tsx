"use client";

import { useTranslation } from "react-i18next";

import type { MapPoint, PathMap } from "@/features/learning/api";

const TYPE_LABEL: Record<MapPoint["type"], string> = {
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

/**
 * The outline: modules in order with what each is for, and their knowledge
 * points with their state. `compact` is the rail beside a conversation.
 */
export function ModuleOutline({
  map,
  nextId,
  compact = false,
}: {
  map: PathMap;
  nextId?: string;
  compact?: boolean;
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
            {module.knowledge_points.map((point) => (
              <li key={point.id} className="flex items-center gap-2">
                <PointMark point={point} next={point.id === nextId} />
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
                {!compact && (
                  <span className="shrink-0 rounded-full bg-[var(--muted)] px-2 py-0.5 text-[10.5px] text-[var(--muted-foreground)]">
                    {t(TYPE_LABEL[point.type])}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ol>
  );
}
