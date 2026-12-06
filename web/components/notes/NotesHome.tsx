"use client";

import { useCallback, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { NotebookPen, Plus } from "lucide-react";
import { useTranslation } from "react-i18next";

import { announceNotesChanged, createNote, noteRoute, notesRoute } from "@/features/notes/api";
import { NoteBrowser } from "./NoteBrowser";
import { NoteEditor } from "./NoteEditor";

/** The learner's notes in folders on the left, the open note on the right. */
export function NotesHome() {
  const { t } = useTranslation();
  const router = useRouter();
  const params = useSearchParams();
  const selectedId = params.get("note");
  const [busy, setBusy] = useState(false);

  const select = useCallback(
    (id: string | null) => router.replace(id ? noteRoute(id) : notesRoute, { scroll: false }),
    [router],
  );

  const onGone = useCallback(() => {
    select(null);
    announceNotesChanged();
  }, [select]);

  const newNote = async () => {
    setBusy(true);
    try {
      const note = await createNote({});
      announceNotesChanged();
      select(note.id);
    } catch {
      // The list on the left offers the same button, with the reason when it fails.
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-full min-h-0">
      <aside className="h-full w-[300px] shrink-0 border-r border-[var(--border)] bg-[var(--card)]/40">
        <NoteBrowser selectedId={selectedId} onSelect={select} />
      </aside>

      <section className="min-h-0 min-w-0 flex-1">
        {selectedId ? (
          <NoteEditor key={selectedId} noteId={selectedId} onGone={onGone} />
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center text-[var(--muted-foreground)]">
            <NotebookPen size={22} strokeWidth={1.5} className="opacity-60" />
            <p className="text-sm">{t("Open a note on the left, or start a new one.")}</p>
            <button
              type="button"
              onClick={() => void newNote()}
              disabled={busy}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 text-[12.5px] font-medium text-[var(--foreground)] transition-colors hover:bg-[var(--muted)]/60"
            >
              <Plus size={14} />
              {t("New note")}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
