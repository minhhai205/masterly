"use client";

import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ClipboardEvent,
  type DragEvent,
  type KeyboardEvent,
} from "react";
import { ArrowUp, Database, FileText, ImageIcon, NotebookPen, Paperclip, Square } from "lucide-react";
import { useTranslation } from "react-i18next";

import { ACCEPTED_FILES, attachmentUrl, MAX_ATTACHMENTS } from "@/features/chat/attachments";
import type { ModelChoice } from "@/features/chat/models";
import type { useAttachments } from "@/features/chat/useAttachments";
import { listBases, type KnowledgeBase } from "@/features/knowledge/api";
import { NotePicker } from "@/components/notes/NotePicker";
import { useAttachmentProblem } from "./Attachments";
import { AttachFilesRow, ComposerResources, type ComposerResourceItem } from "./ComposerResources";
import { KnowledgeSelector } from "./KnowledgeSelector";
import { ModelPicker } from "./ModelPicker";
import { SelectedResources, type SelectedResource } from "./SelectedResources";

const MAX_HEIGHT = 220;

interface ComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  attachments: ReturnType<typeof useAttachments>;
  model: ModelChoice | null;
  onModel: (model: ModelChoice | null) => void;
  /** The knowledge bases searched; no `onKnowledge` where none can be (a path's conversation). */
  knowledge?: string[];
  onKnowledge?: (bases: string[]) => void;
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
  attachments,
  model,
  onModel,
  knowledge,
  onKnowledge,
  answering,
  replying,
  stopping,
  disabled,
}: ComposerProps) {
  const { t } = useTranslation();
  const input = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const resourcesTrigger = useRef<HTMLButtonElement>(null);
  const [dragging, setDragging] = useState(false);
  const [resourcesOpen, setResourcesOpen] = useState(false);
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const problem = useAttachmentProblem();
  // An answer to a card is words only.
  const attaching = !replying;
  // Nothing goes without a file the learner can still see in the composer.
  const settled = replying || attachments.items.every((item) => item.state === "ready");
  const ready = value.trim().length > 0 && settled && (!answering || replying) && !disabled;

  const onPaste = (event: ClipboardEvent) => {
    const files = event.clipboardData.files;
    if (!attaching || !files.length) return;
    event.preventDefault();
    attachments.addFiles(files);
  };
  const onDrag = (event: DragEvent) => {
    if (!attaching || !event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    setDragging(event.type !== "dragleave");
  };
  const onDrop = (event: DragEvent) => {
    setDragging(false);
    if (!attaching || !event.dataTransfer.files.length) return;
    event.preventDefault();
    attachments.addFiles(event.dataTransfer.files);
  };

  // Read again each time the panel opens: bases may have been added meanwhile.
  const searchable = Boolean(onKnowledge);
  useEffect(() => {
    if (!searchable) return;
    let cancelled = false;
    listBases()
      .then((list) => {
        if (!cancelled) setBases(list.bases);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [searchable, resourcesOpen]);

  // Bases since deleted drop out.
  const chosenBases = (knowledge ?? []).filter((id) => bases.some((base) => base.id === id));
  const toggleBase = (id: string) =>
    onKnowledge?.(
      chosenBases.includes(id) ? chosenBases.filter((item) => item !== id) : [...chosenBases, id],
    );

  const resourceItems: ComposerResourceItem[] = [];
  if (onKnowledge && bases.length > 0) {
    resourceItems.push({
      key: "knowledge",
      summary: chosenBases.length
        ? t("{{count}} selected", { count: chosenBases.length })
        : undefined,
      label: t("Document libraries"),
      icon: Database,
      count: chosenBases.length,
      node: (
        <KnowledgeSelector knowledgeBases={bases} selected={chosenBases} onToggle={toggleBase} />
      ),
    });
  }

  // A note picked again is taken off: the copy made of it goes.
  const notesAttached = attachments.items.filter((item) => item.noteId);
  resourceItems.push({
    key: "notes",
    summary: notesAttached.length
      ? t("{{count}} selected", { count: notesAttached.length })
      : undefined,
    label: t("Notes"),
    icon: NotebookPen,
    count: notesAttached.length,
    node: (
      <NotePicker
        chosen={(id) => notesAttached.some((item) => item.noteId === id)}
        full={attachments.items.length >= MAX_ATTACHMENTS}
        onToggle={(note, name) => {
          const attached = notesAttached.find((item) => item.noteId === note.id);
          if (attached) attachments.remove(attached.key);
          else attachments.addNote(note.id, name);
        }}
      />
    ),
  });

  const selected: SelectedResource[] = attaching
    ? [
        ...attachments.items.map(
          (item): SelectedResource => ({
            key: `file-${item.key}`,
            icon: item.noteId ? NotebookPen : item.kind === "image" ? ImageIcon : FileText,
            kind: item.noteId ? t("Notes") : t("Attach files"),
            label: item.name,
            thumbnailUrl:
              item.kind === "image" && item.attachment ? attachmentUrl(item.attachment.id) : undefined,
            everyTurn: false,
            busy: item.state === "uploading",
            problem: item.state === "failed" ? problem(item.error) : undefined,
            onRemove: () => attachments.remove(item.key),
          }),
        ),
        ...chosenBases.map(
          (id): SelectedResource => ({
            key: `kb-${id}`,
            icon: Database,
            kind: t("Document libraries"),
            label: bases.find((base) => base.id === id)?.name ?? id,
            everyTurn: true,
            onRemove: () => toggleBase(id),
          }),
        ),
      ]
    : [];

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
    <div
      onDragEnter={onDrag}
      onDragOver={onDrag}
      onDragLeave={onDrag}
      onDrop={onDrop}
      className={`rounded-2xl border bg-[var(--card)] shadow-sm focus-within:border-[color-mix(in_srgb,var(--ring)_55%,var(--border))] ${
        dragging ? "border-dashed border-[var(--ring)]" : "border-[var(--border)]"
      }`}
    >
      <SelectedResources items={selected} />
      {attaching && attachments.full && (
        <p role="alert" className="px-4 pt-2 text-xs text-[var(--destructive)]">
          {t("At most {{n}} attachments for one question.", { n: MAX_ATTACHMENTS })}
        </p>
      )}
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
        onPaste={onPaste}
        className="block max-h-[220px] w-full resize-none bg-transparent px-4 pb-1 pt-3 text-[15px] leading-6 text-[var(--foreground)] outline-none placeholder:truncate placeholder:text-[var(--muted-foreground)]"
      />
      <div className="flex items-center gap-2 px-2 pb-2">
        {attaching && (
          <>
            <ComposerResources
              selectedCount={selected.length}
              items={resourceItems}
              open={resourcesOpen}
              onOpenChange={setResourcesOpen}
              triggerRef={resourcesTrigger}
              materials={(query) => (
                <AttachFilesRow
                  query={query}
                  count={attachments.items.length}
                  icon={Paperclip}
                  onPick={() => {
                    setResourcesOpen(false);
                    picker.current?.click();
                  }}
                />
              )}
            />
            <input
              ref={picker}
              type="file"
              multiple
              hidden
              accept={ACCEPTED_FILES}
              onChange={(event) => {
                if (event.target.files?.length) attachments.addFiles(event.target.files);
                event.target.value = "";
              }}
            />
          </>
        )}
        <div className="flex min-w-0 flex-1 justify-end">
          {!replying && <ModelPicker value={model} onChange={onModel} />}
        </div>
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
    </div>
  );
}
