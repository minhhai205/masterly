"use client";

import Link from "next/link";
import { ArrowRight, Loader2, MessageCircle, Plus, Radio } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useAppShell } from "@/context/AppShellContext";
import {
  newSessionRoute,
  sessionRoute,
  type LearningMode,
  type PathSession,
} from "@/features/learning/api";
import { formatDate } from "@/lib/datetime";

/** The conversations of a path; the panel scrolls inside itself. */
export function SessionList({
  pathId,
  sessions,
  failed,
  onRetry,
  newMode = "outline",
}: {
  pathId: string;
  /** What a new conversation opens to do. */
  newMode?: LearningMode;
  sessions: PathSession[] | null;
  failed: boolean;
  onRetry: () => void;
}) {
  const { t } = useTranslation();
  const { language } = useAppShell();
  return (
    <section className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)]">
      <div className="flex shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--secondary)] px-4 py-2.5">
        <h2 className="text-[12px] font-semibold text-[var(--foreground)]">{t("Conversations")}</h2>
        <Link
          href={newSessionRoute(pathId, newMode)}
          prefetch={false}
          aria-label={t("New conversation on this path")}
          title={t("New conversation on this path")}
          className="flex h-6 w-6 items-center justify-center rounded-md text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
        >
          <Plus size={14} />
        </Link>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {failed && (
          <button
            type="button"
            onClick={onRetry}
            className="px-2 py-1 text-xs text-[var(--muted-foreground)] underline underline-offset-4"
          >
            {t("Could not load conversations. Try again")}
          </button>
        )}
        {sessions === null && !failed ? (
          <div className="flex min-h-24 items-center justify-center text-[var(--muted-foreground)]">
            <Loader2 size={16} className="animate-spin" />
          </div>
        ) : sessions?.length === 0 ? (
          <p className="px-2 py-4 text-center text-xs text-[var(--muted-foreground)]">
            {t("No conversations on this path yet.")}
          </p>
        ) : (
          <ul className="space-y-1">
            {sessions?.map((session) => (
              <li key={session.id}>
                <Link
                  href={sessionRoute(pathId, session.id)}
                  prefetch={false}
                  className="group flex items-center gap-3 rounded-lg p-2.5 transition-colors hover:bg-[var(--accent)]"
                >
                  <span
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                      session.answering
                        ? "bg-[var(--primary)]/10 text-[var(--primary)]"
                        : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                    }`}
                  >
                    {session.answering ? (
                      <Radio size={15} className="animate-pulse" />
                    ) : (
                      <MessageCircle size={15} />
                    )}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13px] font-medium text-[var(--foreground)]">
                      {session.title === "New conversation" ? t("New conversation") : session.title}
                    </span>
                    <span className="mt-0.5 block truncate text-[11px] text-[var(--muted-foreground)]">
                      {session.answering
                        ? t("The tutor is answering")
                        : `${t("{{count}} messages", { count: session.messageCount })} · ${formatDate(new Date(session.updatedAt * 1000), language)}`}
                    </span>
                  </span>
                  <ArrowRight
                    size={14}
                    className="shrink-0 text-[var(--muted-foreground)] transition-transform group-hover:translate-x-0.5"
                  />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
