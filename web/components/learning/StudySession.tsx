"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  ChevronsLeft,
  ChevronsRight,
  History,
  Loader2,
  X,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { ChatView } from "@/components/chat/ChatView";
import { newOnPath, useChat } from "@/features/chat/ChatProvider";
import { visiblePath } from "@/features/chat/conversation";
import type { StudyAction } from "@/features/chat/protocol";
import { readCards } from "@/features/chat/question-cards";
import {
  announcePathsChanged,
  pathRoute,
  sessionRoute,
  type PathDetail,
  type StudyRequest,
} from "@/features/learning/api";

import { Emblem } from "./emblems";
import { doneOf, StatusIcon } from "./progress";
import { usePath } from "./usePath";

/** Whether the outline beside a path's conversations is open, for every path. */
const OUTLINE_OPEN_KEY = "masterly.path-outline-open";

/** An action with the words that stand for it in the conversation. */
type Move = { study: StudyAction; content: string };

function useMoves(path: PathDetail | null) {
  const { t } = useTranslation();
  return useMemo(() => {
    const parts = path?.outline.parts ?? [];
    const concept = (id?: string) =>
      parts.flatMap((part) => part.concepts).find((item) => item.id === id)?.name ?? "";
    const part = (id?: string) => parts.find((item) => item.id === id)?.name ?? "";
    return {
      onward: (): Move => ({ study: { action: "continue" }, content: t("Continue") }),
      request: ({ action, concept: conceptId, part: partId, scope }: StudyRequest): Move => {
        const name = concept(conceptId) || part(partId);
        const study: StudyAction = {
          action,
          ...(conceptId ? { concept_id: conceptId } : {}),
          ...(partId ? { part_id: partId } : {}),
          ...(scope ? { scope } : {}),
        };
        if (action === "learn") return { study, content: t("Learn {{name}}", { name }) };
        if (action === "review")
          return {
            study,
            content: name
              ? t("Review {{name}}", { name })
              : scope === "all"
                ? t("Review the whole path")
                : t("Review what is due today"),
          };
        return { study, content: t("Let's start learning.") };
      },
      leavePart: (id: string): Move => ({
        study: { action: "later", part_id: id },
        content: t("Leave {{name}} for later.", { name: part(id) }),
      }),
    };
  }, [path, t]);
}

/**
 * A conversation on a learning path: the outline with where the learner stands on
 * the left, and the lesson beside it. On a narrow screen the outline gives its
 * room to the lesson; the path's page shows it there.
 */
