"use client";

import { useMemo } from "react";
import { ChevronRight, FileText, Globe, Loader2, TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";

import { citedSources, NO_SOURCES, siteOf, type SourceMap } from "@/features/chat/citations";
import type { Source } from "@/features/chat/protocol";
import { answerParts, openCard, type ToolStep } from "@/features/chat/steps";
import { Markdown } from "./Markdown";
import { QuestionCard, type CardActions } from "./QuestionCard";

function SourceLink({ source }: { source: Source }) {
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
      <span className="shrink-0 text-xs text-[var(--muted-foreground)]">{siteOf(source.url)}</span>
    </a>
  );
}

function StepRow({ step }: { step: ToolStep }) {
  const { t } = useTranslation();
  const reading = step.tool === "web_fetch";
  const page = step.sources[0]?.title || siteOf(step.input);
  let label: string;
  if (step.state === "failed") {
    label = reading
      ? t("Could not read {{page}}", { page })
      : t("Could not search for “{{query}}”", { query: step.input });
  } else if (step.state === "running") {
    label = reading
      ? t("Reading {{page}}…", { page })
      : t("Searching the web for “{{query}}”…", { query: step.input });
  } else if (step.state === "stopped") {
    label = reading
      ? t("Stopped reading {{page}}", { page })
      : t("Stopped searching for “{{query}}”", { query: step.input });
  } else {
    label = reading
      ? t("Read {{page}}", { page })
      : t("Searched the web for “{{query}}”", { query: step.input });
  }
  const Icon =
    step.state === "running"
      ? Loader2
      : step.state === "failed"
        ? TriangleAlert
        : reading
          ? FileText
          : Globe;
  const row = (
    <>
      <Icon size={14} className={`shrink-0 ${step.state === "running" ? "animate-spin" : ""}`} />
      <span className="min-w-0 truncate" title={step.input}>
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
  return (
    <details className="group/sources mt-3 rounded-xl border border-[var(--border)] px-3 py-2">
      <summary className="flex cursor-pointer list-none items-center gap-2 text-[13px] text-[var(--muted-foreground)] [&::-webkit-details-marker]:hidden">
        <Globe size={14} className="shrink-0" />
        {cited.length
          ? t("{{n}} sources cited", { n: shown.length })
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
