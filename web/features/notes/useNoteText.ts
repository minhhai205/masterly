"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { announceNotesChanged, getNote, NoteRefused, updateNote, type Note } from "./api";

const AUTOSAVE_MS = 1500;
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
  const [note, setNote] = useState<Note | null>(null);
  const [markdown, setMarkdown] = useState("");
  const [savedText, setSavedText] = useState("");
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [undoStack, setUndoStack] = useState<string[]>([]);
  const [redoStack, setRedoStack] = useState<string[]>([]);

  // Saving reads these: the latest typed text, what the server holds, its revision.
  const markdownRef = useRef("");
  const savedRef = useRef("");
  const revisionRef = useRef(0);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const savingRef = useRef<Promise<void> | null>(null);
  const undoTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingUndoRef = useRef<string | null>(null);
  const onSavedRef = useRef(onSaved);
  useEffect(() => {
    onSavedRef.current = onSaved;
  }, [onSaved]);

  const show = useCallback((loaded: Note) => {
    const content = loaded.content ?? "";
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
        show(loaded);
        setUndoStack([]);
        setRedoStack([]);
        setLoadError("");
      } catch (exc) {
        if (cancelled) return;
        if (exc instanceof NoteRefused && exc.code === "not_found") onGone();
        else setLoadError(t("Could not open this note."));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [noteId, onGone, show, t]);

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
            onGone();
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
    [noteId, onGone, show, t],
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
    return () => {
      window.removeEventListener("pagehide", onHide);
      void save(true);
    };
  }, [save]);

  /** Give the note a name; "" goes back to its first line. */
  const rename = useCallback(
    async (title: string) => {
      const next = title.trim();
      if (!note || next === note.title) return;
      try {
        const saved = await updateNote(noteId, { title: next });
        revisionRef.current = saved.revision;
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
