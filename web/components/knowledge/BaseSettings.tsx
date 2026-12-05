"use client";

import { useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { Loader2, RefreshCw, Star, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  deleteBase,
  documentsRoute,
  embeddingModelName,
  KnowledgeRefused,
  setDefaultBase,
  type KnowledgeBase,
} from "@/features/knowledge/api";
import { formatDate } from "@/lib/datetime";
import { useAppShell } from "@/context/AppShellContext";
import { useKnowledgeText } from "./DocumentStatus";

interface BaseSettingsProps {
  base: KnowledgeBase;
  embeddingReady: boolean;
  reprocessing: boolean;
  reprocessError: string;
  onReprocess: () => Promise<void>;
  onChanged: () => Promise<void>;
}

/** What the base is, and making it the default, processing it again or deleting it. */
export function BaseSettings({
  base,
  embeddingReady,
  reprocessing,
  reprocessError,
  onReprocess,
  onChanged,
}: BaseSettingsProps) {
  const { t } = useTranslation();
  const { language } = useAppShell();
  const text = useKnowledgeText();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState("");

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (exc) {
      setError(text.refusal(exc instanceof KnowledgeRefused ? exc.code : ""));
    } finally {
      setBusy(false);
    }
  };

  const model = embeddingModelName(base.embedding_model);

  return (
    <div className="space-y-5">
      <section className="space-y-3">
        <h2 className="text-[14px] font-medium">{t("Overview")}</h2>
        <dl className="grid gap-3 rounded-lg border border-[var(--border)] p-3 sm:grid-cols-2">
          <Field label={t("Documents")}>
            {t("{{ready}} of {{count}} ready", { ready: base.ready, count: base.documents })}
          </Field>
          <Field label={t("Embedding model")}>{model || t("Set by the first processed document")}</Field>
          <Field label={t("Folders")}>{base.folders.length}</Field>
          <Field label={t("Created")}>{formatDate(new Date(base.created_at * 1000), language)}</Field>
        </dl>
      </section>

      <Card
        title={t("Default knowledge base")}
        description={t("The default knowledge base is chosen in advance when you start a conversation.")}
      >
        {base.is_default ? (
          <span className="inline-flex items-center gap-1.5 rounded-md bg-amber-100 px-2.5 py-1 text-[12px] font-medium text-amber-700 dark:bg-amber-950/40 dark:text-amber-300">
            <Star className="h-3 w-3" fill="currentColor" />
            {t("Currently default")}
          </span>
        ) : (
          <button
            type="button"
            onClick={() => void run(async () => {
              await setDefaultBase(base.id);
              await onChanged();
            })}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] px-2.5 py-1 text-[12px] font-medium hover:bg-[var(--muted)] disabled:opacity-50"
          >
            <Star className="h-3 w-3" />
            {t("Make default")}
          </button>
        )}
      </Card>

      <Card
        title={t("Process again")}
        description={t(
          "Read and index every document again with the group's embedding model. Needed after the model changes.",
        )}
      >
        <button
          type="button"
          onClick={() => void onReprocess()}
          disabled={reprocessing || !embeddingReady || base.documents === 0}
          className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] px-2.5 py-1 text-[12px] font-medium hover:bg-[var(--muted)] disabled:opacity-50"
        >
          {reprocessing ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />}
          {t("Process again")}
        </button>
        {reprocessError && <p className="text-[12px] text-red-600 dark:text-red-400">{reprocessError}</p>}
      </Card>

      <Card
        title={t("Delete knowledge base")}
        description={
          base.is_default
            ? t("The default knowledge base cannot be deleted. Make another one the default first.")
            : t("Deletes the knowledge base with all its documents. This cannot be undone.")
        }
        danger
      >
        {confirming ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[12px] text-red-700 dark:text-red-300">
              {t("Delete {{name}} and its {{count}} documents?", { name: base.name, count: base.documents })}
            </span>
            <button
              type="button"
              onClick={() => void run(async () => {
                await deleteBase(base.id);
                router.push(documentsRoute);
              })}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-md bg-red-600 px-2.5 py-1 text-[12px] font-medium text-white hover:bg-red-700 disabled:opacity-50"
            >
              {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <Trash2 className="h-3 w-3" />}
              {t("Delete")}
            </button>
            <button
              type="button"
              onClick={() => setConfirming(false)}
              disabled={busy}
              className="rounded-md px-2.5 py-1 text-[12px] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
            >
              {t("Cancel")}
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setConfirming(true)}
            disabled={base.is_default || busy}
            className="inline-flex items-center gap-1.5 rounded-md border border-red-200 bg-red-50 px-2.5 py-1 text-[12px] font-medium text-red-700 hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300"
          >
            <Trash2 className="h-3 w-3" />
            {t("Delete knowledge base")}
          </button>
        )}
      </Card>

      {error && <p className="text-[12.5px] text-red-600 dark:text-red-400">{error}</p>}
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-[11px] text-[var(--muted-foreground)]">{label}</dt>
      <dd className="mt-0.5 truncate text-[12.5px]">{children}</dd>
    </div>
  );
}

function Card({
  title,
  description,
  danger = false,
  children,
}: {
  title: string;
  description: string;
  danger?: boolean;
  children: ReactNode;
}) {
  return (
    <section
      className={`space-y-3 rounded-lg border p-3 ${
        danger ? "border-red-200 dark:border-red-900/60" : "border-[var(--border)]"
      }`}
    >
      <div>
        <div className="text-[13px] font-medium">{title}</div>
        <p className="mt-0.5 text-[12px] text-[var(--muted-foreground)]">{description}</p>
      </div>
      {children}
    </section>
  );
}
