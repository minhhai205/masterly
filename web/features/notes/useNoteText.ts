"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { announceNotesChanged, getNote, NoteRefused, updateNote, type Note } from "./api";

const AUTOSAVE_MS = 1500;

// The editors open now, by note: a question about a note first saves what is typed in it.
const flushers = new Map<string, () => Promise<void>>();

// The last version of each note seen in this tab: a note opened again shows it
// at once while the server's is fetched.
const lastSeen = new Map<string, Note>();

/** Save what is typed in note *id*, wherever it is open. */
export async function flushNote(id: string): Promise<void> {
  await flushers.get(id)?.();
}
const UNDO_GROUP_MS = 400;
const UNDO_LIMIT = 50;

interface Options {
  /** The note as saved, after each save or rename. */
  onSaved?: (note: Note) => void;
  /** The note is gone: deleted elsewhere. */
  onGone: () => void;
}

/**
 * One note being written: loaded, saved a moment after typing stops and at
 * once when it is left, with its own undo history. A version written
 * elsewhere meanwhile replaces the text rather than being overwritten.
 */
export function useNoteText(noteId: string, { onSaved, onGone }: Options) {
  const { t } = useTranslation();
  const [seen] = useState(() => lastSeen.get(noteId) ?? null);
  const [note, setNote] = useState<Note | null>(seen);
  const [markdown, setMarkdown] = useState(seen?.content ?? "");
  const [savedText, setSavedText] = useState(seen?.content ?? "");
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [undoStack, setUndoStack] = useState<string[]>([]);
  const [redoStack, setRedoStack] = useState<string[]>([]);

  // Saving reads these: the latest typed text, what the server holds, its revision.
  const markdownRef = useRef(seen?.content ?? "");
  const savedRef = useRef(seen?.content ?? "");
  const revisionRef = useRef(seen?.revision ?? 0);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const savingRef = useRef<Promise<void> | null>(null);
  const undoTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingUndoRef = useRef<string | null>(null);
  // Callbacks are read as they are called: a new one does not open the note again.
  const onSavedRef = useRef(onSaved);
  const onGoneRef = useRef(onGone);
  useEffect(() => {
    onSavedRef.current = onSaved;
    onGoneRef.current = onGone;
  }, [onSaved, onGone]);

  const show = useCallback((loaded: Note) => {
    const content = loaded.content ?? "";
    lastSeen.set(loaded.id, loaded);
    markdownRef.current = content;
    savedRef.current = content;
    revisionRef.current = loaded.revision;
    setSavedText(content);
    setNote(loaded);
    setMarkdown(content);
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const loaded = await getNote(noteId);
        if (cancelled) return;
        // Typed into the version shown meanwhile: saving it settles which one stays.
        if (markdownRef.current !== savedRef.current) return;
        show(loaded);
        setUndoStack([]);
        setRedoStack([]);
        setLoadError("");
      } catch (exc) {
        if (cancelled) return;
        if (exc instanceof NoteRefused && exc.code === "not_found") onGoneRef.current();
        else setLoadError(t("Could not open this note."));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [noteId, show, t]);

  /** Send what is typed and not yet saved; *closing* lets it finish as the page goes. */
  const save = useCallback(
    async (closing = false) => {
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
        saveTimerRef.current = null;
      }
      await savingRef.current;
      const content = markdownRef.current;
      if (content === savedRef.current) return;
      const work = (async () => {
        if (!closing) setSaving(true);
        try {
          const saved = await updateNote(noteId, { content, revision: revisionRef.current }, closing);
          savedRef.current = content;
          revisionRef.current = saved.revision;
          lastSeen.set(noteId, { ...saved, content });
          if (closing) return;
          setSavedText(content);
          setNote(saved);
          setError("");
          onSavedRef.current?.(saved);
          announceNotesChanged();
        } catch (exc) {
          if (closing) return;
          if (exc instanceof NoteRefused && exc.code === "changed") {
            const fresh = await getNote(noteId).catch(() => null);
            if (fresh) {
              show(fresh);
              onSavedRef.current?.(fresh);
            }
            setError(t("This note was changed elsewhere; its latest version is shown."));
          } else if (exc instanceof NoteRefused && exc.code === "not_found") {
            onGoneRef.current();
          } else {
            setError(
              exc instanceof NoteRefused && exc.code === "too_long"
                ? t("This note is too long to save.")
                : t("Could not save the note. It will be tried again as you type."),
            );
          }
        } finally {
          if (!closing) setSaving(false);
        }
      })();
      savingRef.current = work;
      await work;
      if (savingRef.current === work) savingRef.current = null;
    },
    [noteId, show, t],
  );

  // Save a moment after typing stops.
  useEffect(() => {
    if (!note || markdown === savedRef.current) return;
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(() => void save(), AUTOSAVE_MS);
    return () => {
      if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    };
  }, [markdown, note, save]);

  // Leaving the note, or closing the page, saves what is left at once.
  useEffect(() => {
    const onHide = () => void save(true);
    window.addEventListener("pagehide", onHide);
    const flush = () => save();
    flushers.set(noteId, flush);
    return () => {
      window.removeEventListener("pagehide", onHide);
      if (flushers.get(noteId) === flush) flushers.delete(noteId);
      void save(true);
    };
  }, [noteId, save]);

  /** Give the note a name; "" goes back to its first line. */
  const rename = useCallback(
    async (title: string) => {
      const next = title.trim();
      if (!note || next === note.title) return;
      try {
        const saved = await updateNote(noteId, { title: next });
        revisionRef.current = saved.revision;
        lastSeen.set(noteId, { ...saved, content: savedRef.current });
        setNote(saved);
        setError("");
        onSavedRef.current?.(saved);
        announceNotesChanged();
      } catch (exc) {
        setError(
          exc instanceof NoteRefused && exc.code === "title_too_long"
            ? t("The name is too long.")
            : t("Could not rename the note."),
        );
      }
    },
    [note, noteId, t],
  );

  const setContent = (value: string) => {
    markdownRef.current = value;
    setMarkdown(value);
  };

  const pushUndo = (previous: string) => {
    setUndoStack((stack) => [...stack.slice(-UNDO_LIMIT), previous]);
    setRedoStack([]);
  };

  const commitPendingUndo = () => {
    if (undoTimerRef.current) clearTimeout(undoTimerRef.current);
    undoTimerRef.current = null;
    const snapshot = pendingUndoRef.current;
    pendingUndoRef.current = null;
    if (snapshot !== null && snapshot !== markdownRef.current) pushUndo(snapshot);
  };

  /** Typing: changes close together undo as one. */
  const type = (value: string) => {
    if (undoTimerRef.current) clearTimeout(undoTimerRef.current);
    if (pendingUndoRef.current === null) pendingUndoRef.current = markdownRef.current;
    const snapshot = pendingUndoRef.current;
    undoTimerRef.current = setTimeout(() => {
      pendingUndoRef.current = null;
      undoTimerRef.current = null;
      if (snapshot !== value) pushUndo(snapshot);
    }, UNDO_GROUP_MS);
    setContent(value);
  };

  /** Put *value* in place in one step that undo takes back. */
  const replace = (value: string) => {
    commitPendingUndo();
    if (value === markdownRef.current) return;
    pushUndo(markdownRef.current);
    setContent(value);
  };

  /**
   * Take in *fresh*, written elsewhere, as one step undo takes back. With
   * nothing unsaved it is shown as it is; otherwise *rebase* puts the same
   * change on what is typed, or returns null to keep what is typed, which is
   * then saved over it.
   */
  const adopt = (fresh: Note, rebase: (typed: string) => string | null): boolean => {
    const typed = markdownRef.current;
    const next = typed === savedRef.current ? (fresh.content ?? "") : rebase(typed);
    savedRef.current = fresh.content ?? "";
    revisionRef.current = fresh.revision;
    lastSeen.set(fresh.id, fresh);
    setSavedText(savedRef.current);
    setNote(fresh);
    // Null keeps what is typed; it differs from what was saved, so the autosave writes it.
    if (next === null) return false;
    replace(next);
    return true;
  };

  const undo = () => {
    if (undoTimerRef.current) clearTimeout(undoTimerRef.current);
    undoTimerRef.current = null;
    const pending = pendingUndoRef.current;
    pendingUndoRef.current = null;
    if (pending !== null && pending !== markdownRef.current) {
      setRedoStack((stack) => [...stack, markdownRef.current]);
      setContent(pending);
      return;
    }
    const previous = undoStack[undoStack.length - 1];
    if (previous === undefined) return;
    setRedoStack((stack) => [...stack, markdownRef.current]);
    setUndoStack((stack) => stack.slice(0, -1));
    setContent(previous);
  };

  const redo = () => {
    const next = redoStack[redoStack.length - 1];
    if (next === undefined) return;
    setUndoStack((stack) => [...stack, markdownRef.current]);
    setRedoStack((stack) => stack.slice(0, -1));
    setContent(next);
  };

  return {
    note,
    markdown,
    /** The text as typed this moment, for work that started earlier. */
    current: () => markdownRef.current,
    loadError,
    error,
    setError,
    saving,
    saved: markdown === savedText,
    type,
    replace,
    undo,
    redo,
    rename,
    adopt,
  };
}

/** Ctrl/Cmd+Z and Ctrl/Cmd+Shift+Z (or Y) on a text area: undo and redo of the note. */
export function undoKeys(
  event: { key: string; metaKey: boolean; ctrlKey: boolean; altKey: boolean; shiftKey: boolean; preventDefault(): void },
  actions: { undo: () => void; redo: () => void },
): void {
  if (!(event.metaKey || event.ctrlKey) || event.altKey) return;
  const key = event.key.toLowerCase();
  if ((key === "z" && event.shiftKey) || key === "y") {
    event.preventDefault();
    actions.redo();
  } else if (key === "z") {
    event.preventDefault();
    actions.undo();
  }
}
