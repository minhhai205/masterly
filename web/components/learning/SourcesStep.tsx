"use client";

import { useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  FileText,
  Library,
  Upload,
  X,
  type LucideIcon,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { useKnowledgeText } from "@/components/knowledge/DocumentStatus";
import {
  ACCEPTED_DOCUMENTS,
  DOCUMENT_EXTENSIONS,
  documentsRoute,
  extensionOf,
  formatBytes,
  getBase,
  MAX_DOCUMENT_MB,
  type KnowledgeBase,
  type KnowledgeDocument,
} from "@/features/knowledge/api";

type Tab = "files" | "libraries";
const TABS: Tab[] = ["files", "libraries"];

/** A file chosen to be uploaded; *problem* is why it cannot be, as a refusal code. */
export interface ChosenFile {
  key: string;
  file: File;
  problem: string;
}

export function chosenFile(file: File): ChosenFile {
  const problem = !DOCUMENT_EXTENSIONS.includes(extensionOf(file.name))
    ? "unsupported"
    : file.size === 0
      ? "empty"
      : file.size > MAX_DOCUMENT_MB * 1024 * 1024
        ? "too_large"
        : "";
  return { key: `${file.name}:${file.size}:${file.lastModified}`, file, problem };
}

interface SourcesStepProps {
  /** The group has an embedding model: documents can be read. Null while not known. */
  ready: boolean | null;
  bases: KnowledgeBase[] | null;
  failed: boolean;
  files: ChosenFile[];
  onFiles: (files: File[]) => void;
  onRemoveFile: (key: string) => void;
  /** The documents chosen, by id. */
  documents: Set<string>;
  onDocuments: (ids: string[], chosen: boolean) => void;
  /** How many more can be chosen. */
  room: number;
  limit: number;
}

/** The documents a path is built from: files to upload, or documents already kept. */
export function SourcesStep(props: SourcesStepProps) {
  const { t } = useTranslation();
  const tabId = useId();
  const tabs: { key: Tab; label: string; icon: LucideIcon; count: number }[] = [
    { key: "files", label: t("Upload files"), icon: FileText, count: props.files.length },
    { key: "libraries", label: t("Document libraries"), icon: Library, count: props.documents.size },
  ];
  const [tab, setTab] = useState<Tab>("files");

  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-lg font-semibold">{t("What do you learn from?")}</h3>
        <p className="mt-1 text-sm leading-6 text-[var(--muted-foreground)]">
          {t(
            "The path follows the order of your documents. Without any, the system looks for pages on the web that teach your goal.",
          )}
        </p>
      </div>
      {props.ready === false && (
        <p className="flex items-start gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2.5 text-xs leading-5 text-amber-800 dark:text-amber-200">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          {t(
            "Your group has no embedding model, so documents cannot be read. You can still build a path from the goal alone.",
          )}
        </p>
      )}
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
              if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
              event.preventDefault();
              const next = TABS[(TABS.indexOf(tab) + 1) % TABS.length];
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
        {tab === "files" ? <FilesPanel {...props} /> : <LibrariesPanel {...props} />}
      </div>
      {props.room <= 0 && (
        <p className="text-xs text-[var(--muted-foreground)]">
          {t("A learning path takes at most {{n}} documents.", { n: props.limit })}
        </p>
      )}
    </div>
  );
}

