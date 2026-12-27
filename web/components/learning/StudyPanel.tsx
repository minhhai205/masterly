"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Bell, BellOff, History, Plus, RotateCcw } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useAppShell } from "@/context/AppShellContext";
import {
  listPathSessions,
  sessionRoute,
  studyRoute,
  type PathDetail,
  type PathSession,
} from "@/features/learning/api";
import { formatDate, formatRelative } from "@/lib/datetime";

import { begun, doneOf, ProgressBar } from "./progress";

export const PRIMARY =
  "inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 text-[13px] font-medium text-[var(--primary-foreground)] transition hover:opacity-90 disabled:opacity-50";
export const SMALL =
  "inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2.5 text-[12px] font-medium text-[var(--muted-foreground)] transition hover:text-[var(--foreground)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]/40 disabled:opacity-50";
const SHOWN = 5;

/** Where the learner is on an approved path, and the ways into it: go on, or review. */
export function StudyPanel({
  path,
  busy,
  onReminders,
  onStartOver,
}: {
  path: PathDetail;
  busy: boolean;
  onReminders: (on: boolean) => void;
  onStartOver: (trigger: HTMLElement) => void;
}) {
  const { t } = useTranslation();
  const { language } = useAppShell();
  const [sessions, setSessions] = useState<PathSession[]>([]);
  useEffect(() => {
    let gone = false;
    listPathSessions(path.id)
      .then((found) => {
        if (!gone) setSessions(found);
      })
      .catch(() => {
        // Going on still works, in a new conversation.
      });
    return () => {
      gone = true;
    };
  }, [path.id, path.session_count]);

  const study = path.study;
  if (!study) return null;
  const concepts = path.outline.parts.flatMap((part) => part.concepts);
  const done = doneOf(study, concepts);
  const current = path.outline.parts.find((part) => part.id === study.current_part);
  const started = begun(path);
  const latest = sessions[0]?.id;
  const reviewable = Object.values(study.concepts).some(
    (concept) => concept.status === "passed" || concept.status === "mastered",
  );

  return (
    <section className="mb-4 rounded-xl border border-[var(--border)] bg-[var(--card)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-[13px] font-medium">
            {t("{{done}} of {{total}} concepts done", { done, total: concepts.length })}
          </p>
          <p className="mt-0.5 text-[12.5px] leading-5 text-[var(--muted-foreground)]">
            {study.finished
              ? t("You have gone through the whole path. Reviews keep it with you.")
              : current
                ? t("Now: {{part}}", { part: current.name })
                : t("What is left was put aside for later. Open it from the outline.")}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {study.due > 0 && (
            <Link
              href={studyRoute(path.id, { action: "review" })}
              prefetch={false}
              className={study.finished ? PRIMARY : `${SMALL} h-9 text-[13px]`}
            >
              <History size={14} />
              {t("Review {{n}} due today", { n: study.due })}
            </Link>
          )}
          {!study.finished && current && (
            <Link
              href={studyRoute(path.id, { action: "continue" }, started ? latest : undefined)}
              prefetch={false}
              className={PRIMARY}
            >
              {started ? t("Continue learning") : t("Start learning")}
              <ArrowRight size={14} />
            </Link>
          )}
        </div>
      </div>
      <div className="mt-3">
        <ProgressBar done={done} total={concepts.length} />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-[12px] text-[var(--muted-foreground)]">
        {study.due === 0 && study.next_review_at !== null && (
          <span className="mr-1">
            {t("Next review: {{date}}", { date: formatDate(new Date(study.next_review_at * 1000), language) })}
          </span>
        )}
        {reviewable && (
          <Link
            href={studyRoute(path.id, { action: "review", scope: "all" })}
            prefetch={false}
            className={SMALL}
          >
            <History size={13} />
            {t("Review everything")}
          </Link>
        )}
        {reviewable && (
          <button
            type="button"
            disabled={busy}
            aria-pressed={study.reminders}
            onClick={() => onReminders(!study.reminders)}
            className={SMALL}
          >
            {study.reminders ? <Bell size={13} /> : <BellOff size={13} />}
            {study.reminders ? t("Review reminders on") : t("Review reminders off")}
          </button>
        )}
        {started && (
          <button
            type="button"
            disabled={busy}
            onClick={(event) => onStartOver(event.currentTarget)}
            className={SMALL}
          >
            <RotateCcw size={13} />
            {t("Start over")}
          </button>
        )}
      </div>
      {sessions.length > 0 && (
        <div className="mt-4 border-t border-[var(--border)] pt-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[12px] font-medium text-[var(--muted-foreground)]">{t("Conversations")}</h2>
            {!study.finished && (
              <Link
                href={studyRoute(path.id, { action: "continue" })}
                prefetch={false}
                className="inline-flex items-center gap-1 text-[12px] font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              >
                <Plus size={12} />
                {t("New conversation")}
              </Link>
            )}
          </div>
          <ul className="mt-1">
            {sessions.slice(0, SHOWN).map((session) => (
              <li key={session.id}>
                <Link
                  href={sessionRoute(path.id, session.id)}
                  prefetch={false}
                  className="-mx-2 flex items-baseline justify-between gap-3 rounded-md px-2 py-1 text-[13px] hover:bg-[var(--accent)]"
                >
                  <span className="min-w-0 truncate">
                    {session.title === "New conversation" ? t("New conversation") : session.title}
                  </span>
                  <span className="shrink-0 text-[11px] text-[var(--muted-foreground)]">
                    {formatRelative(session.updatedAt, language)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