export function StudySession({
  pathId,
  sessionId,
  request,
}: {
  pathId: string;
  sessionId?: string;
  request?: StudyRequest;
}) {
  const { t } = useTranslation();
  const router = useRouter();
  const { path, state } = usePath(pathId);
  const moves = useMoves(path);
  const chat = useChat();
  const newKey = newOnPath(pathId);
  const id = sessionId ?? chat.created[newKey] ?? newKey;
  const conversation = chat.conversations[id];
  const study = path?.study ?? null;

  const busy = Boolean(conversation?.turn);
  const canAct = !busy && chat.connection === "open" && Boolean(study);
  const send = (move: Move) => {
    if (canAct) chat.ask(id, move.content, [], undefined, move.study);
  };

  // Which question is open here, and what it is about.
  const running = conversation?.turn?.steps;
  const { open, current } = useMemo(() => {
    const messages = conversation ? visiblePath(conversation) : [];
    const cards = readCards(messages, running);
    const steps = [...messages.flatMap((message) => message.steps ?? []), ...(running ?? [])];
    return {
      open: cards.open,
      current: steps.findLast((step) => step.question)?.question,
    };
  }, [conversation, running]);

  const routeFor = useCallback((created: string) => sessionRoute(pathId, created), [pathId]);
  // The address forgets the request, so that a reload does not send it again.
  const opened = useCallback(() => {
    if (sessionId) router.replace(sessionRoute(pathId, sessionId));
  }, [router, pathId, sessionId]);
  // A new conversation goes on with the path, whatever it was opened from.
  const wanted = request ?? (sessionId ? undefined : { action: "continue" as const });
  const [dismissed, setDismissed] = useState(false);

  if (state === "not_found" || (path && !path.study)) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
        <p className="text-sm text-[var(--muted-foreground)]">
          {path ? t("Approve the outline before studying this path.") : t("This learning path no longer exists.")}
        </p>
        <Link
          href={path ? pathRoute(pathId) : "/paths"}
          prefetch={false}
          className="text-sm underline underline-offset-4"
        >
          {path ? t("Open the learning path") : t("All learning paths")}
        </Link>
      </div>
    );
  }

  const inviting =
    study !== null &&
    study.reminders &&
    study.due > 0 &&
    !dismissed &&
    !busy &&
    // Reviewing already, or about to.
    !(open && current?.reviewing) &&
    wanted?.action !== "review";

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
        <Emblem value={path?.emoji ?? ""} size={16} className="shrink-0 text-[var(--primary)]" />
        <span className="min-w-0 truncate text-sm font-medium">{path?.name ?? ""}</span>
        {current?.concept.name && (
          <>
            <span aria-hidden="true" className="hidden text-[var(--muted-foreground)] sm:inline">
              /
            </span>
            <span className="hidden min-w-0 truncate text-[12.5px] text-[var(--muted-foreground)] sm:inline">
              {current.concept.name}
            </span>
          </>
        )}
      </header>
      {inviting && (
        <div className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b border-[var(--border)] bg-[var(--primary)]/[0.06] px-4 py-2 text-[13px]">
          <History size={14} className="shrink-0 text-[var(--primary)]" />
          <span className="min-w-0 flex-1">
            {t("{{n}} concepts are due for review today.", { n: study.due })}
          </span>
          <button
            type="button"
            disabled={!canAct}
            onClick={() => send(moves.request({ action: "review" }))}
            className="font-medium text-[var(--primary)] hover:underline disabled:opacity-50"
          >
            {t("Review now")}
          </button>
          <button
            type="button"
            onClick={() => setDismissed(true)}
            aria-label={t("Not now")}
            title={t("Not now")}
            className="rounded p-1 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
          >
            <X size={14} />
          </button>
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        {path && study && (
          <SessionOutline
            path={path}
            currentId={current?.concept.id}
            disabled={!canAct}
            onConcept={(action, conceptId) => send(moves.request({ action, concept: conceptId }))}
            onLeavePart={(partId) => send(moves.leavePart(partId))}
            onLearnPart={(partId) => send(moves.request({ action: "learn", part: partId }))}
          />
        )}
        <div className="min-w-0 flex-1">
          <ChatView
            sessionId={sessionId}
            newKey={newKey}
            routeFor={routeFor}
            opening={path && wanted ? moves.request(wanted) : undefined}
            onOpened={opened}
            onAnswered={announcePathsChanged}
            empty={
              <p
                role="status"
                className="mb-6 flex items-center justify-center gap-2 text-sm text-[var(--muted-foreground)]"
              >
                <Loader2 size={15} className="animate-spin" />
                {t("Preparing the lesson…")}
              </p>
            }
            onward={
              study && !study.finished ? (
                <button
                  type="button"
                  disabled={!canAct}
                  onClick={() => send(moves.onward())}
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 text-[13px] font-medium text-[var(--primary-foreground)] transition hover:opacity-90 disabled:opacity-50"
                >
                  {t("Continue")}
                  <ArrowRight size={14} />
                </button>
              ) : null
            }
          />
        </div>
      </div>
    </div>
  );
}

const ASIDE_BUTTON =
  "text-[11px] font-medium text-[var(--muted-foreground)] underline-offset-2 hover:text-[var(--foreground)] hover:underline disabled:opacity-50";

