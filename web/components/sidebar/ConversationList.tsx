"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Archive } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useChat } from "@/features/chat/ChatProvider";
import { useHistory } from "@/features/chat/HistoryProvider";
import { ConversationBusy, type ConversationSummary } from "@/features/chat/history-api";
import { PathGroups } from "./PathGroups";

function Row({
  item,
  active,
  onNavigate,
  onProblem,
}: {
  item: ConversationSummary;
  active: boolean;
  onNavigate?: () => void;
  onProblem: (message: string) => void;
}) {
  const { t } = useTranslation();
  const { archive } = useChat();
  const [busy, setBusy] = useState(false);
  const title = item.title === "New conversation" ? t("New conversation") : item.title;
  return (
    <li
      className={`group flex items-center rounded-md transition-colors ${
        active ? "bg-[var(--accent)]" : "hover:bg-background/60"
      }`}
    >
      <Link
        href={`/chat/${item.id}`}
        prefetch={false}
        onClick={onNavigate}
        title={title}
        aria-current={active ? "page" : undefined}
        className={`flex min-h-8 min-w-0 flex-1 items-center gap-2 py-1.5 pl-2.5 pr-1 text-[13.5px] ${
          active ? "font-medium text-[var(--foreground)]" : "text-foreground/85"
        }`}
      >
        <span className="truncate">{title}</span>
        {item.answering && (
          <span
            role="img"
            aria-label={t("Answering")}
            className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-[var(--primary)]"
          />
        )}
      </Link>
      <button
        type="button"
        disabled={busy}
        aria-label={t("Archive {{title}}", { title })}
        title={t("Archive")}
        onClick={async () => {
          setBusy(true);
          try {
            await archive(item.id);
            onProblem("");
          } catch (error) {
            onProblem(
              error instanceof ConversationBusy
                ? t("Wait for the answer to finish before archiving.")
                : t("Could not archive the conversation."),
            );
          } finally {
            setBusy(false);
          }
        }}
        className="mr-1 shrink-0 rounded p-1.5 text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-40 md:opacity-0 md:focus-visible:opacity-100 md:group-focus-within:opacity-100 md:group-hover:opacity-100"
      >
        <Archive size={13} />
      </button>
    </li>
  );
}

/**
 * Conversations of the open learning space, under the sidebar's main entries:
 * those of each learning path grouped under its name, then the others.
 */
export function ConversationList({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation();
  const pathname = usePathname();
  const { items, state, hasMore, loadMore, refresh } = useHistory();
  const [problem, setProblem] = useState("");

  return (
    <section aria-label={t("Conversations")} className="pt-4">
      <div className="flex items-center justify-between px-2.5 pb-1">
        <h2 className="text-xs font-medium text-[var(--muted-foreground)]">{t("Conversations")}</h2>
        <Link
          href="/archived"
          prefetch={false}
          onClick={onNavigate}
          className={`text-xs hover:text-[var(--foreground)] hover:underline ${
            pathname === "/archived"
              ? "font-medium text-[var(--foreground)]"
              : "text-[var(--muted-foreground)]"
          }`}
        >
          {t("Archived")}
        </Link>
      </div>
      {problem && (
        <p role="alert" className="px-2.5 pb-1 text-xs text-[var(--destructive)]">
          {problem}
        </p>
      )}
      {state === "error" && (
        <button
          type="button"
          onClick={() => void refresh()}
          className="px-2.5 py-1 text-left text-xs text-[var(--muted-foreground)] underline underline-offset-4"
        >
          {t("Could not load conversations. Try again")}
        </button>
      )}
      <PathGroups onNavigate={onNavigate} />
      {state === "ready" && items.length === 0 && (
        <p className="px-2.5 py-1 text-xs text-[var(--muted-foreground)]">
          {t("No conversations yet.")}
        </p>
      )}
      <ul className="space-y-0.5">
        {items.map((item) => (
          <Row
            key={item.id}
            item={item}
            active={pathname === `/chat/${item.id}`}
            onNavigate={onNavigate}
            onProblem={setProblem}
          />
        ))}
      </ul>
      {hasMore && (
        <button
          type="button"
          onClick={() => void loadMore()}
          className="mt-1 w-full rounded-md px-2.5 py-1.5 text-left text-xs text-[var(--muted-foreground)] hover:bg-background/60 hover:text-[var(--foreground)]"
        >
          {t("Show more")}
        </button>
      )}
    </section>
  );
}
