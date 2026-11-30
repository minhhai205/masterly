"use client";

import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import { useTranslation } from "react-i18next";

import { listModels, sameModel, type ChatModel, type ModelChoice } from "@/features/chat/models";

const ROW =
  "flex w-full min-w-0 items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm transition-colors hover:bg-[var(--accent)]";

function tokens(count: number): string {
  if (count >= 1_000_000) return `${Math.round(count / 100_000) / 10}M`;
  return count >= 1_000 ? `${Math.round(count / 1_000)}K` : String(count);
}

/** The model that answers this conversation, from those the group has. */
export function ModelPicker({
  value,
  onChange,
}: {
  /** Null for the group's default. */
  value: ModelChoice | null;
  onChange: (model: ModelChoice | null) => void;
}) {
  const { t } = useTranslation();
  const [models, setModels] = useState<ChatModel[]>([]);
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  // Read again each time it opens: the owner may have changed the list.
  useEffect(() => {
    let cancelled = false;
    listModels()
      .then((list) => {
        if (!cancelled) setModels(list);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  if (!models.length) return null;
  const standard = models.find((model) => model.default);
  const chosen = value ? models.find((model) => sameModel(model, value)) : undefined;
  const pick = (model: ModelChoice | null) => {
    setOpen(false);
    onChange(model && { profile_id: model.profile_id, model_id: model.model_id });
  };
  return (
    <div ref={root} className="relative min-w-0 shrink-0">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-label={t("Model")}
        aria-expanded={open}
        title={t("Model")}
        className="flex h-9 max-w-28 items-center gap-1 rounded-full px-2.5 text-[13px] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)] sm:max-w-48"
      >
        <span className="truncate">{(chosen ?? standard)?.model_name ?? t("Model")}</span>
        <ChevronDown size={14} className="shrink-0" />
      </button>
      {open && (
        <div
          role="listbox"
          aria-label={t("Model")}
          className="absolute bottom-full right-0 z-20 mb-2 max-h-80 w-72 max-w-[calc(100vw-3rem)] overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--card)] p-1.5 shadow-lg"
        >
          <button
            type="button"
            role="option"
            aria-selected={!chosen}
            className={ROW}
            onClick={() => pick(null)}
          >
            <span className="min-w-0 flex-1">
              <span className="block truncate">{t("Default")}</span>
              {standard && (
                <span className="block truncate text-xs text-[var(--muted-foreground)]">
                  {standard.model_name}
                </span>
              )}
            </span>
            {!chosen && <Check size={15} className="shrink-0 text-[var(--primary)]" />}
          </button>
          <div className="my-1 border-t border-[var(--border)]" />
          {models.map((model) => {
            const on = sameModel(model, chosen ?? null);
            return (
              <button
                key={`${model.profile_id}:${model.model_id}`}
                type="button"
                role="option"
                aria-selected={on}
                className={ROW}
                onClick={() => pick(model)}
              >
                <span className="min-w-0 flex-1">
                  <span className="block truncate">{model.model_name}</span>
                  <span className="block truncate text-xs text-[var(--muted-foreground)]">
                    {model.provider_label}
                    {model.context_window
                      ? ` · ${t("{{n}} tokens", { n: tokens(model.context_window) })}`
                      : ""}
                  </span>
                </span>
                {on && <Check size={15} className="shrink-0 text-[var(--primary)]" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