/** The outline beside the lesson: each concept with its state, and ways to go elsewhere. */
function SessionOutline({
  path,
  currentId,
  disabled,
  onConcept,
  onLeavePart,
  onLearnPart,
}: {
  path: PathDetail;
  currentId?: string;
  disabled: boolean;
  onConcept: (action: "learn" | "review", conceptId: string) => void;
  onLeavePart: (partId: string) => void;
  onLearnPart: (partId: string) => void;
}) {
  const { t } = useTranslation();
  const study = path.study;
  const [open, setOpen] = useState(true);
  useEffect(() => {
    // Read once on mount: the server has no storage to render from.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOpen(window.localStorage.getItem(OUTLINE_OPEN_KEY) !== "0");
  }, []);
  const toggle = () => {
    window.localStorage.setItem(OUTLINE_OPEN_KEY, open ? "0" : "1");
    setOpen(!open);
  };
  if (!study) return null;
  const { parts } = path.outline;
  const concepts = parts.flatMap((part) => part.concepts);
  const heading = "text-[10px] font-medium uppercase tracking-[0.16em] text-[var(--muted-foreground)]";

  return (
    <aside
      aria-label={t("Outline")}
      className={`hidden shrink-0 overflow-y-auto border-r border-[var(--border)] bg-[var(--card)]/30 lg:block ${
        open ? "w-[264px] px-4 pb-10 pt-4" : "w-9"
      }`}
    >
      {!open ? (
        <button
          type="button"
          onClick={toggle}
          aria-label={t("Show outline")}
          className="flex h-full w-full flex-col items-center gap-2.5 pt-4 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]/50 hover:text-[var(--foreground)]"
        >
          <ChevronsRight size={16} />
          <span className={heading} style={{ writingMode: "vertical-rl" }}>
            {t("Outline")}
          </span>
        </button>
      ) : (
        <>
          <div className="flex items-center justify-between gap-2">
            <h2 className={heading}>{t("Outline")}</h2>
            <div className="flex items-center gap-2">
              <span className="text-[11px] tabular-nums text-[var(--muted-foreground)]">
                {doneOf(study, concepts)}/{concepts.length}
              </span>
              <button
                type="button"
                onClick={toggle}
                aria-label={t("Hide outline")}
                title={t("Hide outline")}
                className="flex h-6 w-6 items-center justify-center rounded text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]/60 hover:text-[var(--foreground)]"
              >
                <ChevronsLeft size={14} />
              </button>
            </div>
          </div>
          <ol className="mt-4 space-y-5">
            {parts.map((part) => {
              const status = study.parts[part.id];
              return (
                <li key={part.id}>
                  <div className="flex items-baseline justify-between gap-2">
                    <h3
                      className={`min-w-0 text-[12.5px] font-semibold leading-5 ${
                        study.current_part === part.id ? "" : "text-[var(--muted-foreground)]"
                      }`}
                    >
                      {part.name}
                    </h3>
                    {(status === "learning" || status === "new") && parts.length > 1 && (
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => onLeavePart(part.id)}
                        className={`${ASIDE_BUTTON} shrink-0`}
                      >
                        {t("Later")}
                      </button>
                    )}
                    {status === "later" && (
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => onLearnPart(part.id)}
                        className={`${ASIDE_BUTTON} shrink-0`}
                      >
                        {t("Learn now")}
                      </button>
                    )}
                  </div>
                  <ul className="mt-1.5 space-y-px">
                    {part.concepts.map((concept) => {
                      const progress = study.concepts[concept.id];
                      const here = concept.id === currentId;
                      const passed = progress?.status === "passed" || progress?.status === "mastered";
                      return (
                        <li key={concept.id}>
                          <button
                            type="button"
                            disabled={disabled || here}
                            onClick={() => onConcept(passed ? "review" : "learn", concept.id)}
                            title={
                              here
                                ? undefined
                                : t(passed ? "Review {{name}}" : "Learn {{name}}", { name: concept.name })
                            }
                            aria-current={here ? "step" : undefined}
                            className={`flex w-full items-start gap-2 rounded-md px-1.5 py-1 text-left text-[12.5px] leading-5 transition-colors ${
                              here ? "bg-[var(--accent)] font-medium" : "enabled:hover:bg-[var(--accent)]/60"
                            }`}
                          >
                            <span className="mt-[3px]">
                              <StatusIcon status={progress?.status ?? "new"} size={13} />
                            </span>
                            <span className="min-w-0 flex-1">{concept.name}</span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </li>
              );
            })}
          </ol>
        </>
      )}
    </aside>
  );
}
