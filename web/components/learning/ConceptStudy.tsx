"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronRight, Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";

import { StudyCardView, useQuestionMeta } from "@/components/chat/StudyCard";
import { useAppShell } from "@/context/AppShellContext";
import {
  answeredQuestions,
  studyRoute,
  type AnsweredQuestion,
  type ConceptProgress,
} from "@/features/learning/api";
import { formatDate } from "@/lib/datetime";

import { useStatusLabel } from "./progress";

const LINK = "text-[12.5px] font-medium text-[var(--primary)] hover:underline";

/** Where the learner stands on one concept, what they answered on it, and what to do with it. */
export function ConceptStudy({
  pathId,
  conceptId,
  progress,
}: {
  pathId: string;
  conceptId: string;
  progress: ConceptProgress;
}) {
  const { t } = useTranslation();
  const { language } = useAppShell();
  const statusLabel = useStatusLabel();
  const [questions, setQuestions] = useState<AnsweredQuestion[] | "loading" | "failed" | null>(null);
  const reviewable = progress.status === "passed" || progress.status === "mastered";
  const percent = (value: number) => `${Math.round(100 * value)}%`;
  const facts: [string, string][] = [
    [t("Status"), statusLabel(progress.status)],
    ...(progress.questions > 0
      ? [[t("Estimated mastery"), percent(progress.mastery)] as [string, string]]
      : []),
    ...(progress.recall !== null
      ? [[t("Estimated recall now"), percent(progress.recall)] as [string, string]]
      : []),
    ...(reviewable
      ? [
          [
            t("Next review"),
            progress.due
              ? t("Today")
              : progress.next_review_at !== null
                ? formatDate(new Date(progress.next_review_at * 1000), language)
                : t("Not needed any more"),
          ] as [string, string],
        ]
      : []),
  ];
  const show = async () => {
    if (questions !== null && questions !== "failed") {
      setQuestions(null);
      return;
    }
    setQuestions("loading");
    try {
      setQuestions(await answeredQuestions(pathId, conceptId));
    } catch {
      setQuestions("failed");
    }
  };

  return (
    <div className="mb-3 border-b border-[var(--border)] pb-3">
      <dl className="flex flex-wrap gap-x-5 gap-y-1 text-[12.5px] leading-5">
        {facts.map(([name, value]) => (
          <div key={name} className="flex gap-1.5">
            <dt className="text-[var(--muted-foreground)]">{name}</dt>
            <dd className="font-medium tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1">
        <Link
          href={studyRoute(pathId, { action: reviewable ? "review" : "learn", concept: conceptId })}
          prefetch={false}
          className={LINK}
        >
          {reviewable ? t("Review this concept") : t("Learn this concept")}
        </Link>
        {progress.questions > 0 && (
          <button
            type="button"
            onClick={() => void show()}
            aria-expanded={questions !== null}
            className="inline-flex items-center gap-1 text-[12.5px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          >
            <ChevronRight
              size={12}
              className={`transition-transform ${questions !== null ? "rotate-90" : ""}`}
            />
            {t("{{n}} answered questions", { n: progress.questions })}
          </button>
        )}
      </div>
      {questions === "loading" && (
        <Loader2 size={14} className="mt-3 animate-spin text-[var(--muted-foreground)]" />
      )}
      {questions === "failed" && (
        <p role="alert" className="mt-2 text-[12.5px] text-[var(--destructive)]">
          {t("The questions could not be loaded. Try again.")}
        </p>
      )}
      {Array.isArray(questions) && (
        <div className="mt-1 max-h-[480px] overflow-y-auto pr-1">
          {questions.map((question) => (
            <PastQuestion key={question.question_id} question={question} />
          ))}
        </div>
      )}
    </div>
  );
}

function PastQuestion({ question }: { question: AnsweredQuestion }) {
  const { language } = useAppShell();
  const metaOf = useQuestionMeta();
  const meta = metaOf({ purpose: question.purpose });
  if (question.answered_at) meta.push(formatDate(new Date(question.answered_at * 1000), language));
  return (
    <StudyCardView
      question={{
        question_id: question.question_id,
        concept: { id: "", name: "" },
        purpose: question.purpose,
        type: question.type,
        prompt: question.prompt,
        options: question.options,
        number: 0,
        total: 0,
        assisted: question.assisted,
        unclear: [],
        reviewing: false,
        can_defer: false,
      }}
      grade={question}
      meta={meta}
    />
  );
}
