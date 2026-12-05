"use client";

import { useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import {
  Check,
  ChevronDown,
  FileText,
  Library,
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
import {
  documentsRoute,
  getBase,
  listBases,
  type KnowledgeBase,
  type KnowledgeDocument,
} from "@/features/knowledge/api";
import type { SourceChoice } from "@/features/learning/api";

const PAGE = 50;

type Tab = "files" | "knowledge" | "chats";
const TABS: Tab[] = ["files", "knowledge", "chats"];

/** A knowledge base chosen whole, or one document in it; keyed by `knowledgeKey`. */
export type KnowledgeChoice = SourceChoice & { kind: "knowledge_base" };

export const knowledgeKey = (choice: { id: string; document?: string }) =>
  choice.document ? `${choice.id}/${choice.document}` : choice.id;

interface SourcesStepProps {
  files: PendingAttachment[];
  /** More were picked than there is room for. */
  full: boolean;
  onFiles: (files: FileList) => void;
  onRemoveFile: (key: string) => void;
  chats: Map<string, string>;
  onToggleChat: (id: string, title: string) => void;
  knowledge: Map<string, KnowledgeChoice>;
  onToggleKnowledge: (choice: KnowledgeChoice) => void;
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
    key: Tab;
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
      key: "knowledge",
      label: t("Knowledge bases"),
      icon: Library,
      count: props.knowledge.size,
    },
    {
      key: "chats",
      label: t("Conversations"),
      icon: MessagesSquare,
      count: props.chats.size,
    },
  ];
  const [tab, setTab] = useState<Tab>("files");
  const chosen = props.files.length + props.knowledge.size + props.chats.size;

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
              const step = event.key === "ArrowRight" ? 1 : TABS.length - 1;
              const next = TABS[(TABS.indexOf(tab) + step) % TABS.length];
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
        ) : tab === "knowledge" ? (
          <KnowledgePanel
            chosen={props.knowledge}
            onToggle={props.onToggleKnowledge}
            room={props.room}
          />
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

const CHECKBOX = "flex h-5 w-5 shrink-0 items-center justify-center rounded-md border";

/**
 * The workspace's knowledge bases. The tutor searches a chosen one; opening a
 * base lists its documents, so one of them can be chosen alone instead.
 */
function KnowledgePanel({
  chosen,
  onToggle,
  room,
}: {
  chosen: Map<string, KnowledgeChoice>;
  onToggle: (choice: KnowledgeChoice) => void;
  room: boolean;
}) {
  const { t } = useTranslation();
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [open, setOpen] = useState<string | null>(null);
  const [documents, setDocuments] = useState<
    Record<string, KnowledgeDocument[] | "loading" | "error">
  >({});

  useEffect(() => {
    let cancelled = false;
    listBases()
      .then((list) => {
        if (cancelled) return;
        setBases(list.bases);
        setState("ready");
      })
      .catch(() => {
        if (!cancelled) setState("error");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const expand = (id: string) => {
    setOpen(open === id ? null : id);
    if (documents[id] && documents[id] !== "error") return;
    setDocuments((current) => ({ ...current, [id]: "loading" }));
    getBase(id)
      .then((detail) =>
        setDocuments((current) => ({ ...current, [id]: detail.documents })),
      )
      .catch(() => setDocuments((current) => ({ ...current, [id]: "error" })));
  };

  if (state !== "ready")
    return (
      <p className="text-sm text-[var(--muted-foreground)]">
        {state === "loading" ? t("Loading…") : t("The list could not be loaded.")}
      </p>
    );
  return (
    <div className="space-y-3">
      <ul className="max-h-[300px] space-y-1.5 overflow-y-auto overscroll-contain pr-1">
        {bases.map((base) => {
          const whole = chosen.has(base.id);
          const listed = documents[base.id];
          const expanded = open === base.id;
          return (
            <li
              key={base.id}
              className={`rounded-xl border ${
                whole ? "border-[var(--primary)]" : "border-[var(--border)]"
              }`}
            >
              <div className="flex items-center">
                <button
                  type="button"
                  aria-pressed={whole}
                  disabled={!whole && !room}
                  onClick={() =>
                    onToggle({ kind: "knowledge_base", id: base.id, label: base.name })
                  }
                  className={`flex min-w-0 flex-1 items-center gap-3 rounded-xl px-3 py-2.5 text-left transition disabled:cursor-not-allowed disabled:opacity-50 ${
                    whole ? "bg-[var(--primary)]/5" : "hover:bg-[var(--accent)]/60"
                  }`}
                >
                  <span
                    className={`${CHECKBOX} ${
                      whole
                        ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]"
                        : "border-[var(--input)]"
                    }`}
                  >
                    {whole && <Check size={12} />}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex min-w-0 items-center gap-2">
                      <span className="truncate text-sm">{base.name}</span>
                      {base.is_default && (
                        <span className="shrink-0 rounded-full bg-[var(--muted)] px-1.5 py-px text-[10px] font-medium text-[var(--muted-foreground)]">
                          {t("Default")}
                        </span>
                      )}
                    </span>
                    <span className="block truncate text-xs text-[var(--muted-foreground)]">
                      {base.needs_reprocess
                        ? t("Needs reprocessing")
                        : base.ready
                          ? t("{{count}} documents ready", { count: base.ready })
                          : t("No documents yet")}
                    </span>
                  </span>
                </button>
                {base.documents > 0 && (
                  <button
                    type="button"
                    onClick={() => expand(base.id)}
                    aria-expanded={expanded}
                    aria-label={expanded ? t("Hide documents") : t("Choose single documents")}
                    title={expanded ? t("Hide documents") : t("Choose single documents")}
                    className="mr-1.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
                  >
                    <ChevronDown
                      size={15}
                      className={`transition-transform ${expanded ? "rotate-180" : ""}`}
                    />
                  </button>
                )}
              </div>
              {expanded && (
                <div className="border-t border-[var(--border)] px-2 py-2">
                  {listed === "loading" || listed === undefined ? (
                    <p className="px-2 py-1 text-xs text-[var(--muted-foreground)]">
                      {t("Loading…")}
                    </p>
                  ) : listed === "error" ? (
                    <p className="px-2 py-1 text-xs text-[var(--muted-foreground)]">
                      {t("The list could not be loaded.")}
                    </p>
                  ) : (
                    <ul className="max-h-48 space-y-0.5 overflow-y-auto">
                      {listed.map((document) => {
                        const choice: KnowledgeChoice = {
                          kind: "knowledge_base",
                          id: base.id,
                          document: document.id,
                          label: document.name,
                        };
                        const active = !whole && chosen.has(knowledgeKey(choice));
                        const failed = document.status === "failed";
                        return (
                          <li key={document.id}>
                            <button
                              type="button"
                              aria-pressed={active}
                              disabled={whole || failed || (!active && !room)}
                              onClick={() => onToggle(choice)}
                              className={`flex w-full min-w-0 items-center gap-3 rounded-lg px-2 py-1.5 text-left transition disabled:cursor-not-allowed disabled:opacity-50 ${
                                active ? "bg-[var(--primary)]/5" : "hover:bg-[var(--accent)]/60"
                              }`}
                            >
                              <span
                                className={`${CHECKBOX} h-4 w-4 ${
                                  active || whole
                                    ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]"
                                    : "border-[var(--input)]"
                                }`}
                              >
                                {(active || whole) && <Check size={10} />}
                              </span>
                              <span className="min-w-0 flex-1">
                                <span className="block truncate text-[13px]">
                                  {document.folder
                                    ? `${document.folder}/${document.name}`
                                    : document.name}
                                </span>
                                {(whole || failed || document.status === "processing") && (
                                  <span className="block truncate text-[11px] text-[var(--muted-foreground)]">
                                    {whole
                                      ? t("Covered by the whole knowledge base")
                                      : failed
                                        ? t("Could not be processed")
                                        : t("Processing")}
                                  </span>
                                )}
                              </span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ul>
      <p className="text-xs leading-5 text-[var(--muted-foreground)]">
        {t("The tutor searches a knowledge base rather than reading it whole.")}{" "}
        <Link
          href={documentsRoute}
          className="underline underline-offset-4 hover:text-[var(--foreground)]"
        >
          {t("Manage documents")}
        </Link>
      </p>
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
