"use client";

import { useState, type MouseEvent as ReactMouseEvent, type RefObject } from "react";
import {
  ArrowRight,
  Check,
  ChevronDown,
  Globe,
  Highlighter,
  Library,
  Loader2,
  MessageSquareText,
  X,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import type { KnowledgeBase } from "@/features/knowledge/api";
import type { EditAction, EditMode, EditSource, EditStep } from "@/features/notes/ai";
import { useModalDialog } from "@/hooks/useModalDialog";
import Tooltip from "@/shared/ui/Tooltip";

const TOOLS: { name: EditSource; label: string }[] = [
  { name: "knowledge", label: "Knowledge base" },
  { name: "web", label: "Web search" },
];
const MODES: { value: EditMode; label: string }[] = [
  { value: "none", label: "None" },
  { value: "shorten", label: "Shorten" },
  { value: "expand", label: "Expand" },
  { value: "rewrite", label: "Rewrite" },
];
const ACTIONS: { value: EditAction; label: string }[] = [
  { value: "rewrite", label: "Rewrite" },
  { value: "shorten", label: "Shorten" },
  { value: "expand", label: "Expand" },
];

export interface SelectionRequest {
  instruction: string;
  mode: EditMode;
  tools: EditSource[];
  knowledgeBaseId: string | null;
}

/** What a selection edit has done so far: its searches and the reply as it comes. */
export interface EditTrace {
  steps: EditStep[];
  response: string;
}

const menu =
  "absolute left-0 top-full z-20 mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--popover)] p-1 shadow-lg";
const field =
  "flex h-8 w-full items-center justify-between rounded-lg border border-[var(--border)] px-2.5 text-[12.5px] text-[var(--foreground)] transition-colors hover:bg-[var(--muted)]/55";

/** Floats over the selected text: tell the AI what to do with it. */
export function SelectionPopover({
  top,
  left,
  busy,
  trace,
  bases,
  popoverRef,
  onSubmit,
  onDragStart,
  dragging,
}: {
  top: number;
  left: number;
  busy: boolean;
  trace: EditTrace | null;
  bases: KnowledgeBase[];
  popoverRef: RefObject<HTMLDivElement | null>;
  onSubmit: (request: SelectionRequest) => void;
  onDragStart: (event: ReactMouseEvent<HTMLDivElement>) => void;
  dragging: boolean;
}) {
  const { t } = useTranslation();
  const [instruction, setInstruction] = useState("");
  const [mode, setMode] = useState<EditMode>("rewrite");
  const [tools, setTools] = useState<EditSource[]>([]);
  const [baseId, setBaseId] = useState(bases[0]?.id ?? "");
  const [open, setOpen] = useState<"tools" | "mode" | null>(null);

  const submit = () =>
    onSubmit({
      instruction: instruction.trim(),
      mode,
      tools,
      knowledgeBaseId: tools.includes("knowledge") ? baseId || null : null,
    });

  const toolsLabel =
    tools.length === 0
      ? t("Tools")
      : tools.length === 1
        ? t(TOOLS.find((tool) => tool.name === tools[0])?.label ?? "Tools")
        : t("{{count}} tools", { count: tools.length });

  return (
    <div
      ref={popoverRef}
      onMouseDown={onDragStart}
      className={`fixed z-50 rounded-2xl border border-[var(--border)] bg-[var(--popover)] p-2.5 shadow-lg ${
        dragging ? "cursor-grabbing" : "cursor-grab"
      }`}
      style={{ top, left, width: 360 }}
    >
      <div className="mb-2 flex justify-center" aria-hidden="true">
        <div className="h-1 w-10 rounded-full bg-[var(--border)]/80" />
      </div>
      <div className="relative">
        <input
          value={instruction}
          onChange={(event) => setInstruction(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              if (!busy) submit();
            }
          }}
          placeholder={t("Tell the AI what to do with the selection...")}
          aria-label={t("Tell the AI what to do with the selection...")}
          className="h-10 w-full cursor-text rounded-xl bg-transparent pl-3 pr-10 text-[13px] text-[var(--foreground)] outline-none placeholder:text-[var(--muted-foreground)]"
        />
        <span className="absolute right-1.5 top-1.5">
          <Tooltip label={t("Edit with AI")}>
            <button
              type="button"
              onClick={submit}
              disabled={busy}
              aria-label={t("Edit with AI")}
              className="inline-flex h-7 w-7 items-center justify-center rounded-[10px] bg-[var(--primary)] text-[var(--primary-foreground)] transition hover:bg-[var(--primary)]/90 active:scale-95 disabled:opacity-25"
            >
              {busy ? <Loader2 size={13} className="animate-spin" /> : <ArrowRight size={13} />}
            </button>
          </Tooltip>
        </span>
      </div>
      <div className="mt-2 grid grid-cols-2 gap-2">
        <div className="relative">
          <button type="button" onClick={() => setOpen(open === "tools" ? null : "tools")} className={field}>
            <span className="truncate">{toolsLabel}</span>
            <ChevronDown size={13} className={`shrink-0 transition-transform ${open === "tools" ? "rotate-180" : ""}`} />
          </button>
          {open === "tools" && (
            <div className={menu}>
              {TOOLS.map((tool) => (
                <button
                  key={tool.name}
                  type="button"
                  onClick={() =>
                    setTools((current) =>
                      current.includes(tool.name)
                        ? current.filter((name) => name !== tool.name)
                        : [...current, tool.name],
                    )
                  }
                  className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-[12.5px] text-[var(--foreground)] transition-colors hover:bg-[var(--muted)]/45"
                >
                  <span>{t(tool.label)}</span>
                  {tools.includes(tool.name) ? <Check size={12} /> : <span className="w-3" />}
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="relative">
          <button type="button" onClick={() => setOpen(open === "mode" ? null : "mode")} className={field}>
            <span>{t(MODES.find((item) => item.value === mode)?.label ?? "Mode")}</span>
            <ChevronDown size={13} className={`shrink-0 transition-transform ${open === "mode" ? "rotate-180" : ""}`} />
          </button>
          {open === "mode" && (
            <div className={menu}>
              {MODES.map((item) => (
                <button
                  key={item.value}
                  type="button"
                  onClick={() => {
                    setMode(item.value);
                    setOpen(null);
                  }}
                  className="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-[12px] text-[var(--foreground)] transition-colors hover:bg-[var(--muted)]"
                >
                  <span>{t(item.label)}</span>
                  {mode === item.value ? <Check size={12} /> : <span className="w-3" />}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
      {tools.includes("knowledge") && (
        <select
          value={baseId}
          onChange={(event) => setBaseId(event.target.value)}
          aria-label={t("Knowledge base")}
          className="mt-2 h-8 w-full rounded-lg border border-[var(--border)] bg-transparent px-2.5 text-[12.5px] text-[var(--foreground)] outline-none focus:border-[var(--primary)]/35"
        >
          <option value="">{t("Choose a knowledge base...")}</option>
          {bases.map((base) => (
            <option key={base.id} value={base.id}>
              {base.name}
            </option>
          ))}
        </select>
      )}
      {(busy || trace) && <TraceView busy={busy} trace={trace} />}
    </div>
  );
}

function TraceView({ busy, trace }: { busy: boolean; trace: EditTrace | null }) {
  const { t } = useTranslation();
  const rows: { key: string; icon: typeof Globe; title: string; detail: string; done: boolean }[] = [];
  for (const step of trace?.steps ?? []) {
    if (step.type === "tool_call") {
      rows.push({
        key: `${rows.length}`,
        icon: step.tool === "web" ? Globe : Library,
        title: t(step.tool === "web" ? "Web search" : "Knowledge base"),
        detail: step.query,
        done: false,
      });
    } else if (step.type === "tool_result") {
      const last = rows[rows.length - 1];
      if (last) {
        last.done = true;
        last.detail = step.content ? `${last.detail}\n\n${step.content}` : `${last.detail}\n\n${t("Nothing found.")}`;
      }
    }
  }
  return (
    <div className="mt-2 max-h-56 cursor-auto space-y-1.5 overflow-y-auto rounded-xl border border-[var(--border)]/70 bg-[var(--muted)]/20 px-3 py-2 text-[12px]">
      {rows.map((row) => (
        <details key={row.key} className="group">
          <summary className="flex cursor-pointer list-none items-center gap-1.5 text-[var(--foreground)]">
            {row.done ? (
              <row.icon size={12} className="shrink-0 text-[var(--muted-foreground)]" />
            ) : (
              <Loader2 size={12} className="shrink-0 animate-spin text-[var(--muted-foreground)]" />
            )}
            <span className="font-medium">{row.title}</span>
            <span className="min-w-0 truncate text-[var(--muted-foreground)]">{row.detail.split("\n")[0]}</span>
          </summary>
          <p className="mt-1 whitespace-pre-wrap pl-4 text-[11.5px] text-[var(--muted-foreground)]">{row.detail}</p>
        </details>
      ))}
      {trace?.response ? (
        <div className="flex items-start gap-1.5">
          <MessageSquareText size={12} className="mt-0.5 shrink-0 text-[var(--muted-foreground)]" />
          <p className="min-w-0 whitespace-pre-wrap text-[var(--foreground)]">{trace.response}</p>
        </div>
      ) : busy ? (
        <div className="flex items-center gap-1.5 text-[var(--muted-foreground)]">
          <Loader2 size={12} className="animate-spin" />
          {t("Preparing the edit...")}
        </div>
      ) : null}
    </div>
  );
}

/** Edit the whole note with one instruction, or mark its key ideas. */
export function WholeNoteDialog({
  bases,
  busy,
  marking,
  returnFocusRef,
  onApply,
  onMark,
  onClose,
}: {
  bases: KnowledgeBase[];
  busy: boolean;
  marking: boolean;
  returnFocusRef: RefObject<HTMLElement | null>;
  onApply: (request: {
    action: EditAction;
    instruction: string;
    source: EditSource | null;
    knowledgeBaseId: string | null;
  }) => void;
  onMark: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const dialogRef = useModalDialog(onClose, busy || marking, returnFocusRef);
  const [action, setAction] = useState<EditAction>("rewrite");
  const [instruction, setInstruction] = useState("");
  const [source, setSource] = useState<"none" | EditSource>("none");
  const [baseId, setBaseId] = useState(bases[0]?.id ?? "");
  const label = "mb-1 block text-[10px] font-medium uppercase tracking-wider text-[var(--muted-foreground)]";
  const select =
    "w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-2 py-1.5 text-[12px] text-[var(--foreground)] outline-none focus:border-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-40";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--overlay)] p-4 backdrop-blur-sm"
      onClick={(event) => {
        if (event.target === event.currentTarget && !busy && !marking) onClose();
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="whole-note-title"
        className="w-full max-w-md rounded-2xl border border-[var(--border)] bg-[var(--card)] shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-3">
          <h2 id="whole-note-title" className="text-sm font-semibold">
            {t("Edit the whole note with AI")}
          </h2>
          <button
            type="button"
            onClick={onClose}
            disabled={busy || marking}
            aria-label={t("Close")}
            className="rounded p-1 text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-40"
          >
            <X size={15} />
          </button>
        </div>
        <div className="space-y-3 px-4 py-4">
          <div className="flex gap-1.5">
            {ACTIONS.map((item) => (
              <button
                key={item.value}
                type="button"
                onClick={() => setAction(item.value)}
                aria-pressed={action === item.value}
                className={`rounded-lg px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                  action === item.value
                    ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
                    : "border border-[var(--border)] hover:bg-[var(--muted)]/55"
                }`}
              >
                {t(item.label)}
              </button>
            ))}
          </div>
          <textarea
            value={instruction}
            onChange={(event) => setInstruction(event.target.value)}
            rows={4}
            aria-label={t("Describe how you want the note edited...")}
            placeholder={t("Describe how you want the note edited...")}
            className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm outline-none focus:border-[var(--primary)]"
          />
          <div className="grid grid-cols-2 gap-3">
            <label>
              <span className={label}>{t("Source")}</span>
              <select value={source} onChange={(event) => setSource(event.target.value as "none" | EditSource)} className={select}>
                <option value="none">{t("None")}</option>
                <option value="knowledge">{t("Knowledge base")}</option>
                <option value="web">{t("Web search")}</option>
              </select>
            </label>
            <label>
              <span className={label}>{t("Knowledge base")}</span>
              <select
                value={baseId}
                onChange={(event) => setBaseId(event.target.value)}
                disabled={source !== "knowledge"}
                className={select}
              >
                <option value="">{t("Choose...")}</option>
                {bases.map((base) => (
                  <option key={base.id} value={base.id}>
                    {base.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
        <div className="flex justify-end gap-2 border-t border-[var(--border)] px-4 py-3">
          <button
            type="button"
            onClick={onMark}
            disabled={busy || marking}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 text-[12.5px] font-medium transition-colors hover:bg-[var(--muted)]/55 disabled:opacity-50"
          >
            {marking ? <Loader2 size={13} className="animate-spin" /> : <Highlighter size={13} />}
            {t("Mark key ideas")}
          </button>
          <button
            type="button"
            onClick={() =>
              onApply({
                action,
                instruction: instruction.trim(),
                source: source === "none" ? null : source,
                knowledgeBaseId: source === "knowledge" ? baseId || null : null,
              })
            }
            disabled={busy || marking}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-[12.5px] font-medium text-[var(--primary-foreground)] transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {busy ? <Loader2 size={13} className="animate-spin" /> : <ArrowRight size={13} />}
            {t("Apply")}
          </button>
        </div>
      </div>
    </div>
  );
}
