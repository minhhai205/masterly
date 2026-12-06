"use client";

import { useEffect, useState } from "react";
import { Check, Loader2, NotebookPen } from "lucide-react";
import { useTranslation } from "react-i18next";

import { listNotes, NOTES_CHANGED, type Note } from "@/features/notes/api";
import { noteName } from "@/features/notes/editor-state";

const SEARCH_DELAY_MS = 250;

/**
 * The learner's notes to pick from, searched by name and content. Rows toggle
 * without closing, so several can be picked in one pass.
 */
export function NotePicker({
  chosen,
  onToggle,
  full = false,
}: {
  /** Whether a note is picked. */
  chosen: (id: string) => boolean;
  onToggle: (note: Note, name: string) => void;
  /** No more can be picked; picked ones can still be dropped. */
  full?: boolean;
}) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const again = () => setVersion((value) => value + 1);
    window.addEventListener(NOTES_CHANGED, again);
    return () => window.removeEventListener(NOTES_CHANGED, again);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(
      () => {
        listNotes(query)
          .then((list) => {
            if (cancelled) return;
            setNotes(list.notes);
            setFailed(false);
          })
          .catch(() => {
            if (!cancelled) setFailed(true);
          });
      },
      query ? SEARCH_DELAY_MS : 0,
    );
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, version]);

  const untitled = t("Untitled note");
  let body;
  if (failed) {
    body = <Empty>{t("Could not load notes.")}</Empty>;
  } else if (notes === null) {
    body = (
      <div className="flex justify-center py-4 text-[var(--muted-foreground)]">
        <Loader2 size={16} className="animate-spin" aria-label={t("Loading…")} />
      </div>
    );
  } else if (notes.length === 0) {
    body = <Empty>{query.trim()
            ? t("No notes match “{{query}}”.", { query: query.trim() })
            : t("No notes yet.")}</Empty>;
  } else {
    body = (
      <div className="max-h-[280px] overflow-y-auto py-1">
        {notes.map((note) => {
          const active = chosen(note.id);
          const name = noteName(note, untitled);
          return (
            <button
              key={note.id}
              type="button"
              aria-pressed={active}
              disabled={!active && full}
              onClick={() => onToggle(note, name)}
              className={`flex w-full items-center gap-2.5 px-3 py-2 text-left transition-colors active:bg-[var(--muted)]/70 disabled:opacity-45 ${
                active ? "bg-[var(--primary)]/[0.06]" : "hover:bg-[var(--muted)]/45"
              }`}
            >
              <NotebookPen
                size={15}
                strokeWidth={1.7}
                className={`shrink-0 ${active ? "text-[var(--primary)]" : "text-[var(--muted-foreground)]"}`}
              />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[12.5px] font-medium text-[var(--foreground)]">
                  {name}
                </span>
                {(note.folder || note.preview) && (
                  <span className="block truncate text-[11px] text-[var(--muted-foreground)]">
                    {note.folder ? `${note.folder} · ` : ""}
                    {note.preview}
                  </span>
                )}
              </span>
              {active && (
                <Check size={14} strokeWidth={2} className="shrink-0 text-[var(--primary)]" />
              )}
            </button>
          );
        })}
      </div>
    );
  }

  return (
    <div className="w-full">
      <div className="border-b border-[var(--border)] px-3 py-2">
        <input
          aria-label={t("Search notes…")}
          placeholder={t("Search notes…")}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="w-full rounded-lg bg-[var(--muted)]/50 px-2 py-2 text-[13px] outline-none focus-visible:ring-1 focus-visible:ring-[var(--primary)]"
        />
      </div>
      {body}
    </div>
  );
}

function Empty({ children }: { children: string }) {
  return (
    <div className="px-3 py-4 text-center text-[12px] text-[var(--muted-foreground)]">
      {children}
    </div>
  );
}
