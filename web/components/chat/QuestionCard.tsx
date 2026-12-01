"use client";

import { useEffect, useRef, useState } from "react";
import { Check, MessageCircleQuestion } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { AskCard, AskQuestion } from "@/features/chat/protocol";
import type { CardReply } from "@/features/chat/steps";

const MAX_ANSWER = 2000;

interface Draft {
  picked: string[];
  own: string;
}

const EMPTY: Draft = { picked: [], own: "" };

function textOf(draft: Draft): string {
  return [...draft.picked, draft.own.trim()].filter(Boolean).join(", ");
}

/** Bring the rest of a card that is partly in view into view, its top at most at the top. */
function showWhole(card: HTMLElement) {
  const scroller = card.closest("[data-chat-scroller]");
  if (!scroller) return;
  const view = scroller.getBoundingClientRect();
  const box = card.getBoundingClientRect();
  if (box.top < view.top || box.top >= view.bottom || box.bottom <= view.bottom) return;
  scroller.scrollBy({
    top: Math.min(box.bottom - view.bottom, box.top - view.top),
    behavior: "smooth",
  });
}

/** The card while it waits for the learner. */
export interface CardActions {
  sending: boolean;
  refused: boolean;
  offline: boolean;
  onReply: (reply: CardReply) => void;
}

function Choices({
  question,
  draft,
  disabled,
  onChange,
}: {
  question: AskQuestion;
  draft: Draft;
  disabled: boolean;
  onChange: (draft: Draft) => void;
}) {
  const { t } = useTranslation();
  const toggle = (label: string) => {
    const on = draft.picked.includes(label);
    if (question.multi_select) {
      const picked = on ? draft.picked.filter((item) => item !== label) : [...draft.picked, label];
      onChange({ ...draft, picked });
    } else {
      onChange({ picked: on ? [] : [label], own: "" });
    }
  };
  return (
    <fieldset disabled={disabled} className="min-w-0">
      <legend className="mb-2 text-[15px] font-medium leading-6">
        {question.prompt}
        {question.multi_select && (
          <span className="ml-2 text-xs font-normal text-[var(--muted-foreground)]">
            {t("Pick one or more")}
          </span>
        )}
      </legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {question.options.map((option) => {
          const on = draft.picked.includes(option.label);
          return (
            <button
              key={option.label}
              type="button"
              aria-pressed={on}
              onClick={() => toggle(option.label)}
              className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-left text-sm transition-colors disabled:cursor-default disabled:opacity-60 ${
                on
                  ? "border-[var(--primary)] bg-[color-mix(in_srgb,var(--primary)_8%,transparent)]"
                  : "border-[var(--border)] enabled:hover:bg-[var(--accent)]"
              }`}
            >
              <span className="min-w-0 flex-1 break-words">
                <span className="font-medium">{option.label}</span>
                {option.description && (
                  <span className="mt-0.5 block text-[13px] leading-5 text-[var(--muted-foreground)]">
                    {option.description}
                  </span>
                )}
              </span>
              <Check
                size={15}
                className={`mt-0.5 shrink-0 text-[var(--primary)] ${on ? "" : "invisible"}`}
              />
            </button>
          );
        })}
      </div>
      {question.allow_free_text && (
        <input
          type="text"
          value={draft.own}
          maxLength={MAX_ANSWER}
          aria-label={t("Your own answer")}
          placeholder={question.placeholder || t("Your own answer")}
          onChange={(event) =>
            onChange({
              // With one answer to give, writing it replaces the one picked.
              picked: question.multi_select ? draft.picked : [],
              own: event.target.value,
            })
          }
          className="mt-2 w-full rounded-xl border border-[var(--border)] bg-transparent px-3 py-2 text-sm outline-none focus:border-[var(--ring)] disabled:opacity-60"
        />
      )}
    </fieldset>
  );
}

/** Questions the AI asks mid-answer: to be answered, or with what was answered. */
export function QuestionCard({
  card,
  reply,
  writing,
  actions,
}: {
  card: AskCard;
  reply?: CardReply;
  /** The model is still writing the questions. */
  writing: boolean;
  /** Set while the answer waits for this card. */
  actions?: CardActions;
}) {
  const { t } = useTranslation();
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const answers = card.questions.map((question) => ({
    questionId: question.id,
    text: textOf(drafts[question.id] ?? EMPTY),
  }));
  const form = useRef<HTMLFormElement>(null);
  const open = Boolean(actions) && !writing;
  useEffect(() => {
    if (open && form.current) showWhole(form.current);
  }, [open]);
  const frame = "my-4 rounded-2xl border border-[var(--border)] px-4 py-3";

  if (reply) {
    return (
      <dl className={`${frame} space-y-2 text-sm`}>
        {card.questions.map((question) => {
          const answer = reply.answers.find((item) => item.questionId === question.id);
          return (
            <div key={question.id}>
              <dt className="text-[var(--muted-foreground)]">{question.prompt}</dt>
              {reply.answers.length > 0 && (
                <dd className="break-words font-medium">{answer?.text.trim() || t("Skipped")}</dd>
              )}
            </div>
          );
        })}
        {reply.answers.length === 0 && (
          <dd className="whitespace-pre-wrap break-words font-medium">{reply.text}</dd>
        )}
      </dl>
    );
  }

  const disabled = !actions || writing || actions.sending || actions.offline;
  return (
    <form
      ref={form}
      className={frame}
      onSubmit={(event) => {
        event.preventDefault();
        if (!disabled && answers.some((answer) => answer.text)) {
          actions.onReply({ answers, text: "" });
        }
      }}
    >
      <p className="mb-3 flex items-start gap-2 text-[13px] text-[var(--muted-foreground)]">
        <MessageCircleQuestion size={15} className="mt-0.5 shrink-0" />
        {card.intro || t("Before answering, I need to know:")}
      </p>
      <div className="space-y-4">
        {card.questions.map((question) => (
          <Choices
            key={question.id}
            question={question}
            draft={drafts[question.id] ?? EMPTY}
            disabled={disabled}
            onChange={(draft) => setDrafts((current) => ({ ...current, [question.id]: draft }))}
          />
        ))}
      </div>
      {actions && !writing && (
        <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
          {actions.refused && (
            <span role="alert" className="mr-auto text-[13px] text-[var(--destructive)]">
              {t("This question is no longer waiting for an answer.")}
            </span>
          )}
          <button
            type="button"
            disabled={disabled}
            onClick={() =>
              actions.onReply({
                answers: card.questions.map((question) => ({ questionId: question.id, text: "" })),
                text: "",
              })
            }
            className="rounded-lg px-3 py-1.5 text-[13px] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] disabled:opacity-40"
          >
            {t("Let the AI decide")}
          </button>
          <button
            type="submit"
            disabled={disabled || !answers.some((answer) => answer.text)}
            className="rounded-lg bg-[var(--primary)] px-3 py-1.5 text-[13px] font-medium text-[var(--primary-foreground)] transition-opacity hover:opacity-90 disabled:opacity-40"
          >
            {actions.sending ? t("Sending…") : t("Send answers")}
          </button>
        </div>
      )}
      {!actions && !writing && (
        <p className="mt-3 text-[13px] text-[var(--muted-foreground)]">
          {t("This question is no longer waiting for an answer.")}
        </p>
      )}
    </form>
  );
}
