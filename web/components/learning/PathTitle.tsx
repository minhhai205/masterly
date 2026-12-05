"use client";

import { useEffect, useRef, useState } from "react";
import { Check, Pencil, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import Tooltip from "@/shared/ui/Tooltip";

const TITLE_TYPE = "font-serif text-[22px] font-semibold tracking-[-0.01em] text-[var(--foreground)]";

/**
 * The path's name, renamed in place. An empty name gives the path back the name
 * it derives. Losing focus does not save: it only closes an unchanged editor.
 */
export function PathTitle({
  name,
  onRename,
}: {
  name: string;
  /** Resolves once the new name is saved; may reject. */
  onRename: (name: string) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(name);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (editing) inputRef.current?.select();
  }, [editing]);

  const open = () => {
    setDraft(name);
    setFailed(false);
    setEditing(true);
  };

  const commit = async () => {
    if (saving) return;
    const next = draft.trim();
    if (next === name.trim()) {
      setEditing(false);
      return;
    }
    setSaving(true);
    try {
      await onRename(next);
      setEditing(false);
    } catch {
      // The editor stays open with the text still in it.
      setFailed(true);
    } finally {
      setSaving(false);
    }
  };

  const cancel = () => {
    setDraft(name);
    setEditing(false);
  };

  if (!editing) {
    return (
      <div className="flex min-w-0 items-center gap-2">
        <h1 className={`truncate ${TITLE_TYPE}`}>{name}</h1>
        <Tooltip label={t("Rename")}>
          <button
            type="button"
            onClick={open}
            aria-label={t("Rename")}
            className="shrink-0 cursor-pointer rounded-lg p-1.5 text-[var(--muted-foreground)]/60 transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
          >
            <Pencil size={16} />
          </button>
        </Tooltip>
      </div>
    );
  }

  return (
    <div>
      <div className="flex min-w-0 items-center gap-2">
        <input
          ref={inputRef}
          value={draft}
          autoFocus
          disabled={saving}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") void commit();
            if (event.key === "Escape") cancel();
          }}
          onBlur={() => {
            if (draft.trim() === name.trim()) setEditing(false);
          }}
          maxLength={200}
          aria-label={t("Name of the learning path")}
          placeholder={t("What is this path called?")}
          className={`min-w-0 flex-1 rounded-xl border border-[var(--border)] bg-[var(--background)] px-3 py-1 outline-none focus:border-[var(--primary)] disabled:opacity-60 ${TITLE_TYPE}`}
        />
        {/* mousedown, not click: blur fires first. */}
        <Tooltip label={t("Save")}>
          <button
            type="button"
            onMouseDown={(event) => {
              event.preventDefault();
              void commit();
            }}
            aria-label={t("Save")}
            className="shrink-0 cursor-pointer rounded-lg p-1.5 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
          >
            <Check size={16} />
          </button>
        </Tooltip>
        <Tooltip label={t("Cancel")}>
          <button
            type="button"
            onMouseDown={(event) => {
              event.preventDefault();
              cancel();
            }}
            aria-label={t("Cancel")}
            className="shrink-0 cursor-pointer rounded-lg p-1.5 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
          >
            <X size={16} />
          </button>
        </Tooltip>
      </div>
      {failed && (
        <p role="alert" className="mt-1 text-xs text-[var(--destructive)]">
          {t("Could not rename. Try again.")}
        </p>
      )}
    </div>
  );
}
