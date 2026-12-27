"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Loader2, RefreshCw, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  extensionOf,
  findConcepts,
  getConcepts,
  KnowledgeRefused,
  type DocumentSection,
  type KnowledgeDocument,
} from "@/features/knowledge/api";
import { useKnowledgeText } from "./DocumentStatus";

const POLL_MS = 2000;

/** What a document teaches, section by section: its concepts and what to grasp of each. */
export function DocumentConcepts({
  baseId,
  document,
  onOpenPage,
}: {
  baseId: string;
  document: KnowledgeDocument;
  /** Show the document at this page. */
  onOpenPage: (page: number) => void;
}) {
  const { t } = useTranslation();
  const text = useKnowledgeText();
  const [sections, setSections] = useState<DocumentSection[] | null>(null);
  const [latest, setLatest] = useState(document);
  const [failed, setFailed] = useState(false);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);

  const load = useCallback(async () => {
    try {
      const result = await getConcepts(baseId, document.id);
      setSections(result.sections);
      setLatest(result.document);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [baseId, document.id]);

  useEffect(() => {
    // Loading on mount and when processing ends; the state is set when it returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load, document.status]);

  const reading = latest.stage === "concepts";
  useEffect(() => {
    if (!reading) return;
    const timer = window.setTimeout(() => void load(), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [reading, sections, load]);

  const start = async () => {
    setStarting(true);
    setError("");
    try {
      await findConcepts(baseId, document.id);
      await load();
    } catch (exc) {
      setError(text.refusal(exc instanceof KnowledgeRefused ? exc.code : ""));
    } finally {
      setStarting(false);
    }
  };

  // Seen from a section's page range too, so a deck says "slide".
  const slides = extensionOf(document.name) === "pptx";
  const pages = (from: number | null, to: number | null) => {
    if (from === null) return "";
    if (to === null || to === from) return t(slides ? "Slide {{n}}" : "Page {{n}}", { n: from });
    return t(slides ? "Slides {{from}}–{{to}}" : "Pages {{from}}–{{to}}", { from, to });
  };

  if (document.status !== "ready") {
    return (
      <Centered>
        <p className="text-[13px] text-[var(--muted-foreground)]">
          {t("Concepts can be found once the document is ready.")}
        </p>
      </Centered>
    );
  }
  if (sections === null) {
    return (
      <Centered>
        {failed ? (
          <button type="button" onClick={() => void load()} className="text-sm underline underline-offset-4">
            {t("Could not load the concepts. Try again")}
          </button>
        ) : (
          <Loader2 size={18} className="animate-spin text-[var(--muted-foreground)]" />
        )}
      </Centered>
    );
  }

  const waiting = sections.filter((section) => section.status === "pending").length;
  const broken = sections.filter((section) => section.status === "failed").length;
  const total = sections.reduce(
    (count, section) => count + section.concepts.filter((concept) => concept.role === "definition").length,
    0,
  );
  const untouched = waiting === sections.length && !reading;
  const startButton = (label: string, Icon: typeof Sparkles) => (
    <button
      type="button"
      onClick={() => void start()}
      disabled={starting}
      className="inline-flex h-9 shrink-0 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-[13px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50"
    >
      {starting ? <Loader2 size={14} className="animate-spin" /> : <Icon size={14} />}
      {label}
    </button>
  );

  if (untouched) {
    return (
      <Centered>
        <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--muted)] text-[var(--muted-foreground)]">
          <Sparkles size={20} />
        </span>
        <div className="text-[13px] font-medium">{t("Concepts have not been found yet")}</div>
        <p className="max-w-sm text-[12px] leading-relaxed text-[var(--muted-foreground)]">
          {t(
            "AI reads the document section by section and lists the concepts it teaches. A learning path built from this document does this by itself.",
          )}
        </p>
        {startButton(t("Find concepts"), Sparkles)}
        {error && <p className="text-[12.5px] text-[var(--destructive)]">{error}</p>}
      </Centered>
    );
  }

  return (
    <div className="h-full overflow-y-auto px-5 py-4 sm:px-7">
      <div className="mx-auto max-w-3xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] pb-3">
          <p className="text-[12.5px] text-[var(--muted-foreground)]">
            {t("{{concepts}} concepts in {{sections}} sections", { concepts: total, sections: sections.length })}
          </p>
          {reading ? (
            <span className="inline-flex items-center gap-1.5 text-[12.5px] text-[var(--muted-foreground)]">
              <Loader2 size={13} className="animate-spin" />
              {t("Finding concepts")} <span className="tabular-nums">{latest.progress}%</span>
            </span>
          ) : (
            broken + waiting > 0 && startButton(t("Read the remaining sections"), RefreshCw)
          )}
        </div>
        {error && <p className="mt-2 text-[12.5px] text-[var(--destructive)]">{error}</p>}
        <ol className="divide-y divide-[var(--border)]">
          {sections.map((section, index) => (
            <li key={section.id} className="py-4">
              <div className="flex items-baseline gap-2.5">
                <span className="w-6 shrink-0 text-[11px] tabular-nums text-[var(--muted-foreground)]">
                  {index + 1}
                </span>
                <h3 className="min-w-0 flex-1 text-[13px] font-semibold">
                  {section.title || t("Untitled section")}
                </h3>
                <span className="shrink-0 text-[11px] text-[var(--muted-foreground)]">
                  {pages(section.page_from, section.page_to)}
                </span>
              </div>
              <div className="mt-2 space-y-3 pl-[34px]">
                {section.status === "failed" && (
                  <p className="inline-flex items-center gap-1.5 text-[12px] text-amber-700 dark:text-amber-300">
                    <AlertTriangle size={13} />
                    {t("The model did not answer for this section.")}
                  </p>
                )}
                {section.status === "pending" && (
                  <p className="text-[12px] text-[var(--muted-foreground)]">
                    {reading ? t("Waiting") : t("Not read yet")}
                  </p>
                )}
                {section.status === "ready" && section.concepts.length === 0 && (
                  <p className="text-[12px] text-[var(--muted-foreground)]">{t("Teaches no concept")}</p>
                )}
                {section.concepts.map((concept) => (
                  <div key={concept.id}>
                    <div className="flex flex-wrap items-baseline gap-x-2">
                      <span className="text-[13px] font-medium">{concept.name}</span>
                      {concept.role === "example" && (
                        <span className="rounded-full bg-[var(--muted)] px-1.5 py-0.5 text-[10px] text-[var(--muted-foreground)]">
                          {t("Example only")}
                        </span>
                      )}
                      {concept.page !== null && (
                        <button
                          type="button"
                          onClick={() => onOpenPage(concept.page as number)}
                          title={concept.quote}
                          className="text-[11px] text-[var(--muted-foreground)] underline-offset-2 hover:underline"
                        >
                          {pages(concept.page, concept.page)}
                        </button>
                      )}
                    </div>
                    {concept.ideas.length > 0 && (
                      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[12.5px] leading-5 text-[var(--muted-foreground)]">
                        {concept.ideas.map((idea) => (
                          <li
                            key={idea.text}
                            title={idea.figure ? t("From a figure: {{text}}", { text: idea.quote }) : idea.quote}
                          >
                            {idea.text}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ))}
              </div>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

function Centered({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">{children}</div>
  );
}
