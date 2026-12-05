"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  FileText,
  Loader2,
  RefreshCw,
  Settings as SettingsIcon,
  Star,
  Upload,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  documentsRoute,
  embeddingModelName,
  getBase,
  KnowledgeRefused,
  reprocessBase,
  type BaseDetail as Detail,
} from "@/features/knowledge/api";
import { AddDocuments } from "./AddDocuments";
import { BaseSettings } from "./BaseSettings";
import { BaseBadge, useKnowledgeText } from "./DocumentStatus";
import { FilesTab } from "./FilesTab";
import { EmbeddingMissing } from "./KnowledgeHome";

type Section = "files" | "add" | "settings";

const SECTIONS: { key: Section; label: string; Icon: typeof FileText }[] = [
  { key: "files", label: "Files", Icon: FileText },
  { key: "add", label: "Add documents", Icon: Upload },
  { key: "settings", label: "Settings", Icon: SettingsIcon },
];

/** How often the page asks again while documents are being processed. */
const POLL_MS = 2000;

/** One knowledge base: its files, adding documents, and its settings. */
export function BaseDetail({
  baseId,
  openDocument,
  openPage,
}: {
  baseId: string;
  /** Shown first, at this page: a source an answer cited. */
  openDocument?: string;
  openPage?: number;
}) {
  const { t } = useTranslation();
  const text = useKnowledgeText();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [missing, setMissing] = useState(false);
  const [failed, setFailed] = useState(false);
  const [section, setSection] = useState<Section>("files");
  const [reprocessing, setReprocessing] = useState(false);
  const [reprocessError, setReprocessError] = useState("");

  const load = useCallback(async () => {
    try {
      setDetail(await getBase(baseId));
      setFailed(false);
    } catch (exc) {
      if (exc instanceof KnowledgeRefused && exc.code === "not_found") setMissing(true);
      else setFailed(true);
    }
  }, [baseId]);

  useEffect(() => {
    // Loading on mount; the state is set when it returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const processing = detail?.documents.some((document) => document.status === "processing") ?? false;
  useEffect(() => {
    if (!processing) return;
    const timer = window.setTimeout(() => void load(), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [processing, detail, load]);

  const reprocess = async () => {
    setReprocessing(true);
    setReprocessError("");
    try {
      await reprocessBase(baseId);
      await load();
    } catch (exc) {
      setReprocessError(text.refusal(exc instanceof KnowledgeRefused ? exc.code : ""));
    } finally {
      setReprocessing(false);
    }
  };

  if (missing) {
    return (
      <main className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
        <p className="text-sm text-[var(--muted-foreground)]">{t("This knowledge base no longer exists.")}</p>
        <Link href={documentsRoute} prefetch={false} className="text-sm underline underline-offset-4">
          {t("Back to documents")}
        </Link>
      </main>
    );
  }
  if (!detail) {
    return (
      <main className="flex h-full items-center justify-center text-[var(--muted-foreground)]">
        {failed ? (
          <button type="button" onClick={() => void load()} className="text-sm underline underline-offset-4">
            {t("Could not load the knowledge base. Try again")}
          </button>
        ) : (
          <Loader2 size={20} className="animate-spin" />
        )}
      </main>
    );
  }

  const { base, documents } = detail;
  const model = embeddingModelName(base.embedding_model);

  return (
    <main className="flex h-full flex-col overflow-hidden">
      <div className="border-b border-[var(--border)] bg-[var(--card)] px-4 pt-4 sm:px-6">
        <Link
          href={documentsRoute}
          prefetch={false}
          className="mb-1.5 inline-flex items-center gap-1 text-[12px] font-medium text-[var(--muted-foreground)] transition-colors hover:text-[var(--foreground)]"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          {t("Documents")}
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="truncate text-[19px] font-semibold tracking-tight">{base.name}</h1>
          {base.is_default && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-medium text-amber-700 dark:bg-amber-950/40 dark:text-amber-300">
              <Star className="h-3 w-3" fill="currentColor" />
              {t("Default")}
            </span>
          )}
          <BaseBadge base={base} />
        </div>
        <p className="mt-1 text-[12px] text-[var(--muted-foreground)]">
          {t("{{count}} documents", { count: base.documents })}
          {model ? ` · ${model}` : ""}
        </p>

        <nav className="mt-3 flex gap-1 overflow-x-auto" aria-label={base.name}>
          {SECTIONS.map(({ key, label, Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => setSection(key)}
              aria-current={section === key ? "page" : undefined}
              className={`inline-flex shrink-0 items-center gap-1.5 border-b-2 px-3 py-2 text-[13px] font-medium transition-colors ${
                section === key
                  ? "border-[var(--primary)] text-[var(--foreground)]"
                  : "border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              }`}
            >
              <Icon size={14} />
              {t(label)}
            </button>
          ))}
        </nav>
      </div>

      {(!detail.embedding_ready || base.needs_reprocess) && (
        <div className="space-y-2 border-b border-[var(--border)] px-4 py-3 sm:px-6">
          {!detail.embedding_ready && <EmbeddingMissing />}
          {base.needs_reprocess && (
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-amber-300/60 bg-amber-50 px-3.5 py-3 text-[13px] text-amber-800 dark:border-amber-800/60 dark:bg-amber-950/30 dark:text-amber-200">
              <AlertTriangle size={16} className="shrink-0" />
              <p className="min-w-0 flex-1">
                {t(
                  "The group's embedding model has changed. The tutor cannot search this knowledge base until its documents are processed again.",
                )}
              </p>
              <button
                type="button"
                onClick={() => void reprocess()}
                disabled={reprocessing}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-[12.5px] font-medium text-white hover:bg-amber-700 disabled:opacity-50"
              >
                {reprocessing ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />}
                {t("Process again")}
              </button>
              {reprocessError && <p className="w-full text-[12px]">{reprocessError}</p>}
            </div>
          )}
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-hidden">
        {section === "files" && (
          <FilesTab
            base={base}
            documents={documents}
            openDocument={openDocument}
            openPage={openPage}
            onChanged={load}
            onAdd={() => setSection("add")}
          />
        )}
        {section === "add" && (
          <div className="h-full overflow-y-auto px-4 py-5 sm:px-6">
            <div className="mx-auto max-w-3xl">
              <AddDocuments
                base={base}
                onUploaded={async (allTaken) => {
                  await load();
                  if (allTaken) setSection("files");
                }}
              />
            </div>
          </div>
        )}
        {section === "settings" && (
          <div className="h-full overflow-y-auto px-4 py-5 sm:px-6">
            <div className="mx-auto max-w-3xl">
              <BaseSettings
                base={base}
                embeddingReady={detail.embedding_ready}
                reprocessing={reprocessing}
                reprocessError={reprocessError}
                onReprocess={reprocess}
                onChanged={load}
              />
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
