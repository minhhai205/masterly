"use client";

import { useState } from "react";
import { AlertTriangle, ChevronRight, Plus, Search } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { Candidate } from "@/features/learning/api";
import { ConceptDetail } from "./ConceptDetail";

/** More than this and the list gets a search box. */
const SEARCH_FROM = 8;

/** The concepts found but left out, each to be taken into the outline. */
export function CandidateList({
  candidates,
  onAdd,
  saving,
}: {
  candidates: Candidate[];
  onAdd: (id: string) => void;
  saving: boolean;
}) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const wanted = query.trim().toLocaleLowerCase();
  const shown = candidates
    .filter((item) => item.name.toLocaleLowerCase().includes(wanted))
    // What the outline misses comes first.
    .sort((a, b) => Number(b.needed_by.length > 0) - Number(a.needed_by.length > 0));

  return (
    <section className="rounded-xl border border-[var(--border)] bg-[var(--card)]">
      <div className="border-b border-[var(--border)] px-4 py-3">
        <h2 className="text-[13px] font-semibold">
          {t("Left out")} <span className="font-normal text-[var(--muted-foreground)]">({candidates.length})</span>
        </h2>
        <p className="mt-0.5 text-[12px] leading-5 text-[var(--muted-foreground)]">
          {t("Found in the documents, but not needed for the goal or already known to you.")}
        </p>
        {candidates.length > SEARCH_FROM && (
          <label className="mt-2 flex items-center gap-2 rounded-lg border border-[var(--input)] px-2.5">
            <Search size={13} className="text-[var(--muted-foreground)]" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={t("Find a concept")}
              aria-label={t("Find a concept")}
              className="h-8 min-w-0 flex-1 bg-transparent text-[12.5px] outline-none"
            />
          </label>
        )}
      </div>
      {shown.length === 0 ? (
        <p className="px-4 py-4 text-[12.5px] text-[var(--muted-foreground)]">
          {wanted ? t("Nothing found") : t("Every concept found is in the outline.")}
        </p>
      ) : (
        <ul className="max-h-[420px] divide-y divide-[var(--border)] overflow-y-auto">
          {shown.map((item) => (
            <li key={item.id} className="px-3 py-2">
              <div className="flex items-start gap-1.5">
                <button
                  type="button"
                  onClick={() => setOpen(open === item.id ? null : item.id)}
                  aria-expanded={open === item.id}
                  className="flex min-w-0 flex-1 items-start gap-1.5 text-left text-[13px] leading-6"
                >
                  <ChevronRight
                    size={13}
                    className={`mt-[5px] shrink-0 text-[var(--muted-foreground)] transition-transform ${
                      open === item.id ? "rotate-90" : ""
                    }`}
                  />
                  <span className="min-w-0 flex-1">{item.name}</span>
                </button>
                <button
                  type="button"
                  onClick={() => onAdd(item.id)}
                  disabled={saving}
                  aria-label={t("Add {{name}} to the outline", { name: item.name })}
                  title={t("Add to the outline")}
                  className="rounded-md p-1.5 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)] disabled:opacity-40"
                >
                  <Plus size={14} />
                </button>
              </div>
              <div className="pl-[19px]">
                {item.known && (
                  <p className="text-[11.5px] text-[var(--muted-foreground)]">{t("You said you know this")}</p>
                )}
                {item.needed_by.length > 0 && !item.known && (
                  <p className="flex items-start gap-1.5 text-[11.5px] leading-5 text-amber-700 dark:text-amber-300">
                    <AlertTriangle size={12} className="mt-1 shrink-0" />
                    {t("Needed first for: {{names}}", { names: item.needed_by.join(", ") })}
                  </p>
                )}
                {open === item.id && (
                  <div className="mt-1.5 rounded-lg bg-[var(--muted)]/50 p-3">
                    <ConceptDetail ideas={item.ideas} sources={item.sources} />
                  </div>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
