"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeft, MessagesSquare, Paperclip, Plus, type LucideIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

import { ACCEPTED_FILES } from "@/features/chat/attachments";
import { listConversations, type ConversationSummary } from "@/features/chat/history-api";

const ROW =
  "flex w-full min-w-0 items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm transition-colors hover:bg-[var(--accent)]";
const PAGE = 50;

interface AttachMenuProps {
  /** Left out of the conversations offered. */
  currentId: string;
  disabled: boolean;
  onFiles: (files: FileList) => void;
  onConversation: (id: string, title: string) => void;
}

/** Everything a question can come with; each kind of source adds its own row. */
export function AttachMenu({ currentId, disabled, onFiles, onConversation }: AttachMenuProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<"menu" | "conversations" | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const picker = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(null);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(null);
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <div ref={root} className="relative shrink-0">
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen(open ? null : "menu")}
        aria-label={t("Attach")}
        aria-expanded={open !== null}
        title={t("Attach")}
        className="inline-flex h-9 w-9 items-center justify-center rounded-full text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)] disabled:opacity-35"
      >
        <Plus size={18} />
      </button>
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        accept={ACCEPTED_FILES}
        onChange={(event) => {
          if (event.target.files?.length) onFiles(event.target.files);
          event.target.value = "";
        }}
      />
      {open && (
        <div className="absolute bottom-full left-0 z-20 mb-2 w-72 max-w-[calc(100vw-3rem)] rounded-xl border border-[var(--border)] bg-[var(--card)] p-1.5 shadow-lg">
          {open === "menu" ? (
            <>
              <Entry
                icon={Paperclip}
                label={t("Upload a file or image")}
                onClick={() => {
                  setOpen(null);
                  picker.current?.click();
                }}
              />
              <Entry
                icon={MessagesSquare}
                label={t("A past conversation")}
                onClick={() => setOpen("conversations")}
              />
            </>
          ) : (
            <Conversations
              currentId={currentId}
              onBack={() => setOpen("menu")}
              onPick={(item) => {
                setOpen(null);
                onConversation(item.id, item.title);
              }}
            />
          )}
        </div>
      )}
    </div>
  );
}

function Entry({
  icon: Icon,
  label,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  onClick: () => void;
}) {
  return (
    <button type="button" className={ROW} onClick={onClick}>
      <Icon size={16} className="shrink-0 text-[var(--muted-foreground)]" />
      {label}
    </button>
  );
}

function Conversations({
  currentId,
  onBack,
  onPick,
}: {
  currentId: string;
  onBack: () => void;
  onPick: (item: ConversationSummary) => void;
}) {
  const { t } = useTranslation();
  const [items, setItems] = useState<ConversationSummary[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [more, setMore] = useState(false);
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);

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
  const shown = items.filter(
    (item) => item.id !== currentId && item.title.toLowerCase().includes(wanted),
  );
  return (
    <>
      <div className="mb-1 flex items-center gap-1">
        <button
          type="button"
          onClick={onBack}
          aria-label={t("Back")}
          className="rounded-md p-1.5 text-[var(--muted-foreground)] hover:bg-[var(--accent)]"
        >
          <ArrowLeft size={15} />
        </button>
        <input
          autoFocus
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          aria-label={t("Find a conversation")}
          placeholder={t("Find a conversation")}
          className="min-w-0 flex-1 bg-transparent px-1 py-1 text-sm outline-none placeholder:text-[var(--muted-foreground)]"
        />
      </div>
      <div className="max-h-64 overflow-y-auto">
        {shown.map((item) => (
          <button key={item.id} type="button" className={ROW} onClick={() => onPick(item)}>
            <span className="truncate">
              {item.title === "New conversation" ? t("New conversation") : item.title}
            </span>
          </button>
        ))}
        {state !== "ready" ? (
          <p className="px-2.5 py-2 text-sm text-[var(--muted-foreground)]">
            {state === "loading" ? t("Loading…") : t("The list could not be loaded.")}
          </p>
        ) : (
          !shown.length && (
            <p className="px-2.5 py-2 text-sm text-[var(--muted-foreground)]">
              {t("No conversation found.")}
            </p>
          )
        )}
        {more && state === "ready" && (
          <button
            type="button"
            className={`${ROW} text-[var(--muted-foreground)]`}
            onClick={() => setOffset((value) => value + PAGE)}
          >
            {t("Show more")}
          </button>
        )}
      </div>
    </>
  );
}
