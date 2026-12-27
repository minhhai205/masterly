"use client";

import { useEffect, useState } from "react";
import {
  ArrowLeft,
  Download,
  FileText,
  Loader2,
  Maximize2,
  Minimize2,
  PanelLeftClose,
  PanelLeftOpen,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { Markdown } from "@/components/chat/Markdown";
import {
  canPreview,
  documentFileUrl,
  extensionOf,
  formatBytes,
  IMAGE_EXTENSIONS,
  type KnowledgeDocument,
} from "@/features/knowledge/api";
import { apiFetch } from "@/lib/api";
import Tooltip from "@/shared/ui/Tooltip";
import { DocumentConcepts } from "./DocumentConcepts";
import { DocumentIcon } from "./DocumentTree";

/** More text than this is cut: a page does not need a whole book to be read. */
const MAX_PREVIEW_CHARS = 400_000;

interface DocumentPreviewProps {
  baseId: string;
  document: KnowledgeDocument | null;
  /** The page a PDF opens at. */
  page?: number;
  listCollapsed: boolean;
  onToggleList: () => void;
  /** On phones, back to the list. */
  onBack: () => void;
}

/** The selected document: a PDF, text or Markdown shown in the page; anything else to download. */
export function DocumentPreview({
  baseId,
  document,
  page,
  listCollapsed,
  onToggleList,
  onBack,
}: DocumentPreviewProps) {
  const { t } = useTranslation();
  const [fullscreen, setFullscreen] = useState(false);
  const [view, setView] = useState<"document" | "concepts">("document");
  /** The page a concept's source was opened at, for the document it was opened in. */
  const [opened, setOpened] = useState<{ id: string; page: number } | null>(null);

  useEffect(() => {
    if (!fullscreen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setFullscreen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullscreen]);

  const listToggle = (
    <Tooltip label={listCollapsed ? t("Show file list") : t("Hide file list")} side="bottom">
      <button
        type="button"
        onClick={onToggleList}
        aria-label={listCollapsed ? t("Show file list") : t("Hide file list")}
        className="flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)] max-md:hidden"
      >
        {listCollapsed ? <PanelLeftOpen size={14} /> : <PanelLeftClose size={14} />}
      </button>
    </Tooltip>
  );

  if (!document) {
    return (
      <div className="flex h-full flex-col">
        <div className="flex items-center border-b border-[var(--border)] px-3 py-1.5">{listToggle}</div>
        <div className="flex flex-1 flex-col items-center justify-center gap-3 px-6 text-center">
          <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--muted)] text-[var(--muted-foreground)]">
            <FileText className="h-5 w-5" />
          </span>
          <div className="text-[13px] font-medium">{t("Select a file to preview")}</div>
          <p className="max-w-xs text-[12px] leading-relaxed text-[var(--muted-foreground)]">
            {t("Pick a document from the list to view it here.")}
          </p>
        </div>
      </div>
    );
  }

  const download = documentFileUrl(baseId, document.id);
  const details = [
    formatBytes(document.size),
    document.pages ? t("{{count}} pages", { count: document.pages }) : "",
    document.folder,
  ].filter(Boolean);

  return (
    <div
      className={
        fullscreen
          ? "fixed inset-0 z-50 flex flex-col bg-[var(--background)]"
          : "flex h-full min-h-0 flex-col"
      }
    >
      <div className="flex items-center gap-2 border-b border-[var(--border)] px-3 py-1.5">
        <button
          type="button"
          onClick={onBack}
          aria-label={t("Back")}
          className="flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted-foreground)] hover:bg-[var(--muted)] md:hidden"
        >
          <ArrowLeft size={14} />
        </button>
        {!fullscreen && listToggle}
        <DocumentIcon name={document.name} />
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] font-medium">{document.name}</div>
          <div className="truncate text-[11px] text-[var(--muted-foreground)]">{details.join(" · ")}</div>
        </div>
        <div className="flex shrink-0 items-center gap-0.5 rounded-lg bg-[var(--muted)] p-0.5">
          {(
            [
              ["document", t("Document")],
              ["concepts", t("Concepts")],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              onClick={() => setView(value)}
              aria-pressed={view === value}
              className={`h-6 rounded-md px-2 text-[11.5px] font-medium transition ${
                view === value
                  ? "bg-[var(--background)] text-[var(--foreground)] shadow-sm"
                  : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {canPreview(document) && (
          <Tooltip label={fullscreen ? t("Exit full screen") : t("Full screen")} side="bottom">
            <button
              type="button"
              onClick={() => setFullscreen((value) => !value)}
              aria-label={fullscreen ? t("Exit full screen") : t("Full screen")}
              className="flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
            >
              {fullscreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
            </button>
          </Tooltip>
        )}
        <Tooltip label={t("Download")} side="bottom">
          <a
            href={download}
            download={document.name}
            aria-label={t("Download")}
            className="flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
          >
            <Download size={14} />
          </a>
        </Tooltip>
      </div>
      <div className="min-h-0 flex-1 overflow-hidden">
        {view === "concepts" ? (
          <DocumentConcepts
            key={document.id}
            baseId={baseId}
            document={document}
            onOpenPage={(at) => {
              setOpened({ id: document.id, page: at });
              setView("document");
            }}
          />
        ) : (
          <PreviewBody
            key={`${document.id}:${opened?.id === document.id ? opened.page : ""}`}
            baseId={baseId}
            document={document}
            page={opened?.id === document.id ? opened.page : page}
          />
        )}
      </div>
    </div>
  );
}

function PreviewBody({
  baseId,
  document,
  page,
}: {
  baseId: string;
  document: KnowledgeDocument;
  page?: number;
}) {
  const { t } = useTranslation();
  const ext = extensionOf(document.name);
  const url = documentFileUrl(baseId, document.id, true);
  const isText = ext === "txt" || ext === "md" || ext === "markdown";
  const isImage = IMAGE_EXTENSIONS.has(ext);
  const [text, setText] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!isText) return;
    const controller = new AbortController();
    apiFetch(url, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(String(response.status));
        setText(await response.text());
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [isText, url]);

  if (ext === "pdf") {
    return (
      <iframe
        src={page ? `${url}#page=${page}` : url}
        title={document.name}
        className="h-full w-full border-0 bg-white"
      />
    );
  }
  if (isImage) {
    return (
      <div className="flex h-full items-center justify-center overflow-auto p-4">
        {/* eslint-disable-next-line @next/next/no-img-element -- a private file, not a site asset */}
        <img src={url} alt={document.name} className="max-h-full max-w-full object-contain" />
      </div>
    );
  }
  if (!isText) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
        <DocumentIcon name={document.name} size={28} />
        <div className="text-[13px] font-medium">{t("No preview available")}</div>
        <p className="max-w-xs text-[12px] text-[var(--muted-foreground)]">
          {t("Download the file to open it on your device.")}
        </p>
        <a
          href={documentFileUrl(baseId, document.id)}
          download={document.name}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 text-[12.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90"
        >
          <Download size={14} />
          {t("Download")}
        </a>
      </div>
    );
  }
  if (failed) {
    return (
      <div className="flex h-full items-center justify-center text-[13px] text-[var(--muted-foreground)]">
        {t("The file could not be opened.")}
      </div>
    );
  }
  if (text === null) {
    return (
      <div className="flex h-full items-center justify-center text-[var(--muted-foreground)]">
        <Loader2 size={16} className="animate-spin" />
      </div>
    );
  }
  const cut = text.length > MAX_PREVIEW_CHARS;
  const shown = cut ? text.slice(0, MAX_PREVIEW_CHARS) : text;
  return (
    <div className="h-full overflow-y-auto px-5 py-4 sm:px-8">
      {ext === "txt" ? (
        <pre className="whitespace-pre-wrap break-words font-mono text-[12.5px] leading-6">{shown}</pre>
      ) : (
        <div className="mx-auto max-w-3xl">
          <Markdown text={shown} />
        </div>
      )}
      {cut && (
        <p className="mt-4 border-t border-[var(--border)] pt-3 text-[12px] text-[var(--muted-foreground)]">
          {t("Only the beginning is shown. Download the file to read all of it.")}
        </p>
      )}
    </div>
  );
}
