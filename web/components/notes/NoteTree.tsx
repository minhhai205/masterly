"use client";

import { useMemo, useState, type DragEvent, type ReactNode } from "react";
import {
  Check,
  ChevronDown,
  ChevronRight,
  FilePlus2,
  Folder,
  MoveRight,
  NotebookText,
  PenLine,
  Trash2,
  X,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  deleteNote,
  deleteNoteFolder,
  moveNote,
  moveNoteFolder,
  NoteRefused,
  renameNoteFolder,
  type Note,
} from "@/features/notes/api";
import { noteName } from "@/features/notes/editor-state";
import Tooltip from "@/shared/ui/Tooltip";

interface FolderNode {
  name: string;
  path: string;
  folders: FolderNode[];
  notes: Note[];
}

export function parentOf(path: string): string {
  const index = path.lastIndexOf("/");
  return index === -1 ? "" : path.slice(0, index);
}

function buildTree(folders: string[], notes: Note[], untitled: string): FolderNode {
  const root: FolderNode = { name: "", path: "", folders: [], notes: [] };
  const nodes = new Map<string, FolderNode>([["", root]]);
  const ensure = (path: string): FolderNode => {
    const found = nodes.get(path);
    if (found) return found;
    const node: FolderNode = { name: path.slice(path.lastIndexOf("/") + 1), path, folders: [], notes: [] };
    nodes.set(path, node);
    ensure(parentOf(path)).folders.push(node);
    return node;
  };
  folders.forEach(ensure);
  notes.forEach((note) => ensure(note.folder).notes.push(note));
  const order = (node: FolderNode) => {
    node.folders.sort((a, b) => a.name.localeCompare(b.name));
    node.notes.sort((a, b) => noteName(a, untitled).localeCompare(noteName(b, untitled)));
    node.folders.forEach(order);
  };
  order(root);
  return root;
}

/** Counts every note inside a folder, its folders' included. */
function countNotes(node: FolderNode): number {
  return node.notes.length + node.folders.reduce((sum, child) => sum + countNotes(child), 0);
}

type Moving = { kind: "note"; id: string; from: string } | { kind: "folder"; path: string };
const DRAG_TYPE = "application/x-masterly-note";

/** The page's text for a refusal code. */
export function useNoteRefusal() {
  const { t } = useTranslation();
  return (code: string) =>
    ({
      bad_folder: t("Use a plain folder name, at most five folders deep."),
      folder_taken: t("A folder of that name is already there."),
      into_itself: t("A folder cannot go inside itself."),
      too_many_folders: t("There are too many folders."),
      no_folder: t("That folder is gone. The list is shown again."),
      not_found: t("That note is gone. The list is shown again."),
    })[code] ?? t("That did not work. Try again.");
}

interface NoteTreeProps {
  folders: string[];
  notes: Note[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  /** Make a note in *folder*. */
  onNew: (folder: string) => void;
  onChanged: () => Promise<void>;
}

/** The folders and notes: open, move by dragging or by menu, rename and delete folders. */
export function NoteTree({ folders, notes, selectedId, onSelect, onNew, onChanged }: NoteTreeProps) {
  const { t } = useTranslation();
  const refusal = useNoteRefusal();
  const untitled = t("Untitled note");
  const root = useMemo(() => buildTree(folders, notes, untitled), [folders, notes, untitled]);
  const [closed, setClosed] = useState<Set<string>>(new Set());
  const [menuFor, setMenuFor] = useState<string | null>(null);
  const [confirmFor, setConfirmFor] = useState<string | null>(null);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const act = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (exc) {
      setError(refusal(exc instanceof NoteRefused ? exc.code : ""));
    } finally {
      await onChanged();
      setBusy(false);
    }
  };

  const move = (moving: Moving, into: string) => {
    setMenuFor(null);
    setDropTarget(null);
    if (moving.kind === "note") {
      if (moving.from !== into) void act(() => moveNote(moving.id, into));
      return;
    }
    if (parentOf(moving.path) === into) return;
    if (into === moving.path || into.startsWith(`${moving.path}/`)) {
      setError(refusal("into_itself"));
      return;
    }
    void act(() => moveNoteFolder(moving.path, into));
  };

  const commitRename = (path: string) => {
    const name = renameDraft.trim();
    setRenaming(null);
    if (!name || name === path.slice(path.lastIndexOf("/") + 1)) return;
    void act(() => renameNoteFolder(path, name));
  };

  const toggle = (path: string) =>
    setClosed((current) => {
      const next = new Set(current);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });

