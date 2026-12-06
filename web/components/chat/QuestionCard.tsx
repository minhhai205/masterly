"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Pencil } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { AskCard, AskQuestion } from "@/features/chat/protocol";
import type { CardReply } from "@/features/chat/steps";

const MAX_ANSWER = 2000;

const SHELL =
  "my-3 rounded-xl border border-[var(--border)] bg-[var(--card)] shadow-[0_1px_2px_rgba(0,0,0,0.04),0_4px_14px_rgba(0,0,0,0.04)]";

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
  if (reply) return <AnsweredCard card={card} reply={reply} />;
  return <OpenCard card={card} writing={writing} actions={actions} />;
}

/**
 * One question at a time, its options a numbered list with writing your own
 * answer as the last row. Picking the one answer of a question moves on to the
 * next unanswered one; skipping the last question sends the card.
 */
function OpenCard({
  card,
  writing,
  actions,
}: {
  card: AskCard;
  writing: boolean;
  actions?: CardActions;
}) {
  const { t } = useTranslation();
  const questions = card.questions;
  const total = questions.length;
  // Labels picked per question: at most one unless the question takes several.
  const [picks, setPicks] = useState<Record<string, string[]>>({});
  // What was written per question, kept while options are picked and tabs change.
  const [own, setOwn] = useState<Record<string, string>>({});
  // Whether writing is the chosen answer of a question.
  const [ownChosen, setOwnChosen] = useState<Record<string, boolean>>({});
  const [activeIdx, setActiveIdx] = useState(0);
  const locked = !actions || writing || actions.sending || actions.offline;
  const active = questions[activeIdx] ?? questions[0];

  const answers = useMemo(() => {
    const out: Record<string, string> = {};
    for (const question of questions) {
      const picked = picks[question.id] ?? [];
      const written = ownChosen[question.id] ? (own[question.id] ?? "").trim() : "";
      out[question.id] = question.multi_select
        ? [...picked, written].filter(Boolean).join(", ")
        : ownChosen[question.id]
          ? written
          : (picked[0] ?? "");
    }
    return out;
  }, [questions, picks, own, ownChosen]);
  const allAnswered = questions.every((question) => answers[question.id].trim());

  const send = useCallback(
    (table: Record<string, string>) => {
      if (locked || !actions) return;
      actions.onReply({
        answers: questions.map((question) => ({
          questionId: question.id,
          text: (table[question.id] ?? "").trim(),
        })),
        text: "",
      });
    },
    [locked, actions, questions],
  );

  const pick = useCallback(
    (question: AskQuestion, label: string) => {
      const id = question.id;
      if (question.multi_select) {
        setPicks((current) => {
          const picked = current[id] ?? [];
          return {
            ...current,
            [id]: picked.includes(label) ? picked.filter((item) => item !== label) : [...picked, label],
          };
        });
        return;
      }
      setPicks((current) => ({ ...current, [id]: [label] }));
      setOwnChosen((current) => ({ ...current, [id]: false }));
      // The question is answered: go on to the next one still open.
      for (let step = 1; step < total; step++) {
        const next = (activeIdx + step) % total;
        if (questions[next].id !== id && !answers[questions[next].id].trim()) {
          setActiveIdx(next);
          break;
        }
      }
    },
    [total, activeIdx, questions, answers],
  );

  const chooseOwn = useCallback((question: AskQuestion) => {
    setOwnChosen((current) => ({ ...current, [question.id]: true }));
    if (!question.multi_select) setPicks((current) => ({ ...current, [question.id]: [] }));
  }, []);

  const skip = useCallback(() => {
    if (locked || !active) return;
    const id = active.id;
    setPicks((current) => ({ ...current, [id]: [] }));
    setOwnChosen((current) => ({ ...current, [id]: false }));
    // Only forward, so two skipped questions cannot send the card back and forth.
    for (let next = activeIdx + 1; next < total; next++) {
      if (!answers[questions[next].id].trim()) {
        setActiveIdx(next);
        return;
      }
    }
    send({ ...answers, [id]: "" });
  }, [locked, active, activeIdx, total, questions, answers, send]);

  // Number keys pick the option with that number, unless something is being typed.
  useEffect(() => {
    if (locked || !active || active.options.length === 0) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)))
        return;
      const number = Number(event.key);
      if (!Number.isInteger(number) || number < 1 || number > active.options.length) return;
      event.preventDefault();
      pick(active, active.options[number - 1].label);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [locked, active, pick]);

  const shell = useRef<HTMLDivElement>(null);
  const open = Boolean(actions) && !writing;
  useEffect(() => {
    if (open && shell.current) showWhole(shell.current);
  }, [open]);

  const refused = Boolean(actions?.refused);
  const status = writing
    ? t("Writing the question…")
    : actions?.sending
      ? t("Sending your answers…")
      : refused || !actions
        ? t("This question is no longer waiting for an answer.")
        : null;

  return (
    <div ref={shell} className={`${SHELL} px-3.5 py-3`}>
      {(card.intro || total === 0) && (
        <div className="text-[12.5px] leading-snug text-[var(--muted-foreground)]">
          {card.intro || t("Please answer to continue.")}
        </div>
      )}
      {status && (
        <div
          role={refused ? "alert" : undefined}
          className={`mt-0.5 text-[11px] ${refused ? "text-[var(--destructive)]" : "text-[var(--muted-foreground)]"}`}
        >
          {status}
        </div>
      )}

      {total > 1 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {questions.map((question, index) => {
            const current = index === activeIdx;
            const answered = answers[question.id].trim().length > 0;
            return (
              <button
                key={question.id}
                type="button"
                onClick={() => setActiveIdx(index)}
                disabled={locked}
                className={`flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11.5px] font-medium transition-all disabled:cursor-not-allowed disabled:opacity-60 ${
                  current
                    ? "border-[var(--foreground)]/35 bg-[color-mix(in_srgb,var(--foreground)_5%,transparent)] text-[var(--foreground)]"
                    : "border-[var(--border)] bg-transparent text-[var(--muted-foreground)] hover:border-[var(--foreground)]/25 hover:text-[var(--foreground)]"
                }`}
              >
                <span
                  className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] ${
                    answered
                      ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
                      : "bg-[var(--muted)]/60 text-[var(--muted-foreground)]"
                  }`}
                >
                  {answered ? "✓" : index + 1}
                </span>
                <span className="max-w-[160px] truncate">{question.header || question.prompt}</span>
              </button>
            );
          })}
        </div>
      )}

      {active ? (
        <QuestionBody
          key={active.id}
          question={active}
          picked={picks[active.id] ?? []}
          own={own[active.id] ?? ""}
          ownChosen={Boolean(ownChosen[active.id])}
          locked={locked}
          spaced={Boolean(card.intro) || status !== null || total > 1}
          onPick={(label) => pick(active, label)}
          onChooseOwn={() => chooseOwn(active)}
          onOwnChange={(text) => {
            setOwn((current) => ({ ...current, [active.id]: text }));
            setOwnChosen((current) => ({ ...current, [active.id]: true }));
          }}
        />
      ) : (
        // Stands in for the question and its first option while they are written.
        <div className="mt-2 flex flex-col gap-1.5" aria-hidden>
          <div className="h-4 w-2/3 animate-pulse rounded bg-[color-mix(in_srgb,var(--foreground)_8%,transparent)]" />
          <div className="h-9 w-full animate-pulse rounded-xl bg-[color-mix(in_srgb,var(--foreground)_5%,transparent)]" />
        </div>
      )}

      <div className="mt-2 flex items-center justify-between gap-2 border-t border-[var(--border)]/60 pt-2">
        <div className="flex min-w-0 flex-1 items-center">
          {total > 1 && activeIdx > 0 ? (
            <button
              type="button"
              onClick={() => setActiveIdx((index) => Math.max(0, index - 1))}
              disabled={locked}
              className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-transparent px-2 py-1 text-[12px] font-medium text-[var(--foreground)] transition-colors hover:border-[var(--foreground)]/30 hover:bg-[color-mix(in_srgb,var(--foreground)_4%,transparent)] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft size={14} strokeWidth={2} />
              <span>{t("Previous question")}</span>
            </button>
          ) : (
            <div className="text-[11.5px] text-[var(--muted-foreground)]">
              {writing || total < 2
                ? null
                : allAnswered
                  ? t("All questions answered.")
                  : t("Unanswered questions will be submitted as skipped.")}
            </div>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          {active && (
            <button
              type="button"
              onClick={skip}
              disabled={locked}
              className="rounded-md border border-[var(--border)] px-2 py-1 text-[12px] font-medium text-[var(--muted-foreground)] transition-colors hover:border-[var(--foreground)]/30 hover:text-[var(--foreground)] disabled:cursor-not-allowed disabled:opacity-40"
            >
              {t("Skip")}
            </button>
          )}
          {total > 1 && activeIdx < total - 1 ? (
            <button
              type="button"
              onClick={() => setActiveIdx((index) => Math.min(total - 1, index + 1))}
              disabled={locked}
              className="inline-flex items-center gap-1 rounded-md bg-[var(--primary)] px-2.5 py-1 text-[12px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <span>{t("Next question")}</span>
              <ChevronRight size={14} strokeWidth={2} />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => send(answers)}
              disabled={locked}
              className="rounded-md bg-[var(--primary)] px-2.5 py-1 text-[12px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {total > 1 ? t("Submit answers") : t("Submit")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

/** One question: its prompt, its numbered options, and writing your own as the last row. */
function QuestionBody({
  question,
  picked,
  own,
  ownChosen,
  locked,
  spaced,
  onPick,
  onChooseOwn,
  onOwnChange,
}: {
  question: AskQuestion;
  picked: string[];
  own: string;
  ownChosen: boolean;
  locked: boolean;
  /** Something above (intro, status, tabs) needs clearing. */
  spaced: boolean;
  onPick: (label: string) => void;
  onChooseOwn: () => void;
  onOwnChange: (text: string) => void;
}) {
  const { t } = useTranslation();
  const field = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (ownChosen) field.current?.focus();
  }, [ownChosen]);
  const row =
    "group -mx-1.5 flex w-[calc(100%+0.75rem)] gap-2.5 rounded-lg px-1.5 py-1 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60";
  const badge = "flex h-6 w-6 shrink-0 items-center justify-center rounded-md";

  return (
    <>
      <div className={`${spaced ? "mt-1.5 " : ""}text-[15px] font-medium leading-snug text-[var(--foreground)]`}>
        {question.prompt}
        {question.multi_select && (
          <span className="ml-1.5 text-[11px] font-normal text-[var(--muted-foreground)]">
            {t("Select all that apply.")}
          </span>
        )}
      </div>

      {question.options.length > 0 && (
        <div className="mt-1.5 flex flex-col">
          {question.options.map((option, index) => {
            const on = question.multi_select
              ? picked.includes(option.label)
              : !ownChosen && picked[0] === option.label;
            return (
              <button
                key={`${index}-${option.label}`}
                type="button"
                onClick={() => !locked && onPick(option.label)}
                disabled={locked}
                aria-pressed={on}
                className={`${row} items-start ${
                  on
                    ? "bg-[color-mix(in_srgb,var(--foreground)_6%,transparent)]"
                    : locked
                      ? ""
                      : "hover:bg-[color-mix(in_srgb,var(--foreground)_3.5%,transparent)]"
                }`}
              >
                <span
                  className={`${badge} text-[12px] font-semibold tabular-nums transition-colors ${
                    on
                      ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
                      : "bg-[color-mix(in_srgb,var(--foreground)_6%,transparent)] text-[var(--muted-foreground)] group-hover:text-[var(--foreground)]"
                  }`}
                >
                  {question.multi_select && on ? "✓" : index + 1}
                </span>
                <span className="min-w-0 flex-1 break-words pt-0.5">
                  <span className="block text-[14px] font-medium leading-snug text-[var(--foreground)]">
                    {option.label}
                  </span>
                  {option.description && (
                    <span className="mt-0.5 block text-[12.5px] leading-snug text-[var(--muted-foreground)]">
                      {option.description}
                    </span>
                  )}
                </span>
              </button>
            );
          })}
        </div>
      )}

      {question.allow_free_text && (
        <div className={question.options.length > 0 ? "" : "mt-1.5"}>
          {ownChosen ? (
            <div className="flex min-w-0 items-start gap-2.5 py-1">
              <span className={`${badge} bg-[var(--primary)] text-[var(--primary-foreground)]`}>
                <Pencil size={13} strokeWidth={2} />
              </span>
              <textarea
                ref={field}
                value={own}
                maxLength={MAX_ANSWER}
                onChange={(event) => onOwnChange(event.target.value)}
                placeholder={question.placeholder ?? t("Type your reply…")}
                rows={2}
                disabled={locked}
                className="min-h-[1.5rem] w-full resize-y bg-transparent pt-0.5 text-[14px] leading-snug text-[var(--foreground)] outline-none placeholder:text-[var(--muted-foreground)]/80 disabled:opacity-60"
              />
            </div>
          ) : (
            <button
              type="button"
              onClick={() => !locked && onChooseOwn()}
              disabled={locked}
              className={`${row} items-center hover:bg-[color-mix(in_srgb,var(--foreground)_3.5%,transparent)]`}
            >
              <span
                className={`${badge} bg-[color-mix(in_srgb,var(--foreground)_6%,transparent)] text-[var(--muted-foreground)] group-hover:text-[var(--foreground)]`}
              >
                <Pencil size={13} strokeWidth={2} />
              </span>
              <span className="truncate text-[14px] text-[var(--muted-foreground)] group-hover:text-[var(--foreground)]">
                {own.trim() ? t("Other: {{text}}", { text: own.trim() }) : t("Something else…")}
              </span>
            </button>
          )}
        </div>
      )}
    </>
  );
}

/** The same shell once answered: each question muted, its answer below it. */
function AnsweredCard({ card, reply }: { card: AskCard; reply: CardReply }) {
  const { t } = useTranslation();
  return (
    <div className={`${SHELL} space-y-2 px-3.5 py-2.5`}>
      {card.questions.map((question) => {
        const answer = reply.answers.find((item) => item.questionId === question.id)?.text.trim();
        return (
          <div key={question.id} className="space-y-0.5">
            <div className="text-[12.5px] leading-snug text-[var(--muted-foreground)]">{question.prompt}</div>
            {reply.answers.length > 0 && (
              <div className="break-words text-[14px] font-medium leading-snug text-[var(--foreground)]">
                {answer || (
                  <span className="font-normal italic text-[var(--muted-foreground)]/70">{t("(skipped)")}</span>
                )}
              </div>
            )}
          </div>
        );
      })}
      {reply.answers.length === 0 && (
        // Answered by a message in the composer instead of the card.
        <div className="whitespace-pre-wrap break-words text-[14px] font-medium leading-snug text-[var(--foreground)]">
          {reply.text}
        </div>
      )}
    </div>
  );
}
