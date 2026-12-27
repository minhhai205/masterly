"use client";

import { useCallback, useRef, useState, type DragEvent } from "react";
import { AlertTriangle, FolderInput, Loader2, Upload, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  ACCEPTED_DOCUMENTS,
  DOCUMENT_EXTENSIONS,
  extensionOf,
  formatBytes,
  KnowledgeRefused,
  MAX_DOCUMENT_MB,
  MAX_UPLOAD_FILES,
  uploadDocuments,
  type KnowledgeBase,
  type RefusedFile,
} from "@/features/knowledge/api";
import Tooltip from "@/shared/ui/Tooltip";
import { useKnowledgeText } from "./DocumentStatus";
import { DocumentIcon } from "./DocumentTree";

/** A file chosen to be uploaded; *path* is its place inside a picked folder. */
interface Chosen {
  key: string;
  file: File;
  path: string;
  /** Why it will be skipped, as a refusal code; "" when it can go. */
  problem: string;
}

function problemOf(file: File): string {
  if (!DOCUMENT_EXTENSIONS.includes(extensionOf(file.name))) return "unsupported";
  if (file.size === 0) return "empty";
  if (file.size > MAX_DOCUMENT_MB * 1024 * 1024) return "too_large";
  return "";
}

function chosen(file: File, path = ""): Chosen {
  return { key: `${path || file.name}:${file.size}:${file.lastModified}`, file, path, problem: problemOf(file) };
}

interface AddDocumentsProps {
  base: KnowledgeBase;
  /** Without an embedding model nothing uploaded could be processed. */
  embeddingReady: boolean;
  /** After an upload; *allTaken* when no file was refused. */
  onUploaded: (allTaken: boolean) => Promise<void>;
}