  const dropProps = (into: string) => ({
    onDragOver: (event: DragEvent) => {
      if (!event.dataTransfer.types.includes(DRAG_TYPE)) return;
      event.preventDefault();
      event.stopPropagation();
      setDropTarget(into);
    },
    onDragLeave: () => setDropTarget((current) => (current === into ? null : current)),
    onDrop: (event: DragEvent) => {
      const raw = event.dataTransfer.getData(DRAG_TYPE);
      if (!raw) return;
      event.preventDefault();
      event.stopPropagation();
      move(JSON.parse(raw) as Moving, into);
    },
  });

  const dragProps = (moving: Moving) => ({
    draggable: true,
    onDragStart: (event: DragEvent) => {
      event.dataTransfer.setData(DRAG_TYPE, JSON.stringify(moving));
      event.dataTransfer.effectAllowed = "move";
    },
    onDragEnd: () => setDropTarget(null),
  });

  const destinations = (moving: Moving): string[] => {
    const here = moving.kind === "note" ? moving.from : parentOf(moving.path);
    return ["", ...folders].filter(
      (path) =>
        path !== here &&
        (moving.kind === "note" || (path !== moving.path && !path.startsWith(`${moving.path}/`))),
    );
  };

  const moveMenu = (key: string, moving: Moving) =>
    menuFor === key && (
      <>
        <div className="fixed inset-0 z-10" onClick={() => setMenuFor(null)} />
        <div className="absolute right-1 top-8 z-20 max-h-60 w-52 overflow-y-auto rounded-lg border border-[var(--border)] bg-[var(--card)] py-1 shadow-lg">
          <div className="px-2.5 py-1 text-[10px] uppercase tracking-wide text-[var(--muted-foreground)]">
            {t("Move to")}
          </div>
          {destinations(moving).map((path) => (
            <button
              key={path || "/"}
              type="button"
              onClick={() => move(moving, path)}
              className="block w-full truncate px-2.5 py-1.5 text-left text-[12px] transition-colors hover:bg-[var(--muted)]/60"
            >
              {path ? path : `/ ${t("Top of the notes")}`}
            </button>
          ))}
          {destinations(moving).length === 0 && (
            <div className="px-2.5 py-1.5 text-[11px] text-[var(--muted-foreground)]">{t("No folders yet")}</div>
          )}
        </div>
      </>
    );

  const iconButton = (label: string, onClick: () => void, icon: ReactNode, danger = false) => (
    <Tooltip label={label} side="top">
      <button
        type="button"
        onClick={(event) => {
          event.stopPropagation();
          onClick();
        }}
        disabled={busy}
        aria-label={label}
        className={`rounded p-1 text-[var(--muted-foreground)] transition-colors disabled:opacity-40 ${
          danger
            ? "hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40 dark:hover:text-red-400"
            : "hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
        }`}
      >
        {icon}
      </button>
    </Tooltip>
  );

  const confirmRow = (label: string, onConfirm: () => void) => (
    <div className="flex shrink-0 items-center gap-0.5">
      <span className="px-0.5 text-[10.5px] font-medium text-red-600 dark:text-red-400">{label}</span>
      {iconButton(t("Confirm delete"), onConfirm, <Check className="h-3.5 w-3.5" />, true)}
      {iconButton(t("Cancel"), () => setConfirmFor(null), <X className="h-3.5 w-3.5" />)}
    </div>
  );

  const renderNote = (note: Note, depth: number) => {
    const active = selectedId === note.id;
    const key = `n:${note.id}`;
    return (
      <li key={key} className="group/row relative">
        <div
          {...dragProps({ kind: "note", id: note.id, from: note.folder })}
          style={{ paddingLeft: depth * 14 + 8 }}
          className={`flex items-center gap-2 rounded-md py-1.5 pr-1 transition-colors ${
            active ? "bg-[var(--primary)]/10" : "hover:bg-[var(--muted)]/50"
          }`}
        >
          <button
            type="button"
            onClick={() => onSelect(note.id)}
            aria-current={active ? "true" : undefined}
            className="flex min-w-0 flex-1 items-center gap-2 text-left"
          >
            <NotebookText size={13} strokeWidth={1.7} className="shrink-0 text-violet-500" />
            <span className="block truncate text-[12.5px] font-medium">{noteName(note, untitled)}</span>
          </button>
          {confirmFor === key ? (
            confirmRow(t("Delete?"), () => {
              setConfirmFor(null);
              if (active) onSelect(null);
              void act(() => deleteNote(note.id));
            })
          ) : (
            <div className="flex shrink-0 items-center opacity-0 transition-opacity focus-within:opacity-100 group-hover/row:opacity-100">
              {iconButton(
                t("Move to…"),
                () => {
                  setConfirmFor(null);
                  setMenuFor((current) => (current === key ? null : key));
                },
                <MoveRight className="h-3.5 w-3.5" />,
              )}
              {iconButton(
                t("Delete note"),
                () => {
                  setMenuFor(null);
                  setConfirmFor(key);
                },
                <Trash2 className="h-3.5 w-3.5" />,
                true,
              )}
            </div>
          )}
        </div>
        {moveMenu(key, { kind: "note", id: note.id, from: note.folder })}
      </li>
    );
  };

