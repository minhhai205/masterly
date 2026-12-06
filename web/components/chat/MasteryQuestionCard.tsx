"use client";

/**
 * A question the tutor posed on a learning path.
 *
 * A rule down the left margin, the prompt, and lines to pick from: state is
 * carried by the rule and the option markers, never by a coloured panel. The
 * rule is neutral while it is the learner's move, then primary or destructive
 * once the answer is graded, and dashed when the question was set aside.
 */

import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import type { GradeResult, MasteryQuestion } from "@/features/chat/protocol";
import { ControlMarkdown, Markdown } from "./Markdown";

const DIFFICULTY: Record<string, string> = { easy: "Easy", medium: "Medium", hard: "Hard" };

type OptionState = "idle" | "picked" | "correct" | "wrong";

function OptionRow({
  option,
  state,
  disabled,
  onPick,
}: {
  option: { label: string; body: string };
  state: OptionState;
  disabled: boolean;
  onPick: () => void;
}) {
  const marker =
    state === "correct" || state === "picked"
      ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]"
      : state === "wrong"
        ? "border-[var(--destructive)] bg-[var(--destructive)] text-white"
        : "border-[var(--border)] text-[var(--muted-foreground)] group-hover:text-[var(--foreground)]";
  return (
    <button
      type="button"
      onClick={onPick}
      disabled={disabled}
      aria-pressed={state === "picked"}
      className={`group -mx-2 flex items-baseline gap-3 rounded-lg px-2 py-1.5 text-left transition-colors ${
        disabled ? "cursor-default" : "hover:bg-[var(--accent)]"
      }`}
    >
      <span
        className={`relative top-px flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[11px] font-semibold transition-colors ${marker}`}
      >
        {option.label}
      </span>
      <span
        className={`min-w-0 flex-1 [&_p]:my-0 [&>div]:text-sm [&>div]:leading-6 ${
          state === "wrong" ? "text-[var(--muted-foreground)]" : ""
        }`}
      >
        <ControlMarkdown text={option.body} />
      </span>
    </button>
  );
}

