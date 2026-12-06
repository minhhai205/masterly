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
import { formatRelative } from "@/lib/datetime";

/**
 * The conversations of a path. It takes the height left in its column and
 * scrolls inside, so a long history never pushes the rest of the page away.
 */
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
  const newHref = newSessionRoute(pathId, newMode);
  return (
    <aside className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] lg:flex-1">
      <div className="shrink-0 border-b border-[var(--border)] bg-[var(--secondary)] px-4 py-2.5">
        <div className="flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2">
            <h2 className="text-[12px] font-semibold text-[var(--foreground)]">{t("Conversations")}</h2>
            {failed && (
              <button
                type="button"
                onClick={onRetry}
                className="text-[11px] text-[var(--muted-foreground)] underline underline-offset-2 transition hover:text-[var(--foreground)]"
              >
                {t("Could not refresh — retry")}
              </button>
            )}
          </div>
          <Link
            href={newHref}
            prefetch={false}
            aria-label={t("New conversation on this path")}
            className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
          >
            <Plus size={14} />
          </Link>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {sessions === null ? (
          !failed && (
            <div className="flex min-h-28 items-center justify-center text-[var(--muted-foreground)]">
              <Loader2 size={16} className="animate-spin" />
            </div>
          )
        ) : sessions.length === 0 ? (
          <div className="px-3 py-6 text-center">
            <MessageCircle size={28} className="mx-auto text-[var(--muted-foreground)] opacity-45" />
            <p className="mt-3 text-sm font-medium text-[var(--foreground)]">
              {t("No conversations yet")}
            </p>
            <p className="mx-auto mt-1 max-w-xs text-xs leading-5 text-[var(--muted-foreground)]">
              {t(
                "Start your first conversation. Later you can pick it up again or begin another from a fresh angle.",
              )}
            </p>
            <Link
              href={newHref}
              prefetch={false}
              className="mt-4 inline-flex h-9 items-center gap-2 rounded-xl bg-[var(--primary)] px-3.5 text-xs font-medium text-[var(--primary-foreground)]"
            >
              <Plus size={14} />
              {t("Begin learning")}
            </Link>
          </div>
        ) : (
          <div className="space-y-1.5">
            {sessions.map((session) => (
              <Link
                key={session.id}
                href={sessionRoute(pathId, session.id)}
                prefetch={false}
                className="group flex w-full items-center gap-3 rounded-xl p-3 text-left transition hover:bg-[var(--accent)]/70"
              >
                <span
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${
                    session.answering
                      ? "bg-[var(--primary)]/10 text-[var(--primary)]"
                      : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                  }`}
                >
                  {session.answering ? (
                    <Radio size={16} className="animate-pulse" />
                  ) : (
                    <MessageCircle size={16} />
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium text-[var(--foreground)]">
                    {session.title === "New conversation" ? t("New conversation") : session.title}
                  </span>
                  <span className="mt-0.5 block truncate text-[11px] text-[var(--muted-foreground)]">
                    {session.answering
                      ? t("The tutor is answering")
                      : `${t("{{count}} messages", { count: session.messageCount })} · ${formatRelative(session.updatedAt, language)}`}
                  </span>
                  {session.lastMessage && (
                    <span className="mt-1 block truncate text-[11px] text-[var(--muted-foreground)]/75">
                      {session.lastMessage}
                    </span>
                  )}
                </span>
                <ArrowRight
                  size={14}
                  className="shrink-0 text-[var(--muted-foreground)] transition-transform group-hover:translate-x-0.5"
                />
              </Link>
            ))}
            <Link
              href={newHref}
              prefetch={false}
              className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--border)] py-2.5 text-xs font-medium text-[var(--muted-foreground)] hover:border-[var(--primary)]/40 hover:text-[var(--foreground)]"
            >
              <Plus size={14} />
              {t("Start from a fresh angle")}
            </Link>
          </div>
        )}
      </div>
    </aside>
  );
}
