"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, NotebookPen, Pencil, RotateCcw } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { ChatMessage, Failure } from "@/features/chat/conversation";
import type { SourceMap } from "@/features/chat/citations";
import type { ToolStep } from "@/features/chat/steps";
import { useReveal } from "@/features/chat/useReveal";
import { MODEL_FAILURES, SETTINGS_FAILURES } from "@/lib/model-failures";
import { AnswerBody } from "./AnswerBody";
import { SentAttachments } from "./Attachments";
import { CopyButton } from "./Markdown";
import type { CardActions } from "./QuestionCard";

const ICON_BUTTON =
  "rounded-md p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)] disabled:opacity-35";
const TEXT_BUTTON =
  "rounded-lg border border-[var(--border)] px-3 py-1.5 text-[13px] transition-colors hover:bg-[var(--accent)]";

interface BranchProps {
  /** Every version of this message, oldest first. */
  versions: ChatMessage[];
  message: ChatMessage;
  onSelect: (message: ChatMessage) => void;
}

function BranchPicker({ versions, message, onSelect }: BranchProps) {
  const { t } = useTranslation();
  if (versions.length < 2) return null;
  const index = versions.findIndex((item) => item.id === message.id);
  const step = (by: number) => {
    const target = versions[index + by];
    if (target) onSelect(target);
  };
  return (
    <span className="flex items-center text-xs text-[var(--muted-foreground)]">
      <button
        type="button"
        className={ICON_BUTTON}
        disabled={index <= 0}
        onClick={() => step(-1)}
        aria-label={t("Previous version")}
      >
        <ChevronLeft size={14} />
      </button>
      {index + 1}/{versions.length}
      <button
        type="button"
        className={ICON_BUTTON}
        disabled={index >= versions.length - 1}
        onClick={() => step(1)}
        aria-label={t("Next version")}
      >
        <ChevronRight size={14} />
      </button>
    </span>
  );
}

