"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  Check,
  Compass,
  ExternalLink,
  FileText,
  Loader2,
  RefreshCw,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { DocumentBadge, useKnowledgeText } from "@/components/knowledge/DocumentStatus";
import { baseRoute } from "@/features/knowledge/api";
import {
  addConcepts,
  announcePathsChanged,
  approvePath,
  arrangeOutline,
  buildPath,
  deletePath,
  PathRefused,
  renamePath,
  setReminders,
  startOver,
  stopBuilding,
  type PathDetail,
  type PathDocument,
} from "@/features/learning/api";

import { BuildProgress } from "./BuildProgress";
import { CandidateList } from "./CandidateList";
import { ConfirmDialog } from "./ConfirmDialog";
import { Emblem } from "./emblems";
import { OutlineView } from "./OutlineView";
import { usePathText } from "./path-text";
import { PathStatus } from "./PathCard";
import { PathTitle } from "./PathTitle";
import { RebuildDialog } from "./RebuildDialog";
import { PRIMARY, SMALL, StudyPanel } from "./StudyPanel";
import { usePath } from "./usePath";
import "./mastery-theme.css";

/** Building can go on without these, when the learner says so. */
const SKIPPABLE = new Set(["documents_failed", "concepts_failed"]);

/** One learning path: being built, waiting for the learner to go through it, or agreed. */
export function PathPage({ pathId }: { pathId: string }) {
  const { t } = useTranslation();
  const router = useRouter();
  const text = usePathText();
  const { path, state, reload, setPath } = usePath(pathId);
  const triggerRef = useRef<HTMLElement | null>(null);
  const [confirm, setConfirm] = useState<"approve" | "delete" | "start-over" | null>(null);
  const [rebuilding, setRebuilding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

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

  /** Make a change on the server and show the path as it then is. */
  const act = async (work: () => Promise<PathDetail>): Promise<boolean> => {
    setBusy(true);
    setError("");
    try {
      setPath(await work());
      return true;
    } catch (exc) {
      setError(text.refusal(exc instanceof PathRefused ? exc.code : ""));
      // What is shown may be older than what is there.
      await reload();
      return false;
    } finally {
      setBusy(false);
    }
  };

  const ask = (action: "approve" | "delete" | "start-over", trigger: HTMLElement) => {
    triggerRef.current = trigger;
    setError("");
    setConfirm(action);
  };

  const approve = async () => {
    await act(() => approvePath(pathId, path.revision));
    setConfirm(null);
    announcePathsChanged();
  };

  const restart = async () => {
    if (await act(() => startOver(pathId))) setConfirm(null);
    announcePathsChanged();
  };

  const remind = (on: boolean) =>
    void act(async () => ({ ...path, study: await setReminders(pathId, on) })).then(
      announcePathsChanged,
    );

  const remove = async () => {
    setBusy(true);
    try {
      await deletePath(pathId);
      announcePathsChanged();
      router.replace("/paths");
    } catch {
      setError(t("Could not delete the learning path. Try again."));
      setBusy(false);
    }
  };

  const startBuild = async (skipFailed = false) => {
    if (await act(() => buildPath(pathId, { skip_failed: skipFailed }))) announcePathsChanged();
  };

  const { parts, candidates } = path.outline;
  const building = path.stage !== "";
  const draft = path.status === "draft";
  const failedDocuments = path.documents.filter((document) => document.status === "failed");

  return (
    <main className="mastery-shell h-full overflow-y-auto [scrollbar-gutter:stable]">
      <div className="mx-auto w-full max-w-[1180px] px-4 pb-16 pt-6 sm:px-7 lg:px-8 lg:py-8">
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
            {!building && parts.length > 0 && (
              <button type="button" onClick={() => setRebuilding(true)} className={SMALL}>
                <RefreshCw size={14} />
                <span className="hidden sm:inline">{t("Build again")}</span>
              </button>
            )}
            <button
              type="button"
              onClick={(event) => ask("delete", event.currentTarget)}
              aria-label={t("Delete path")}
              className={`${SMALL} hover:text-red-600`}
            >
              <Trash2 size={14} />
              <span className="hidden sm:inline">{t("Delete path")}</span>
            </button>
          </div>
        </div>

        <header className="mt-6 flex items-start gap-4">
          <span className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[var(--muted)] text-[var(--muted-foreground)] sm:flex">
            <Emblem value={path.emoji} size={21} />
          </span>
          <div className="min-w-0 flex-1">
            <PathTitle
              name={path.name}
              onRename={async (name) => {
                setPath(await renamePath(pathId, name));
                announcePathsChanged();
              }}
            />
            <p className="mt-1 max-w-3xl whitespace-pre-wrap text-sm leading-6 text-[var(--muted-foreground)]">
              {path.goal}
            </p>
            {path.prior_knowledge && (
              <p className="mt-1 max-w-3xl whitespace-pre-wrap text-[12.5px] leading-5 text-[var(--muted-foreground)]">
                <span className="font-medium">{t("Already known")}:</span> {path.prior_knowledge}
              </p>
            )}
            <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[12px] text-[var(--muted-foreground)]">
              <PathStatus path={path} />
              {path.concepts > 0 && (
                <span>
                  {t("{{parts}} parts · {{concepts}} concepts", { parts: path.parts, concepts: path.concepts })}
                </span>
              )}
            </div>
          </div>
        </header>

        {error && !confirm && (
          <p
            role="alert"
            className="mt-5 flex items-start gap-2 rounded-xl border border-[var(--destructive)]/20 bg-[var(--destructive)]/5 p-3 text-[13px] text-[var(--destructive)]"
          >
            <AlertCircle size={15} className="mt-0.5 shrink-0" />
            {error}
          </p>
        )}

        {building ? (
          <>
            <BuildProgress path={path} stopping={busy} onStop={() => void act(() => stopBuilding(pathId))} />
            {path.documents.length > 0 && (
              <div className="mx-auto mt-4 w-full max-w-xl">
                <DocumentList documents={path.documents} />
              </div>
            )}
          </>
        ) : (
          <>
            {path.error && (
              <section className="mt-5 rounded-xl border border-[var(--destructive)]/20 bg-[var(--destructive)]/5 p-4">
                <p className="flex items-start gap-2 text-[13px] font-medium">
                  <AlertCircle size={15} className="mt-0.5 shrink-0 text-[var(--destructive)]" />
                  {text.error(path.error)}
                </p>
                {parts.length > 0 && (
                  <p className="mt-1 pl-[23px] text-[12.5px] text-[var(--muted-foreground)]">
                    {t("The outline below is the one from before.")}
                  </p>
                )}
                <div className="mt-3 flex flex-wrap gap-2 pl-[23px]">
                  <button type="button" onClick={() => void startBuild()} disabled={busy} className={PRIMARY}>
                    {t("Try again")}
                  </button>
                  {SKIPPABLE.has(path.error) && failedDocuments.length < path.documents.length && (
                    <button type="button" onClick={() => void startBuild(true)} disabled={busy} className={`${SMALL} h-9`}>
                      {t("Go on without them")}
                    </button>
                  )}
                  <button type="button" onClick={() => setRebuilding(true)} disabled={busy} className={`${SMALL} h-9`}>
                    {t("Change the goal")}
                  </button>
                </div>
              </section>
            )}
            {parts.length === 0 && !path.error && (
              <section className="mastery-map-paper mt-8 flex min-h-60 flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border)] p-8 text-center">
                <Sparkles size={30} className="text-[var(--mastery-route)]" />
                <h2 className="mt-4 text-lg font-semibold">
                  {path.concepts || candidates.length ? t("The outline is empty") : t("This path is not built yet")}
                </h2>
                <p className="mt-2 max-w-md text-sm leading-6 text-[var(--muted-foreground)]">
                  {candidates.length
                    ? t("Add concepts from the list, or build the path again.")
                    : path.documents.length
                      ? t("The system reads the documents, finds the concepts in them and puts them in order.")
                      : t("There are no documents: the system looks for pages on the web that teach your goal.")}
                </p>
                <button type="button" onClick={() => void startBuild()} disabled={busy} className={`${PRIMARY} mt-5`}>
                  {busy && <Loader2 size={14} className="animate-spin" />}
                  {t("Build the path")}
                </button>
              </section>
            )}
            {(parts.length > 0 || candidates.length > 0 || path.documents.length > 0) && (
              <div className="mt-6 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
                <div className="min-w-0">
                  {draft && parts.length > 0 && (
                    <section className="mb-4 flex flex-col gap-3 rounded-xl border border-[var(--border)] bg-[var(--card)] p-4 sm:flex-row sm:items-center sm:justify-between">
                      <div className="text-[13px] leading-6 text-[var(--muted-foreground)]">
                        <p>
                          {t("Go through the outline: reorder, rename, split, join or leave out. Changes are saved at once.")}
                        </p>
                        {path.documents.length !== 1 && (
                          <p>{t("There is no single document to follow, so this order is suggested by the system.")}</p>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={(event) => ask("approve", event.currentTarget)}
                        disabled={busy}
                        className={PRIMARY}
                      >
                        {busy ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />}
                        {t("Approve the outline")}
                      </button>
                    </section>
                  )}
                  {path.study && (
                    <StudyPanel
                      path={path}
                      busy={busy}
                      onReminders={remind}
                      onStartOver={(trigger) => ask("start-over", trigger)}
                    />
                  )}
                  <OutlineView
                    parts={parts}
                    study={path.study ? { pathId, progress: path.study } : undefined}
                    saving={busy}
                    onArrange={
                      draft ? (next) => void act(() => arrangeOutline(pathId, path.revision, next)) : undefined
                    }
                  />
                </div>
                <div className="min-w-0 space-y-4">
                  {draft && (parts.length > 0 || candidates.length > 0) && (
                    <CandidateList
                      candidates={candidates}
                      saving={busy}
                      onAdd={(id) => void act(() => addConcepts(pathId, path.revision, [id]))}
                    />
                  )}
                  {path.documents.length > 0 && <DocumentList documents={path.documents} />}
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {rebuilding && (
        <RebuildDialog
          path={path}
          onClose={() => setRebuilding(false)}
          onStarted={(next) => {
            setPath(next);
            setRebuilding(false);
            announcePathsChanged();
          }}
        />
      )}
      {confirm === "approve" && (
        <ConfirmDialog
          title={t("Approve this outline?")}
          description={`${t(
            "The path is then learned in this order and the outline can no longer be edited. The concepts left out are let go; building the path again finds them again.",
          )}${
            candidates.some((item) => item.known)
              ? ` ${t("What you said you know and this path needs comes first, with one question on each.")}`
              : ""
          }`}
          confirmLabel={t("Approve")}
          cancelLabel={t("Cancel")}
          busy={busy}
          error={error}
          returnFocusRef={triggerRef}
          onConfirm={() => void approve()}
          onClose={() => setConfirm(null)}
        />
      )}
      {confirm === "start-over" && (
        <ConfirmDialog
          title={t("Start this path over?")}
          description={t(
            "Every answer, result and review date on it is deleted and cannot be brought back. The outline and the conversations stay.",
          )}
          confirmLabel={t("Start over")}
          cancelLabel={t("Cancel")}
          destructive
          busy={busy}
          error={error}
          returnFocusRef={triggerRef}
          onConfirm={() => void restart()}
          onClose={() => setConfirm(null)}
        />
      )}
      {confirm === "delete" && (
        <ConfirmDialog
          title={t("Delete this learning path?")}
          description={t(
            "Its outline is deleted and cannot be brought back. The documents stay in their document library.",
          )}
          confirmLabel={t("Delete permanently")}
          cancelLabel={t("Cancel")}
          destructive
          busy={busy}
          error={error}
          returnFocusRef={triggerRef}
          onConfirm={() => void remove()}
          onClose={() => setConfirm(null)}
        />
      )}
    </main>
  );
}

/** What the path is built from, each opening in its library. */
function DocumentList({ documents }: { documents: PathDocument[] }) {
  const { t } = useTranslation();
  const text = useKnowledgeText();
  return (
    <section className="rounded-xl border border-[var(--border)] bg-[var(--card)]">
      <h2 className="border-b border-[var(--border)] px-4 py-3 text-[13px] font-semibold">
        {t("Documents")} <span className="font-normal text-[var(--muted-foreground)]">({documents.length})</span>
      </h2>
      <ul className="max-h-80 divide-y divide-[var(--border)] overflow-y-auto">
        {documents.map((document) => (
          <li key={document.id} className="flex items-start gap-2 px-4 py-2.5">
            <FileText size={13} className="mt-1 shrink-0 text-[var(--muted-foreground)]" />
            <div className="min-w-0 flex-1">
              <Link
                href={`${baseRoute(document.library_id)}?document=${document.id}`}
                prefetch={false}
                title={`${document.library} / ${document.name}`}
                className="block truncate text-[13px] leading-5 underline-offset-2 hover:underline"
              >
                {document.name}
              </Link>
              {(document.status !== "ready" || document.stage) && (
                <span className="mt-1 block">
                  <DocumentBadge document={document} />
                </span>
              )}
              {document.status === "failed" && (
                <span className="mt-1 block text-[11.5px] leading-4 text-red-600 dark:text-red-400">
                  {text.failure(document.error)}
                </span>
              )}
            </div>
            {document.source_url && (
              <a
                href={document.source_url}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={t("Open the web page")}
                title={document.source_url}
                className="mt-0.5 shrink-0 p-0.5 text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              >
                <ExternalLink size={13} />
              </a>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
