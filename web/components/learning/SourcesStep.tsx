"use client";

import { useEffect, useId, useRef, useState } from "react";
import {
  Check,
  FileText,
  MessagesSquare,
  Upload,
  type LucideIcon,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { PendingAttachments } from "@/components/chat/Attachments";
import { DOCUMENT_FILES } from "@/features/chat/attachments";
import {
  listConversations,
  type ConversationSummary,
} from "@/features/chat/history-api";
import type { PendingAttachment } from "@/features/chat/useAttachments";

const PAGE = 50;

interface SourcesStepProps {
  files: PendingAttachment[];
  /** More were picked than there is room for. */
  full: boolean;
  onFiles: (files: FileList) => void;
  onRemoveFile: (key: string) => void;
  chats: Map<string, string>;
  onToggleChat: (id: string, title: string) => void;
  /** Whether one more source can be chosen. */
  room: boolean;
  limit: number;
}

/**
 * The materials a path is built from. One tab per kind of source; the tutor
 * reads every one of them, so choosing is the whole question asked here.
 */
export function SourcesStep(props: SourcesStepProps) {
  const { t } = useTranslation();
  const tabId = useId();
  const tabs: {
    key: "files" | "chats";
    label: string;
    icon: LucideIcon;
    count: number;
  }[] = [
    {
      key: "files",
      label: t("Files"),
      icon: FileText,
      count: props.files.length,
    },
    {
      key: "chats",
      label: t("Conversations"),
      icon: MessagesSquare,
      count: props.chats.size,
    },
  ];
  const [tab, setTab] = useState<"files" | "chats">("files");
  const chosen = props.files.length + props.chats.size;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h3 className="text-sm font-semibold">{t("Learning materials")}</h3>
        <span
          className="text-xs text-[var(--muted-foreground)]"
          aria-live="polite"
        >
          {t("{{count}} selected", { count: chosen })}
        </span>
      </div>
      <p className="text-xs leading-5 text-[var(--muted-foreground)]">
        {t(
          "The tutor reads what you choose and designs the outline from it. You can also skip this and build the path from your goal alone.",
        )}
      </p>
      <div
        role="tablist"
        aria-label={t("Learning materials")}
        className="flex gap-1 border-b border-[var(--border)]"
      >
        {tabs.map((item) => (
          <button
            key={item.key}
            type="button"
            role="tab"
            id={`${tabId}-${item.key}`}
            aria-controls={`${tabId}-panel`}
            aria-selected={tab === item.key}
            tabIndex={tab === item.key ? 0 : -1}
            onClick={() => setTab(item.key)}
            onKeyDown={(event) => {
              if (event.key !== "ArrowLeft" && event.key !== "ArrowRight")
                return;
              event.preventDefault();
              const next = tab === "files" ? "chats" : "files";
              setTab(next);
              document.getElementById(`${tabId}-${next}`)?.focus();
            }}
            className={`inline-flex shrink-0 items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs ${
              tab === item.key
                ? "border-[var(--primary)] font-medium text-[var(--foreground)]"
                : "border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
            }`}
          >
            <item.icon size={14} />
            {item.label}
            <span className="tabular-nums opacity-60">{item.count}</span>
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id={`${tabId}-panel`}
        aria-labelledby={`${tabId}-${tab}`}
        className="min-h-40"
      >
        {tab === "files" ? (
          <FilesPanel {...props} />
        ) : (
          <ChatsPanel
            chosen={props.chats}
            onToggle={props.onToggleChat}
            room={props.room}
          />
        )}
      </div>
      {(props.full || !props.room) && (
        <p className="text-xs text-[var(--muted-foreground)]">
          {t("A learning path takes at most {{n}} materials.", {
            n: props.limit,
          })}
        </p>
      )}
    </div>
  );
}

function FilesPanel({ files, onFiles, onRemoveFile, room }: SourcesStepProps) {
  const { t } = useTranslation();
  const picker = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    <div className="space-y-3">
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        accept={DOCUMENT_FILES}
        onChange={(event) => {
          if (event.target.files?.length) onFiles(event.target.files);
          event.target.value = "";
        }}
      />
      <button
        type="button"
        disabled={!room}
        onClick={() => picker.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setOver(false);
          if (event.dataTransfer.files.length)
            onFiles(event.dataTransfer.files);
        }}
        className={`flex w-full flex-col items-center gap-1.5 rounded-xl border border-dashed px-4 py-6 text-center transition disabled:cursor-not-allowed disabled:opacity-50 ${
          over
            ? "border-[var(--primary)] bg-[var(--primary)]/5"
            : "border-[var(--border)] hover:bg-[var(--accent)]/60"
        }`}
      >
        <Upload size={18} className="text-[var(--muted-foreground)]" />
        <span className="text-sm font-medium">{t("Upload files")}</span>
        <span className="text-xs text-[var(--muted-foreground)]">
          {t(
            "PDF, Word, PowerPoint, Excel or text. A long file takes a while: it is read in full.",
          )}
        </span>
      </button>
      {files.length > 0 && (
        <PendingAttachments items={files} onRemove={onRemoveFile} />
      )}
    </div>
  );
}

function ChatsPanel({
  chosen,
  onToggle,
  room,
}: {
  chosen: Map<string, string>;
  onToggle: (id: string, title: string) => void;
  room: boolean;
}) {
  const { t } = useTranslation();
  const [items, setItems] = useState<ConversationSummary[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [more, setMore] = useState(false);
  const [offset, setOffset] = useState(0);
  const [query, setQuery] = useState("");

  useEffect(() => {
    let cancelled = false;
    listConversations(PAGE, offset)
      .then((page) => {
        if (cancelled) return;
        setItems((list) => (offset ? [...list, ...page] : page));
        setMore(page.length === PAGE);
        setState("ready");
      })
      .catch(() => {
        if (!cancelled) setState("error");
      });
    return () => {
      cancelled = true;
    };
  }, [offset]);

  const wanted = query.trim().toLowerCase();
  const shown = items.filter((item) =>
    item.title.toLowerCase().includes(wanted),
  );
  return (
    <div className="space-y-3">
      <input
        type="search"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        aria-label={t("Find a conversation")}
        placeholder={t("Find a conversation")}
        className="h-9 w-full rounded-lg border border-[var(--input)] bg-[var(--background)] px-3 text-sm outline-none focus:border-[var(--ring)] focus:ring-2 focus:ring-[var(--ring)]/15"
      />
      <ul className="max-h-[300px] space-y-1.5 overflow-y-auto overscroll-contain pr-1">
        {shown.map((item) => {
          const active = chosen.has(item.id);
          const title =
            item.title === "New conversation"
              ? t("New conversation")
              : item.title;
          return (
            <li key={item.id}>
              <button
                type="button"
                aria-pressed={active}
                disabled={!active && !room}
                onClick={() => onToggle(item.id, title)}
                className={`flex w-full items-center gap-3 rounded-xl border px-3 py-2.5 text-left transition disabled:cursor-not-allowed disabled:opacity-50 ${
                  active
                    ? "border-[var(--primary)] bg-[var(--primary)]/5"
                    : "border-[var(--border)] hover:bg-[var(--accent)]/60"
                }`}
              >
                <span
                  className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border ${
                    active
                      ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]"
                      : "border-[var(--input)]"
                  }`}
                >
                  {active && <Check size={12} />}
                </span>
                <span className="min-w-0 truncate text-sm">{title}</span>
              </button>
            </li>
          );
        })}
      </ul>
      {state !== "ready" ? (
        <p className="text-sm text-[var(--muted-foreground)]">
          {state === "loading"
            ? t("Loading…")
            : t("The list could not be loaded.")}
        </p>
      ) : (
        !shown.length && (
          <p className="text-sm text-[var(--muted-foreground)]">
            {t("No conversation found.")}
          </p>
        )
      )}
      {more && state === "ready" && (
        <button
          type="button"
          onClick={() => setOffset((value) => value + PAGE)}
          className="text-xs text-[var(--muted-foreground)] underline underline-offset-4 hover:text-[var(--foreground)]"
        >
          {t("Show more")}
        </button>
      )}
    </div>
  );
}
