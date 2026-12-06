"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Compass,
  Library,
  LayoutGrid,
  List,
  Loader2,
  NotebookPen,
  PencilRuler,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  announcePathsChanged,
  continueRoute,
  deletePath,
  newSessionRoute,
  PathBusy,
  renamePath,
  resetPath,
  sessionRoute,
  setRecallTarget,
} from "@/features/learning/api";
import { baseRoute } from "@/features/knowledge/api";
import { noteRoute } from "@/features/notes/api";
import { ConfirmDialog } from "./ConfirmDialog";
import { PathOutline, pointAnchor, type PointSelection } from "./ModuleOutline";
import { PathBoard } from "./PathBoard";
import { PathTitle } from "./PathTitle";
import { ProfileCard } from "./ProfileCard";
import { ReviewPlan } from "./ReviewPlan";
import { SessionList } from "./SessionList";
import { usePath, usePathSessions } from "./usePath";
import "./mastery-theme.css";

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
  const triggerRef = useRef<HTMLElement | null>(null);
  const [confirm, setConfirm] = useState<"reset" | "delete" | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmError, setConfirmError] = useState("");
  const [savingTarget, setSavingTarget] = useState(false);
  const [targetError, setTargetError] = useState("");
  const [selectedPoint, setSelectedPoint] = useState<string | null>(null);
  const [view, setView] = useState<"outline" | "board">("outline");

  if (state === "not_found" || state === "error") {
    return (
      <div className="mastery-shell flex h-full flex-col items-center justify-center px-6 text-center">
        <Compass size={40} className="text-[var(--muted-foreground)] opacity-40" />
        <h1 className="mt-4 text-lg font-semibold">
          {state === "not_found"
            ? t("This learning path no longer exists.")
            : t("The learning path could not be loaded.")}
        </h1>
        {state === "error" ? (
          <button
            type="button"
            onClick={() => void reload()}
            className="mt-5 text-sm font-medium text-[var(--primary)] hover:underline"
          >
            {t("Try again")}
          </button>
        ) : (
          <Link
            href="/paths"
            prefetch={false}
            className="mt-5 text-sm font-medium text-[var(--primary)] hover:underline"
          >
            {t("All learning paths")}
          </Link>
        )}
      </div>
    );
  }
  if (!path) {
    return (
      <div className="mastery-shell flex h-full items-center justify-center text-[var(--muted-foreground)]">
        <Loader2 size={20} className="animate-spin" />
      </div>
    );
  }

  const { mastered, total } = path.map.counts;
  const progress = total ? Math.round((mastered / total) * 100) : 0;
  const noOutline = total === 0;
  const latest = sessions.sessions?.[0];
  const designHref = latest ? sessionRoute(pathId, latest.id) : `${newSessionRoute(pathId)}?start=1`;
  // The next step of learning: the conversation holding an open question; else
  // the latest conversation, asked to review what is due when something is.
  const pending = path.next.action === "answer_pending" ? path.next.session_id : "";
  const learnHref = pending
    ? sessionRoute(pathId, pending)
    : continueRoute(pathId, path.next.action === "review" ? "review" : "learn");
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

  const ask = (action: "reset" | "delete", trigger: HTMLElement) => {
    triggerRef.current = trigger;
    setConfirmError("");
    setConfirm(action);
  };

  const busyMessage = t(
    "The tutor is answering in one of this path's conversations. Try again when it has finished.",
  );

  const startOver = async () => {
    setBusy(true);
    setConfirmError("");
    try {
      setPath(await resetPath(pathId));
      setSelectedPoint(null);
      announcePathsChanged();
      setConfirm(null);
    } catch (error) {
      setConfirmError(error instanceof PathBusy ? busyMessage : t("Could not start the path over. Try again."));
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    setBusy(true);
    setConfirmError("");
    try {
      await deletePath(pathId);
      announcePathsChanged();
      router.replace("/paths");
    } catch (error) {
      setConfirmError(error instanceof PathBusy ? busyMessage : t("Could not delete the learning path. Try again."));
      setBusy(false);
    }
  };

  // The goal is shown on its own above them.
  const materials = path.sources.filter((source) => source.kind !== "goal").slice(0, 5);
  const primaryButton =
    "inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 text-[13px] font-medium text-[var(--primary-foreground)] transition hover:opacity-90";

  return (
    <main className="mastery-shell flex h-full flex-col overflow-y-auto [scrollbar-gutter:stable]">
      <div className="mx-auto flex w-full max-w-[1180px] flex-1 flex-col lg:min-h-0 px-4 pb-40 pt-6 sm:px-7 sm:pb-10 lg:px-8 lg:py-8">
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
            {!noOutline && (
              <button
                type="button"
                onClick={(event) => ask("reset", event.currentTarget)}
                aria-label={t("Start over")}
                title={t("Start over")}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2.5 text-[12px] font-medium text-[var(--muted-foreground)] transition hover:text-[var(--foreground)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]/40"
              >
                <RotateCcw size={14} />
                <span className="hidden sm:inline">{t("Start over")}</span>
              </button>
            )}
            <button
              type="button"
              onClick={(event) => ask("delete", event.currentTarget)}
              aria-label={t("Delete path")}
              title={t("Delete path")}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2.5 text-[12px] font-medium text-[var(--muted-foreground)] transition hover:text-red-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]/40"
            >
              <Trash2 size={14} />
              <span className="hidden sm:inline">{t("Delete path")}</span>
            </button>
          </div>
        </div>

        <header className="mt-6 flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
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
              <div className="mt-4 flex flex-wrap items-center gap-2 pl-0 sm:pl-[60px]">
                {materials.map((source) => {
                  const chip =
                    "inline-flex min-w-0 max-w-[16rem] items-center gap-1.5 rounded-full bg-[var(--muted)] px-2.5 py-1 text-[10px] text-[var(--muted-foreground)]";
                  // A note is read as it reads now: open it.
                  if (source.kind === "note")
                    return (
                      <Link
                        key={source.id}
                        href={noteRoute(source.source_id)}
                        prefetch={false}
                        title={source.label}
                        className={`${chip} hover:text-[var(--foreground)]`}
                      >
                        <NotebookPen size={12} className="shrink-0" />
                        <span className="truncate">{source.label}</span>
                      </Link>
                    );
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
          <div className="flex shrink-0 items-center gap-3">
            <span className="text-[13px] tabular-nums text-[var(--muted-foreground)]">
              {t("{{mastered}}/{{total}} knowledge points", { mastered, total })}
            </span>
            <span className="h-3 w-px bg-[var(--border)]" aria-hidden="true" />
            <div className="flex items-center gap-2">
              <div className="h-1 w-24 overflow-hidden rounded-full bg-[var(--muted)]">
                <div
                  className="h-full rounded-full bg-[var(--primary)] transition-[width] duration-500"
                  style={{ width: `${progress}%` }}
                />
              </div>
              <span className="text-[13px] font-medium tabular-nums text-[var(--foreground)]">{progress}%</span>
            </div>
          </div>
        </header>

        {/* On a phone the next step stays at the bottom of the screen. */}
        <section className="fixed bottom-3 left-4 right-4 z-20 flex flex-col gap-3 rounded-xl border border-[var(--border)] bg-[var(--card)]/95 p-4 backdrop-blur sm:static sm:mt-6 sm:flex-row sm:items-center sm:justify-between sm:gap-6 sm:rounded-none sm:border-0 sm:border-y sm:border-[var(--border)] sm:bg-transparent sm:px-0 sm:py-4 sm:backdrop-blur-none">
          <div className="flex min-w-0 items-baseline gap-3">
            <span className="shrink-0 text-[12px] text-[var(--muted-foreground)]">{t("Next up")}</span>
            <div className="min-w-0">
              <div className="truncate text-[14px] font-medium text-[var(--foreground)]">
                {noOutline
                  ? t("Design the outline")
                  : path.next.knowledge_point_name || t("Every point is mastered")}
              </div>
              <p className="mt-0.5 truncate text-[12px] text-[var(--muted-foreground)]">
                {noOutline
                  ? t("This path has no outline yet. The tutor designs it with you in a conversation.")
                  : path.next.knowledge_point_name && NEXT_REASONS[path.next.action]
                    ? `${path.next.module_name} · ${t(NEXT_REASONS[path.next.action])}`
                    : t("You have mastered the whole outline.")}
              </p>
            </div>
          </div>
          <Link href={noOutline ? designHref : learnHref} prefetch={false} className={primaryButton}>
            {noOutline && <PencilRuler size={16} />}
            {noOutline ? t("Design the outline with the tutor") : learnLabel}
            <ArrowRight size={14} />
          </Link>
        </section>

        <div className="mt-6 grid flex-1 items-start gap-7 lg:min-h-0 lg:grid-cols-[minmax(0,1fr)_340px] lg:items-stretch">
          {noOutline ? (
            <section className="mastery-map-paper flex min-h-72 flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border)] p-8 text-center">
              <PencilRuler size={36} className="text-[var(--mastery-route)]" />
              <h2 className="mt-4 text-lg font-semibold">{t("No outline yet")}</h2>
              <p className="mt-2 max-w-md text-sm leading-6 text-[var(--muted-foreground)]">
                {t(
                  "In a conversation the tutor reads your materials, asks what you already know and how much time you have, then designs the outline with you.",
                )}
              </p>
              <Link
                href={designHref}
                prefetch={false}
                className="mt-5 inline-flex h-10 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] transition hover:opacity-90"
              >
                {t("Design the outline with the tutor")}
                <ArrowRight size={16} />
              </Link>
            </section>
          ) : (
            <div className="flex min-h-0 flex-col gap-5 lg:h-full">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-[12px] font-semibold text-[var(--foreground)]">{t("Path outline")}</h2>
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
                      className={`flex h-8 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium transition ${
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
              {/* The outline is the tall thing on this page, so it is the one that scrolls. */}
              <div className="min-h-0 lg:min-h-[260px] lg:flex-1 lg:overflow-y-auto lg:pr-1">
                {view === "outline" ? (
                  <PathOutline
                    map={path.map}
                    pathName={path.name}
                    nextId={path.next.knowledge_point_id}
                    selection={selection}
                  />
                ) : (
                  <PathBoard map={path.map} selection={selection} />
                )}
              </div>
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
          <div className="flex min-h-0 flex-col gap-5 lg:h-full">
            <ProfileCard profile={path.learner_profile} />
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

      {confirm === "reset" && (
        <ConfirmDialog
          title={t("Start this path over?")}
          description={t(
            "The outline and its knowledge points stay. Mastery, every graded answer, the open question and the review schedule are cleared. Conversations stay.",
          )}
          confirmLabel={t("Start over")}
          cancelLabel={t("Cancel")}
          busy={busy}
          error={confirmError}
          returnFocusRef={triggerRef}
          onConfirm={() => void startOver()}
          onClose={() => setConfirm(null)}
        />
      )}
      {confirm === "delete" && (
        <ConfirmDialog
          title={t("Delete this learning path?")}
          description={
            path.session_count
              ? t(
                  "Its outline, progress, the materials uploaded for it and its {{count}} conversations are deleted. This cannot be undone.",
                  { count: path.session_count },
                )
              : t("Its outline, progress and the materials uploaded for it are deleted. This cannot be undone.")
          }
          confirmLabel={t("Delete permanently")}
          cancelLabel={t("Cancel")}
          destructive
          busy={busy}
          error={confirmError}
          returnFocusRef={triggerRef}
          onConfirm={() => void remove()}
          onClose={() => setConfirm(null)}
        />
      )}
    </main>
  );
}
