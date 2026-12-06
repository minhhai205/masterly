"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { FolderPlus, Loader2, NotebookPen, Plus, Search, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  addNoteFolder,
  createNote,
  listNotes,
  NOTES_CHANGED,
  NoteRefused,
  noteRoute,
  notesRoute,
  type Note,
  type NoteList,
} from "@/features/notes/api";
import { noteName } from "@/features/notes/editor-state";
import Tooltip from "@/shared/ui/Tooltip";
import { NoteEditor } from "./NoteEditor";
import { NoteTree, useNoteRefusal } from "./NoteTree";

const SEARCH_DELAY_MS = 250;

/** The learner's notes in folders on the left, the open note on the right. */
export function NotesHome() {
  const { t } = useTranslation();
  const router = useRouter();
  const params = useSearchParams();
  const selectedId = params.get("note");
  const refusal = useNoteRefusal();
  const [list, setList] = useState<NoteList | null>(null);
  const [failed, setFailed] = useState(false);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<Note[] | null>(null);
  const [newFolderOpen, setNewFolderOpen] = useState(false);
  const [newFolder, setNewFolder] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setList(await listNotes());
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    // Loading on mount; the state is set when it returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
    const onChange = () => void load();
    window.addEventListener(NOTES_CHANGED, onChange);
    return () => window.removeEventListener(NOTES_CHANGED, onChange);
  }, [load]);

  useEffect(() => {
    const q = query.trim();
    if (!q) {
      // Nothing to search: the tree shows again.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setFound(null);
      return;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const result = await listNotes(q);
        if (!cancelled) setFound(result.notes);
      } catch {
        if (!cancelled) setFound([]);
      }
    }, SEARCH_DELAY_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, list]);

  const select = useCallback(
    (id: string | null) => router.replace(id ? noteRoute(id) : notesRoute, { scroll: false }),
    [router],
  );

  const onSaved = useCallback(
    (saved: Note) =>
      setList((current) =>
        current
          ? {
              ...current,
              notes: [saved, ...current.notes.filter((note) => note.id !== saved.id)].map((note) =>
                note.id === saved.id ? { ...saved, content: undefined } : note,
              ),
            }
          : current,
      ),
    [],
  );

  const onGone = useCallback(() => {
    select(null);
    void load();
  }, [load, select]);

  const newNote = async (folder: string) => {
    setBusy(true);
    setError("");
    try {
      const note = await createNote({ folder });
      await load();
      select(note.id);
    } catch (exc) {
      setError(refusal(exc instanceof NoteRefused ? exc.code : ""));
    } finally {
      setBusy(false);
    }
  };

  const createFolder = async () => {
    const path = newFolder.trim();
    if (!path) return;
    setBusy(true);
    setError("");
    try {
      await addNoteFolder(path);
      setNewFolder("");
      setNewFolderOpen(false);
      await load();
    } catch (exc) {
      setError(refusal(exc instanceof NoteRefused ? exc.code : ""));
    } finally {
      setBusy(false);
    }
  };

  const untitled = t("Untitled note");
  const empty = list && list.notes.length === 0 && list.folders.length === 0;

  return (
    <div className="flex h-full min-h-0">
      <aside className="flex h-full w-[300px] shrink-0 flex-col border-r border-[var(--border)] bg-[var(--card)]/40">
        <div className="flex items-center justify-between gap-1 px-3 pb-2 pt-3">
          <div className="flex items-center gap-1.5">
            <h1 className="text-[15px] font-semibold tracking-tight">{t("Notes")}</h1>
            {list && (
              <span className="rounded-full bg-[var(--muted)] px-1.5 text-[10px] text-[var(--muted-foreground)]">
                {list.notes.length}
              </span>
            )}
            {busy && <Loader2 className="h-3 w-3 animate-spin text-[var(--muted-foreground)]" />}
          </div>
          <div className="flex items-center gap-0.5">
            <Tooltip label={t("New folder")}>
              <button
                type="button"
                onClick={() => {
                  setNewFolderOpen((value) => !value);
                  setNewFolder("");
                }}
                aria-label={t("New folder")}
                className="rounded p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
              >
                <FolderPlus size={15} strokeWidth={1.7} />
              </button>
            </Tooltip>
            <button
              type="button"
              onClick={() => void newNote("")}
              disabled={busy}
              className="inline-flex h-7 items-center gap-1 rounded-lg bg-[var(--primary)] px-2.5 text-[12px] font-medium text-[var(--primary-foreground)] transition hover:opacity-90 disabled:opacity-50"
            >
              <Plus size={13} />
              {t("New note")}
            </button>
          </div>
        </div>

        {newFolderOpen && (
          <div className="flex items-center gap-1 px-3 pb-2">
            <input
              value={newFolder}
              onChange={(event) => setNewFolder(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") void createFolder();
                if (event.key === "Escape") setNewFolderOpen(false);
              }}
              autoFocus
              placeholder={t("Folder name")}
              aria-label={t("Folder name")}
              className="min-w-0 flex-1 rounded-md border border-[var(--border)] bg-[var(--background)] px-2 py-1 text-[12px] outline-none focus:border-[var(--foreground)]/25"
            />
            <button
              type="button"
              onClick={() => void createFolder()}
              disabled={busy || !newFolder.trim()}
              className="shrink-0 rounded-md bg-[var(--primary)] px-2 py-1 text-[11px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-40"
            >
              {t("Add")}
            </button>
          </div>
        )}

        <div className="px-3 pb-2">
          <label className="flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--background)] px-2.5 py-1.5 focus-within:border-[var(--foreground)]/25">
            <Search size={13} className="shrink-0 text-[var(--muted-foreground)]" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={t("Search notes…")}
              aria-label={t("Search notes…")}
              className="min-w-0 flex-1 bg-transparent text-[12.5px] outline-none placeholder:text-[var(--muted-foreground)]"
            />
            {query && (
              <button type="button" onClick={() => setQuery("")} aria-label={t("Clear search")}>
                <X size={12} className="text-[var(--muted-foreground)]" />
              </button>
            )}
          </label>
        </div>

        {error && (
          <div role="alert" className="mx-3 mb-2 rounded-md border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11.5px] text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
            {error}
          </div>
        )}

        {failed ? (
          <p role="alert" className="px-3 py-6 text-center text-[12px]">
            {t("Could not load notes.")}{" "}
            <button type="button" onClick={() => void load()} className="underline underline-offset-4">
              {t("Try again")}
            </button>
          </p>
        ) : !list ? (
          <div className="flex justify-center py-8 text-[var(--muted-foreground)]">
            <Loader2 size={16} className="animate-spin" />
          </div>
        ) : found ? (
          <ul className="min-h-0 flex-1 space-y-px overflow-y-auto px-1.5 pb-3">
            {found.map((note) => (
              <li key={note.id}>
                <button
                  type="button"
                  onClick={() => select(note.id)}
                  className={`block w-full rounded-md px-2.5 py-2 text-left transition-colors ${
                    note.id === selectedId ? "bg-[var(--primary)]/10" : "hover:bg-[var(--muted)]/50"
                  }`}
                >
                  <span className="block truncate text-[12.5px] font-medium">{noteName(note, untitled)}</span>
                  {note.folder && (
                    <span className="block truncate text-[10.5px] text-[var(--muted-foreground)]">{note.folder}</span>
                  )}
                  {note.preview && (
                    <span className="mt-0.5 line-clamp-2 text-[11.5px] text-[var(--muted-foreground)]">{note.preview}</span>
                  )}
                </button>
              </li>
            ))}
            {found.length === 0 && (
              <li className="px-3 py-6 text-center text-[12px] text-[var(--muted-foreground)]">
                {t("No notes match “{{query}}”.", { query: query.trim() })}
              </li>
            )}
          </ul>
        ) : empty ? (
          <div className="px-4 py-10 text-center text-[12px] text-[var(--muted-foreground)]">
            <NotebookPen className="mx-auto mb-2 h-5 w-5 opacity-50" />
            <p>{t("No notes yet.")}</p>
            <p className="mt-1">{t("Write what you learn here, or beside a conversation.")}</p>
          </div>
        ) : (
          <NoteTree
            folders={list.folders}
            notes={list.notes}
            selectedId={selectedId}
            onSelect={select}
            onNew={(folder) => void newNote(folder)}
            onChanged={load}
          />
        )}
      </aside>

      <section className="min-h-0 min-w-0 flex-1">
        {selectedId ? (
          <NoteEditor key={selectedId} noteId={selectedId} onSaved={onSaved} onGone={onGone} />
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center text-[var(--muted-foreground)]">
            <NotebookPen size={22} strokeWidth={1.5} className="opacity-60" />
            <p className="text-sm">{t("Open a note on the left, or start a new one.")}</p>
            <button
              type="button"
              onClick={() => void newNote("")}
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
