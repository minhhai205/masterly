"use client";

import { useEffect, useRef, useState } from "react";
import { AlertCircle, Check, ChevronDown } from "lucide-react";
import { useTranslation } from "react-i18next";

import ProviderIcon from "@/components/common/ProviderIcon";
import { listModels, sameModel, type ChatModel, type ModelChoice } from "@/features/chat/models";

const BUTTON =
  "flex h-9 min-w-0 items-center gap-1.5 rounded-full px-2.5 text-[13px] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)]";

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
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const root = useRef<HTMLDivElement>(null);

  // Read again each time it opens: the owner may have changed the list.
  useEffect(() => {
    let cancelled = false;
    listModels()
      .then((list) => {
        if (cancelled) return;
        setModels(list);
        setFailed(false);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [open, attempt]);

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

  if (!models.length) {
    if (!failed) return null;
    return (
      <button type="button" className={BUTTON} onClick={() => setAttempt((value) => value + 1)}>
        <AlertCircle size={15} className="shrink-0" />
        <span className="truncate">{t("Reload models")}</span>
      </button>
    );
  }
  const standard = models.find((model) => model.default);
  const chosen = value ? models.find((model) => sameModel(model, value)) : undefined;
  const current = chosen ?? standard;
  const pick = (model: ModelChoice | null) => {
    setOpen(false);
    onChange(model && { profile_id: model.profile_id, model_id: model.model_id });
  };
  return (
    <div ref={root} className="relative min-w-0">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-label={t("Model")}
        aria-expanded={open}
        title={current?.model ?? t("Model")}
        className={`${BUTTON} max-w-full sm:max-w-64 ${open ? "bg-[var(--accent)] text-[var(--foreground)]" : ""}`}
      >
        <ProviderIcon provider={current?.provider} size={15} />
        <span className="truncate">{current?.model_name ?? t("Model")}</span>
        <ChevronDown
          size={14}
          className={`shrink-0 transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open && (
        <div
          role="listbox"
          aria-label={t("Model")}
          className="absolute bottom-full right-0 z-20 mb-2 max-h-72 w-80 max-w-[calc(100vw-5.5rem)] overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--card)] p-1.5 shadow-lg"
        >
          <Option
            selected={!chosen}
            provider={standard?.provider}
            name={t("Default")}
            detail={standard?.model_name ?? ""}
            title={t("Follows the model your group uses by default")}
            onPick={() => pick(null)}
          />
          {models.map((model) => (
            <Option
              key={`${model.profile_id}:${model.model_id}`}
              selected={sameModel(model, chosen ?? null)}
              provider={model.provider}
              name={model.model_name}
              tag={model.default ? t("Default") : undefined}
              detail={model.provider_label}
              size={model.context_window ? tokens(model.context_window) : undefined}
              title={model.model}
              onPick={() => pick(model)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function Option({
  selected,
  provider,
  name,
  tag,
  detail,
  size,
  title,
  onPick,
}: {
  selected: boolean;
  provider?: string;
  name: string;
  tag?: string;
  detail: string;
  /** The context window, shortened. */
  size?: string;
  title: string;
  onPick: () => void;
}) {
  const { t } = useTranslation();
  return (
    <button
      type="button"
      role="option"
      aria-selected={selected}
      title={title}
      onClick={onPick}
      className={`flex w-full min-w-0 items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition-colors ${
        selected
          ? "bg-[color-mix(in_srgb,var(--primary)_7%,transparent)]"
          : "hover:bg-[var(--accent)]"
      }`}
    >
      <ProviderIcon
        provider={provider}
        size={15}
        className={selected ? "text-[var(--primary)]" : "text-[var(--muted-foreground)]"}
      />
      <span className="min-w-0 truncate font-medium">{name}</span>
      {tag && (
        <span className="shrink-0 rounded-full bg-[var(--muted)] px-1.5 py-px text-[10px] font-medium text-[var(--muted-foreground)]">
          {tag}
        </span>
      )}
      <span className="min-w-0 flex-1 truncate text-xs text-[var(--muted-foreground)]">
        {detail}
      </span>
      {size && (
        <span className="shrink-0 text-xs text-[var(--muted-foreground)]">
          {t("{{n}} tokens", { n: size })}
        </span>
      )}
      {selected && <Check size={14} className="shrink-0 text-[var(--primary)]" />}
    </button>
  );
}
