"use client";

import { useMemo, useState, type DragEvent, type ReactNode } from "react";
import {
  Check,
  ChevronDown,
  ChevronRight,
  FileText,
  Folder,
  Image as ImageIcon,
  FolderPlus,
  Loader2,
  MoveRight,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  addFolder,
  deleteDocument,
  extensionOf,
  formatBytes,
  IMAGE_EXTENSIONS,
  KnowledgeRefused,
  moveDocument,
  moveFolder,
  retryDocument,
  type KnowledgeBase,
  type KnowledgeDocument,
} from "@/features/knowledge/api";
import Tooltip from "@/shared/ui/Tooltip";
import { DocumentBadge, useKnowledgeText } from "./DocumentStatus";

const TINTS: Record<string, string> = {
  pdf: "text-red-500",
  docx: "text-blue-500",
  pptx: "text-orange-500",
  md: "text-violet-500",
  markdown: "text-violet-500",
};

export function DocumentIcon({ name, size = 14 }: { name: string; size?: number }) {
  if (IMAGE_EXTENSIONS.has(extensionOf(name))) {
    return <ImageIcon size={size} strokeWidth={1.7} className="shrink-0 text-emerald-500" />;
  }
  const tint = TINTS[extensionOf(name)] ?? "text-[var(--muted-foreground)]";
  return <FileText size={size} strokeWidth={1.7} className={`shrink-0 ${tint}`} />;
}

interface FolderNode {
  name: string;
  path: string;
  folders: FolderNode[];
  documents: KnowledgeDocument[];
}

function parentOf(path: string): string {
  const index = path.lastIndexOf("/");
  return index === -1 ? "" : path.slice(0, index);
}

function buildTree(folders: string[], documents: KnowledgeDocument[]): FolderNode {
  const root: FolderNode = { name: "", path: "", folders: [], documents: [] };
  const nodes = new Map<string, FolderNode>([["", root]]);
  const ensure = (path: string): FolderNode => {
    const found = nodes.get(path);
    if (found) return found;
    const node: FolderNode = { name: path.slice(path.lastIndexOf("/") + 1), path, folders: [], documents: [] };
    nodes.set(path, node);
    ensure(parentOf(path)).folders.push(node);
    return node;
  };
  folders.forEach(ensure);
  documents.forEach((document) => ensure(document.folder).documents.push(document));
  const order = (node: FolderNode) => {
    node.folders.sort((a, b) => a.name.localeCompare(b.name));
    node.documents.sort((a, b) => a.name.localeCompare(b.name));
    node.folders.forEach(order);
  };
  order(root);
  return root;
}

/** What is being dragged or moved: a document by id, or a folder by path. */
type Moving = { kind: "document"; id: string; from: string } | { kind: "folder"; path: string };
const DRAG_TYPE = "application/x-masterly-knowledge";

interface DocumentTreeProps {
  base: KnowledgeBase;
  documents: KnowledgeDocument[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onChanged: () => Promise<void>;
  onAdd: () => void;
}

/** The base's folders and documents: open, move, retry, delete; make folders. */
export function DocumentTree({ base, documents, selectedId, onSelect, onChanged, onAdd }: DocumentTreeProps) {
  const { t } = useTranslation();
  const text = useKnowledgeText();
  const root = useMemo(() => buildTree(base.folders, documents), [base.folders, documents]);
  const [closed, setClosed] = useState<Set<string>>(new Set());
  const [newFolderOpen, setNewFolderOpen] = useState(false);
  const [newFolder, setNewFolder] = useState("");
  const [menuFor, setMenuFor] = useState<string | null>(null);
  const [confirmFor, setConfirmFor] = useState<string | null>(null);
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const act = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (exc) {
      setError(text.refusal(exc instanceof KnowledgeRefused ? exc.code : ""));
    } finally {
      await onChanged();
      setBusy(false);
    }
  };

  const move = (moving: Moving, into: string) => {
    setMenuFor(null);
    setDropTarget(null);
    if (moving.kind === "document") {
      if (moving.from === into) return;
      void act(() => moveDocument(base.id, moving.id, into));
    } else {
      if (parentOf(moving.path) === into) return;
      if (into === moving.path || into.startsWith(`${moving.path}/`)) {
        setError(text.refusal("into_itself"));
        return;
      }
      void act(() => moveFolder(base.id, moving.path, into));
    }
  };

