"use client";

import { Check, ChevronRight, Circle, CircleDot } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { MapPoint, PathMap } from "@/features/learning/api";

import { PointDetail } from "./PointDetail";

export const TYPE_LABEL: Record<MapPoint["type"], string> = {
  memory: "Memory",
  procedure: "Procedure",
  concept: "Concept",
  design: "Design",
};

const STATUS_LABEL: Record<MapPoint["status"], string> = {
  mastered: "Mastered",
  learning: "In progress",
  new: "Not started",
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

/** Fill, ring, outline: the state reads without relying on hue. */
function StatusMark({ point }: { point: MapPoint }) {
  const base = "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border";
  if (point.status === "mastered") {
    return (
      <span className={`${base} border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]`}>
        <Check size={14} />
      </span>
    );
  }
  if (point.status === "learning") {
    return (
      <span className={`${base} border-[var(--primary)] bg-[var(--card)] text-[var(--primary)]`}>
        <CircleDot size={14} />
      </span>
    );
  }
  return (
    <span className={`${base} border-[var(--border)] bg-[var(--card)] text-[var(--muted-foreground)]`}>
      <Circle size={12} />
    </span>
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

/** The outline as the rail beside a conversation: modules and their points with their state. */
export function ModuleOutline({ map, nextId }: { map: PathMap; nextId?: string }) {
  return (
    <ol className="space-y-4">
      {map.modules.map((module, index) => (
        <li key={module.id}>
          <div className="flex items-baseline justify-between gap-3">
            <h3 className="min-w-0 text-[12.5px] font-semibold text-[var(--foreground)]">
              <span className="mr-1.5 tabular-nums text-[var(--muted-foreground)]">{index + 1}.</span>
              {module.name}
            </h3>
            <span className="shrink-0 text-[11px] tabular-nums text-[var(--muted-foreground)]">
              {module.mastered}/{module.total}
            </span>
          </div>
          <ul className="mt-1.5 ml-1 space-y-1 border-l border-[var(--border)] pl-3">
            {module.knowledge_points.map((point) => (
              <li key={point.id} className="flex items-center gap-2">
                <PointMark point={point} next={point.id === nextId} />
                <span
                  className={`min-w-0 flex-1 truncate text-[12px] ${
                    point.status === "mastered"
                      ? "text-[var(--muted-foreground)]"
                      : "text-[var(--foreground)]"
                  }`}
                  title={point.name}
                >
                  {point.name}
                </span>
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ol>
  );
}

/**
 * The outline on the path's page: a card per module with what it is for, a row
 * per knowledge point with its state. A row opens the point's detail below it.
 */
export function PathOutline({
  map,
  pathName,
  nextId,
  selection,
}: {
  map: PathMap;
  pathName: string;
  nextId?: string;
  selection: PointSelection;
}) {
  const { t } = useTranslation();
  return (
    <section id="path-outline-start" aria-label={t("Path outline")} className="space-y-3">
      {map.modules.map((module, index) => (
        <div
          key={module.id}
          className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--card)]"
        >
          <header className="bg-[var(--secondary)] px-4 py-2.5">
            <div className="flex items-baseline gap-2.5">
              <span className="text-[11px] font-semibold tabular-nums text-[var(--muted-foreground)]">
                {t("Module {{n}}", { n: index + 1 })}
              </span>
              {module.name.trim() !== pathName.trim() && (
                <h2 className="min-w-0 flex-1 truncate text-[13px] font-semibold">{module.name}</h2>
              )}
              <span className="ml-auto shrink-0 text-[11px] tabular-nums text-[var(--muted-foreground)]">
                {module.mastered}/{module.total}
              </span>
            </div>
            {module.objective.trim() && (
              <p className="mt-1 text-[12px] leading-5 text-[var(--muted-foreground)]">
                {module.objective}
              </p>
            )}
          </header>
          <ul>
            {module.knowledge_points.map((point) => {
              const selected = point.id === selection.selectedId;
              return (
                <li key={point.id} id={pointAnchor(point.id)} className="scroll-mt-6">
                  <button
                    type="button"
                    onClick={() => selection.onSelect(selected ? null : point.id)}
                    aria-expanded={selected}
                    className={`flex w-full items-center gap-3 px-4 py-2.5 text-left transition ${
                      selected ? "bg-[var(--muted)]" : "hover:bg-[var(--muted)]/60"
                    }`}
                  >
                    <StatusMark point={point} />
                    <span
                      className={`min-w-0 flex-1 truncate text-[13px] ${
                        point.status === "new"
                          ? "text-[var(--muted-foreground)]"
                          : "text-[var(--foreground)]"
                      }`}
                    >
                      {point.name}
                    </span>
                    {point.id === nextId && (
                      <span className="shrink-0 rounded-full bg-[var(--primary)]/10 px-2 py-0.5 text-[10px] font-semibold text-[var(--primary)]">
                        {t("Next")}
                      </span>
                    )}
                    <span className="hidden shrink-0 text-[11px] text-[var(--muted-foreground)] sm:inline">
                      {t(STATUS_LABEL[point.status])}
                    </span>
                    <ChevronRight
                      size={14}
                      className={`shrink-0 text-[var(--muted-foreground)] transition ${selected ? "rotate-90" : ""}`}
                    />
                  </button>
                  {selected && (
                    <aside className="border-t border-[var(--border)] bg-[var(--secondary)]/60 py-4 pl-[52px] pr-4">
                      <div className="flex items-start justify-between gap-4">
                        <span className="text-[11px] text-[var(--muted-foreground)]">
                          {t(TYPE_LABEL[point.type])}
                        </span>
                        <button
                          type="button"
                          onClick={() => selection.onSelect(null)}
                          className="rounded-lg px-2 py-1 text-[11px] text-[var(--muted-foreground)] hover:bg-[var(--accent)]"
                        >
                          {t("Collapse")}
                        </button>
                      </div>
                      <PointDetail
                        pathId={selection.pathId}
                        pointId={point.id}
                        revision={selection.revision}
                      />
                    </aside>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </section>
  );
}
