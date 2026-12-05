"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Library,
  LayoutGrid,
  List,
  ListTree,
  Loader2,
  PencilRuler,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import Modal from "@/components/common/Modal";
import {
  announcePathsChanged,
  deletePath,
  newSessionRoute,
  PathBusy,
  renamePath,
  resetPath,
  reviewRoute,
  sessionRoute,
  setRecallTarget,
} from "@/features/learning/api";
import { baseRoute } from "@/features/knowledge/api";
import { EditOutlineDialog } from "./EditOutlineDialog";
import { Emblem } from "./emblems";
import { ModuleOutline, pointAnchor, type PointSelection } from "./ModuleOutline";
import { PathBoard } from "./PathBoard";
import { PathTitle } from "./PathTitle";
import { ProfileCard } from "./ProfileCard";
import { ReviewPlan } from "./ReviewPlan";
import { SessionList } from "./SessionList";
import { usePath, usePathSessions } from "./usePath";

/** Why the next step is what it is, by its kind. */
const NEXT_REASONS: Record<string, string> = {
  teach: "Learn this knowledge point first, then check that it is understood.",
  practice: "Keep practising until you clear the mastery gate reliably.",
  assess: "Explain it in your own words; that is what clears this point.",
  review: "It is due for review, before it starts to fade.",
  answer_pending: "Your tutor is waiting for your answer to a question.",
};

