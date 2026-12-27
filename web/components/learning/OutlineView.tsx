"use client";

import { useState, type DragEvent, type ReactNode } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Check,
  ChevronRight,
  Combine,
  CornerLeftUp,
  GripVertical,
  Pencil,
  Scissors,
  X,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  studyRoute,
  type ArrangedPart,
  type ConceptProgress,
  type PathConcept,
  type PathPart,
  type StudyProgress,
} from "@/features/learning/api";
import Tooltip from "@/shared/ui/Tooltip";

import { ConceptDetail } from "./ConceptDetail";
import { ConceptStudy } from "./ConceptStudy";
import {
  arranged,
  conceptNotes,
  joinPart,
  leaveOut,
  moveConcept,
  splitPart,
  stepConcept,
  stepPart,
  type ConceptNotes,
} from "./outline";
import { doneOf, StatusIcon, useStatusLabel } from "./progress";

function Action({
  label,
  onClick,
  disabled,
  children,
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  children: ReactNode;
}) {
  return (
    <Tooltip label={label}>
      <button
        type="button"
        onClick={onClick}
        disabled={disabled}
        aria-label={label}
        className="rounded-md p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)] disabled:pointer-events-none disabled:opacity-30"
      >
        {children}
      </button>
    </Tooltip>
  );
}

/**
 * The outline: its parts, each with its concepts in learning order. With
 * *onArrange* the learner can move, split, join, rename and leave out; every
 * change is given whole, to be saved at once. With *study*, of an approved path,
 * each concept shows where the learner stands on it.
 */
