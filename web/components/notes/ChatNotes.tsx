"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useSyncExternalStore,
  useState,
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";
import Link from "next/link";
import { ArrowLeft, ExternalLink, FolderOpen, Loader2, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Markdown } from "@/components/chat/Markdown";
import { getNote, NOTE_EDITED, noteRoute, type NoteEdit } from "@/features/notes/api";
import { noteName } from "@/features/notes/editor-state";
import { undoKeys, useNoteText } from "@/features/notes/useNoteText";
import Tooltip from "@/shared/ui/Tooltip";
import { NoteBrowser } from "./NoteBrowser";

const OPEN_KEY = "masterly.chat.notes-open";
const WIDTH_KEY = "masterly.chat.notes-width";
const WIDTH_DEFAULT = 420;
const WIDTH_MIN = 320;
/** The panel leaves the conversation at least this much of the screen. */
const CHAT_MIN = 420;

function clampWidth(width: number): number {
  const max = Math.max(WIDTH_MIN, window.innerWidth - CHAT_MIN);
  return Math.round(Math.min(Math.max(width, WIDTH_MIN), max));
}

const OPEN_CHANGED = "masterly:notes-open";

function watchOpen(onChange: () => void): () => void {
  window.addEventListener(OPEN_CHANGED, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(OPEN_CHANGED, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/**
 * Whether the note panel is open beside conversations; the same for all of
 * them. Read as a conversation is drawn, so moving to another one keeps the
 * panel where it is; only the server's first draw has it closed.
 */
export function useNotesOpen(): [boolean, (open: boolean) => void] {
  const open = useSyncExternalStore(
    watchOpen,
    () => window.localStorage.getItem(OPEN_KEY) === "1",
    () => false,
  );
  const change = useCallback((next: boolean) => {
    window.localStorage.setItem(OPEN_KEY, next ? "1" : "0");
    window.dispatchEvent(new Event(OPEN_CHANGED));
  }, []);
  return [open, change];
}

/** Lines selected in the open note, for the next question to be about. */
export interface NoteLines {
  noteId: string;
  name: string;
  text: string;
  /** Numbered from 1. */
  firstLine: number;
  lastLine: number;
}

/** What is selected in *textarea*, by whole lines; null when nothing is. */
function selectedLines(textarea: HTMLTextAreaElement): Omit<NoteLines, "noteId" | "name"> | null {
  const { selectionStart: start, selectionEnd: end, value } = textarea;
  const text = value.slice(start, end);
  if (!text.trim()) return null;
  const firstLine = value.slice(0, start).split("\n").length;
  // A selection ending at the start of a line does not take that line.
  const lastLine = value.slice(0, end).replace(/\n$/, "").split("\n").length;
  return { text, firstLine, lastLine: Math.max(firstLine, lastLine) };
}

/** The tutor's change put on text typed since it read the note; null when it does not fit. */
function rebase(typed: string, edit: NoteEdit): string | null {
  if (edit.action === "append") {
    const body = typed.replace(/\n+$/, "");
    return body.trim() ? `${body}\n\n${(edit.text ?? "").replace(/^\n+|\n+$/g, "")}\n` : `${edit.text ?? ""}\n`;
  }
  if (edit.action === "replace" && edit.old_text) {
    const at = typed.indexOf(edit.old_text);
    if (at === -1 || typed.indexOf(edit.old_text, at + 1) !== -1) return null;
    return typed.slice(0, at) + (edit.text ?? "") + typed.slice(at + edit.old_text.length);
  }
  return null;
}

interface ChatNotesProps {
  /** The conversation, once it exists: a new note records it as its origin. */
  sessionId: string | null;
  /** The note open in it; undefined until the conversation has loaded. */
  noteId: string | null | undefined;
  onOpen: (noteId: string | null) => void;
  onClose: () => void;
  /** The lines selected in the open note, as they change. */
  onSelection: (lines: NoteLines | null) => void;
}

/** A note beside the conversation: pick one from the folders, or write in it. */
export function ChatNotes({ sessionId, noteId, onOpen, onClose, onSelection }: ChatNotesProps) {
  const { t } = useTranslation();
  const [browsing, setBrowsing] = useState(false);
  // The panel is drawn only in the browser (it opens after the first draw), so
  // its width is read at once, not a frame later.
  const [width, setWidth] = useState(() =>
    clampWidth(Number(window.localStorage.getItem(WIDTH_KEY) ?? WIDTH_DEFAULT)),
  );
  const [resizing, setResizing] = useState(false);

  useEffect(() => {
    window.localStorage.setItem(WIDTH_KEY, String(width));
  }, [width]);

  const startResize = (event: ReactPointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = width;
    setResizing(true);
    const move = (moved: PointerEvent) => setWidth(clampWidth(startWidth + startX - moved.clientX));
    const end = () => {
      setResizing(false);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
  };

  const gone = useCallback(() => onOpen(null), [onOpen]);
  const closeButton = (
    <Tooltip label={t("Close notes")}>
      <button
        type="button"
        onClick={onClose}
        aria-label={t("Close notes")}
        className="rounded p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
      >
        <X size={15} />
      </button>
    </Tooltip>
  );

  return (
    <aside
      aria-label={t("Notes")}
      className={`relative flex h-full shrink-0 flex-col border-l border-[var(--border)] bg-[var(--card)] ${
        resizing ? "select-none" : ""
      }`}
      style={{ width }}
    >
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label={t("Resize the note panel")}
        onPointerDown={startResize}
        onDoubleClick={() => setWidth(clampWidth(WIDTH_DEFAULT))}
        className="group absolute inset-y-0 -left-1 z-10 w-2 cursor-col-resize"
      >
        <span
          className={`absolute left-[3px] top-1/2 h-10 w-[3px] -translate-y-1/2 rounded-full transition-colors ${
            resizing ? "bg-[var(--primary)]/50" : "group-hover:bg-[var(--muted-foreground)]/35"
          }`}
        />
      </div>
      {noteId === undefined ? null : browsing || !noteId ? (
        <NoteBrowser
          heading="h2"
          selectedId={noteId}
          sessionId={sessionId}
          onSelect={(id) => {
            onOpen(id);
            setBrowsing(false);
          }}
          actions={
            <>
              {noteId && (
                <Tooltip label={t("Back to the note")}>
                  <button
                    type="button"
                    onClick={() => setBrowsing(false)}
                    aria-label={t("Back to the note")}
                    className="rounded p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
                  >
                    <ArrowLeft size={15} />
                  </button>
                </Tooltip>
              )}
              {closeButton}
            </>
          }
        />
      ) : (
        <ChatNoteEditor
          key={noteId}
          noteId={noteId}
          onBrowse={() => setBrowsing(true)}
          onGone={gone}
          onSelection={onSelection}
          closeButton={closeButton}
        />
      )}
    </aside>
  );
}

/** The simple editor of the panel: a name, the Markdown, and its preview. */
function ChatNoteEditor({
  noteId,
  onBrowse,
  onGone,
  onSelection,
  closeButton,
}: {
  noteId: string;
  onBrowse: () => void;
  onGone: () => void;
  onSelection: (lines: NoteLines | null) => void;
  closeButton: React.ReactNode;
}) {
  const { t } = useTranslation();
  const text = useNoteText(noteId, { onGone });
  const { note, markdown, loadError, error, setError, saving } = text;
  const [view, setView] = useState<"write" | "preview">("write");
  const [titleDraft, setTitleDraft] = useState<string | null>(null);
  // Kept apart from save errors, which a later save clears.
  const [notice, setNotice] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const name = note ? noteName(note, t("Untitled note")) : "";

  const reportSelection = () => {
    const textarea = textareaRef.current;
    const lines = textarea ? selectedLines(textarea) : null;
    onSelection(lines ? { noteId, name, ...lines } : null);
  };

  // Nothing stays selected once the note is left or only previewed.
  useEffect(() => () => onSelection(null), [onSelection]);

  // The tutor changed this note: take the change in, as one step undo takes back.
  const adoptRef = useRef(text.adopt);
  useEffect(() => {
    adoptRef.current = text.adopt;
  });
  useEffect(() => {
    const onEdited = async (event: Event) => {
      const edit = (event as CustomEvent<NoteEdit>).detail;
      if (edit.id !== noteId || edit.status !== "edited") return;
      const fresh = await getNote(noteId).catch(() => null);
      if (!fresh) return;
      setNotice(
        adoptRef.current(fresh, (typed) => rebase(typed, edit))
          ? ""
          : t("You were writing in that part, so the tutor's change was not kept."),
      );
    };
    window.addEventListener(NOTE_EDITED, onEdited);
    return () => window.removeEventListener(NOTE_EDITED, onEdited);
  }, [noteId, t]);

  const commitTitle = () => {
    if (titleDraft !== null) void text.rename(titleDraft);
    setTitleDraft(null);
  };

  const onTitleKey = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") event.currentTarget.blur();
    if (event.key === "Escape") {
      setTitleDraft(null);
      requestAnimationFrame(() => (event.target as HTMLInputElement).blur());
    }
  };

  const iconButton =
    "rounded p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]";

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex shrink-0 items-center gap-1 border-b border-[var(--border)] px-2 py-1.5">
        <Tooltip label={t("Open another note")}>
          <button type="button" onClick={onBrowse} aria-label={t("Open another note")} className={iconButton}>
            <FolderOpen size={15} strokeWidth={1.7} />
          </button>
        </Tooltip>
        <input
          value={titleDraft ?? note?.title ?? ""}
          onChange={(event) => setTitleDraft(event.target.value)}
          onBlur={commitTitle}
          onKeyDown={onTitleKey}
          disabled={!note}
          placeholder={note ? noteName({ title: "", heading: note.heading }, t("Untitled note")) : ""}
          aria-label={t("Note name")}
          maxLength={200}
          className="min-w-0 flex-1 rounded-md border border-transparent bg-transparent px-1.5 py-1 text-[13px] font-medium outline-none placeholder:text-[var(--foreground)]/70 hover:border-[var(--border)] focus:border-[var(--foreground)]/25 focus:bg-[var(--background)]"
        />
        <span className="shrink-0 px-1 text-[11px] text-[var(--muted-foreground)]" aria-live="polite">
          {saving ? (
            <Loader2 size={12} className="animate-spin" aria-label={t("Saving…")} />
          ) : note && text.saved ? (
            t("Saved")
          ) : null}
        </span>
        <Tooltip label={t("Open on the Notes page")}>
          <Link href={noteRoute(noteId)} aria-label={t("Open on the Notes page")} className={iconButton}>
            <ExternalLink size={14} strokeWidth={1.8} />
          </Link>
        </Tooltip>
        {closeButton}
      </div>

      <div className="flex shrink-0 items-center gap-1 px-3 pt-2" role="tablist">
        {(["write", "preview"] as const).map((option) => (
          <button
            key={option}
            type="button"
            role="tab"
            aria-selected={view === option}
            onClick={() => {
              setView(option);
              if (option === "preview") onSelection(null);
            }}
            className={`rounded-md px-2.5 py-1 text-[12px] font-medium transition-colors ${
              view === option
                ? "bg-[var(--muted)] text-[var(--foreground)]"
                : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
            }`}
          >
            {option === "write" ? t("Write") : t("Preview")}
          </button>
        ))}
      </div>

      {loadError ? (
        <p role="alert" className="px-4 py-8 text-center text-[12.5px] text-[var(--muted-foreground)]">
          {loadError}
        </p>
      ) : !note ? (
        <div className="flex justify-center py-10 text-[var(--muted-foreground)]">
          <Loader2 size={16} className="animate-spin" />
        </div>
      ) : view === "write" ? (
        <textarea
          ref={textareaRef}
          value={markdown}
          onSelect={reportSelection}
          onMouseUp={reportSelection}
          onKeyUp={reportSelection}
          onChange={(event) => text.type(event.target.value)}
          onKeyDown={(event) => undoKeys(event, text)}
          placeholder={t("Start writing in Markdown...")}
          aria-label={t("Markdown")}
          spellCheck={false}
          className="min-h-0 flex-1 resize-none bg-transparent px-4 py-3 font-mono text-[12.5px] leading-relaxed outline-none placeholder:text-[var(--muted-foreground)]/70"
        />
      ) : (
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3 text-[13.5px]">
          {markdown.trim() ? (
            <Markdown text={markdown} />
          ) : (
            <p className="text-[12.5px] text-[var(--muted-foreground)]">{t("Nothing written yet.")}</p>
          )}
        </div>
      )}

      {(error || notice) && (
        <div
          role="alert"
          className="flex shrink-0 items-start gap-2 border-t border-[var(--border)] bg-[color-mix(in_srgb,var(--destructive)_8%,transparent)] px-3 py-2 text-[11.5px] text-[var(--destructive)]"
        >
          <span className="min-w-0 flex-1">{error || notice}</span>
          <button
            type="button"
            onClick={() => {
              setError("");
              setNotice("");
            }}
            aria-label={t("Close")}
          >
            <X size={12} />
          </button>
        </div>
      )}
    </div>
  );
}