  const renderFolder = (node: FolderNode, depth: number): ReactNode => {
    const open = !closed.has(node.path);
    const key = `f:${node.path}`;
    const inside = countNotes(node);
    return (
      <li key={key} className="relative">
        <div
          {...dragProps({ kind: "folder", path: node.path })}
          {...dropProps(node.path)}
          onClick={() => renaming !== node.path && toggle(node.path)}
          style={{ paddingLeft: depth * 14 + 8 }}
          className={`group/row flex min-h-[34px] cursor-pointer items-center gap-1 rounded-md py-1.5 pr-1 transition-colors ${
            dropTarget === node.path ? "bg-[var(--primary)]/15 ring-1 ring-[var(--primary)]/40" : "hover:bg-[var(--muted)]/50"
          }`}
        >
          {open ? (
            <ChevronDown className="h-3 w-3 shrink-0 text-[var(--muted-foreground)]" />
          ) : (
            <ChevronRight className="h-3 w-3 shrink-0 text-[var(--muted-foreground)]" />
          )}
          <Folder className="h-3.5 w-3.5 shrink-0 text-[var(--muted-foreground)]" />
          {renaming === node.path ? (
            <input
              autoFocus
              value={renameDraft}
              onClick={(event) => event.stopPropagation()}
              onChange={(event) => setRenameDraft(event.target.value)}
              onFocus={(event) => event.currentTarget.select()}
              onBlur={() => commitRename(node.path)}
              onKeyDown={(event) => {
                if (event.key === "Enter") commitRename(node.path);
                if (event.key === "Escape") setRenaming(null);
              }}
              aria-label={t("Folder name")}
              className="min-w-0 flex-1 rounded border border-[var(--primary)]/40 bg-[var(--background)] px-1.5 py-0.5 text-[12.5px] outline-none"
            />
          ) : (
            <span className="min-w-0 flex-1 truncate text-[12.5px] font-medium">{node.name}</span>
          )}
          {confirmFor === key ? (
            confirmRow(
              inside
                ? t(inside === 1 ? "Delete with {{count}} note?" : "Delete with {{count}} notes?", { count: inside })
                : t("Delete?"),
              () => {
                setConfirmFor(null);
                if (notes.some((note) => note.id === selectedId && (note.folder === node.path || note.folder.startsWith(`${node.path}/`)))) {
                  onSelect(null);
                }
                void act(() => deleteNoteFolder(node.path));
              },
            )
          ) : (
            <>
              {node.notes.length > 0 && (
                <span className="text-[10px] text-[var(--muted-foreground)] group-hover/row:hidden">{node.notes.length}</span>
              )}
              <div className="hidden shrink-0 items-center focus-within:flex group-hover/row:flex">
                {iconButton(t("New note here"), () => onNew(node.path), <FilePlus2 className="h-3.5 w-3.5" />)}
                {iconButton(
                  t("Rename folder"),
                  () => {
                    setRenameDraft(node.name);
                    setRenaming(node.path);
                  },
                  <PenLine className="h-3.5 w-3.5" />,
                )}
                {iconButton(
                  t("Move to…"),
                  () => {
                    setConfirmFor(null);
                    setMenuFor((current) => (current === key ? null : key));
                  },
                  <MoveRight className="h-3.5 w-3.5" />,
                )}
                {iconButton(
                  t("Delete folder"),
                  () => {
                    setMenuFor(null);
                    setConfirmFor(key);
                  },
                  <Trash2 className="h-3.5 w-3.5" />,
                  true,
                )}
              </div>
            </>
          )}
        </div>
        {moveMenu(key, { kind: "folder", path: node.path })}
        {open && (node.folders.length > 0 || node.notes.length > 0) && (
          <ul className="space-y-px">
            {node.folders.map((child) => renderFolder(child, depth + 1))}
            {node.notes.map((note) => renderNote(note, depth + 1))}
          </ul>
        )}
      </li>
    );
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {error && (
        <div className="mx-2.5 mb-1.5 flex items-start gap-1 rounded-md border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11.5px] text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
          <span className="min-w-0 flex-1">{error}</span>
          <button type="button" onClick={() => setError("")} aria-label={t("Close")}>
            <X className="h-3 w-3" />
          </button>
        </div>
      )}
      <div
        {...dropProps("")}
        className={`min-h-0 flex-1 overflow-y-auto px-1.5 pb-3 ${dropTarget === "" ? "bg-[var(--primary)]/5" : ""}`}
      >
        <ul className="space-y-px">
          {root.folders.map((node) => renderFolder(node, 0))}
          {root.notes.map((note) => renderNote(note, 0))}
        </ul>
      </div>
    </div>
  );
}