  const createFolder = () => {
    const path = newFolder.trim();
    if (!path) return;
    void act(async () => {
      await addFolder(base.id, path);
      setNewFolder("");
      setNewFolderOpen(false);
    });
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

  /** Where something can go: the top and every folder, but not where it is or inside itself. */
  const destinations = (moving: Moving): string[] => {
    const here = moving.kind === "document" ? moving.from : parentOf(moving.path);
    return ["", ...base.folders].filter(
      (path) =>
        path !== here &&
        (moving.kind === "document" || (path !== moving.path && !path.startsWith(`${moving.path}/`))),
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
              {path ? path : `/ ${t("Top of the document library")}`}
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

  const renderDocument = (document: KnowledgeDocument, depth: number) => {
    const active = selectedId === document.id;
    const key = `d:${document.id}`;
    const details = [formatBytes(document.size), document.pages ? t("{{count}} pages", { count: document.pages }) : ""]
      .filter(Boolean)
      .join(" · ");
    return (
      <li key={key} className="group/row relative">
        <div
          {...dragProps({ kind: "document", id: document.id, from: document.folder })}
          style={{ paddingLeft: depth * 14 + 8 }}
          className={`flex items-start gap-2 rounded-md py-1.5 pr-1 transition-colors ${
            active ? "bg-[var(--primary)]/10" : "hover:bg-[var(--muted)]/50"
          }`}
        >
          <button
            type="button"
            onClick={() => onSelect(document.id)}
            className="flex min-w-0 flex-1 items-start gap-2 text-left"
          >
            <span className="mt-0.5">
              <DocumentIcon name={document.name} size={13} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[12.5px] font-medium">{document.name}</span>
              <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10.5px] text-[var(--muted-foreground)]">
                {document.status !== "ready" && <DocumentBadge document={document} />}
                <span className="truncate">{details}</span>
              </span>
              {document.status === "failed" && (
                <span className="mt-1 block text-[11px] leading-snug text-red-600 dark:text-red-400">
                  {text.failure(document.error)}
                </span>
              )}
              {confirmFor === key && Boolean(document.used_by?.length) && (
                <span className="mt-1 block text-[11px] leading-snug text-red-600 dark:text-red-400">
                  {t("Learning paths built from it lose their links to this document: {{names}}", {
                    names: document.used_by?.join(", "),
                  })}
                </span>
              )}
              {document.status === "ready" &&
                text.notes(document).map((note) => (
                  <span
                    key={note}
                    className="mt-1 block text-[11px] leading-snug text-amber-700 dark:text-amber-300"
                  >
                    {note}
                  </span>
                ))}
            </span>
          </button>
          {confirmFor === key ? (
            <div className="flex shrink-0 items-center gap-0.5">
              <span className="px-0.5 text-[10.5px] font-medium text-red-600 dark:text-red-400">{t("Delete?")}</span>
              {iconButton(
                t("Confirm delete"),
                () => {
                  setConfirmFor(null);
                  if (active) onSelect(null);
                  void act(() => deleteDocument(base.id, document.id));
                },
                <Check className="h-3.5 w-3.5" />,
                true,
              )}
              {iconButton(t("Cancel"), () => setConfirmFor(null), <X className="h-3.5 w-3.5" />)}
            </div>
          ) : (
            <div
              className={`flex shrink-0 items-center transition-opacity ${
                document.status === "failed" ? "" : "opacity-0 group-hover/row:opacity-100 focus-within:opacity-100 max-md:opacity-100"
              }`}
            >
              {document.status === "failed" &&
                iconButton(
                  t("Try again"),
                  () => void act(() => retryDocument(base.id, document.id)),
                  <RefreshCw className="h-3.5 w-3.5" />,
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
                t("Delete document"),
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
        {moveMenu(key, { kind: "document", id: document.id, from: document.folder })}
      </li>
    );
  };

  const renderFolder = (node: FolderNode, depth: number): ReactNode => {
    const open = !closed.has(node.path);
    const key = `f:${node.path}`;
    const count = node.documents.length;
    return (
      <li key={key} className="relative">
        <div
          {...dragProps({ kind: "folder", path: node.path })}
          {...dropProps(node.path)}
          onClick={() => toggle(node.path)}
          style={{ paddingLeft: depth * 14 + 8 }}
          className={`group/row flex cursor-pointer items-center gap-1 rounded-md py-1.5 pr-1 transition-colors ${
            dropTarget === node.path
              ? "bg-[var(--primary)]/15 ring-1 ring-[var(--primary)]/40"
              : "hover:bg-[var(--muted)]/50"
          }`}
        >
          {open ? (
            <ChevronDown className="h-3 w-3 shrink-0 text-[var(--muted-foreground)]" />
          ) : (
            <ChevronRight className="h-3 w-3 shrink-0 text-[var(--muted-foreground)]" />
          )}
          <Folder className="h-3.5 w-3.5 shrink-0 text-[var(--muted-foreground)]" />
          <span className="min-w-0 flex-1 truncate text-[12.5px] font-medium">{node.name}</span>
          {count > 0 && <span className="text-[10px] text-[var(--muted-foreground)]">{count}</span>}
          <div className="flex shrink-0 items-center opacity-0 transition-opacity focus-within:opacity-100 group-hover/row:opacity-100 max-md:opacity-100">
            {iconButton(
              t("Move to…"),
              () => {
                setConfirmFor(null);
                setMenuFor((current) => (current === key ? null : key));
              },
              <MoveRight className="h-3.5 w-3.5" />,
            )}
          </div>
        </div>
        {moveMenu(key, { kind: "folder", path: node.path })}
        {open && (node.folders.length > 0 || node.documents.length > 0) && (
          <ul className="space-y-px">
            {node.folders.map((child) => renderFolder(child, depth + 1))}
            {node.documents.map((document) => renderDocument(document, depth + 1))}
          </ul>
        )}
      </li>
    );
  };

  const empty = documents.length === 0 && base.folders.length === 0;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-1 px-2.5 pb-1.5 pt-2.5">
        <div className="flex items-center gap-1.5">
          <span className="text-[12.5px] font-medium">{t("Files")}</span>
          <span className="rounded-full bg-[var(--muted)] px-1.5 text-[10px] text-[var(--muted-foreground)]">
            {documents.length}
          </span>
          {busy && <Loader2 className="h-3 w-3 animate-spin text-[var(--muted-foreground)]" />}
        </div>
        {iconButton(
          t("New folder"),
          () => {
            setNewFolderOpen((value) => !value);
            setNewFolder("");
          },
          <FolderPlus size={14} strokeWidth={1.7} />,
        )}
      </div>

      {newFolderOpen && (
        <div className="flex items-center gap-1 px-2.5 pb-1.5">
          <input
            value={newFolder}
            onChange={(event) => setNewFolder(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") createFolder();
              if (event.key === "Escape") setNewFolderOpen(false);
            }}
            autoFocus
            placeholder={t("Folder name")}
            aria-label={t("Folder name")}
            className="min-w-0 flex-1 rounded-md border border-[var(--border)] bg-[var(--background)] px-2 py-1 text-[12px] outline-none focus:border-[var(--foreground)]/25"
          />
          <button
            type="button"
            onClick={createFolder}
            disabled={busy || !newFolder.trim()}
            className="shrink-0 rounded-md bg-[var(--primary)] px-2 py-1 text-[11px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-40"
          >
            {t("Add")}
          </button>
        </div>
      )}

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
        className={`min-h-0 flex-1 overflow-y-auto px-1.5 pb-3 ${
          dropTarget === "" ? "bg-[var(--primary)]/5" : ""
        }`}
      >
        {empty ? (
          <div className="px-3 py-8 text-center text-[12px] text-[var(--muted-foreground)]">
            <Folder className="mx-auto mb-2 h-4 w-4 opacity-50" />
            <p>{t("No documents yet.")}</p>
            <button
              type="button"
              onClick={onAdd}
              className="mt-2 font-medium text-[var(--foreground)] underline underline-offset-4"
            >
              {t("Add documents")}
            </button>
          </div>
        ) : (
          <ul className="space-y-px">
            {root.folders.map((node) => renderFolder(node, 0))}
            {root.documents.map((document) => renderDocument(document, 0))}
          </ul>
        )}
      </div>
    </div>
  );
}
