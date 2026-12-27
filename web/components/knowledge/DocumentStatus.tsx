"use client";

import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  MAX_DOCUMENT_MB,
  MAX_UPLOAD_FILES,
  type KnowledgeBase,
  type KnowledgeDocument,
} from "@/features/knowledge/api";

/** Why a document failed to be processed, by the server's code. */
const FAILURES: Record<string, string> = {
  unreadable: "The file could not be read.",
  protected: "The file is password-protected.",
  no_text: "No text was found in the file.",
  missing: "The stored file is missing. Upload it again.",
  embedding_not_set: "No embedding model is set for your group.",
  embedding_failed: "The embedding model did not answer. Try again.",
  embedding_changed: "The embedding model changed while the file was processed.",
  images_failed: "The chat model could not read the images. Try again.",
  needs_vision: "This file is an image or a scan, and the group's chat model cannot read images.",
};

/** What a ready document left out, by code. */
const NOTES: Record<string, string> = {
  figures_left: "{{count}} images past the first 64 were left out.",
  images_failed: "{{count}} images could not be read.",
  images_skipped: "{{count}} images were left out: the group's chat model cannot read images.",
  scans_left: "{{count}} scanned pages past the first 100 were not read.",
};

/** Why the server refused a request, by its code. */
const REFUSALS: Record<string, string> = {
  bad_folder: "That folder name cannot be used.",
  bad_name: "Enter a name of at most 100 characters.",
  embedding_not_set: "No embedding model is set for your group.",
  empty: "The file is empty.",
  folder_taken: "A folder with this name is already there.",
  into_itself: "A folder cannot go inside itself.",
  name_taken: "That name is already used here.",
  needs_reprocess: "Process the document library again with the new embedding model first.",
  no_folder: "That folder no longer exists.",
  not_found: "It no longer exists. Reload the page.",
  not_ready: "The document is still being processed.",
  too_large: "Larger than {{mb}} MB.",
  too_many_files: "At most {{count}} files at a time.",
  too_many_folders: "This document library has too many folders.",
  unsupported: "This file type is not supported.",
};

const STAGES: Record<string, string> = {
  reading: "Reading",
  images: "Reading images",
  chunking: "Splitting into passages",
  embedding: "Indexing",
  concepts: "Finding concepts",
};

export function useKnowledgeText() {
  const { t } = useTranslation();
  return {
    failure: (code: string) => t(FAILURES[code] ?? "The file could not be processed."),
    refusal: (code: string) =>
      t(REFUSALS[code] ?? "Something went wrong. Try again.", {
        mb: MAX_DOCUMENT_MB,
        count: MAX_UPLOAD_FILES,
      }),
    notes: (document: KnowledgeDocument) =>
      Object.entries(document.notes ?? {})
        .filter(([code, count]) => NOTES[code] && count > 0)
        .map(([code, count]) => t(NOTES[code], { count })),
    stage: (document: Pick<KnowledgeDocument, "stage">) =>
      document.stage ? t(STAGES[document.stage] ?? "Processing") : t("Waiting"),
  };
}

/** A document's state: processing with its progress, ready, or failed. */
export function DocumentBadge({
  document,
}: {
  document: Pick<KnowledgeDocument, "status" | "stage" | "progress">;
}) {
  const { t } = useTranslation();
  const text = useKnowledgeText();
  if (document.status === "processing" || document.stage === "concepts") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-1.5 py-0.5 text-[10px] font-medium text-sky-700 dark:bg-sky-950/40 dark:text-sky-300">
        <Loader2 className="h-2.5 w-2.5 animate-spin" />
        {text.stage(document)}
        {document.progress > 0 && <span className="tabular-nums">{document.progress}%</span>}
      </span>
    );
  }
  if (document.status === "failed") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-1.5 py-0.5 text-[10px] font-medium text-red-700 dark:bg-red-950/40 dark:text-red-300">
        <AlertTriangle className="h-2.5 w-2.5" />
        {t("Failed")}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
      <CheckCircle2 className="h-2.5 w-2.5" />
      {t("Ready")}
    </span>
  );
}

type BaseState = "reprocess" | "failed" | "processing" | "ready" | "empty";

export function baseState(base: KnowledgeBase): BaseState {
  if (base.needs_reprocess) return "reprocess";
  if (base.processing > 0) return "processing";
  if (base.failed > 0) return "failed";
  return base.documents > 0 ? "ready" : "empty";
}

const DOT: Record<BaseState, string> = {
  reprocess: "bg-amber-500",
  failed: "bg-red-500",
  processing: "bg-sky-500 animate-pulse",
  ready: "bg-emerald-500",
  empty: "",
};

export function BaseDot({ base }: { base: KnowledgeBase }) {
  if (baseState(base) === "empty") return null;
  return <span className={`inline-block h-2 w-2 shrink-0 rounded-full ${DOT[baseState(base)]}`} />;
}

/** The base as a whole: what it needs, or how many documents are where. */
export function BaseBadge({ base }: { base: KnowledgeBase }) {
  const { t } = useTranslation();
  const state = baseState(base);
  const tone = {
    reprocess: "bg-amber-100 text-amber-700 dark:bg-amber-950/40 dark:text-amber-300",
    failed: "bg-red-100 text-red-700 dark:bg-red-950/40 dark:text-red-300",
    processing: "bg-sky-100 text-sky-700 dark:bg-sky-950/40 dark:text-sky-300",
    ready: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300",
    empty: "bg-[var(--muted)] text-[var(--muted-foreground)]",
  }[state];
  const label = {
    reprocess: t("Needs processing again"),
    failed: t("{{count}} failed", { count: base.failed }),
    processing: t("{{count}} processing", { count: base.processing }),
    ready: t("Ready"),
    empty: t("No documents"),
  }[state];
  const Icon = state === "processing" ? Loader2 : state === "ready" ? CheckCircle2 : AlertTriangle;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${tone}`}>
      {state !== "empty" && (
        <Icon className={`h-3 w-3 ${state === "processing" ? "animate-spin" : ""}`} />
      )}
      {label}
    </span>
  );
}
