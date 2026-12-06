"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Compass, Plus, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";

import { CreatePathDialog } from "@/components/learning/CreatePathDialog";
import {
  LearningEmptyState,
  LearningErrorState,
  LearningShell,
  LearningSkeleton,
} from "@/components/learning/LearningShell";
import { PathCard } from "@/components/learning/PathCard";
import "@/components/learning/mastery-theme.css";
import { continueRoute, listPaths, PATHS_CHANGED, type LearningPath } from "@/features/learning/api";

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

  return (
    <LearningShell
      className="mastery-shell"
      title={t("Learning paths")}
      subtitle={t("Design an outline with the tutor, then work through it point by point.")}
      action={
        <button
          type="button"
          onClick={() => setCreating(true)}
          className="inline-flex h-9 shrink-0 items-center justify-center gap-2 rounded-xl bg-[var(--primary)] px-5 text-sm font-medium text-[var(--primary-foreground)] transition hover:opacity-90 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)] focus-visible:ring-offset-2"
        >
          <Plus size={16} />
          {t("New learning path")}
        </button>
      }
    >
      {dueCount > 0 && (
        <section className="mt-8 flex flex-col gap-3 rounded-lg border border-[var(--border)] bg-[var(--muted-foreground)]/[0.07] px-4 py-3.5 text-sm text-[var(--foreground)] sm:flex-row sm:items-center">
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
          {/* Straight into reviewing in the path's conversation: landing on the
              path's page would make the learner find the door twice. */}
          <Link
            href={continueRoute(duePaths[0].id, "review")}
            prefetch={false}
            className="inline-flex h-9 min-w-0 shrink-0 items-center justify-center gap-1.5 rounded-xl bg-[var(--primary)] px-3.5 text-xs font-semibold text-[var(--primary-foreground)] transition hover:opacity-90 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--primary)] focus-visible:ring-offset-2"
          >
            <span className="truncate">
              {t("Start review")}: {duePaths[0].name}
            </span>
            <ArrowRight size={14} className="shrink-0" />
          </Link>
        </section>
      )}

      {failed && (
        <LearningErrorState
          message={t("Could not load the learning paths.")}
          onRetry={() => void load()}
        />
      )}
      {paths === null ? (
        !failed && <LearningSkeleton count={6} />
      ) : paths.length > 0 ? (
        <section aria-label={t("Learning paths")} className="mt-9 grid gap-6 md:grid-cols-2 xl:grid-cols-3">
          {paths.map((path) => (
            <PathCard key={path.id} path={path} />
          ))}
        </section>
      ) : (
        <LearningEmptyState
          icon={<Compass size={28} />}
          title={t("No learning paths yet")}
          description={t(
            "Tell the tutor what you want to learn. It asks what you already know and how much time you have, then designs the first outline with you.",
          )}
          action={
            <button
              type="button"
              onClick={() => setCreating(true)}
              className="inline-flex h-9 items-center gap-2 rounded-lg bg-[var(--primary)] px-4 text-sm text-[var(--primary-foreground)]"
            >
              <Plus size={14} />
              {t("Start the first path")}
            </button>
          }
        />
      )}
      {creating && <CreatePathDialog onClose={() => setCreating(false)} />}
    </LearningShell>
  );
}
