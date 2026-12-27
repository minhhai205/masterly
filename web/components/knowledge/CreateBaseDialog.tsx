"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Library, Loader2, Plus } from "lucide-react";
import { useTranslation } from "react-i18next";

import Modal from "@/components/common/Modal";
import { baseRoute, createBase, KnowledgeRefused } from "@/features/knowledge/api";
import { useKnowledgeText } from "./DocumentStatus";

/** Name a new knowledge base, then open it to add documents. */
export function CreateBaseDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const text = useKnowledgeText();
  const router = useRouter();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const create = async () => {
    if (!name.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const base = await createBase(name.trim());
      router.push(baseRoute(base.id));
    } catch (exc) {
      setError(
        exc instanceof KnowledgeRefused && exc.code === "name_taken"
          ? t("A document library with this name already exists.")
          : text.refusal(exc instanceof KnowledgeRefused ? exc.code : ""),
      );
      setBusy(false);
    }
  };

  return (
    <Modal
      isOpen
      onClose={busy ? () => {} : onClose}
      width="sm"
      title={t("New document library")}
      titleIcon={<Library size={16} className="text-[var(--primary)]" />}
      closeOnBackdrop={!busy}
      footer={
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            className="inline-flex h-10 items-center rounded-xl px-4 text-sm text-[var(--muted-foreground)] hover:bg-[var(--accent)] disabled:opacity-40"
          >
            {t("Cancel")}
          </button>
          <button
            type="button"
            onClick={() => void create()}
            disabled={busy || !name.trim()}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {busy ? <Loader2 size={16} className="animate-spin" /> : <Plus size={16} />}
            {t("Create")}
          </button>
        </div>
      }
    >
      <div className="space-y-2 p-4">
        <label htmlFor="knowledge-base-name" className="text-sm font-medium">
          {t("Name")}
        </label>
        <input
          id="knowledge-base-name"
          data-autofocus
          value={name}
          maxLength={100}
          onChange={(event) => setName(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") void create();
          }}
          placeholder={t("For example: Data structures")}
          className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm outline-none placeholder:text-[var(--muted-foreground)] focus:border-[var(--foreground)]/25"
        />
        {error && <p className="text-[12.5px] text-red-600 dark:text-red-400">{error}</p>}
        <p className="text-[12px] text-[var(--muted-foreground)]">
          {t("Group documents by subject so a conversation or a learning path can use the right ones.")}
        </p>
      </div>
    </Modal>
  );
}
