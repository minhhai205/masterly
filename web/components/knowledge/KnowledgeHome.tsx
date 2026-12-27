"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AlertTriangle, Database, Library, Loader2, Plus, Search } from "lucide-react";
import { useTranslation } from "react-i18next";

import { baseRoute, listBases, type KnowledgeBase } from "@/features/knowledge/api";
import { BaseDot } from "./DocumentStatus";
import { CreateBaseDialog } from "./CreateBaseDialog";

/** Shown while the group has no embedding model: documents cannot be processed. */
export function EmbeddingMissing() {
  const { t } = useTranslation();
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-amber-300/60 bg-amber-50 px-3.5 py-3 text-[13px] text-amber-800 dark:border-amber-800/60 dark:bg-amber-950/30 dark:text-amber-200">
      <AlertTriangle size={16} className="mt-0.5 shrink-0" />
      <div>
        <div className="font-medium">{t("No embedding model is set for your group.")}</div>
        <p className="mt-0.5 text-[12.5px] opacity-90">
          {t("Documents can be added once the group owner sets one in Settings, under Embedding models.")}
        </p>
      </div>
    </div>
  );
}

/** Every knowledge base of the learning space, and the way to make another. */
export function KnowledgeHome() {
  const { t } = useTranslation();
  const [bases, setBases] = useState<KnowledgeBase[] | null>(null);
  const [embeddingReady, setEmbeddingReady] = useState(true);
  const [failed, setFailed] = useState(false);
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState("");

  const load = useCallback(async () => {
    try {
      const result = await listBases();
      setBases(result.bases);
      setEmbeddingReady(result.embedding_ready);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    // Loading on mount; the state is set when it returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? (bases ?? []).filter((base) => base.name.toLowerCase().includes(q)) : (bases ?? []);
  }, [bases, query]);

  return (
    <main className="h-full overflow-y-auto">
      <div className="mx-auto w-full max-w-5xl px-4 py-8 sm:px-7">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">{t("Documents")}</h1>
            <p className="mt-1 text-sm text-[var(--muted-foreground)]">
              {t("Keep your study documents in document libraries for the tutor to search.")}
            </p>
          </div>
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="inline-flex h-9 shrink-0 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] transition hover:opacity-90"
          >
            <Plus size={16} />
            {t("New document library")}
          </button>
        </header>

        {!embeddingReady && (
          <div className="mt-6">
            <EmbeddingMissing />
          </div>
        )}

        {failed && (
          <button
            type="button"
            onClick={() => void load()}
            className="mt-8 text-sm text-[var(--muted-foreground)] underline underline-offset-4"
          >
            {t("Could not load the document libraries. Try again")}
          </button>
        )}

        {bases === null && !failed ? (
          <div className="mt-16 flex justify-center text-[var(--muted-foreground)]">
            <Loader2 size={20} className="animate-spin" />
          </div>
        ) : (
          bases !== null && (
            <section className="mt-8">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wide text-[var(--muted-foreground)]">
                  <Library className="h-3.5 w-3.5" />
                  {t("Document libraries")}
                  <span className="rounded-full bg-[var(--muted)] px-1.5 py-0.5 text-[10px]">
                    {bases.length}
                  </span>
                </h2>
                {bases.length > 6 && (
                  <div className="relative w-52">
                    <Search
                      className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--muted-foreground)]"
                      aria-hidden
                    />
                    <input
                      value={query}
                      onChange={(event) => setQuery(event.target.value)}
                      placeholder={t("Search document libraries…")}
                      aria-label={t("Search document libraries…")}
                      className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] py-1.5 pl-8 pr-3 text-[12px] outline-none placeholder:text-[var(--muted-foreground)] focus:border-[var(--foreground)]/25"
                    />
                  </div>
                )}
              </div>
              {bases.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-[var(--border)] px-4 py-12 text-center">
                  <Database className="mx-auto mb-2 h-6 w-6 text-[var(--muted-foreground)]" />
                  <div className="text-[13px] font-medium text-[var(--foreground)]">
                    {t("No document libraries yet")}
                  </div>
                  <p className="mx-auto mt-1 max-w-sm text-[12px] leading-relaxed text-[var(--muted-foreground)]">
                    {t("Create one to upload documents and retrieve grounded context in chat.")}
                  </p>
                  <button
                    type="button"
                    onClick={() => setCreating(true)}
                    className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 text-[12.5px] font-medium text-[var(--primary-foreground)] transition-opacity hover:opacity-90"
                  >
                    <Plus size={14} />
                    {t("New document library")}
                  </button>
                </div>
              ) : shown.length === 0 ? (
                <div className="rounded-xl border border-dashed border-[var(--border)] px-4 py-8 text-center text-[12px] text-[var(--muted-foreground)]">
                  {t("No matches")}
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {shown.map((base) => (
                    <BaseCard key={base.id} base={base} />
                  ))}
                </div>
              )}
            </section>
          )
        )}
      </div>
      {creating && <CreateBaseDialog onClose={() => setCreating(false)} />}
    </main>
  );
}

function BaseCard({ base }: { base: KnowledgeBase }) {
  const { t } = useTranslation();
  return (
    <Link
      href={baseRoute(base.id)}
      prefetch={false}
      className="group flex flex-col gap-2 rounded-xl border border-[var(--border)] bg-[var(--card)] p-4 transition-colors hover:border-[var(--ring)]/40 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)]"
    >
      <div className="flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--primary)]/10 text-[var(--primary)]">
          <Library size={17} />
        </span>
        <div className="min-w-0 flex-1 pt-0.5">
          <div className="flex items-center gap-2">
            <BaseDot base={base} />
            <span className="truncate text-[14px] font-medium">{base.name}</span>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-[var(--muted-foreground)]">
            <span>{t("{{count}} documents", { count: base.documents })}</span>
            {base.processing > 0 && <span>· {t("{{count}} processing", { count: base.processing })}</span>}
            {base.failed > 0 && (
              <span className="text-red-600 dark:text-red-400">
                · {t("{{count}} failed", { count: base.failed })}
              </span>
            )}
            {base.needs_reprocess && (
              <span className="text-amber-700 dark:text-amber-300">· {t("Needs processing again")}</span>
            )}
          </div>
        </div>
      </div>
    </Link>
  );
}