export function OutlineView({
  parts,
  onArrange,
  saving = false,
  study,
}: {
  parts: PathPart[];
  study?: { pathId: string; progress: StudyProgress };
  onArrange?: (parts: ArrangedPart[]) => void;
  saving?: boolean;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [editing, setEditing] = useState<string | null>(null);
  const [dragged, setDragged] = useState<string | null>(null);
  /** Where the dragged concept would land: before a concept, or at the end of a part. */
  const [target, setTarget] = useState<string | null>(null);
  const notes = conceptNotes(parts);
  const now = arranged(parts);
  const change = (next: ArrangedPart[]) => {
    if (!saving) onArrange?.(next);
  };

  const toggle = (id: string) =>
    setOpen((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const dropZone = (key: string, part: number, place: number) =>
    onArrange
      ? {
          onDragOver: (event: DragEvent) => {
            if (!dragged) return;
            event.preventDefault();
            event.stopPropagation();
            setTarget(key);
          },
          onDrop: (event: DragEvent) => {
            if (!dragged) return;
            event.preventDefault();
            event.stopPropagation();
            if (dragged !== key) change(moveConcept(now, dragged, part, place));
            setDragged(null);
            setTarget(null);
          },
        }
      : {};

  const starts = parts.map((_, index) =>
    parts.slice(0, index).reduce((count, part) => count + part.concepts.length, 0),
  );
  const total = parts.reduce((count, part) => count + part.concepts.length, 0);

  return (
    <ol className="space-y-4" aria-busy={saving}>
      {parts.map((part, index) => (
        <li
          key={part.id}
          {...dropZone(part.id, index, part.concepts.length)}
          className={`rounded-xl border bg-[var(--card)] ${
            target === part.id ? "border-[var(--primary)]" : "border-[var(--border)]"
          }`}
        >
          <div className="flex items-start gap-3 border-b border-[var(--border)] px-4 py-3">
            <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[var(--muted)] text-[11px] font-semibold tabular-nums">
              {index + 1}
            </span>
            {editing === part.id ? (
              <PartFields
                part={part}
                onCancel={() => setEditing(null)}
                onSave={(name, objective) => {
                  setEditing(null);
                  change(now.map((item, at) => (at === index ? { ...item, name, objective } : item)));
                }}
              />
            ) : (
              <>
                <div className="min-w-0 flex-1">
                  <h3 className="text-[14px] font-semibold leading-6">{part.name}</h3>
                  {part.objective && (
                    <p className="text-[12.5px] leading-5 text-[var(--muted-foreground)]">{part.objective}</p>
                  )}
                </div>
                {study && <PartStudy part={part} {...study} />}
                {onArrange && (
                  <div className="flex shrink-0 items-center">
                    <Action label={t("Rename part")} onClick={() => setEditing(part.id)} disabled={saving}>
                      <Pencil size={13} />
                    </Action>
                    <Action
                      label={t("Move part up")}
                      onClick={() => change(stepPart(now, index, -1))}
                      disabled={saving || index === 0}
                    >
                      <ArrowUp size={13} />
                    </Action>
                    <Action
                      label={t("Move part down")}
                      onClick={() => change(stepPart(now, index, 1))}
                      disabled={saving || index === parts.length - 1}
                    >
                      <ArrowDown size={13} />
                    </Action>
                    <Action
                      label={t("Join with the part above")}
                      onClick={() => change(joinPart(now, index))}
                      disabled={saving || index === 0}
                    >
                      <Combine size={13} />
                    </Action>
                    <Action
                      label={t("Leave this part out")}
                      onClick={() => change(leaveOut(now, now[index].concepts))}
                      disabled={saving}
                    >
                      <X size={13} />
                    </Action>
                  </div>
                )}
              </>
            )}
          </div>
          <ol className="divide-y divide-[var(--border)]">
            {part.concepts.map((concept, place) => {
              const number = starts[index] + place + 1;
              return (
                <li
                  key={concept.id}
                  draggable={Boolean(onArrange) && !saving}
                  onDragStart={(event) => {
                    event.dataTransfer.effectAllowed = "move";
                    event.dataTransfer.setData("text/plain", concept.name);
                    setDragged(concept.id);
                  }}
                  onDragEnd={() => {
                    setDragged(null);
                    setTarget(null);
                  }}
                  {...dropZone(concept.id, index, place)}
                  className={`group/row relative ${dragged === concept.id ? "opacity-40" : ""} ${
                    target === concept.id && dragged !== concept.id
                      ? "before:absolute before:inset-x-0 before:-top-px before:h-0.5 before:bg-[var(--primary)]"
                      : ""
                  }`}
                >
                  <ConceptRow
                    concept={concept}
                    number={number}
                    notes={notes.get(concept.id)}
                    study={
                      study && {
                        pathId: study.pathId,
                        progress: study.progress.concepts[concept.id],
                      }
                    }
                    open={open.has(concept.id)}
                    onToggle={() => toggle(concept.id)}
                    onBringUp={
                      onArrange && ((id) => change(moveConcept(now, id, index, place)))
                    }
                    actions={
                      onArrange && (
                        <>
                          <Action
                            label={t("Move up")}
                            onClick={() => change(stepConcept(now, concept.id, -1))}
                            disabled={saving || number === 1}
                          >
                            <ArrowUp size={13} />
                          </Action>
                          <Action
                            label={t("Move down")}
                            onClick={() => change(stepConcept(now, concept.id, 1))}
                            disabled={saving || number === total}
                          >
                            <ArrowDown size={13} />
                          </Action>
                          <Action
                            label={t("Start a new part here")}
                            onClick={() => change(splitPart(now, concept.id, concept.name))}
                            disabled={saving || place === 0}
                          >
                            <Scissors size={13} />
                          </Action>
                          <Action
                            label={t("Leave out")}
                            onClick={() => change(leaveOut(now, [concept.id]))}
                            disabled={saving}
                          >
                            <X size={13} />
                          </Action>
                        </>
                      )
                    }
                  />
                </li>
              );
            })}
          </ol>
        </li>
      ))}
    </ol>
  );
}

function PartFields({
  part,
  onSave,
  onCancel,
}: {
  part: PathPart;
  onSave: (name: string, objective: string) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState(part.name);
  const [objective, setObjective] = useState(part.objective);
  const save = () => {
    if (name.trim()) onSave(name.trim(), objective.trim());
  };
  const field =
    "w-full rounded-lg border border-[var(--input)] bg-[var(--background)] px-2.5 py-1.5 outline-none focus:border-[var(--ring)]";
  return (
    <div
      className="min-w-0 flex-1 space-y-2"
      onKeyDown={(event) => {
        if (event.key === "Enter" && !event.nativeEvent.isComposing) {
          event.preventDefault();
          save();
        }
        if (event.key === "Escape") onCancel();
      }}
    >
      <input
        autoFocus
        value={name}
        maxLength={200}
        onChange={(event) => setName(event.target.value)}
        aria-label={t("Name of the part")}
        className={`${field} text-[14px] font-semibold`}
      />
      <textarea
        value={objective}
        maxLength={500}
        rows={2}
        onChange={(event) => setObjective(event.target.value)}
        aria-label={t("What you can do after it")}
        placeholder={t("What you can do after it")}
        className={`${field} resize-none text-[12.5px] leading-5`}
      />
      <div className="flex gap-2">
        <button
          type="button"
          onClick={save}
          disabled={!name.trim()}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 text-xs font-medium text-[var(--primary-foreground)] disabled:opacity-40"
        >
          <Check size={13} />
          {t("Save")}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="h-8 rounded-lg px-3 text-xs text-[var(--muted-foreground)] hover:bg-[var(--accent)]"
        >
          {t("Cancel")}
        </button>
      </div>
    </div>
  );
}

/** How much of a part is done, and the way into it. */
function PartStudy({
  part,
  pathId,
  progress,
}: {
  part: PathPart;
  pathId: string;
  progress: StudyProgress;
}) {
  const { t } = useTranslation();
  const status = progress.parts[part.id];
  const passed = part.concepts.some((concept) =>
    ["passed", "mastered"].includes(progress.concepts[concept.id]?.status ?? ""),
  );
  const over = status === "passed" || status === "known";
  return (
    <div className="flex shrink-0 flex-col items-end gap-0.5 text-[12px] leading-5">
      <span className="tabular-nums text-[var(--muted-foreground)]">
        {status === "later" ? `${t("Left for later")} · ` : ""}
        {doneOf(progress, part.concepts)}/{part.concepts.length}
      </span>
      {(!over || passed) && progress.current_part !== part.id && (
        <Link
          href={studyRoute(pathId, { action: over ? "review" : "learn", part: part.id })}
          prefetch={false}
          className="font-medium text-[var(--primary)] hover:underline"
        >
          {over ? t("Review this part") : t("Learn this part")}
        </Link>
      )}
    </div>
  );
}

function ConceptRow({
  concept,
  number,
  notes,
  study,
  open,
  onToggle,
  onBringUp,
  actions,
}: {
  concept: PathConcept;
  number: number;
  notes?: ConceptNotes;
  study?: { pathId: string; progress?: ConceptProgress };
  open: boolean;
  onToggle: () => void;
  /** Put a concept this one needs right before it. */
  onBringUp?: (id: string) => void;
  actions?: ReactNode;
}) {
  const { t } = useTranslation();
  const statusLabel = useStatusLabel();
  const progress = study?.progress;
  return (
    <div className="px-4 py-2.5">
      <div className="flex items-start gap-2">
        {actions && (
          <GripVertical
            size={14}
            aria-hidden="true"
            className="mt-[5px] hidden shrink-0 cursor-grab text-[var(--muted-foreground)]/50 sm:block"
          />
        )}
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={open}
          className="flex min-w-0 flex-1 items-start gap-2 text-left"
        >
          <span className="mt-0.5 w-5 shrink-0 text-right text-[11px] leading-5 tabular-nums text-[var(--muted-foreground)]">
            {number}
          </span>
          <ChevronRight
            size={13}
            className={`mt-[5px] shrink-0 text-[var(--muted-foreground)] transition-transform ${open ? "rotate-90" : ""}`}
          />
          <span className="min-w-0 flex-1 text-[13.5px] leading-6">{concept.name}</span>
          {progress && (
            <span className="mt-0.5 flex h-5 shrink-0 items-center gap-1.5 text-[11.5px] leading-5 text-[var(--muted-foreground)]">
              {progress.due ? t("Review today") : progress.status !== "new" ? statusLabel(progress.status) : ""}
              <StatusIcon status={progress.status} />
            </span>
          )}
        </button>
        {actions && (
          <div className="flex shrink-0 items-center transition-opacity md:opacity-0 md:group-hover/row:opacity-100 md:focus-within:opacity-100">
            {actions}
          </div>
        )}
      </div>
      <div className={actions ? "pl-[48px] sm:pl-[70px]" : "pl-[48px]"}>
        {notes?.first.map((item) => (
          <p key={item.name} className="flex items-start gap-1.5 text-[12px] leading-5 text-[var(--muted-foreground)]">
            <CornerLeftUp size={12} className="mt-1 shrink-0" />
            <span>
              {item.reason
                ? t("Comes first because {{name}} needs it: {{reason}}", item)
                : t("Comes first because {{name}} needs it", { name: item.name })}
            </span>
          </p>
        ))}
        {notes?.late.map((item) => (
          <p key={item.id} className="flex items-start gap-1.5 text-[12px] leading-5 text-amber-700 dark:text-amber-300">
            <AlertTriangle size={12} className="mt-1 shrink-0" />
            <span>
              {t("Needs {{name}} first, which comes later.", { name: item.name })}{" "}
              {onBringUp && (
                <button
                  type="button"
                  onClick={() => onBringUp(item.id)}
                  className="font-medium underline underline-offset-2"
                >
                  {t("Move it here")}
                </button>
              )}
            </span>
          </p>
        ))}
        {open && (
          <div className="mt-2 mb-1.5 rounded-lg bg-[var(--muted)]/50 p-3">
            {study && progress && (
              <ConceptStudy pathId={study.pathId} conceptId={concept.id} progress={progress} />
            )}
            <ConceptDetail ideas={concept.ideas} sources={concept.sources} requires={concept.requires} />
          </div>
        )}
      </div>
    </div>
  );
}
