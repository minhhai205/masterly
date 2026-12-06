"use client";

import { useMemo } from "react";
import {
  ChevronRight,
  FileText,
  Globe,
  Library,
  ListTree,
  Loader2,
  NotebookPen,
  TriangleAlert,
} from "lucide-react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";

import {
  citedSources,
  isDocument,
  NO_SOURCES,
  placeOf,
  siteOf,
  type SourceMap,
} from "@/features/chat/citations";
import type { Source } from "@/features/chat/protocol";
import { useQuestionCards } from "@/features/chat/question-cards";
import { answerParts, openCard, TUTOR_TOOLS, type ToolStep } from "@/features/chat/steps";
import { Markdown } from "./Markdown";
import { MasteryQuestionCard } from "./MasteryQuestionCard";
import { QuestionCard, type CardActions } from "./QuestionCard";

function SourceLink({ source }: { source: Source }) {
  const { t } = useTranslation();
  const where = isDocument(source) ? placeOf(source, t) : siteOf(source.url);
  return (
    <a
      href={source.url}
      target="_blank"
      rel="noopener noreferrer"
      className="flex min-w-0 items-baseline gap-2 rounded-md px-1.5 py-1 text-[13px] transition-colors hover:bg-[var(--accent)]"
    >
      <span className="w-5 shrink-0 text-right text-xs text-[var(--muted-foreground)]">
        {source.number}
      </span>
      <span className="truncate">{source.title || source.url}</span>
      {where && <span className="shrink-0 text-xs text-[var(--muted-foreground)]">{where}</span>}
    </a>
  );
}

/** Running, done, failed or stopped, for each of the tutor's tools. */
const TUTOR_LABELS: Record<string, [string, string, string, string]> = {
  mastery_status: [
    "Reading the learning path…",
    "Read the learning path",
    "Could not read the learning path",
    "Stopped reading the learning path",
  ],
  mastery_profile: [
    "Noting what you said about yourself…",
    "Noted what you said about yourself",
    "Could not note what you said about yourself",
    "Stopped noting what you said about yourself",
  ],
  mastery_build: [
    "Designing the outline…",
    "Designed the outline",
    "Could not save the outline",
    "Stopped designing the outline",
  ],
  mastery_revise: [
    "Revising part of the outline…",
    "Revised part of the outline",
    "Could not revise the outline",
    "Stopped revising the outline",
  ],
  mastery_quiz: [
    "Posing a question…",
    "Posed a question",
    "Could not pose the question",
    "Stopped posing the question",
  ],
  mastery_grade: [
    "Grading your answer…",
    "Graded your answer",
    "Could not grade the answer",
    "Stopped grading the answer",
  ],
  mastery_assess: [
    "Judging your explanation…",
    "Judged your explanation",
    "Could not record the judgement",
    "Stopped judging your explanation",
  ],
  mastery_repair_question: [
    "Repairing the question…",
    "Repaired the question",
    "Could not repair the question",
    "Stopped repairing the question",
  ],
  mastery_defer_objective: [
    "Leaving this point for later…",
    "Left this point for later",
    "Could not leave this point for later",
    "Stopped leaving this point for later",
  ],
  mastery_mode: [
    "Changing the mode…",
    "Changed the mode",
    "Could not change the mode",
    "Stopped changing the mode",
  ],
  mastery_skip_question: [
    "Setting the question aside…",
    "Set the question aside",
    "Could not set the question aside",
    "Stopped setting the question aside",
  ],
};

function stepLabel(step: ToolStep, page: string, t: TFunction): string {
  const tutor = TUTOR_LABELS[step.tool];
  if (tutor) {
    const [running, done, failed, stopped] = tutor;
    return t({ running, done, failed, stopped }[step.state]);
  }
  if (step.tool === "note_edit") {
    if (step.state === "running") return t("Editing your note…");
    if (step.state === "stopped") return t("Stopped editing your note");
    if (step.state === "failed") {
      return step.note?.status === "changed"
        ? t("Left your note as it is: you changed that part meanwhile")
        : t("Could not change your note");
    }
    if (step.note?.action === "append") return t("Added to your note");
    if (step.note?.action === "rewrite") return t("Rewrote your note");
    return t("Edited your note");
  }
  if (step.tool === "read_attachment") {
    const name = step.attachment ?? "";
    if (step.state === "failed") return t("Could not read the attachment");
    if (step.state === "running") return t("Reading the attachment…");
    if (step.state === "stopped") return t("Stopped reading the attachment");
    return t("Read {{page}}", { page: name });
  }
  if (step.tool === "knowledge_search") {
    const query = step.input;
    if (step.state === "failed") return t("Could not search the documents");
    if (step.state === "running") return t("Searching the documents for “{{query}}”…", { query });
    if (step.state === "stopped") return t("Stopped searching the documents");
    return t("Searched the documents for “{{query}}”", { query });
  }
  if (step.tool === "knowledge_files") {
    if (step.state === "failed") return t("Could not list the documents");
    if (step.state === "running") return t("Listing the documents…");
    if (step.state === "stopped") return t("Stopped listing the documents");
    return t("Listed the documents of {{base}}", { base: step.base ?? "" });
  }
  if (step.tool === "web_fetch") {
    if (step.state === "failed") return t("Could not read {{page}}", { page });
    if (step.state === "running") return t("Reading {{page}}…", { page });
    if (step.state === "stopped") return t("Stopped reading {{page}}", { page });
    return t("Read {{page}}", { page });
  }
  const query = step.input;
  if (step.state === "failed") return t("Could not search for “{{query}}”", { query });
  if (step.state === "running") return t("Searching the web for “{{query}}”…", { query });
  if (step.state === "stopped") return t("Stopped searching for “{{query}}”", { query });
  return t("Searched the web for “{{query}}”", { query });
}

