"use client";

import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";
import { ArrowLeft, ChevronRight, Layers, Search, X, type LucideIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useLingerExpand } from "@/hooks/useLingerExpand";
import { useOutsideClick } from "@/hooks/use-outside-click";

/** A kind of resource that opens its own picker inside the panel. */
export interface ComposerResourceItem {
  key: string;
  label: string;
  icon: LucideIcon;
  count: number;
  summary?: string;
  node: ReactNode;
  onClear?: () => void;
  resetLabel?: string;
}

/**
 * What a question can draw on, behind one button: materials to attach, and
 * the kinds of resource with a picker of their own (knowledge bases).
 */
export function ComposerResources({
  items,
  open,
  onOpenChange,
  triggerRef,
  materials,
  selectedCount = 0,
}: {
  selectedCount?: number;
  items: ComposerResourceItem[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  triggerRef: RefObject<HTMLButtonElement | null>;
  materials: (query: string) => ReactNode;
}) {
  const { t } = useTranslation();
  const id = useId();
  const { expanded, triggerProps } = useLingerExpand(open);
  const rootRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const backRef = useRef<HTMLButtonElement>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [position, setPosition] = useState<{
    left: number;
    top: number;
    width: number;
    maxHeight: number;
  } | null>(null);
  const current = items.find((item) => item.key === selectedKey);
  const configured = selectedCount > 0 || items.some((item) => item.count > 0);
  const close = () => {
    onOpenChange(false);
    setSelectedKey(null);
    setQuery("");
  };
  useOutsideClick(rootRef, open, close);
  useLayoutEffect(() => {
    if (!open) return;
    let anchor: { left: number; top: number } | null = null;
    const place = () => {
      const rect = triggerRef.current?.getBoundingClientRect();
      const panel = panelRef.current;
      if (!rect || !panel) return;
      const mobile = window.innerWidth < 768;
      const width = mobile ? window.innerWidth - 24 : 336;
      const left = mobile ? 12 : Math.max(12, Math.min(rect.left, window.innerWidth - width - 12));
      panel.style.width = `${width}px`;
      const height = Math.min(42 + (bodyRef.current?.scrollHeight ?? 0), window.innerHeight - 24);
      const top = Math.max(
        12,
        Math.min(
          mobile ? window.innerHeight - height - 12 : rect.top - height - 8,
          window.innerHeight - height - 12,
        ),
      );
      anchor = { left: rect.left, top: rect.top };
      setPosition({ left, top, width, maxHeight: window.innerHeight - top - 12 });
    };
    // Measured before paint. The anchor holds while navigating or filtering,
    // so a change of content height does not move the header under the pointer.
    place();
    const followScroll = () => {
      const rect = triggerRef.current?.getBoundingClientRect();
      if (rect && anchor && (rect.left !== anchor.left || rect.top !== anchor.top)) place();
    };
    window.addEventListener("resize", place);
    window.addEventListener("scroll", followScroll, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", followScroll, true);
    };
  }, [open, triggerRef]);
  const currentKey = current?.key;
  const positioned = position !== null;
  useEffect(() => {
    if (!open || !positioned) return;
    if (bodyRef.current) bodyRef.current.scrollTop = 0;
    if (currentKey) backRef.current?.focus({ preventScroll: true });
    else searchRef.current?.focus({ preventScroll: true });
  }, [open, currentKey, positioned]);

  const back = () => setSelectedKey(null);
  const wanted = query.toLowerCase().trim();
  const rows = items.filter((item) =>
    `${item.label} ${item.summary || ""}`.toLowerCase().includes(wanted),
  );

  return (
    <div ref={rootRef} className="relative shrink-0">
      <button
        ref={triggerRef}
        {...triggerProps}
        aria-label={t("Resources")}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => (open ? close() : onOpenChange(true))}
        className={`inline-flex h-8 items-center rounded-lg px-2 text-[14px] font-medium transition-colors hover:bg-[var(--muted)] ${configured ? "text-[var(--primary)]" : "text-[var(--muted-foreground)]"}`}
      >
        <span className="relative shrink-0">
          <Layers size={16} strokeWidth={1.7} />
          {configured && (
            <span
              className="absolute -right-1 -top-0.5 h-1.5 w-1.5 rounded-full bg-[var(--primary)]"
              aria-label={t("Configured")}
            />
          )}
        </span>
        <span
          aria-hidden="true"
          className={`inline-flex min-w-0 overflow-hidden whitespace-nowrap transition-[max-width,margin-left,opacity] duration-300 ease-out ${
            expanded ? "ml-1.5 max-w-[180px] opacity-100" : "ml-0 max-w-0 opacity-0"
          }`}
        >
          <span className="inline-flex shrink-0 items-center gap-1">
            <span>{t("Resources")}</span>
            <ChevronRight
              size={13}
              className={`shrink-0 transition-transform duration-200 ${open ? "rotate-90" : ""}`}
            />
          </span>
        </span>
      </button>
      {open && (
        <>
          <div
            className="animate-overlay-in fixed inset-0 z-[59] bg-black/20 md:hidden"
            onClick={close}
            aria-hidden="true"
          />
          <div
            ref={panelRef}
            id={id}
            role="dialog"
            aria-label={t("Resources")}
            style={{ ...position, visibility: position ? "visible" : "hidden" }}
            className="animate-overlay-in fixed left-3 top-3 z-[60] flex w-[calc(100vw-24px)] max-h-[calc(100dvh-24px)] flex-col overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--popover)] shadow-[0_8px_40px_rgba(0,0,0,0.14)] md:w-[336px]"
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                event.preventDefault();
                event.stopPropagation();
                if (current) back();
                else {
                  close();
                  triggerRef.current?.focus();
                }
              }
              if (event.key === "Tab") {
                const focusable = Array.from(
                  event.currentTarget.querySelectorAll<HTMLElement>("*"),
                ).filter(
                  (element) =>
                    element.tabIndex >= 0 && !element.matches(":disabled") && !element.hidden,
                );
                const first = focusable[0];
                const last = focusable[focusable.length - 1];
                if (event.shiftKey && document.activeElement === first) {
                  event.preventDefault();
                  last?.focus();
                } else if (!event.shiftKey && document.activeElement === last) {
                  event.preventDefault();
                  first?.focus();
                }
              }
            }}
          >
            <div className="flex h-10 shrink-0 items-center gap-2 border-b border-[var(--border)] px-2">
              {current && (
                <button
                  ref={backRef}
                  type="button"
                  onClick={back}
                  aria-label={t("Back")}
                  className="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-[var(--muted)]"
                >
                  <ArrowLeft size={16} />
                </button>
              )}
              <span className="flex-1 px-2 text-[14px] font-medium">
                {current?.label || t("Resources")}
              </span>
              <button
                type="button"
                onClick={() => {
                  close();
                  triggerRef.current?.focus();
                }}
                aria-label={t("Close")}
                className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
              >
                <X size={16} />
              </button>
            </div>
            <div ref={bodyRef} className="min-h-0 overflow-y-auto overscroll-contain">
              {current ? (
                <div key={current.key}>
                  {current.onClear && (
                    <div className="flex items-center justify-between gap-2 bg-[var(--muted)]/30 px-3 py-2 text-xs text-[var(--muted-foreground)]">
                      <span>{current.summary}</span>
                      <button
                        type="button"
                        onClick={current.onClear}
                        className="rounded-md px-2 py-1 hover:bg-[var(--muted)]"
                      >
                        {current.resetLabel || t("Reset")}
                      </button>
                    </div>
                  )}
                  {current.node}
                </div>
              ) : (
                <>
                  <div className="flex items-center gap-2 px-3 py-2">
                    <Search size={15} className="text-[var(--muted-foreground)]" />
                    <input
                      ref={searchRef}
                      value={query}
                      onChange={(event) => setQuery(event.target.value)}
                      aria-label={t("Search resource types")}
                      placeholder={t("Search resource types")}
                      className="min-w-0 flex-1 bg-transparent text-[13px] outline-none"
                    />
                  </div>
                  <section className="border-t border-[var(--border)]/60 py-1">
                    <h3 className="px-4 py-1 text-[11px] font-medium text-[var(--muted-foreground)]">
                      {t("Reference materials")}
                    </h3>
                    {materials(query)}
                    {rows.map((item) => (
                      <button
                        key={item.key}
                        type="button"
                        onClick={() => setSelectedKey(item.key)}
                        aria-pressed={item.count > 0}
                        className={`flex min-h-9 w-full items-center gap-2 px-3 py-1.5 text-left transition-colors active:scale-[0.99] ${item.count > 0 ? "bg-[var(--primary)]/[0.07] text-[var(--primary)]" : "hover:bg-[var(--muted)]/60"}`}
                      >
                        <item.icon
                          size={15}
                          strokeWidth={1.7}
                          className="shrink-0 text-[var(--muted-foreground)]"
                        />
                        <span className="flex-1 text-[13px]">{item.label}</span>
                        {(item.summary || item.count > 0) && (
                          <span
                            className={`max-w-[120px] truncate rounded-md px-1.5 py-0.5 text-[11px] ${item.count > 0 ? "bg-[var(--primary)]/10 font-medium text-[var(--primary)]" : "text-[var(--muted-foreground)]"}`}
                          >
                            {item.summary || `${item.count}`}
                          </span>
                        )}
                        <ChevronRight size={14} className="text-[var(--muted-foreground)]" />
                      </button>
                    ))}
                  </section>
                </>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

/**
 * The materials row of the panel: attaching files is an action of its own,
 * not a picker, so it has no chevron.
 */
export function AttachFilesRow({
  query,
  count,
  icon: Icon,
  onPick,
}: {
  query: string;
  count: number;
  icon: LucideIcon;
  onPick: () => void;
}) {
  const { t } = useTranslation();
  if (!t("Attach files").toLowerCase().includes(query.trim().toLowerCase())) return null;
  return (
    <div className="w-full py-1">
      <div className="grid grid-cols-2">
        <button
          type="button"
          onClick={onPick}
          className={`col-span-2 flex w-full items-center gap-2.5 px-3 py-2 text-left text-[12px] transition-[background-color,transform] active:scale-[0.98] active:bg-[var(--muted)]/70 ${
            count > 0 ? "bg-[var(--primary)]/[0.07]" : "hover:bg-[var(--muted)]/40"
          }`}
        >
          <Icon
            size={15}
            strokeWidth={1.7}
            className={`shrink-0 ${count > 0 ? "text-[var(--primary)]" : "text-[var(--muted-foreground)]"}`}
          />
          <span className="min-w-0 flex-1">
            <span className="block truncate font-medium text-[var(--foreground)]">
              {t("Attach files")}
            </span>
          </span>
          {count > 0 && (
            <span className="shrink-0 rounded-full bg-[var(--primary)]/10 px-1.5 py-px text-[9px] font-semibold text-[var(--primary)]">
              {count}
            </span>
          )}
        </button>
      </div>
    </div>
  );
}
