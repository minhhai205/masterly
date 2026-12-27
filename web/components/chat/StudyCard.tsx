"use client";

/**
 * A question of a learning path, with its verdict once it is answered.
 *
 * A rule down the left margin carries the state: neutral while it is the
 * learner's move, then primary, amber or destructive once the answer is graded,
 * and dashed when the question does not count.
 */

import { useState, type ReactNode } from "react";
import { Check, Minus, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { GradedIdea, StudyGrade, StudyQuestion } from "@/features/chat/protocol";
import { useQuestionCards } from "@/features/chat/question-cards";
import { ControlMarkdown, Markdown } from "./Markdown";

const LABELS = "ABCD";
/** What is being written on each card, kept while a hint moves the card down. */
const drafts = new Map<string, string>();

const QUIET =
  "rounded-md px-2 py-1.5 text-xs text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)] disabled:opacity-40";
const FIELD =
  "w-full rounded-lg border border-[var(--border)] bg-transparent px-2.5 py-2 text-sm leading-6 outline-none focus:border-[var(--ring)] disabled:opacity-60";

type OptionState = "idle" | "picked" | "correct" | "wrong";

function OptionRow({
  label,
  text,
  state,
  disabled,
  onPick,
}: {
  label: string;
  text: string;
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
        {label}
      </span>
      <span
        className={`min-w-0 flex-1 [&_p]:my-0 [&>div]:text-sm [&>div]:leading-6 ${
          state === "wrong" ? "text-[var(--muted-foreground)]" : ""
        }`}
      >
        <ControlMarkdown text={text} />
      </span>
    </button>
  );
}

function Idea({ idea }: { idea: GradedIdea }) {
  const { t } = useTranslation();
  const [Icon, tone, label] =
    idea.verdict === "yes"
      ? [Check, "text-[var(--primary)]", t("You have this")]
      : idea.verdict === "wrong"
        ? [X, "text-[var(--destructive)]", t("Not right")]
        : [Minus, "text-amber-600 dark:text-amber-400", t("Missing")];
  return (
    <li className="flex items-start gap-2">
      <Icon size={14} aria-label={label} className={`mt-[5px] shrink-0 ${tone}`} />
      <div className="min-w-0 flex-1 [&>div]:text-[13px] [&>div]:leading-6 [&_p]:my-0">
        <Markdown text={idea.text} />
        {idea.said && idea.verdict !== "missing" && (
          <p className="text-[12px] leading-5 text-[var(--muted-foreground)]">
            {t("You wrote: “{{text}}”", { text: idea.said })}
          </p>
        )}
        {idea.misconception && (
          <p className="text-[12.5px] leading-5 text-[var(--destructive)]">{idea.misconception}</p>
        )}
      </div>
    </li>
  );
}

/** The result, idea by idea where there are several, then the answer and why. */
function Verdict({ question, grade }: { question: StudyQuestion; grade: StudyGrade }) {
  const { t } = useTranslation();
  const block = "mt-1 [&>div]:text-[13px] [&>div]:leading-6 [&_p]:my-0";
  if (grade.status === "void") {
    return (
      <div className="mt-3 border-t border-[var(--border)] pt-2.5 text-[13px] leading-6">
        <span className="font-semibold">{t("This question was faulty and does not count.")}</span>
        {grade.why && <p className="text-[var(--muted-foreground)]">{grade.why}</p>}
      </div>
    );
  }
  const [label, tone] =
    grade.result === "correct"
      ? [t("Correct"), "text-[var(--primary)]"]
      : grade.result === "partial"
        ? [t("Partly right"), "text-amber-700 dark:text-amber-300"]
        : [t("Not quite"), "text-[var(--destructive)]"];
  return (
    <div className="mt-3 border-t border-[var(--border)] pt-2.5 text-[13px] leading-6">
      <span className={`font-semibold ${tone}`}>{label}</span>
      {grade.assisted && grade.result !== "incorrect" && (
        <span className="text-[var(--muted-foreground)]"> · {t("Not counted, because you had help")}</span>
      )}
      {grade.withheld ? (
        <p className="text-[var(--muted-foreground)]">
          {t("Another question on the same concept comes first, then you see what was missing.")}
        </p>
      ) : (
        <>
          {Boolean(grade.ideas?.length) && (
            <ul className="mt-1 space-y-1">
              {grade.ideas?.map((idea, index) => <Idea key={index} idea={idea} />)}
            </ul>
          )}
          {!grade.ideas?.length &&
            grade.misconceptions?.map((text) => (
              <p key={text} className="text-[var(--destructive)]">
                {text}
              </p>
            ))}
          {question.type !== "choice" && grade.result !== "correct" && grade.answer && (
            <div className={block}>
              <span className="font-medium">{t("Answer")}</span>
              <Markdown text={grade.answer} />
            </div>
          )}
          {grade.explanation && (
            <div className={`${block} text-[var(--muted-foreground)]`}>
              <Markdown text={grade.explanation} />
            </div>
          )}
          {grade.quote && (
            <p className="mt-1.5 border-l-2 border-[var(--border)] pl-2.5 text-[12px] leading-5 text-[var(--muted-foreground)]">
              “{grade.quote}”{grade.page ? ` · ${t("Page {{n}}", { n: grade.page })}` : ""}
            </p>
          )}
        </>
      )}
    </div>
  );
}

/** A question as it was put and what became of it, without anything to press. */
export function StudyCardView({
  question,
  grade,
  meta,
  options,
  children,
}: {
  question: StudyQuestion;
  grade?: StudyGrade;
  meta: string[];
  options?: { picked: string; disabled: boolean; onPick: (text: string) => void };
  children?: ReactNode;
}) {
  const { t } = useTranslation();
  const settled = grade !== undefined && grade.status !== "waiting";
  const rule = !settled
    ? "border-[var(--border)]"
    : grade.status === "void"
      ? "border-dashed border-[var(--border)]"
      : grade.result === "correct"
        ? "border-[var(--primary)]"
        : grade.result === "partial"
          ? "border-amber-500"
          : "border-[var(--destructive)]";
  const optionState = (text: string): OptionState => {
    if (settled && grade.answer !== undefined) {
      if (text === grade.answer) return "correct";
      return text === grade.response ? "wrong" : "idle";
    }
    return text === (settled ? grade.response : options?.picked) ? "picked" : "idle";
  };
  return (
    <div
      data-question={question.question_id}
      className={`my-4 border-l-2 pl-4 transition-colors sm:pl-5 ${rule}`}
    >
      {meta.length > 0 && (
        <div className="text-xs leading-5 text-[var(--muted-foreground)]">{meta.join(" · ")}</div>
      )}
      <div className="mt-0.5 font-semibold [&_p]:my-0">
        <Markdown text={question.prompt} />
      </div>
      {question.type === "choice" && (
        <div className="mt-2.5 flex flex-col gap-0.5">
          {question.options.map((text, index) => (
            <OptionRow
              key={text}
              label={LABELS[index] ?? ""}
              text={text}
              state={optionState(text)}
              disabled={options?.disabled ?? true}
              onPick={() => options?.onPick(text)}
            />
          ))}
        </div>
      )}
      {grade && (grade.response === null ? grade.status === "done" : question.type !== "choice") && (
        <p className="mt-2 whitespace-pre-wrap break-words text-sm">
          {grade.response ?? (
            <span className="text-[var(--muted-foreground)]">{t("You said you do not know.")}</span>
          )}
        </p>
      )}
      {settled && <Verdict question={question} grade={grade} />}
      {children}
    </div>
  );
}

/** Something said about the question before it is looked at again. */
function Remark({
  label,
  placeholder,
  disabled,
  onSend,
  onCancel,
}: {
  label: string;
  placeholder: string;
  disabled: boolean;
  onSend: (text: string) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  return (
    <div className="mt-2.5">
      <textarea
        autoFocus
        rows={2}
        maxLength={1000}
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder={placeholder}
        aria-label={placeholder}
        className={`${FIELD} resize-y`}
      />
      <div className="mt-1.5 flex justify-end gap-1">
        <button type="button" className={QUIET} onClick={onCancel}>
          {t("Cancel")}
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={() => onSend(text.trim())}
          className="rounded-md border border-[var(--border)] px-3 py-1.5 text-xs font-medium transition-colors hover:bg-[var(--accent)] disabled:opacity-40"
        >
          {label}
        </button>
      </div>
    </div>
  );
}

export function useQuestionMeta() {
  const { t } = useTranslation();
  return (question: Pick<StudyQuestion, "purpose"> & Partial<StudyQuestion>): string[] => {
    const place = question.total
      ? t("Question {{n}} of {{total}}", { n: question.number, total: question.total })
      : "";
    const purpose = {
      practice: "",
      final: t("End of the part"),
      review: t("Review"),
      probe: t("Checking what you know"),
    }[question.purpose];
    return [purpose, place, question.concept?.name ?? ""].filter(Boolean);
  };
}

/** The question in a conversation: answered, asked about and disputed here. */
export function StudyCard({ question }: { question: StudyQuestion }) {
  const { t } = useTranslation();
  const cards = useQuestionCards();
  const metaOf = useQuestionMeta();
  const id = question.question_id;
  const grade = cards?.grades.get(id);
  const [text, setText] = useState(() => drafts.get(id) ?? "");
  const [remark, setRemark] = useState<"report" | "regrade" | null>(null);

  const open = cards?.open === id;
  const canSend = Boolean(cards?.canSend);
  const locked = !open || !canSend;
  const settled = grade !== undefined && grade.status !== "waiting";
  const act = (
    action: "answer" | "unknown" | "hint" | "report" | "regrade" | "later",
    content: string,
    said = "",
  ) => {
    const target = action === "later" ? { concept_id: question.concept.id } : { question_id: id };
    if (cards?.act({ action, ...target, ...(said ? { text: said } : {}) }, content)) setRemark(null);
  };
  const write = (value: string) => {
    setText(value);
    drafts.set(id, value);
  };
  const submit = () => {
    const answer = text.trim();
    if (locked || !answer) return;
    drafts.delete(id);
    act("answer", answer, answer);
  };
  const label = t("Write your answer…");
  const meta = metaOf(question);
  if (question.assisted && !settled) meta.push(t("With help"));

  return (
    <StudyCardView
      question={question}
      grade={grade}
      meta={meta}
      options={{ picked: text, disabled: locked, onPick: write }}
    >
      {!settled && question.unclear.length > 0 && (
        <p className="mt-2 text-[13px] leading-5 text-amber-700 dark:text-amber-300">
          {t("Add a sentence to say what you mean. It is graded together with what you wrote.")}
        </p>
      )}
      {!settled && open && question.type === "short" && (
        <input
          value={text}
          onChange={(event) => write(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.nativeEvent.isComposing) submit();
          }}
          maxLength={4000}
          placeholder={label}
          aria-label={label}
          disabled={locked}
          className={`${FIELD} mt-2.5`}
        />
      )}
      {!settled && open && question.type === "open" && (
        <textarea
          value={text}
          onChange={(event) => write(event.target.value)}
          rows={question.unclear.length ? 2 : 4}
          maxLength={4000}
          placeholder={label}
          aria-label={label}
          disabled={locked}
          className={`${FIELD} mt-2.5 resize-y`}
        />
      )}
      {!settled && open && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <div className="-ml-2 flex flex-wrap items-center gap-0.5">
            <button
              type="button"
              disabled={locked}
              className={QUIET}
              onClick={() => act("unknown", t("I don't know."))}
            >
              {t("I don't know")}
            </button>
            {question.purpose !== "review" && (
              <button
                type="button"
                disabled={locked}
                className={QUIET}
                title={t("A right answer after a hint is not counted.")}
                onClick={() => act("hint", t("Give me a hint."))}
              >
                {t("Hint")}
              </button>
            )}
            {question.can_defer && (
              <button
                type="button"
                disabled={locked}
                className={QUIET}
                onClick={() =>
                  act("later", t("Leave {{name}} for later.", { name: question.concept.name }))
                }
              >
                {t("Leave the concept for later")}
              </button>
            )}
            <button type="button" disabled={locked} className={QUIET} onClick={() => setRemark("report")}>
              {t("Question is wrong")}
            </button>
          </div>
          <button
            type="button"
            onClick={submit}
            disabled={locked || !text.trim()}
            className="rounded-md bg-[var(--primary)] px-3 py-1.5 text-xs font-medium text-[var(--primary-foreground)] transition-opacity hover:opacity-90 disabled:opacity-40"
          >
            {t("Submit")}
          </button>
        </div>
      )}
      {settled && !remark && grade.status === "done" && !grade.withheld && (
        <div className="-ml-2 mt-1.5 flex flex-wrap gap-0.5">
          {grade.can_regrade && (
            <button type="button" disabled={!canSend} className={QUIET} onClick={() => setRemark("regrade")}>
              {t("Grade again")}
            </button>
          )}
          <button type="button" disabled={!canSend} className={QUIET} onClick={() => setRemark("report")}>
            {t("Question is wrong")}
          </button>
        </div>
      )}
      {remark && (
        <Remark
          label={remark === "report" ? t("Check the question") : t("Grade again")}
          placeholder={
            remark === "report"
              ? t("What is wrong with it? (optional)")
              : t("Where does your answer say it? (optional)")
          }
          disabled={!canSend}
          onCancel={() => setRemark(null)}
          onSend={(said) =>
            act(
              remark,
              said || (remark === "report" ? t("I think this question is wrong.") : t("Please grade my answer again.")),
              said,
            )
          }
        />
      )}
    </StudyCardView>
  );
}