/** One learning path: where it stands, its outline, its conversations, its learner. */
export function PathPage({ pathId }: { pathId: string }) {
  const { t } = useTranslation();
  const router = useRouter();
  const { path, state, reload, setPath } = usePath(pathId);
  const sessions = usePathSessions(pathId);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteFailed, setDeleteFailed] = useState("");
  const [editing, setEditing] = useState(false);
  const [savingTarget, setSavingTarget] = useState(false);
  const [targetError, setTargetError] = useState("");
  const [selectedPoint, setSelectedPoint] = useState<string | null>(null);
  const [view, setView] = useState<"outline" | "board">("outline");
  const [resetting, setResetting] = useState<"idle" | "confirm" | "busy">("idle");
  const [resetError, setResetError] = useState("");

  if (state === "not_found" || state === "error") {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
        <p className="text-sm text-[var(--muted-foreground)]">
          {state === "not_found"
            ? t("This learning path no longer exists.")
            : t("The learning path could not be loaded.")}
        </p>
        {state === "error" ? (
          <button
            type="button"
            onClick={() => void reload()}
            className="text-sm underline underline-offset-4"
          >
            {t("Try again")}
          </button>
        ) : (
          <Link href="/paths" className="text-sm underline underline-offset-4">
            {t("All learning paths")}
          </Link>
        )}
      </div>
    );
  }
  if (!path) {
    return (
      <div className="flex h-full items-center justify-center text-[var(--muted-foreground)]">
        <Loader2 size={20} className="animate-spin" />
      </div>
    );
  }

  const { mastered, total } = path.map.counts;
  const progress = total ? Math.round((mastered / total) * 100) : 0;
  const noOutline = total === 0;
  const latest = sessions.sessions?.[0];
  const designHref = latest ? sessionRoute(pathId, latest.id) : `${newSessionRoute(pathId)}?start=1`;
  // The next step of learning: the conversation holding an open question; a
  // review that is due opens a review of it; else the latest conversation, else
  // a new one that opens to study.
  const continuation =
    path.next.action === "answer_pending" ? path.next.session_id || latest?.id : latest?.id;
  const learnHref =
    path.next.action === "review"
      ? reviewRoute(pathId)
      : continuation
        ? sessionRoute(pathId, continuation)
        : newSessionRoute(pathId, "study");
  const learnLabel =
    path.next.action === "answer_pending"
      ? t("Answer in the original conversation")
      : path.next.action === "review"
        ? t("Start this review")
        : path.next.action === "teach"
        ? t("Learn this knowledge point")
        : path.next.action === "complete"
          ? t("Keep exploring")
          : latest
            ? t("Continue learning")
            : t("Begin the first knowledge point");

  const changeTarget = async (value: number) => {
    setSavingTarget(true);
    setTargetError("");
    try {
      setPath(await setRecallTarget(pathId, value));
    } catch {
      setTargetError(t("Could not save review target. Try again."));
    } finally {
      setSavingTarget(false);
    }
  };

  const selection: PointSelection = {
    pathId,
    revision: path.revision,
    selectedId: selectedPoint,
    onSelect: setSelectedPoint,
  };

  const startOver = async () => {
    setResetting("busy");
    setResetError("");
    try {
      setPath(await resetPath(pathId));
      setSelectedPoint(null);
      announcePathsChanged();
      setResetting("idle");
    } catch (error) {
      setResetError(
        error instanceof PathBusy
          ? t("The tutor is answering in one of this path's conversations. Try again when it has finished.")
          : t("Could not start the path over. Try again."),
      );
      setResetting("confirm");
    }
  };

  const remove = async () => {
    setDeleting(true);
    try {
      await deletePath(pathId);
      announcePathsChanged();
      router.replace("/paths");
    } catch (error) {
      setDeleteFailed(
        error instanceof PathBusy
          ? t("The tutor is answering in one of this path's conversations. Try again when it has finished.")
          : t("Could not delete the learning path. Try again."),
      );
      setDeleting(false);
    }
  };
  // The goal is shown on its own above them.
  const materials = path.sources.filter((source) => source.kind !== "goal").slice(0, 5);

  return (
    <main className="h-full overflow-y-auto">
      <div className="mx-auto w-full max-w-[1120px] px-4 pb-12 pt-6 sm:px-7">
        <div className="flex items-center justify-between gap-3">
          <Link
            href="/paths"
            prefetch={false}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          >
            <ArrowLeft size={14} />
            {t("Learning paths")}
          </Link>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setEditing(true)}
              aria-label={t("Edit the outline")}
              title={t("Edit the outline")}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2.5 text-[12px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
            >
              <ListTree size={14} />
              <span className="hidden sm:inline">{t("Edit the outline")}</span>
            </button>
            {!noOutline && (
              <button
                type="button"
                onClick={() => {
                  setResetError("");
                  setResetting("confirm");
                }}
                aria-label={t("Start over")}
                title={t("Start over")}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2.5 text-[12px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              >
                <RotateCcw size={14} />
                <span className="hidden sm:inline">{t("Start over")}</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setDeleteFailed("");
                setConfirming(true);
              }}
              aria-label={t("Delete path")}
              title={t("Delete path")}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2.5 text-[12px] text-[var(--muted-foreground)] hover:text-[var(--destructive)]"
            >
              <Trash2 size={14} />
              <span className="hidden sm:inline">{t("Delete path")}</span>
            </button>
          </div>
        </div>

        <header className="mt-6 flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex min-w-0 items-start gap-3">
            <span className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[var(--primary)]/10 text-[var(--primary)]">
              <Emblem value={path.emoji} size={20} />
            </span>
            <div className="min-w-0">
              <PathTitle
                name={path.name}
                onRename={async (name) => {
                  setPath(await renamePath(pathId, name));
                  announcePathsChanged();
                }}
              />
              <p className="mt-1 max-w-3xl text-sm text-[var(--muted-foreground)]">{path.goal}</p>
              {materials.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {materials.map((source) => {
                    const chip =
                      "inline-flex min-w-0 max-w-[16rem] items-center gap-1.5 rounded-full bg-[var(--muted)] px-2.5 py-1 text-[11px] text-[var(--muted-foreground)]";
                    if (source.kind !== "knowledge_base")
                      return (
                        <span key={source.id} title={source.label} className={chip}>
                          <BookOpen size={12} className="shrink-0" />
                          <span className="truncate">{source.label}</span>
                        </span>
                      );
                    // A knowledge base is searched as it reads now: open it.
                    const document = source.metadata?.document_id;
                    const base = source.metadata?.knowledge_base;
                    return (
                      <Link
                        key={source.id}
                        href={`${baseRoute(source.source_id)}${document ? `?document=${document}` : ""}`}
                        prefetch={false}
                        title={document && base ? `${source.label} · ${base}` : source.label}
                        className={`${chip} hover:text-[var(--foreground)]`}
                      >
                        <Library size={12} className="shrink-0" />
                        <span className="truncate">{source.label}</span>
                      </Link>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-3">
            <span className="text-[13px] tabular-nums text-[var(--muted-foreground)]">
              {t("{{mastered}}/{{total}} knowledge points", { mastered, total })}
            </span>
            <div className="h-1 w-24 overflow-hidden rounded-full bg-[var(--muted)]">
              <div className="h-full rounded-full bg-[var(--primary)]" style={{ width: `${progress}%` }} />
            </div>
            <span className="text-[13px] font-medium tabular-nums">{progress}%</span>
          </div>
        </header>

        <section className="mt-6 flex flex-col gap-3 border-y border-[var(--border)] py-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 items-baseline gap-3">
            <span className="shrink-0 text-[12px] text-[var(--muted-foreground)]">{t("Next up")}</span>
            <div className="min-w-0">
              <div className="truncate text-[14px] font-medium">
                {noOutline
                  ? t("Design the outline")
                  : path.next.knowledge_point_name || t("Every point is mastered")}
              </div>
              <p className="mt-0.5 text-[12px] text-[var(--muted-foreground)]">
                {noOutline
                  ? t("This path has no outline yet. The tutor designs it with you in a conversation.")
                  : path.next.knowledge_point_name && NEXT_REASONS[path.next.action]
                    ? `${path.next.module_name} · ${t(NEXT_REASONS[path.next.action])}`
                    : t("You have mastered the whole outline.")}
              </p>
            </div>
          </div>
          <Link
            href={noOutline ? designHref : learnHref}
            prefetch={false}
            className="inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 text-[13px] font-medium text-[var(--primary-foreground)] transition hover:opacity-90"
          >
            {noOutline && <PencilRuler size={15} />}
            {noOutline ? t("Design the outline with the tutor") : learnLabel}
            <ArrowRight size={14} />
          </Link>
        </section>

        <div className="mt-6 grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
          {noOutline ? (
            <section className="flex min-h-64 flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border)] p-8 text-center">
              <PencilRuler size={32} className="text-[var(--muted-foreground)]" />
              <h2 className="mt-4 text-lg font-semibold">{t("No outline yet")}</h2>
              <p className="mt-2 max-w-md text-sm leading-6 text-[var(--muted-foreground)]">
                {t(
                  "In a conversation the tutor reads your materials, asks what you already know and how much time you have, then designs the outline with you.",
                )}
              </p>
            </section>
          ) : (
            <div className="flex min-w-0 flex-col gap-5">
              <section>
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h2 className="text-[12px] font-semibold">{t("Outline")}</h2>
                  <div className="flex items-center gap-0.5 rounded-lg bg-[var(--muted)] p-0.5">
                    {(
                      [
                        ["outline", List, t("Outline")],
                        ["board", LayoutGrid, t("Board")],
                      ] as const
                    ).map(([value, Icon, label]) => (
                      <button
                        key={value}
                        type="button"
                        onClick={() => setView(value)}
                        aria-pressed={view === value}
                        className={`flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium transition ${
                          view === value
                            ? "bg-[var(--background)] text-[var(--foreground)] shadow-sm"
                            : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                        }`}
                      >
                        <Icon size={14} />
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
                {view === "outline" ? (
                  <ModuleOutline
                    map={path.map}
                    nextId={path.next.knowledge_point_id}
                    selection={selection}
                  />
                ) : (
                  <PathBoard map={path.map} selection={selection} />
                )}
              </section>
              <ReviewPlan
                pathId={pathId}
                reviews={path.reviews}
                desiredRetention={path.review_settings.desired_retention}
                saving={savingTarget}
                error={targetError}
                onRetentionChange={(value) => void changeTarget(value)}
                onOpenPoint={(pointId) => {
                  setView("outline");
                  setSelectedPoint(pointId);
                  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
                  requestAnimationFrame(() =>
                    document
                      .getElementById(pointAnchor(pointId))
                      ?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" }),
                  );
                }}
              />
            </div>
          )}
          <div className="flex flex-col gap-5 lg:sticky lg:top-6">
            <ProfileCard profile={path.learner_profile} />
            <div className="max-h-[420px] min-h-0">
              <SessionList
                pathId={pathId}
                sessions={sessions.sessions}
                failed={sessions.failed}
                onRetry={() => void sessions.reload()}
                newMode={noOutline ? "outline" : "study"}
              />
            </div>
          </div>
        </div>
      </div>

      {editing && (
        <EditOutlineDialog
          path={path}
          onClose={() => setEditing(false)}
          onStale={() => void reload()}
          onSaved={(next) => {
            setPath(next);
            setEditing(false);
            announcePathsChanged();
          }}
        />
      )}

      <Modal
        isOpen={confirming}
        onClose={() => (deleting ? undefined : setConfirming(false))}
        width="sm"
        title={t("Delete this learning path?")}
        footer={
          <div className="flex justify-end gap-2">
            <button
              type="button"
              disabled={deleting}
              onClick={() => setConfirming(false)}
              className="h-9 rounded-lg px-3 text-sm hover:bg-[var(--accent)]"
            >
              {t("Cancel")}
            </button>
            <button
              type="button"
              disabled={deleting}
              onClick={() => void remove()}
              className="h-9 rounded-lg bg-[var(--destructive)] px-3 text-sm font-medium text-white disabled:opacity-50"
            >
              {deleting ? t("Deleting…") : t("Delete permanently")}
            </button>
          </div>
        }
      >
        <div className="px-5 py-4">
          <p className="text-sm leading-6 text-[var(--muted-foreground)]">
            {path.session_count
              ? t(
                  "Its outline, progress, the materials uploaded for it and its {{count}} conversations are deleted. This cannot be undone.",
                  { count: path.session_count },
                )
              : t(
                  "Its outline, progress and the materials uploaded for it are deleted. This cannot be undone.",
                )}
          </p>
          {deleteFailed && (
            <p role="alert" className="mt-3 text-sm text-[var(--destructive)]">
              {deleteFailed}
            </p>
          )}
        </div>
      </Modal>

      <Modal
        isOpen={resetting !== "idle"}
        onClose={() => (resetting === "busy" ? undefined : setResetting("idle"))}
        width="sm"
        title={t("Start this path over?")}
        footer={
          <div className="flex justify-end gap-2">
            <button
              type="button"
              disabled={resetting === "busy"}
              onClick={() => setResetting("idle")}
              className="h-9 rounded-lg px-3 text-sm hover:bg-[var(--accent)]"
            >
              {t("Cancel")}
            </button>
            <button
              type="button"
              disabled={resetting === "busy"}
              onClick={() => void startOver()}
              className="h-9 rounded-lg bg-[var(--primary)] px-3 text-sm font-medium text-[var(--primary-foreground)] disabled:opacity-50"
            >
              {resetting === "busy" ? t("Starting over…") : t("Start over")}
            </button>
          </div>
        }
      >
        <div className="px-5 py-4">
          <p className="text-sm leading-6 text-[var(--muted-foreground)]">
            {t(
              "The outline and its knowledge points stay. Mastery, every graded answer, the open question and the review schedule are cleared. Conversations stay.",
            )}
          </p>
          {resetError && (
            <p role="alert" className="mt-3 text-sm text-[var(--destructive)]">
              {resetError}
            </p>
          )}
        </div>
      </Modal>
    </main>
  );
}
