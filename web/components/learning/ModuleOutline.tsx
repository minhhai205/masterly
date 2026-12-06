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

/** A 7px dot on the rail: filled = mastered, ring = next, outlined = being learned, hollow = new. */
function PointMark({ point, next }: { point: MapPoint; next: boolean }) {
  if (point.status === "mastered") {
    return <span className="h-[7px] w-[7px] rounded-full bg-[var(--primary)]" />;
  }
  if (next) {
    return <span className="h-[7px] w-[7px] rounded-full bg-[var(--background)] ring-2 ring-[var(--primary)]" />;
  }
  return (
    <span
      className={`h-[7px] w-[7px] rounded-full border ${
        point.status === "learning"
          ? "border-[var(--primary)]/60"
          : "border-[var(--muted-foreground)]/35"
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

/**
 * The outline as the rail beside a conversation: modules and their points with
 * their state, every name in full. One hairline per module ties its points
 * together; the point being worked on is tinted.
 */
export function ModuleOutline({ map, nextId }: { map: PathMap; nextId?: string }) {
  return (
    <div className="space-y-6">
      {map.modules.map((module, index) => (
        <section key={module.id}>
          <div className="flex items-baseline gap-2">
            <span className="w-[18px] shrink-0 text-[10.5px] font-medium tabular-nums text-[var(--muted-foreground)]/45">
              {String(index + 1).padStart(2, "0")}
            </span>
            <h3 className="min-w-0 text-[12.5px] font-semibold leading-5 text-[var(--foreground)]">
              {module.name}
            </h3>
          </div>
          <ul className="relative mt-1.5 before:absolute before:bottom-[14px] before:left-[21px] before:top-[14px] before:w-px before:bg-[var(--border)]">
            {module.knowledge_points.map((point) => {
              const next = point.id === nextId;
              return (
                <li key={point.id} className="relative">
                  <div
                    className={`flex items-start gap-2 rounded-md py-[5px] pl-[18px] pr-2 ${
                      next ? "bg-[color-mix(in_srgb,var(--primary)_7%,transparent)]" : ""
                    }`}
                  >
                    <span className="relative z-[1] flex h-[18px] w-[7px] shrink-0 items-center justify-center">
                      <PointMark point={point} next={next} />
                    </span>
                    <span
                      className={`min-w-0 break-words text-[12px] leading-[18px] ${
                        next
                          ? "font-medium text-[var(--foreground)]"
                          : point.status === "mastered"
                            ? "text-[var(--muted-foreground)]/75"
                            : "text-[var(--muted-foreground)]"
                      }`}
                    >
                      {point.name}
                    </span>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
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