/** Choose files or a whole folder, pick where they go, upload them to be processed. */
export function AddDocuments({ base, embeddingReady, onUploaded }: AddDocumentsProps) {
  const { t } = useTranslation();
  const text = useKnowledgeText();
  const fileInput = useRef<HTMLInputElement>(null);
  const folderInput = useRef<HTMLInputElement | null>(null);
  const depth = useRef(0);
  const [items, setItems] = useState<Chosen[]>([]);
  const [folder, setFolder] = useState("");
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [refused, setRefused] = useState<RefusedFile[]>([]);
  const [error, setError] = useState("");

  // Picking a folder is not in React's typings, but browsers support it.
  const setFolderInput = useCallback((element: HTMLInputElement | null) => {
    folderInput.current = element;
    if (element) {
      element.setAttribute("webkitdirectory", "");
      element.setAttribute("directory", "");
    }
  }, []);

  const add = (incoming: Chosen[]) => {
    setRefused([]);
    setError("");
    setItems((current) => {
      const known = new Set(current.map((item) => item.key));
      return [...current, ...incoming.filter((item) => !known.has(item.key))];
    });
  };

  const ready = items.filter((item) => !item.problem);
  const skipped = items.length - ready.length;

  const upload = async () => {
    if (!ready.length || uploading) return;
    setUploading(true);
    setError("");
    const refusedNow: RefusedFile[] = [];
    try {
      // The server takes a limited number of files per request.
      for (let start = 0; start < ready.length; start += MAX_UPLOAD_FILES) {
        const batch = ready.slice(start, start + MAX_UPLOAD_FILES);
        const keepsFolders = batch.some((item) => item.path);
        const result = await uploadDocuments(
          base.id,
          batch.map((item) => item.file),
          folder,
          keepsFolders ? batch.map((item) => item.path || item.file.name) : undefined,
        );
        refusedNow.push(...result.refused);
      }
      setItems([]);
      setRefused(refusedNow);
      await onUploaded(refusedNow.length === 0);
    } catch (exc) {
      setError(text.refusal(exc instanceof KnowledgeRefused ? exc.code : ""));
      await onUploaded(false);
    } finally {
      setUploading(false);
    }
  };

  const hasFiles = (event: DragEvent) => Array.from(event.dataTransfer.types).includes("Files");

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-[14px] font-medium">{t("Add documents")}</h2>
        <p className="mt-0.5 text-[12.5px] text-[var(--muted-foreground)]">
          {t("Each document is read, split into passages and indexed so the tutor can search it.")}
        </p>
      </div>

      <button
        type="button"
        onClick={() => fileInput.current?.click()}
        onDragEnter={(event) => {
          if (!hasFiles(event)) return;
          event.preventDefault();
          depth.current += 1;
          setDragging(true);
        }}
        onDragOver={(event) => {
          if (!hasFiles(event)) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = "copy";
        }}
        onDragLeave={(event) => {
          if (!hasFiles(event)) return;
          depth.current = Math.max(0, depth.current - 1);
          if (depth.current === 0) setDragging(false);
        }}
        onDrop={(event) => {
          if (!hasFiles(event)) return;
          event.preventDefault();
          depth.current = 0;
          setDragging(false);
          add(Array.from(event.dataTransfer.files).map((file) => chosen(file)));
        }}
        disabled={uploading}
        className={`flex w-full flex-col items-center gap-2 rounded-xl border-2 border-dashed px-5 py-8 text-center transition-colors disabled:opacity-50 ${
          dragging
            ? "border-[var(--primary)] bg-[var(--primary)]/5"
            : "border-[var(--border)] hover:border-[var(--ring)]/50 hover:bg-[var(--muted)]/30"
        }`}
      >
        <Upload size={20} className="text-[var(--muted-foreground)]" />
        <span className="text-[13px] font-medium">
          {dragging ? t("Drop files to add them") : t("Choose files or drop them here")}
        </span>
        <span className="text-[11.5px] text-[var(--muted-foreground)]">
          {t("PDF, Word, PowerPoint, text, Markdown or images, up to {{mb}} MB each", { mb: MAX_DOCUMENT_MB })}
        </span>
      </button>
      <input
        ref={fileInput}
        type="file"
        multiple
        accept={ACCEPTED_DOCUMENTS}
        className="hidden"
        onChange={(event) => {
          add(Array.from(event.target.files ?? []).map((file) => chosen(file)));
          event.target.value = "";
        }}
      />
      <input
        ref={setFolderInput}
        type="file"
        multiple
        className="hidden"
        onChange={(event) => {
          add(Array.from(event.target.files ?? []).map((file) => chosen(file, file.webkitRelativePath)));
          event.target.value = "";
        }}
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => folderInput.current?.click()}
          disabled={uploading}
          className="inline-flex items-center gap-1.5 text-[12.5px] font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-50"
        >
          <FolderInput size={14} />
          {t("Or upload a whole folder, keeping its folders")}
        </button>
        <label className="flex items-center gap-2 text-[12.5px]">
          <span className="text-[var(--muted-foreground)]">{t("Add to folder")}</span>
          <select
            value={folder}
            onChange={(event) => setFolder(event.target.value)}
            disabled={uploading}
            className="max-w-56 rounded-lg border border-[var(--border)] bg-[var(--background)] px-2 py-1.5 text-[12.5px] outline-none"
          >
            <option value="">{t("Top of the document library")}</option>
            {base.folders.map((path) => (
              <option key={path} value={path}>
                {path}
              </option>
            ))}
          </select>
        </label>
      </div>

      {items.length > 0 && (
        <div className="rounded-xl border border-[var(--border)]">
          <div className="flex items-center justify-between gap-2 border-b border-[var(--border)] px-3 py-2">
            <span className="text-[12.5px] font-medium">
              {skipped
                ? t("{{ready}} ready, {{skipped}} will be skipped", { ready: ready.length, skipped })
                : t("{{count}} files ready", { count: ready.length })}
            </span>
            <button
              type="button"
              onClick={() => setItems([])}
              disabled={uploading}
              className="text-[12px] text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-50"
            >
              {t("Clear")}
            </button>
          </div>
          <ul className="max-h-72 divide-y divide-[var(--border)] overflow-y-auto">
            {items.map((item) => (
              <li key={item.key} className="flex items-center gap-2 px-3 py-2">
                <DocumentIcon name={item.file.name} />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[12.5px]">{item.path || item.file.name}</div>
                  <div className="text-[11px] text-[var(--muted-foreground)]">
                    {formatBytes(item.file.size)}
                    {item.problem && (
                      <span className="text-amber-700 dark:text-amber-300"> · {text.refusal(item.problem)}</span>
                    )}
                  </div>
                </div>
                <Tooltip label={t("Remove")} side="top">
                  <button
                    type="button"
                    onClick={() => setItems((current) => current.filter((other) => other.key !== item.key))}
                    disabled={uploading}
                    aria-label={t("Remove")}
                    className="rounded p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
                  >
                    <X size={13} />
                  </button>
                </Tooltip>
              </li>
            ))}
          </ul>
        </div>
      )}

      {error && <p className="text-[12.5px] text-red-600 dark:text-red-400">{error}</p>}

      {refused.length > 0 && (
        <div className="rounded-lg border border-amber-300/60 bg-amber-50 px-3.5 py-3 text-[12.5px] text-amber-800 dark:border-amber-800/60 dark:bg-amber-950/30 dark:text-amber-200">
          <div className="flex items-center gap-1.5 font-medium">
            <AlertTriangle size={14} />
            {t("{{count}} files were not added", { count: refused.length })}
          </div>
          <ul className="mt-1.5 space-y-0.5">
            {refused.map((item, index) => (
              <li key={`${item.name}:${index}`}>
                <span className="font-medium">{item.name}</span>: {text.refusal(item.code)}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => void upload()}
          disabled={!ready.length || uploading || !embeddingReady}
          className="inline-flex h-9 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {uploading ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />}
          {uploading ? t("Uploading…") : t("Upload")}
        </button>
      </div>
    </div>
  );
}
