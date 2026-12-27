"use client";

import { useState } from "react";
import { Check, Database } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { KnowledgeBase } from "@/features/knowledge/api";

/** As many knowledge bases as one conversation searches. */
export const MAX_KNOWLEDGE_BASES = 5;

/**
 * The knowledge bases the tutor searches in this conversation, inside the
 * resources panel. Rows toggle without closing, so several bases can be
 * picked in one pass; the choice is kept for the conversation's next questions.
 */
export function KnowledgeSelector({
  knowledgeBases,
  selected,
  onToggle,
}: {
  knowledgeBases: KnowledgeBase[];
  selected: string[];
  onToggle: (id: string) => void;
}) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const full = selected.length >= MAX_KNOWLEDGE_BASES;

  return (
    <div className="w-full">
      <div className="border-b border-[var(--border)] px-3 py-2">
        <input
          aria-label={t("Search")}
          placeholder={t("Search")}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="w-full rounded-lg bg-[var(--muted)]/50 px-2 py-2 text-[13px] outline-none focus-visible:ring-1 focus-visible:ring-[var(--primary)]"
        />
      </div>
      {knowledgeBases.length === 0 ? (
        <div className="px-3 py-4 text-center text-[12px] text-[var(--muted-foreground)]">
          {t("No document libraries available")}
        </div>
      ) : (
        <div className="max-h-[280px] overflow-y-auto py-1">
          {knowledgeBases
            .filter((base) => base.name.toLowerCase().includes(query.toLowerCase().trim()))
            .map((base) => {
              const active = selected.includes(base.id);
              return (
                <button
                  key={base.id}
                  type="button"
                  aria-pressed={active}
                  // The server searches at most this many.
                  disabled={!active && full}
                  onClick={() => onToggle(base.id)}
                  className={`flex w-full items-center gap-2.5 px-3 py-2.5 text-left transition-colors active:bg-[var(--muted)]/70 disabled:opacity-45 ${
                    active ? "bg-[var(--primary)]/[0.06]" : "hover:bg-[var(--muted)]/45"
                  }`}
                >
                  <Database
                    size={15}
                    strokeWidth={1.7}
                    className={`shrink-0 ${active ? "text-[var(--primary)]" : "text-[var(--muted-foreground)]"}`}
                  />
                  <span className="min-w-0 flex-1 truncate text-[12.5px] font-medium text-[var(--foreground)]">
                    {base.name}
                  </span>
                  {active && (
                    <Check size={14} strokeWidth={2} className="shrink-0 text-[var(--primary)]" />
                  )}
                </button>
              );
            })}
        </div>
      )}
    </div>
  );
}