export function FailureNotice({
  failure,
  isOwner,
  onRetry,
}: {
  failure: Failure;
  isOwner: boolean;
  onRetry?: () => void;
}) {
  const { t } = useTranslation();
  const missingModel = failure.code === "model_not_configured";
  // Fixed in the model settings rather than by trying again.
  const settings = SETTINGS_FAILURES.has(failure.code);
  const known: Record<string, string> = {
    server_shutdown: t("The server restarted while answering."),
    empty_answer: t("The model returned an empty answer."),
    answer_not_graded: t("Your answer is kept, but the model did not grade it."),
    question_not_written: t("The model did not write a usable question."),
    path_not_approved: t("Approve the outline before studying this path."),
    path_not_found: t("This learning path no longer exists."),
    model_not_configured: isOwner
      ? t("No language model is configured for your group yet.")
      : t("No language model is configured yet. Please ask your group owner."),
  };
  // The provider's own text is not shown: it is in the server log.
  const said =
    known[failure.code] ??
    (MODEL_FAILURES[failure.code]
      ? t(MODEL_FAILURES[failure.code])
      : t("The answer could not be completed."));
  return (
    <div
      role="alert"
      className="mt-3 rounded-xl border border-[color-mix(in_srgb,var(--destructive)_35%,var(--border))] bg-[color-mix(in_srgb,var(--destructive)_6%,transparent)] px-4 py-3 text-sm"
    >
      <p className="font-medium">{said}</p>
      {settings && !isOwner && (
        <p className="mt-1 text-[13px] text-[var(--muted-foreground)]">
          {t("Please tell your group owner.")}
        </p>
      )}
      {(onRetry || ((missingModel || settings) && isOwner)) && (
        <div className="mt-3 flex gap-2">
          {missingModel && isOwner && (
            <Link href="/settings/connections" className={TEXT_BUTTON}>
              {t("Configure a model")}
            </Link>
          )}
          {settings && isOwner && (
            <Link href="/settings/llm" className={TEXT_BUTTON}>
              {t("Check the model settings")}
            </Link>
          )}
          {onRetry && (
            <button type="button" onClick={onRetry} className={TEXT_BUTTON}>
              {t("Try again")}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

interface QuestionProps extends BranchProps {
  isOwner: boolean;
  busy: boolean;
  onEdit: (content: string) => boolean;
  onRetry?: () => void;
}

export function Question({
  message,
  versions,
  onSelect,
  isOwner,
  busy,
  onEdit,
  onRetry,
}: QuestionProps) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState<string | null>(null);

  if (draft !== null) {
    return (
      <div className="ml-auto w-full max-w-[85%]">
        <textarea
          autoFocus
          value={draft}
          rows={Math.min(10, draft.split("\n").length + 1)}
          aria-label={t("Edit question")}
          onChange={(event) => setDraft(event.target.value)}
          className="w-full resize-y rounded-2xl border border-[var(--border)] bg-[var(--card)] px-4 py-3 text-[15px] leading-6 outline-none focus:border-[var(--ring)]"
        />
        <div className="mt-2 flex justify-end gap-2">
          <button type="button" className={TEXT_BUTTON} onClick={() => setDraft(null)}>
            {t("Cancel")}
          </button>
          <button
            type="button"
            disabled={busy || !draft.trim() || draft.trim() === message.content}
            className={`${TEXT_BUTTON} disabled:opacity-40`}
            onClick={() => {
              if (onEdit(draft.trim())) setDraft(null);
            }}
          >
            {t("Send again")}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="group flex flex-col items-end">
      {message.noteSelection && <NoteSelectionChip selection={message.noteSelection} />}
      {Boolean(message.attachments?.length) && (
        <SentAttachments attachments={message.attachments ?? []} />
      )}
      <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl bg-[var(--secondary)] px-4 py-2.5 text-[15px] leading-6">
        {message.content}
      </div>
      <div className="mt-1 flex min-h-7 items-center md:opacity-0 md:transition-opacity md:focus-within:opacity-100 md:group-hover:opacity-100">
        <BranchPicker versions={versions} message={message} onSelect={onSelect} />
        <CopyButton text={message.content} />
        <button
          type="button"
          className={ICON_BUTTON}
          disabled={busy || message.id < 0}
          onClick={() => setDraft(message.content)}
          aria-label={t("Edit question")}
          title={t("Edit question")}
        >
          <Pencil size={14} />
        </button>
      </div>
      {message.failure && (
        <div className="w-full">
          <FailureNotice failure={message.failure} isOwner={isOwner} onRetry={onRetry} />
        </div>
      )}
    </div>
  );
}

/** Shown elsewhere: an answer on its question's card, going on by the next step. */
const SILENT = new Set(["answer", "unknown", "continue"]);

/** What the learner did on their path by a button. */
export function StudyMove({
  message,
  isOwner,
  onRetry,
}: {
  message: ChatMessage;
  isOwner: boolean;
  onRetry?: () => void;
}) {
  const silent = SILENT.has(message.study?.action ?? "");
  if (silent && !message.failure) return null;
  return (
    <div className="flex flex-col items-center">
      {!silent && (
        <p className="max-w-[75%] break-words rounded-full border border-[var(--border)] px-3 py-1 text-center text-[13px] text-[var(--muted-foreground)]">
          {message.content}
        </p>
      )}
      {message.failure && (
        <div className="w-full">
          <FailureNotice failure={message.failure} isOwner={isOwner} onRetry={onRetry} />
        </div>
      )}
    </div>
  );
}

interface AnswerProps extends BranchProps {
  isOwner: boolean;
  sources?: SourceMap;
  /** Set on the conversation's last answer only. */
  onRegenerate?: () => void;
}

export function Answer({
  message,
  versions,
  onSelect,
  isOwner,
  sources,
  onRegenerate,
}: AnswerProps) {
  const { t } = useTranslation();
  return (
    <div>
      <AnswerBody text={message.content} steps={message.steps} sources={sources} />
      {message.stopped && (
        <p className="mt-2 text-xs text-[var(--muted-foreground)]">{t("You stopped this answer.")}</p>
      )}
      {message.failure && (
        <FailureNotice failure={message.failure} isOwner={isOwner} onRetry={onRegenerate} />
      )}
      <div className="-ml-1.5 mt-1.5 flex items-center">
        {message.content.trim() && <CopyButton text={message.content} />}
        {onRegenerate && (
          <button
            type="button"
            className={ICON_BUTTON}
            onClick={onRegenerate}
            aria-label={t("Answer again")}
            title={t("Answer again")}
          >
            <RotateCcw size={14} />
          </button>
        )}
        <BranchPicker versions={versions} message={message} onSelect={onSelect} />
        {message.model && (
          <span className="ml-1.5 min-w-0 truncate text-xs text-[var(--muted-foreground)]">
            {message.model}
          </span>
        )}
      </div>
    </div>
  );
}

/** The answer being written, and one just written until all of it is on screen. */
export function LiveAnswer({
  text,
  steps,
  sources,
  cardActions,
  onShown,
}: {
  text: string;
  steps?: ToolStep[];
  sources?: SourceMap;
  /** Set while the answer waits for the learner. */
  cardActions?: CardActions;
  /** Set once the answer is complete: called when all of it is on screen. */
  onShown?: () => void;
}) {
  const { t } = useTranslation();
  const shown = useReveal(text, Boolean(onShown));
  const done = shown === text;
  useEffect(() => {
    if (done) onShown?.();
  }, [done, onShown]);
  // A tool or a card waits for the text before it.
  const shownSteps = useMemo(() => {
    if (done) return steps;
    const written = Array.from(shown).length;
    return steps?.filter((step) => step.offset <= written);
  }, [done, shown, steps]);
  return (
    <div aria-busy="true">
      <AnswerBody text={shown} steps={shownSteps} sources={sources} live cardActions={cardActions} />
      <p
        role="status"
        className="mt-2 flex items-center gap-2 text-sm text-[var(--muted-foreground)]"
      >
        <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-[var(--primary)]" />
        {cardActions ? t("Waiting for your answer") : text ? t("Writing…") : t("Thinking…")}
      </p>
    </div>
  );
}

/** The lines of a note a question was asked about. */
export function NoteSelectionChip({
  selection,
  className = "mb-1.5",
}: {
  selection: { name: string; lines: number };
  className?: string;
}) {
  const { t } = useTranslation();
  return (
    <span
      className={`inline-flex max-w-[85%] items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2 py-1 text-[12px] text-[var(--muted-foreground)] ${className}`}
    >
      <NotebookPen size={12} className="shrink-0" />
      <span className="truncate">
        {t(selection.lines === 1 ? "{{count}} line selected · {{name}}" : "{{count}} lines selected · {{name}}", {
          count: selection.lines,
          name: selection.name,
        })}
      </span>
    </span>
  );
}
