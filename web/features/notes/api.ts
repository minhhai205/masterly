import { apiFetch, apiUrl } from "@/lib/api";

/** A learner's Markdown note. */
export interface Note {
  id: string;
  workspace_id: string;
  /** The conversation open when it was written, if any. */
  session_id: string | null;
  /** "" is the top. */
  folder: string;
  /** "" until the learner names it. */
  title: string;
  /** The first heading or line of the content: shown while it has no title. */
  heading: string;
  preview: string;
  /** Goes up with every change, so a writer can tell it changed since it read it. */
  revision: number;
  created_at: number;
  updated_at: number;
  /** Only when one note is read. */
  content?: string;
}

export interface NoteList {
  /** Every folder path, parents included, joined by "/". */
  folders: string[];
  /** The last changed first. */
  notes: Note[];
}

/** Refused by the server; `code` is the reason it gave. */
export class NoteRefused extends Error {
  constructor(
    readonly code: string,
    readonly status = 0,
  ) {
    super(code);
  }
}

const BASE = "/api/v1/notes";
const noteUrl = (id: string) => `${BASE}/${encodeURIComponent(id)}`;

async function json<T>(response: Response): Promise<T> {
  if (response.ok) return (await response.json()) as T;
  const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
  const code =
    response.status === 404 && body.detail === "Note not found"
      ? "not_found"
      : typeof body.detail === "string"
        ? body.detail
        : `http_${response.status}`;
  throw new NoteRefused(code, response.status);
}

function send(path: string, method: string, body?: unknown, keepalive = false): Promise<Response> {
  return apiFetch(apiUrl(path), {
    method,
    keepalive,
    ...(body === undefined
      ? {}
      : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
}

export async function listNotes(query = ""): Promise<NoteList> {
  const q = query.trim();
  return json(await apiFetch(apiUrl(q ? `${BASE}?q=${encodeURIComponent(q)}` : BASE)));
}

export async function getNote(id: string): Promise<Note> {
  return json(await apiFetch(apiUrl(noteUrl(id))));
}

export async function createNote(note: {
  title?: string;
  content?: string;
  folder?: string;
  session_id?: string | null;
}): Promise<Note> {
  return json(await send(BASE, "POST", note));
}

/**
 * Change the title, the content or both. With *revision*, the server refuses
 * (`changed`) when the note was written elsewhere since. *keepalive* lets the
 * request finish while the page is closing.
 */
export async function updateNote(
  id: string,
  change: { title?: string; content?: string; revision?: number },
  keepalive = false,
): Promise<Note> {
  return json(await send(noteUrl(id), "PATCH", change, keepalive));
}

export async function moveNote(id: string, folder: string): Promise<Note> {
  return json(await send(`${noteUrl(id)}/move`, "POST", { folder }));
}

export async function deleteNote(id: string): Promise<void> {
  await json(await send(noteUrl(id), "DELETE"));
}

export async function addNoteFolder(path: string): Promise<string[]> {
  return (await json<{ folders: string[] }>(await send(`${BASE}/folders`, "POST", { path }))).folders;
}

/** Put folder *path*, with all it holds, inside *into* ("" = the top). */
export async function moveNoteFolder(path: string, into: string): Promise<string[]> {
  return (await json<{ folders: string[] }>(await send(`${BASE}/folders/move`, "POST", { path, into })))
    .folders;
}

export async function renameNoteFolder(path: string, name: string): Promise<string[]> {
  return (await json<{ folders: string[] }>(await send(`${BASE}/folders/rename`, "POST", { path, name })))
    .folders;
}

/** Delete a folder with its folders and notes; how many notes went. */
export async function deleteNoteFolder(path: string): Promise<number> {
  return (await json<{ deleted: number }>(await send(`${BASE}/folders/delete`, "POST", { path }))).deleted;
}

/** The note to open again beside conversation *sessionId*; null for none. */
export async function rememberNote(sessionId: string, noteId: string | null): Promise<void> {
  await json(
    await send(`/api/v1/sessions/${encodeURIComponent(sessionId)}/note`, "PUT", { note_id: noteId }),
  );
}

/** Save *content* as a Markdown file named after *title*. */
export function downloadMarkdown(title: string, content: string, fallback: string): void {
  const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  const safe = title.trim().replace(/[\\/:*?"<>|]/g, "-").slice(0, 80);
  anchor.download = `${safe || fallback}.md`;
  anchor.click();
  URL.revokeObjectURL(url);
}

/** The note open beside a conversation, sent with a question: the answer reads it. */
export interface NoteRef {
  id: string;
  /** Lines selected in it, numbered from 1. */
  selection?: { text: string; first_line: number; last_line: number };
}

/** A change the tutor made, or was refused, in the open note. */
export interface NoteEdit {
  id: string;
  name: string;
  action: "replace" | "append" | "rewrite";
  status: "edited" | "changed" | "not_found" | "ambiguous" | "too_long" | "gone";
  revision: number;
  /** When it was made: what the tutor replaced, and with what. */
  old_text?: string;
  text?: string;
}

/** The tutor changed a note: an editor showing it takes the change in. */
export const NOTE_EDITED = "masterly:note-edited";

export function announceNoteEdited(edit: NoteEdit): void {
  window.dispatchEvent(new CustomEvent<NoteEdit>(NOTE_EDITED, { detail: edit }));
}

/** Notes changed: open lists read them again. */
export const NOTES_CHANGED = "masterly:notes-changed";

export function announceNotesChanged(): void {
  window.dispatchEvent(new Event(NOTES_CHANGED));
}

export const notesRoute = "/notes";
export const noteRoute = (id: string) => `/notes?note=${encodeURIComponent(id)}`;
