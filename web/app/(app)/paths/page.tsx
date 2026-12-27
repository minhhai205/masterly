"use client";

import { useCallback, useEffect, useState } from "react";
import { Compass, Plus } from "lucide-react";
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
import { listPaths, PATHS_CHANGED, type LearningPath } from "@/features/learning/api";

/** How often the page asks again while a path is being built. */
const POLL_MS = 3000;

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

  const building = Boolean(paths?.some((path) => path.stage));
  useEffect(() => {
    if (!building) return;
    const timer = window.setTimeout(() => void load(), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [building, paths, load]);

  return (
    <LearningShell
      className="mastery-shell"
      title={t("Learning paths")}
      subtitle={t("Each path follows your documents and puts first what has to be known first.")}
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
            "Say what you want to learn and add your documents. The system finds the concepts in them, orders them and divides them into parts for you to review.",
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