function FilesPanel({ files, onFiles, onRemoveFile, room, ready }: SourcesStepProps) {
  const { t } = useTranslation();
  const text = useKnowledgeText();
  const picker = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const closed = room <= 0 || ready === false;
  return (
    <div className="space-y-3">
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        accept={ACCEPTED_DOCUMENTS}
        onChange={(event) => {
          if (event.target.files?.length) onFiles([...event.target.files]);
          event.target.value = "";
        }}
      />
      <button
        type="button"
        disabled={closed}
        onClick={() => picker.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setOver(false);
          if (event.dataTransfer.files.length) onFiles([...event.dataTransfer.files]);
        }}
        className={`flex w-full flex-col items-center gap-1.5 rounded-xl border border-dashed px-4 py-6 text-center transition disabled:cursor-not-allowed disabled:opacity-50 ${
          over ? "border-[var(--primary)] bg-[var(--primary)]/5" : "border-[var(--border)] hover:bg-[var(--accent)]/60"
        }`}
      >
        <Upload size={18} className="text-[var(--muted-foreground)]" />
        <span className="text-sm font-medium">{t("Drop files here or choose them")}</span>
        <span className="text-xs text-[var(--muted-foreground)]">
          {t("PDF, Word, PowerPoint, text, Markdown or images, up to {{mb}} MB each. They are kept in a new document library.", {
            mb: MAX_DOCUMENT_MB,
          })}
        </span>
      </button>
      {files.length > 0 && (
        <ul className="max-h-52 space-y-1 overflow-y-auto">
          {files.map((item) => (
            <li
              key={item.key}
              className="flex items-center gap-2.5 rounded-lg border border-[var(--border)] px-3 py-2"
            >
              <FileText size={14} className="shrink-0 text-[var(--muted-foreground)]" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px]">{item.file.name}</span>
                {item.problem && (
                  <span className="block text-[11px] text-[var(--destructive)]">{text.refusal(item.problem)}</span>
                )}
              </span>
              <span className="shrink-0 text-[11px] tabular-nums text-[var(--muted-foreground)]">
                {formatBytes(item.file.size)}
              </span>
              <button
                type="button"
                onClick={() => onRemoveFile(item.key)}
                aria-label={t("Remove {{name}}", { name: item.file.name })}
                className="shrink-0 rounded p-1 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
              >
                <X size={14} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Box({ state }: { state: "on" | "some" | "off" }) {
  return (
    <span
      className={`flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded border ${
        state === "off"
          ? "border-[var(--input)]"
          : "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]"
      }`}
    >
      {state === "on" && <Check size={12} />}
      {state === "some" && <span className="h-0.5 w-2 rounded bg-current" />}
    </span>
  );
}

/** The workspace's libraries: a whole one, or some documents of it. */
function LibrariesPanel({ bases, failed, documents, onDocuments, room, ready }: SourcesStepProps) {
  const { t } = useTranslation();
  if (bases === null)
    return (
      <p className="text-sm text-[var(--muted-foreground)]">
        {failed ? t("The list could not be loaded.") : t("Loading…")}
      </p>
    );
  const filled = bases.filter((base) => base.documents > 0);
  if (filled.length === 0)
    return <p className="text-sm text-[var(--muted-foreground)]">{t("No document libraries available")}</p>;
  return (
    <div className="space-y-3">
      <ul className="max-h-[300px] space-y-1.5 overflow-y-auto overscroll-contain pr-1">
        {filled.map((base) => (
          <LibraryRow
            key={base.id}
            base={base}
            documents={documents}
            onDocuments={onDocuments}
            room={ready === false ? 0 : room}
          />
        ))}
      </ul>
      <Link
        href={documentsRoute}
        className="text-xs text-[var(--muted-foreground)] underline underline-offset-4 hover:text-[var(--foreground)]"
      >
        {t("Manage documents")}
      </Link>
    </div>
  );
}

function LibraryRow({
  base,
  documents,
  onDocuments,
  room,
}: {
  base: KnowledgeBase;
  documents: Set<string>;
  onDocuments: (ids: string[], chosen: boolean) => void;
  room: number;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [listed, setListed] = useState<KnowledgeDocument[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getBase(base.id)
      .then((detail) => {
        if (!cancelled) setListed(detail.documents);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [base.id]);

  const usable = (listed ?? []).filter((document) => document.status !== "failed").map((document) => document.id);
  const count = usable.filter((id) => documents.has(id)).length;
  const state = count === 0 ? "off" : count === usable.length ? "on" : "some";
  const missing = usable.length - count;
  return (
    <li className={`rounded-xl border ${count ? "border-[var(--primary)]" : "border-[var(--border)]"}`}>
      <div className="flex items-center">
        <button
          type="button"
          aria-pressed={state === "on"}
          disabled={!usable.length || (state !== "on" && missing > room)}
          onClick={() => onDocuments(usable, state !== "on")}
          className="flex min-w-0 flex-1 items-center gap-3 rounded-xl px-3 py-2.5 text-left transition hover:bg-[var(--accent)]/60 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Box state={state} />
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm">{base.name}</span>
            <span className="block truncate text-xs text-[var(--muted-foreground)]">
              {failed
                ? t("The list could not be loaded.")
                : count
                  ? t("{{chosen}} of {{count}} documents", { chosen: count, count: usable.length })
                  : t("{{count}} documents", { count: base.documents })}
            </span>
          </span>
        </button>
        <button
          type="button"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          aria-label={open ? t("Hide documents") : t("Choose single documents")}
          title={open ? t("Hide documents") : t("Choose single documents")}
          className="mr-1.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
        >
          <ChevronDown size={15} className={`transition-transform ${open ? "rotate-180" : ""}`} />
        </button>
      </div>
      {open && (
        <ul className="max-h-48 space-y-0.5 overflow-y-auto border-t border-[var(--border)] px-2 py-2">
          {(listed ?? []).map((document) => {
            const active = documents.has(document.id);
            const broken = document.status === "failed";
            return (
              <li key={document.id}>
                <button
                  type="button"
                  aria-pressed={active}
                  disabled={broken || (!active && room <= 0)}
                  onClick={() => onDocuments([document.id], !active)}
                  className="flex w-full min-w-0 items-center gap-3 rounded-lg px-2 py-1.5 text-left transition hover:bg-[var(--accent)]/60 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Box state={active ? "on" : "off"} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13px]">
                      {document.folder ? `${document.folder}/${document.name}` : document.name}
                    </span>
                    {document.status !== "ready" && (
                      <span className="block text-[11px] text-[var(--muted-foreground)]">
                        {broken ? t("Could not be processed") : t("Processing")}
                      </span>
                    )}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </li>
  );
}