export function MasteryQuestionCard({
  question,
  grade,
  skipped,
  sentAnswer,
  open,
  onAnswer,
  onSkip,
}: {
  question: MasteryQuestion;
  /** The verdict, once the answer is graded. */
  grade?: GradeResult;
  /** The question was set aside without a verdict. */
  skipped?: boolean;
  /** What the learner sent from this card, when it was answered. */
  sentAnswer?: string;
  /** The card still takes an answer: it is the newest and nothing settled it. */
  open: boolean;
  onAnswer: (text: string) => boolean;
  onSkip: () => boolean;
}) {
  const { t } = useTranslation();
  const [picked, setPicked] = useState("");
  const [ownWords, setOwnWords] = useState(false);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (ownWords) area.current?.focus();
  }, [ownWords]);

  const hasChoices = question.options.length > 0;
  const writing = ownWords || !hasChoices;
  const answer = writing ? text.trim() : picked;
  const settled = Boolean(grade) || Boolean(skipped) || sentAnswer !== undefined;
  const locked = settled || !open || sending;
  const learnerAnswer = grade?.learner_answer || sentAnswer || "";

  const optionState = (label: string): OptionState => {
    if (grade) {
      if (label === grade.correct_label) return "correct";
      if (label === learnerAnswer && !grade.is_correct) return "wrong";
      return "idle";
    }
    if (settled) return label === learnerAnswer ? "picked" : "idle";
    return !writing && label === picked ? "picked" : "idle";
  };

  const meta = [
    question.objective.name,
    DIFFICULTY[question.difficulty] ? t(DIFFICULTY[question.difficulty]) : "",
    question.attempt > 1 ? t("Attempt {{count}}", { count: question.attempt }) : "",
  ].filter(Boolean);
  const rule = grade
    ? grade.is_correct
      ? "border-[var(--primary)]"
      : "border-[var(--destructive)]"
    : skipped
      ? "border-dashed border-[var(--border)]"
      : "border-[var(--border)]";

  const submit = () => {
    if (locked || !answer) return;
    setSending(true);
    if (!onAnswer(answer)) setSending(false);
  };
  const skip = () => {
    if (locked) return;
    setSending(true);
    if (!onSkip()) setSending(false);
  };

  return (
    <div className={`my-4 border-l-2 pl-4 transition-colors sm:pl-5 ${rule}`}>
      {meta.length > 0 && (
        <div className="text-xs leading-5 text-[var(--muted-foreground)]">{meta.join(" · ")}</div>
      )}
      <div className="mt-0.5 font-semibold [&_p]:my-0">
        <Markdown text={question.prompt} />
      </div>

      {hasChoices && (
        <div className="mt-2.5 flex flex-col gap-0.5">
          {question.options.map((option) => (
            <OptionRow
              key={option.label}
              option={option}
              state={optionState(option.label)}
              disabled={locked}
              onPick={() => {
                setOwnWords(false);
                setPicked(option.label);
              }}
            />
          ))}
        </div>
      )}

      {sentAnswer !== undefined && !hasChoices && !grade && (
        <p className="mt-2 whitespace-pre-wrap break-words text-sm">{sentAnswer}</p>
      )}
      {grade && !hasChoices && (
        <p className="mt-2 whitespace-pre-wrap break-words text-sm">{grade.learner_answer}</p>
      )}

      {question.allow_free_text && !settled && open && (
        <div className="mt-1.5">
          {writing ? (
            <textarea
              ref={area}
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder={t("Write your answer…")}
              aria-label={t("Write your answer…")}
              rows={hasChoices ? 2 : 3}
              disabled={locked}
              className="w-full resize-y rounded-lg border border-[var(--border)] bg-transparent px-2.5 py-2 text-sm leading-6 outline-none focus:border-[var(--ring)] disabled:opacity-60"
            />
          ) : (
            <button
              type="button"
              onClick={() => setOwnWords(true)}
              disabled={locked}
              className="-mx-2 flex items-baseline gap-3 rounded-lg px-2 py-1.5 text-left text-[13px] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
            >
              <span className="relative top-px flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-dashed border-[var(--border)] text-[11px] font-semibold">
                +
              </span>
              {t("Answer in my own words")}
            </button>
          )}
        </div>
      )}

      {grade && (
        <div className="mt-3 border-t border-[var(--border)] pt-2.5 text-[13px] leading-6">
          <span
            className={`font-semibold ${
              grade.is_correct ? "text-[var(--primary)]" : "text-[var(--destructive)]"
            }`}
          >
            {grade.is_correct ? t("Correct") : t("Not quite")}
          </span>
          {!grade.is_correct && grade.correct_label && (
            <span>
              {" · "}
              {t("Answer: {{label}}", { label: grade.correct_label })}
            </span>
          )}
          {grade.explanation && (
            <div className="mt-1 text-[var(--muted-foreground)] [&>div]:text-[13px] [&>div]:leading-6 [&_p]:my-0">
              <Markdown text={grade.explanation} />
            </div>
          )}
        </div>
      )}

      {!settled && open ? (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-[var(--muted-foreground)]">
            {sending
              ? t("Sending your answer…")
              : hasChoices
                ? t("Pick the option you think is right.")
                : t("Write your answer to continue.")}
          </span>
          <div className="flex shrink-0 items-center gap-1">
            <button
              type="button"
              onClick={skip}
              disabled={locked}
              className="rounded-md px-2 py-1.5 text-xs text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)] disabled:opacity-40"
            >
              {t("Skip this one")}
            </button>
            <button
              type="button"
              onClick={submit}
              disabled={locked || !answer}
              className="rounded-md bg-[var(--primary)] px-3 py-1.5 text-xs font-medium text-[var(--primary-foreground)] transition-opacity hover:opacity-90 disabled:opacity-40"
            >
              {t("Submit")}
            </button>
          </div>
        </div>
      ) : skipped ? (
        <p className="mt-2.5 text-xs text-[var(--muted-foreground)]">
          {t("Skipped — no attempt was recorded for this question.")}
        </p>
      ) : sentAnswer !== undefined && !grade ? (
        <p className="mt-2.5 text-xs text-[var(--muted-foreground)]">
          {t("Answer submitted — your tutor is checking it.")}
        </p>
      ) : null}
    </div>
  );
}
