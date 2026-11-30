"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useTranslation } from "react-i18next";

import { RestoreButton } from "@/components/chat/RestoreButton";
import { useAppShell } from "@/context/AppShellContext";
import { listArchived, type ConversationSummary } from "@/features/chat/history-api";
import { formatDate } from "@/lib/datetime";

const PAGE = 50;

/** Conversations put away: read them, or bring them back. */
export default function ArchivedPage() {
  const { t } = useTranslation();
  const { language } = useAppShell();
  const [items, setItems] = useState<ConversationSummary[] | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async (offset: number) => {
    try {
      const next = await listArchived(PAGE, offset);
      setItems((current) => {
        const before = offset ? (current ?? []) : [];
        const known = new Set(before.map((item) => item.id));
        return [...before, ...next.filter((item) => !known.has(item.id))];
      });
      setHasMore(next.length === PAGE);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    // Fetching on mount; the state is set when it returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load(0);
  }, [load]);

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">
        <h1 className="font-serif text-2xl font-semibold tracking-tight">
          {t("Archived conversations")}
        </h1>
        {failed && (
          <p role="alert" className="mt-6 text-sm">
            {t("Could not load conversations.")}{" "}
            <button
              type="button"
              className="underline underline-offset-4"
              onClick={() => void load(items?.length ?? 0)}
            >
              {t("Try again")}
            </button>
          </p>
        )}
        {!items && !failed && (
          <p role="status" className="mt-6 text-sm text-[var(--muted-foreground)]">
            {t("Loading…")}
          </p>
        )}
        {items?.length === 0 && (
          <p className="mt-6 text-sm text-[var(--muted-foreground)]">
            {t("Conversations you archive appear here.")}
          </p>
        )}
        <ul className="mt-6 divide-y divide-[var(--border)]">
          {items?.map((item) => (
            <li key={item.id} className="flex items-center justify-between gap-4 py-3">
              <Link href={`/chat/${item.id}`} prefetch={false} className="min-w-0 flex-1 hover:underline">
                <span className="block truncate text-[15px]">
                  {item.title === "New conversation" ? t("New conversation") : item.title}
                </span>
                <span className="text-xs text-[var(--muted-foreground)]">
                  {formatDate(new Date(item.updatedAt * 1000), language)}
                </span>
              </Link>
              <RestoreButton
                id={item.id}
                onDone={() =>
                  setItems((current) => current?.filter((other) => other.id !== item.id) ?? null)
                }
              />
            </li>
          ))}
        </ul>
        {hasMore && (
          <button
            type="button"
            onClick={() => void load(items?.length ?? 0)}
            className="mt-4 text-sm text-[var(--muted-foreground)] underline underline-offset-4"
          >
            {t("Show more")}
          </button>
        )}
      </div>
    </div>
  );
}
