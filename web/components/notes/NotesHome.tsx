"use client";

import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { NotebookPen, PanelLeftClose, PanelLeftOpen, Plus, Search } from "lucide-react";
import { useTranslation } from "react-i18next";

import { announceNotesChanged, createNote, noteRoute, notesRoute } from "@/features/notes/api";
import { useSidebarResize } from "@/hooks/useSidebarResize";
import Tooltip from "@/shared/ui/Tooltip";
import { NoteBrowser } from "./NoteBrowser";
import { NoteEditor } from "./NoteEditor";

const TREE_WIDTH = { key: "masterly.notes.tree-width", min: 220, max: 480, initial: 300 };
const COLLAPSED_KEY = "masterly.notes.tree-collapsed";

/**
 * The learner's notes in folders on the left, the open note on the right. The
 * list is resized at its edge and folds to a rail, as the app sidebar does.
 */
export function NotesHome() {
  const { t } = useTranslation();
  const router = useRouter();
  const params = useSearchParams();
  const selectedId = params.get("note");
  const [busy, setBusy] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const resize = useSidebarResize(collapsed, TREE_WIDTH);
  const treeRef = useRef<HTMLElement>(null);
  const wantSearch = useRef(false);

  useEffect(() => {
    // Read after mount, so the first render matches the server's.
    const frame = requestAnimationFrame(() =>
      setCollapsed(window.localStorage.getItem(COLLAPSED_KEY) === "1"),
    );
    return () => cancelAnimationFrame(frame);
  }, []);

  const fold = (next: boolean) => {
    setCollapsed(next);
    window.localStorage.setItem(COLLAPSED_KEY, next ? "1" : "0");
  };

  // Opened to search: the search box takes the keys once it is back.
  useEffect(() => {
    if (collapsed || !wantSearch.current) return;
    wantSearch.current = false;
    treeRef.current?.querySelector<HTMLInputElement>("input")?.focus();
  }, [collapsed]);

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
      {collapsed ? (
        <aside className="flex h-full w-12 shrink-0 flex-col items-center gap-1 border-r border-[var(--border)] bg-[var(--card)]/40 py-3">
          <RailButton label={t("Expand the note list")} onClick={() => fold(false)}>
            <PanelLeftOpen size={15} />
          </RailButton>
          <RailButton label={t("New note")} onClick={() => void newNote()} disabled={busy}>
            <Plus size={15} />
          </RailButton>
          <RailButton
            label={t("Search notes…")}
            onClick={() => {
              wantSearch.current = true;
              fold(false);
            }}
          >
            <Search size={15} />
          </RailButton>
        </aside>
      ) : (
        <aside
          ref={treeRef}
          style={{ "--tree-width": `${resize.width}px` } as CSSProperties}
          className="relative h-full w-[var(--tree-width)] shrink-0 border-r border-[var(--border)] bg-[var(--card)]/40"
        >
          <NoteBrowser
            selectedId={selectedId}
            onSelect={select}
            actions={
              <Tooltip label={t("Collapse the note list")}>
                <button
                  type="button"
                  onClick={() => fold(true)}
                  aria-label={t("Collapse the note list")}
                  className="rounded p-1.5 text-[var(--muted-foreground)] transition-colors hover:text-[var(--foreground)]"
                >
                  <PanelLeftClose size={15} />
                </button>
              </Tooltip>
            }
          />
          <div
            role="separator"
            aria-label={t("Resize the note list")}
            aria-orientation="vertical"
            aria-valuemin={resize.min}
            aria-valuemax={resize.max}
            aria-valuenow={resize.width}
            tabIndex={0}
            {...resize.handleProps}
            className="group/resize absolute inset-y-0 -right-1 z-30 w-2 touch-none cursor-col-resize outline-none"
          >
            <div
              className={`mx-auto h-full w-0.5 transition-colors group-hover/resize:bg-[var(--ring)] group-focus-visible/resize:bg-[var(--ring)] ${resize.resizing ? "bg-[var(--ring)]" : "bg-transparent"}`}
            />
          </div>
        </aside>
      )}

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

function RailButton({
  label,
  onClick,
  disabled = false,
  children,
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  children: React.ReactNode;
}) {
  return (
    <Tooltip label={label} side="right">
      <button
        type="button"
        onClick={onClick}
        disabled={disabled}
        aria-label={label}
        className="rounded-md p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)] disabled:opacity-50"
      >
        {children}
      </button>
    </Tooltip>
  );
}
