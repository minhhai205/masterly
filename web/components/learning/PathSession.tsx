"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ChevronsLeft,
  ChevronsRight,
  PencilRuler,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { ChatView } from "@/components/chat/ChatView";
import { newOnPath } from "@/features/chat/ChatProvider";
import {
  announcePathsChanged,
  pathRoute,
  sessionRoute,
} from "@/features/learning/api";
import { Emblem } from "./emblems";
import { ModuleOutline } from "./ModuleOutline";
import { usePath } from "./usePath";

/** Whether the outline beside a path's conversations is open, for every path. */
const OUTLINE_OPEN_KEY = "masterly.path-outline-open";

/**
 * A conversation on a learning path: the outline on the left, kept current
 * after every answer, and the tutor beside it. On a narrow screen the outline
 * gives its room to the conversation; the path's page shows it there.
 */
export function PathSession({
  pathId,
  sessionId,
  start = false,
}: {
  pathId: string;
  sessionId?: string;
  /** A new conversation that opens by asking for the outline. */
  start?: boolean;
}) {
  const { t } = useTranslation();
  const { path, state } = usePath(pathId);
  const routeFor = useCallback(
    (id: string) => sessionRoute(pathId, id),
    [pathId],
  );
  const [outlineOpen, setOutlineOpen] = useState(true);
  useEffect(() => {
    // Read once on mount: the server has no storage to render from.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOutlineOpen(window.localStorage.getItem(OUTLINE_OPEN_KEY) !== "0");
  }, []);
  const toggleOutline = () =>
    setOutlineOpen((open) => {
      window.localStorage.setItem(OUTLINE_OPEN_KEY, open ? "0" : "1");
      return !open;
    });

  if (state === "not_found") {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
        <p className="text-sm text-[var(--muted-foreground)]">
          {t("This learning path no longer exists.")}
        </p>
        <Link href="/paths" className="text-sm underline underline-offset-4">
          {t("All learning paths")}
        </Link>
      </div>
    );
  }

  const counts = path?.map.counts;
  return (
    <div className="flex h-full flex-col">
      <header className="flex h-12 shrink-0 items-center gap-3 border-b border-[var(--border)] px-4">
        <Link
          href={pathRoute(pathId)}
          prefetch={false}
          aria-label={t("Back to the learning path")}
          className="rounded-md p-1.5 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
        >
          <ArrowLeft size={16} />
        </Link>
        <Emblem
          value={path?.emoji ?? ""}
          size={16}
          className="shrink-0 text-[var(--primary)]"
        />
        <span className="min-w-0 truncate text-sm font-medium">
          {path?.name ?? ""}
        </span>
        <span className="ml-auto flex shrink-0 items-center gap-1.5 rounded-full bg-[var(--muted)] px-2.5 py-1 text-[11px] text-[var(--muted-foreground)]">
          <PencilRuler size={12} />
          {t("Designing the outline")}
        </span>
      </header>
      <div className="flex min-h-0 flex-1">
        <aside
          aria-label={t("Outline")}
          className={`hidden shrink-0 overflow-y-auto border-r border-[var(--border)] transition-[width] duration-200 xl:block ${
            outlineOpen ? "w-[272px] px-5 py-5" : "w-9"
          }`}
        >
          {outlineOpen ? (
            <>
              <div className="mb-3 flex items-center justify-between gap-2">
                <h2 className="text-[12px] font-semibold">{t("Outline")}</h2>
                <div className="flex items-center gap-2">
                  {counts && counts.total > 0 && (
                    <span className="text-[11px] tabular-nums text-[var(--muted-foreground)]">
                      {t("{{mastered}}/{{total}} knowledge points", {
                        mastered: counts.mastered,
                        total: counts.total,
                      })}
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={toggleOutline}
                    aria-label={t("Hide outline")}
                    title={t("Hide outline")}
                    className="flex h-5 w-5 items-center justify-center rounded text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
                  >
                    <ChevronsLeft size={14} />
                  </button>
                </div>
              </div>
              {path && counts && counts.total > 0 ? (
                <>
                  <p className="mb-3 text-[11.5px] leading-4 text-[var(--muted-foreground)]">
                    {t("The outline is saved as soon as the tutor designs it.")}
                  </p>
                  <ModuleOutline
                    map={path.map}
                    nextId={path.next.knowledge_point_id}
                    compact
                  />
                </>
              ) : (
                <p className="text-[12px] leading-5 text-[var(--muted-foreground)]">
                  {t(
                    "No outline yet. It appears here once the tutor designs it with you.",
                  )}
                </p>
              )}
            </>
          ) : (
            <button
              type="button"
              onClick={toggleOutline}
              aria-label={t("Show outline")}
              className="flex h-full w-full flex-col items-center gap-2.5 pt-4 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]/50 hover:text-[var(--foreground)]"
            >
              <ChevronsRight size={16} />
              <span
                className="text-[10px] font-medium uppercase tracking-[0.16em]"
                style={{ writingMode: "vertical-rl" }}
              >
                {t("Outline")}
              </span>
            </button>
          )}
        </aside>
        <div className="min-w-0 flex-1">
          <ChatView
            sessionId={sessionId}
            newKey={newOnPath(pathId)}
            routeFor={routeFor}
            opening={
              start
                ? t(
                    "Use the materials I chose and design the outline for this goal with me.",
                  )
                : undefined
            }
            empty={
              <div className="mb-6 text-center">
                <h1 className="font-serif text-2xl font-semibold tracking-tight">
                  {t("Design the outline with the tutor")}
                </h1>
                <p className="mt-2 text-sm text-[var(--muted-foreground)]">
                  {path?.goal}
                </p>
              </div>
            }
            onAnswered={announcePathsChanged}
          />
        </div>
      </div>
    </div>
  );
}
