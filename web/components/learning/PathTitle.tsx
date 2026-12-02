"use client";

import { useState } from "react";
import { Check, Pencil, X } from "lucide-react";
import { useTranslation } from "react-i18next";

/** The path's name, renamed in place. An empty name goes back to the derived one. */
export function PathTitle({
  name,
  onRename,
}: {
  name: string;
  onRename: (name: string) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(name);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const save = async () => {
    if (value.trim() === name) {
      setEditing(false);
      return;
    }
    setBusy(true);
    try {
      await onRename(value.trim());
      setEditing(false);
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  if (!editing) {
    return (
      <div className="group flex min-w-0 items-center gap-2">
        <h1 className="truncate text-2xl font-semibold tracking-tight text-[var(--foreground)]">
          {name}
        </h1>
        <button
          type="button"
          onClick={() => {
            setValue(name);
            setEditing(true);
          }}
          aria-label={t("Rename")}
          title={t("Rename")}
          className="shrink-0 rounded-md p-1.5 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)] md:opacity-0 md:group-hover:opacity-100 md:focus-visible:opacity-100"
        >
          <Pencil size={14} />
        </button>
      </div>
    );
  }
  return (
    <div>
      <form
        className="flex items-center gap-1.5"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <input
          autoFocus
          value={value}
          maxLength={200}
          disabled={busy}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Escape") setEditing(false);
          }}
          aria-label={t("Name of the learning path")}
          className="min-w-0 flex-1 rounded-lg border border-[var(--input)] bg-[var(--background)] px-2.5 py-1.5 text-xl font-semibold outline-none focus:border-[var(--ring)]"
        />
        <button
          type="submit"
          disabled={busy}
          aria-label={t("Save")}
          className="rounded-md p-2 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
        >
          <Check size={16} />
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => setEditing(false)}
          aria-label={t("Cancel")}
          className="rounded-md p-2 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
        >
          <X size={16} />
        </button>
      </form>
      <p className="mt-1 text-xs text-[var(--muted-foreground)]">
        {failed
          ? t("Could not rename. Try again.")
          : t("Leave it empty to use the name the tutor gave.")}
      </p>
    </div>
  );
}
