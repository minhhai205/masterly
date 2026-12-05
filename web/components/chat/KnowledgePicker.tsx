"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Check, ChevronDown, Library } from "lucide-react";
import { useTranslation } from "react-i18next";

import { listBases, type KnowledgeBase } from "@/features/knowledge/api";

/** As many knowledge bases as one conversation searches. */
export const MAX_KNOWLEDGE_BASES = 5;

const BUTTON =
  "flex h-9 min-w-0 items-center gap-1.5 rounded-full px-2.5 text-[13px] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)]";

/** The bases a conversation searches: what it chose, else the default one. */
export function searchedBases(value: string[] | undefined, bases: KnowledgeBase[]): string[] {
  const known = new Set(bases.map((base) => base.id));
  if (value === undefined) return bases.filter((base) => base.is_default).map((base) => base.id);
  return value.filter((id) => known.has(id));
}

/**
 * The knowledge bases the tutor searches in this conversation, kept for its
 * next questions. Several can be on at once; none is fine too.
 */
export function KnowledgePicker({
  value,
  onChange,
}: {
  /** Undefined until the conversation chooses: its default base is on. */
  value: string[] | undefined;
  onChange: (bases: string[]) => void;
}) {
  const { t } = useTranslation();
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  // Read again each time it opens: documents may have been added meanwhile.
  useEffect(() => {
    let cancelled = false;
    listBases()
      .then((list) => {
        if (!cancelled) setBases(list.bases);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  if (!bases.length) return null;
  const chosen = searchedBases(value, bases);
  const full = chosen.length >= MAX_KNOWLEDGE_BASES;
  const label =
    chosen.length === 0
      ? t("Documents")
      : chosen.length === 1
        ? (bases.find((base) => base.id === chosen[0])?.name ?? t("Documents"))
        : t("{{count}} knowledge bases", { count: chosen.length });
  const toggle = (id: string) => {
    onChange(chosen.includes(id) ? chosen.filter((item) => item !== id) : [...chosen, id]);
  };

  return (
    <div ref={root} className="relative min-w-0">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-label={t("Knowledge bases to search")}
        aria-expanded={open}
        title={t("Knowledge bases to search")}
        className={`${BUTTON} max-w-44 ${
          open
            ? "bg-[var(--accent)] text-[var(--foreground)]"
            : chosen.length
              ? "text-[var(--primary)]"
              : "text-[var(--muted-foreground)]"
        }`}
      >
        <Library size={15} className="shrink-0" />
        <span className="truncate max-sm:hidden">{label}</span>
        <ChevronDown
          size={14}
          className={`shrink-0 transition-transform max-sm:hidden ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open && (
        <div
          aria-label={t("Knowledge bases to search")}
          className="absolute bottom-full left-0 z-20 mb-2 w-72 max-w-[calc(100vw-2rem)] rounded-xl border border-[var(--border)] bg-[var(--card)] p-1.5 shadow-lg"
        >
          <p className="px-2.5 pb-1.5 pt-1 text-xs text-[var(--muted-foreground)]">
            {t("The tutor searches these and cites them.")}
          </p>
          <div className="max-h-64 overflow-y-auto">
            {bases.map((base) => {
              const on = chosen.includes(base.id);
              return (
                <button
                  key={base.id}
                  type="button"
                  aria-pressed={on}
                  disabled={!on && full}
                  onClick={() => toggle(base.id)}
                  className={`flex w-full min-w-0 items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm transition-colors disabled:opacity-45 ${
                    on
                      ? "bg-[color-mix(in_srgb,var(--primary)_7%,transparent)]"
                      : "hover:bg-[var(--accent)]"
                  }`}
                >
                  <Library
                    size={15}
                    className={`shrink-0 ${on ? "text-[var(--primary)]" : "text-[var(--muted-foreground)]"}`}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="flex min-w-0 items-center gap-2">
                      <span className="truncate">{base.name}</span>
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
                  {on && <Check size={14} className="shrink-0 text-[var(--primary)]" />}
                </button>
              );
            })}
          </div>
          <Link
            href="/documents"
            className="mt-1 block rounded-lg px-2.5 py-2 text-xs text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
          >
            {t("Manage documents")}
          </Link>
        </div>
      )}
    </div>
  );
}
