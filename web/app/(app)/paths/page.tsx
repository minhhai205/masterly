"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Compass, Loader2, Plus, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";

import { CreatePathDialog } from "@/components/learning/CreatePathDialog";
import { PathCard } from "@/components/learning/PathCard";
import { listPaths, PATHS_CHANGED, reviewRoute, type LearningPath } from "@/features/learning/api";

/** Every learning path of the account, and the way to start a new one. */
export default function PathsPage() {
  const { t } = useTranslation();
  const [paths, setPaths] = useState<LearningPath[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    try {
      setPaths(await listPaths());
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    // Loading on mount; the state is set when it returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
    const onChange = () => void load();
    window.addEventListener(PATHS_CHANGED, onChange);
    return () => window.removeEventListener(PATHS_CHANGED, onChange);
  }, [load]);

  const dueCount = (paths ?? []).reduce((count, path) => count + path.map.due_reviews, 0);
  const duePaths = (paths ?? []).filter((path) => path.map.due_reviews > 0);

  const newButton = (label: string) => (
    <button
      type="button"
      onClick={() => setCreating(true)}
      className="inline-flex h-9 shrink-0 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] transition hover:opacity-90"
    >
      <Plus size={16} />
      {label}
    </button>
  );

  return (
    <main className="h-full overflow-y-auto">
      <div className="mx-auto w-full max-w-5xl px-4 py-8 sm:px-7">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">{t("Learning paths")}</h1>
            <p className="mt-1 text-sm text-[var(--muted-foreground)]">
              {t("Design an outline with the tutor, then work through it point by point.")}
            </p>
          </div>
          {newButton(t("New learning path"))}
        </header>

        {dueCount > 0 && (
          <section className="mt-8 flex flex-col gap-3 rounded-lg border border-[var(--border)] bg-[var(--muted-foreground)]/[0.07] px-4 py-3.5 text-sm sm:flex-row sm:items-center">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--muted-foreground)]/15 text-[var(--muted-foreground)]">
              <Sparkles size={16} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="font-medium">
                {t("{{reviews}} reviews are due across {{count}} paths", {
                  reviews: dueCount,
                  count: duePaths.length,
                })}
              </div>
              <div className="mt-0.5 text-xs text-[var(--muted-foreground)]">
                {t("A short review keeps what you mastered without losing your place.")}
              </div>
            </div>
            {/* Straight into a review: landing on the path's page would make the
                learner find the door twice. */}
            <Link
              href={reviewRoute(duePaths[0].id)}
              prefetch={false}
              className="inline-flex h-9 min-w-0 shrink-0 items-center justify-center gap-1.5 rounded-xl bg-[var(--primary)] px-3.5 text-xs font-semibold text-[var(--primary-foreground)] transition hover:opacity-90"
            >
              <span className="truncate">
                {t("Start review")}: {duePaths[0].name}
              </span>
              <ArrowRight size={14} className="shrink-0" />
            </Link>
          </section>
        )}

        {failed && (
          <button
            type="button"
            onClick={() => void load()}
            className="mt-8 text-sm text-[var(--muted-foreground)] underline underline-offset-4"
          >
            {t("Could not load the learning paths. Try again")}
          </button>
        )}
        {paths === null && !failed ? (
          <div className="mt-16 flex justify-center text-[var(--muted-foreground)]">
            <Loader2 size={20} className="animate-spin" />
          </div>
        ) : paths?.length === 0 ? (
          <section className="mt-12 flex flex-col items-center rounded-xl border border-dashed border-[var(--border)] px-6 py-14 text-center">
            <Compass size={28} className="text-[var(--muted-foreground)]" />
            <h2 className="mt-4 text-lg font-semibold">{t("No learning paths yet")}</h2>
            <p className="mt-1 max-w-md text-sm leading-6 text-[var(--muted-foreground)]">
              {t(
                "Tell the tutor what you want to learn. It asks what you already know and how much time you have, then designs the first outline with you.",
              )}
            </p>
            <div className="mt-5">{newButton(t("Start the first path"))}</div>
          </section>
        ) : (
          <section
            aria-label={t("Learning paths")}
            className="mt-8 grid gap-5 md:grid-cols-2 xl:grid-cols-3"
          >
            {paths?.map((path) => <PathCard key={path.id} path={path} />)}
          </section>
        )}
      </div>
      {creating && <CreatePathDialog onClose={() => setCreating(false)} />}
    </main>
  );
}