function StepRow({ step }: { step: ToolStep }) {
  const { t } = useTranslation();
  const searching = step.tool === "web_search" || step.tool === "knowledge_search";
  const reading = !searching;
  const knowledge = step.tool.startsWith("knowledge_");
  const noting = step.tool === "note_edit";
  const tutor = TUTOR_TOOLS.has(step.tool);
  const page = step.sources[0]?.title || siteOf(step.input);
  const label = stepLabel(step, page, t);
  const Icon =
    step.state === "running"
      ? Loader2
      : step.state === "failed"
        ? TriangleAlert
        : noting
          ? NotebookPen
          : tutor
            ? ListTree
          : knowledge
            ? Library
            : reading
              ? FileText
              : Globe;
  const row = (
    <>
      <Icon size={14} className={`shrink-0 ${step.state === "running" ? "animate-spin" : ""}`} />
      <span className="min-w-0 truncate" title={label}>
        {label}
      </span>
      {!reading && step.state === "done" && (
        <span className="shrink-0 text-xs">
          {t("{{n}} results", { n: step.sources.length })}
          {step.unavailable && ` · ${t("{{name}} did not answer", { name: step.unavailable })}`}
        </span>
      )}
    </>
  );
  const line = "flex min-w-0 items-center gap-2 py-1 text-[13px] text-[var(--muted-foreground)]";
  if (!step.sources.length) return <div className={line}>{row}</div>;
  return (
    <details className="group/step">
      <summary
        className={`${line} cursor-pointer list-none rounded-md hover:text-[var(--foreground)] [&::-webkit-details-marker]:hidden`}
      >
        {row}
        <ChevronRight
          size={14}
          className="shrink-0 transition-transform group-open/step:rotate-90"
        />
      </summary>
      <div className="ml-1.5 border-l border-[var(--border)] pl-2">
        {step.sources.map((source) => (
          <SourceLink key={source.number} source={source} />
        ))}
      </div>
    </details>
  );
}

/** The sources under a finished answer: those it cites, else those it looked at. */
function SourceList({ text, steps, sources }: { text: string; steps: ToolStep[]; sources: SourceMap }) {
  const { t } = useTranslation();
  const cited = citedSources(text, sources);
  const seen = steps.flatMap((step) => step.sources);
  const shown = cited.length
    ? cited
    : [...new Map(seen.map((source) => [source.number, source])).values()];
  if (!shown.length) return null;
  const Icon = shown.every(isDocument) ? Library : Globe;
  return (
    <details className="group/sources mt-3 rounded-xl border border-[var(--border)] px-3 py-2">
      <summary className="flex cursor-pointer list-none items-center gap-2 text-[13px] text-[var(--muted-foreground)] [&::-webkit-details-marker]:hidden">
        <Icon size={14} className="shrink-0" />
        {cited.length
          ? t("{{n}} sources cited", { n: shown.length })
          : shown.some(isDocument)
            ? t("{{n}} sources looked at", { n: shown.length })
            : t("{{n}} pages looked at", { n: shown.length })}
        <ChevronRight
          size={14}
          className="shrink-0 transition-transform group-open/sources:rotate-90"
        />
      </summary>
      <div className="mt-1">
        {shown.map((source) => (
          <SourceLink key={source.number} source={source} />
        ))}
      </div>
    </details>
  );
}

/** An answer's text with the tools it used in place, and its sources. */
export function AnswerBody({
  text,
  steps = [],
  sources = NO_SOURCES,
  live = false,
  cardActions,
}: {
  text: string;
  steps?: ToolStep[];
  sources?: SourceMap;
  live?: boolean;
  /** For the card this answer waits on. */
  cardActions?: CardActions;
}) {
  const parts = useMemo(() => answerParts(text, steps), [text, steps]);
  const waiting = live ? openCard(steps)?.id : undefined;
  const cards = useQuestionCards();
  return (
    <>
      {parts.map((part, index) =>
        part.kind === "text" ? (
          <Markdown key={index} text={part.text} sources={sources} />
        ) : part.kind === "card" ? (
          <QuestionCard
            key={`card:${part.step.callId}`}
            card={part.card}
            reply={part.step.reply}
            writing={live && part.step.state === "running"}
            actions={part.step.id === waiting ? cardActions : undefined}
          />
        ) : part.kind === "question" ? (
          <MasteryQuestionCard
            key={`question:${part.question.question_id}`}
            question={part.question}
            grade={cards?.outcomes.get(part.question.question_id)?.grade}
            skipped={cards?.outcomes.get(part.question.question_id)?.skipped}
            sentAnswer={cards?.sent.get(part.question.question_id)?.answer}
            open={Boolean(
              cards?.canSend &&
                cards.latest === part.question.question_id &&
                !cards.sent.has(part.question.question_id),
            )}
            onAnswer={(answer) => cards?.answer(part.question.question_id, answer) ?? false}
            onSkip={() => cards?.skip(part.question.question_id) ?? false}
          />
        ) : (
          <div key={index} className="my-3 first:mt-0">
            {part.steps.map((step) => (
              <StepRow key={step.id} step={step} />
            ))}
          </div>
        ),
      )}
      {!live && <SourceList text={text} steps={steps} sources={sources} />}
    </>
  );
}
