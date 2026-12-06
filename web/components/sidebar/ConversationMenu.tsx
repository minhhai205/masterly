"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import { Archive, MoreHorizontal, Pencil, Trash2, type LucideIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useChat } from "@/features/chat/ChatProvider";
import { ConversationBusy } from "@/features/chat/history-api";
import { placeMenu, type FloatingMenuPosition } from "@/lib/floating-menu";

const MENU_WIDTH = 240;

/**
 * What a conversation row can do to its conversation: rename it in place,
 * archive it, delete it for good. Deleting the open conversation leaves for
 * `leaveTo`.
 */
export function useConversationActions({
  id,
  active,
  leaveTo,
  onProblem,
  onChanged,
}: {
  id: string;
  active: boolean;
  leaveTo: string;
  onProblem: (message: string) => void;
  onChanged?: () => void;
}) {
  const { t } = useTranslation();
  const router = useRouter();
  const { archive, rename, deleteForever } = useChat();
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);

  const run = async (action: () => Promise<void>, busyMessage: string, failed: string) => {
    setBusy(true);
    try {
      await action();
      onProblem("");
      onChanged?.();
      return true;
    } catch (error) {
      onProblem(error instanceof ConversationBusy ? busyMessage : failed);
      return false;
    } finally {
      setBusy(false);
    }
  };

  return {
    editing,
    busy,
    startRename: () => setEditing(true),
    cancelRename: () => setEditing(false),
    saveTitle: async (title: string) => {
      setEditing(false);
      await run(() => rename(id, title), "", t("Could not rename the conversation."));
    },
    archive: () =>
      void run(
        () => archive(id),
        t("Wait for the answer to finish before archiving."),
        t("Could not archive the conversation."),
      ),
    remove: async () => {
      if (!window.confirm(t("Permanently delete this chat? This cannot be undone."))) return;
      const done = await run(
        () => deleteForever(id),
        t("Wait for the answer to finish before deleting."),
        t("Could not delete the conversation."),
      );
      if (done && active) router.push(leaveTo);
    },
  };
}

/**
 * The "…" of a conversation row and the menu it opens: rename, archive where
 * the row can be archived, delete.
 */
export function ConversationMenu({
  onRename,
  onArchive,
  onDelete,
}: {
  onRename: () => void;
  onArchive?: () => void;
  onDelete: () => void;
}) {
  const { t } = useTranslation();
  const [position, setPosition] = useState<FloatingMenuPosition | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const anchorRef = useRef<HTMLButtonElement>(null);
  const open = position !== null;

  useEffect(() => {
    if (!open) return;
    const close = () => setPosition(null);
    const onPointer = (event: MouseEvent) => {
      const target = event.target as Node;
      if (!menuRef.current?.contains(target) && !anchorRef.current?.contains(target)) close();
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
    };
    const onScroll = (event: Event) => {
      if (event.target instanceof Node && menuRef.current?.contains(event.target)) return;
      close();
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", close);
    window.addEventListener("scroll", onScroll, true);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", close);
      window.removeEventListener("scroll", onScroll, true);
    };
  }, [open]);

  const choose = (action: () => void) => () => {
    setPosition(null);
    action();
  };

  return (
    <>
      <button
        ref={anchorRef}
        type="button"
        onClick={(event) => {
          event.preventDefault();
          event.stopPropagation();
          setPosition(open ? null : placeMenu(event.currentTarget.getBoundingClientRect(), MENU_WIDTH));
        }}
        className={`mr-1 shrink-0 rounded p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)] ${
          open ? "opacity-100" : "md:opacity-0 md:focus-visible:opacity-100 md:group-hover:opacity-100"
        }`}
        aria-label={t("Conversation actions")}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <MoreHorizontal size={13} />
      </button>
      {position &&
        createPortal(
          <div
            ref={menuRef}
            role="menu"
            style={{
              left: position.left,
              top: position.top,
              maxHeight: position.maxHeight,
              transform: position.openUpward ? "translateY(-100%)" : undefined,
              transformOrigin: position.openUpward ? "bottom" : "top",
            }}
            className="fixed z-[100] w-60 overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--popover)] p-2 text-[12px] shadow-xl"
          >
            <MenuButton icon={Pencil} label={t("Rename chat")} onClick={choose(onRename)} />
            {onArchive && <MenuButton icon={Archive} label={t("Archive")} onClick={choose(onArchive)} />}
            <div className="my-1 border-t border-[var(--border)]/70" />
            <MenuButton icon={Trash2} label={t("Delete chat")} danger onClick={choose(onDelete)} />
          </div>,
          document.body,
        )}
    </>
  );
}

function MenuButton({
  icon: Icon,
  label,
  danger = false,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  danger?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      role="menuitem"
      onClick={onClick}
      className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-[var(--muted)] disabled:opacity-50 ${
        danger ? "text-[var(--destructive)]" : "text-[var(--foreground)]"
      }`}
    >
      <Icon size={13} strokeWidth={1.7} />
      <span className="min-w-0 flex-1 truncate">{label}</span>
    </button>
  );
}

/** The row's title being renamed in place: Enter or leaving it saves, Escape gives up. */
export function TitleInput({
  initial,
  onSave,
  onCancel,
}: {
  initial: string;
  onSave: (title: string) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState(initial);
  const done = useRef(false);
  const commit = () => {
    if (done.current) return;
    done.current = true;
    const next = draft.trim();
    if (next && next !== initial) onSave(next);
    else onCancel();
  };
  return (
    <input
      value={draft}
      autoFocus
      maxLength={100}
      aria-label={t("Rename chat")}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onFocus={(event) => event.currentTarget.select()}
      onKeyDown={(event) => {
        event.stopPropagation();
        if (event.key === "Enter") commit();
        if (event.key === "Escape") {
          done.current = true;
          onCancel();
        }
      }}
      className="mx-1 my-0.5 min-w-0 flex-1 rounded border border-[var(--border)] bg-[var(--background)] px-1.5 py-0.5 text-[12.5px] outline-none focus:border-[var(--ring)]"
    />
  );
}
