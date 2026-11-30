"use client";

import { useLayoutEffect, useRef, type KeyboardEvent } from "react";
import { ArrowUp, Square } from "lucide-react";
import { useTranslation } from "react-i18next";

const MAX_HEIGHT = 220;

interface ComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  answering: boolean;
  /** The answer waits for the learner: what is sent answers it. */
  replying: boolean;
  stopping: boolean;
  /** Set while nothing can be sent, e.g. offline. */
  disabled: boolean;
}

export function Composer({
  value,
  onChange,
  onSend,
  onStop,
  answering,
  replying,
  stopping,
  disabled,
}: ComposerProps) {
  const { t } = useTranslation();
  const input = useRef<HTMLTextAreaElement>(null);
  const ready = value.trim().length > 0 && (!answering || replying) && !disabled;

  useLayoutEffect(() => {
    const element = input.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, MAX_HEIGHT)}px`;
  }, [value]);

  const onKeyDown = (event: KeyboardEvent) => {
    // Enter also confirms an input method's suggestion (e.g. Vietnamese Telex).
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (ready) onSend();
  };

  return (
    <div className="flex items-end gap-2 rounded-2xl border border-[var(--border)] bg-[var(--card)] py-2 pl-4 pr-2 shadow-sm focus-within:border-[color-mix(in_srgb,var(--ring)_55%,var(--border))]">
      <textarea
        ref={input}
        rows={1}
        autoFocus
        value={value}
        maxLength={replying ? 4000 : 100000}
        aria-label={t("Your question")}
        placeholder={
          replying ? t("Answer in your own words") : t("Ask anything you want to understand")
        }
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
        className="max-h-[220px] min-h-9 flex-1 resize-none bg-transparent py-1.5 text-[15px] leading-6 text-[var(--foreground)] outline-none placeholder:text-[var(--muted-foreground)]"
      />
      {answering && !(replying && value.trim()) ? (
        <button
          type="button"
          onClick={onStop}
          disabled={stopping}
          aria-label={t("Stop answering")}
          title={t("Stop answering")}
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--foreground)] text-[var(--background)] transition-opacity hover:opacity-85 disabled:opacity-40"
        >
          <Square size={13} fill="currentColor" />
        </button>
      ) : (
        <button
          type="button"
          onClick={onSend}
          disabled={!ready}
          aria-label={t("Send")}
          title={t("Send")}
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--primary)] text-[var(--primary-foreground)] transition-opacity hover:opacity-90 disabled:opacity-35"
        >
          <ArrowUp size={17} strokeWidth={2.2} />
        </button>
      )}
    </div>
  );
}
