"use client";

import { useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Check,
  Loader2,
  PencilRuler,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import Modal from "@/components/common/Modal";
import {
  editOutline,
  OutlineRefused,
  type KnowledgeType,
  type LearningPath,
} from "@/features/learning/api";
import {
  draftFromMap,
  draftIssues,
  draftKey,
  draftPayload,
  MAX_MODULES,
  MAX_POINTS,
  move,
  type DraftModule,
  type DraftPoint,
} from "@/features/learning/outline-draft";

const TYPES: { value: KnowledgeType; label: string }[] = [
  { value: "concept", label: "Concept" },
  { value: "memory", label: "Memory" },
  { value: "procedure", label: "Procedure" },
  { value: "design", label: "Design" },
];

const FIELD =
  "min-w-0 rounded-lg border border-transparent bg-transparent px-2 outline-none hover:border-[var(--border)] focus:border-[var(--ring)] aria-[invalid=true]:border-[var(--destructive)]/50";

/**
 * The outline edited by hand: modules and their points added, removed,
 * renamed, retyped and reordered, saved as a whole. The tutor's conversation
 * stays the main way to change it; this is for the change one can simply make.
 */
export function EditOutlineDialog({
  path,
  onClose,
  onSaved,
  onStale,
}: {
  path: LearningPath;
  onClose: () => void;
  onSaved: (path: LearningPath) => void;
  /** The path changed meanwhile: the page loads it again for the next edit. */
  onStale: () => void;
}) {
  const { t } = useTranslation();
  const [modules, setModules] = useState<DraftModule[]>(() => draftFromMap(path.map));
  // What the draft was read from: saving it over a newer outline would undo that one.
  const [revision] = useState(path.revision);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const issues = draftIssues(modules);

  const newPoint = (): DraftPoint => ({
    key: draftKey(),
    name: t("New knowledge point"),
    type: "concept",
    prerequisite_ids: [],
    topic_source_ids: [],
  });
  const update = (index: number, change: Partial<DraftModule>) =>
    setModules((list) =>
      list.map((module, at) => (at === index ? { ...module, ...change } : module)),
    );
  const updatePoint = (index: number, pointIndex: number, change: Partial<DraftPoint>) =>
    update(index, {
      points: modules[index].points.map((point, at) =>
        at === pointIndex ? { ...point, ...change } : point,
      ),
    });
  const has = (code: string, index: number, pointIndex?: number) =>
    issues.some(
      (issue) =>
        issue.code === code &&
        "module" in issue &&
        issue.module === index &&
        (pointIndex === undefined || ("point" in issue && issue.point === pointIndex)),
    );

  const save = async () => {
    if (issues.length || busy) return;
    setBusy(true);
    setError("");
    try {
      onSaved(await editOutline(path.id, revision, draftPayload(modules)));
    } catch (reason) {
      if (reason instanceof OutlineRefused && reason.code === "stale") onStale();
      setError(
        reason instanceof OutlineRefused
          ? reason.code === "stale"
            ? t(
                "The outline changed while you were editing it. Close and open it again to edit the new one.",
              )
            : reason.code === "path_busy"
              ? t(
                  "The tutor is answering in a conversation of this path. Save once it has finished.",
                )
              : reason.message
          : t("The outline could not be saved. Please try again."),
      );
      setBusy(false);
    }
  };

  return (
    <Modal
      isOpen
      onClose={busy ? () => {} : onClose}
      width="xl"
      title={t("Edit the outline")}
      titleIcon={<PencilRuler size={16} className="text-[var(--primary)]" />}
      closeOnBackdrop={false}
      footer={
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            className="h-10 rounded-xl px-4 text-sm text-[var(--muted-foreground)] hover:bg-[var(--accent)]"
          >
            {t("Cancel")}
          </button>
          <button
            type="button"
            onClick={() => void save()}
            disabled={busy || issues.length > 0}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] disabled:opacity-50"
          >
            {busy ? <Loader2 size={16} className="animate-spin" /> : <Check size={16} />}
            {t("Save")}
          </button>
        </div>
      }
    >
      <div className="px-5 py-5 sm:px-7">
        <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-[var(--border)] bg-[var(--muted)]/50 p-3 text-xs leading-5 text-[var(--muted-foreground)]">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" />
          {t(
            "Moving a knowledge point keeps its progress. Renaming it or changing its type starts it afresh, as something new to learn; removing it removes its progress.",
          )}
        </div>
        {issues.some((issue) => issue.code === "no_modules") && (
          <p role="alert" className="mb-3 text-xs font-medium text-[var(--destructive)]">
            {t("Keep at least one module.")}
          </p>
        )}
        <div className="space-y-3">
          {modules.map((module, index) => {
            const blank = has("blank_module", index);
            const empty = has("no_points", index);
            return (
              <div
                key={module.key}
                className={`rounded-lg border bg-[var(--background)] p-3.5 ${
                  blank || empty ? "border-[var(--destructive)]/45" : "border-[var(--border)]"
                }`}
              >
                <div className="flex items-center gap-2">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-[var(--primary)]/10 text-[11px] font-semibold text-[var(--primary)]">
                    {index + 1}
                  </span>
                  <input
                    aria-label={t("Module {{n}} name", { n: index + 1 })}
                    aria-invalid={blank}
                    value={module.name}
                    maxLength={200}
                    onChange={(event) => update(index, { name: event.target.value })}
                    className={`${FIELD} h-9 flex-1 text-sm font-semibold`}
                  />
                  <OrderButtons
                    index={index}
                    count={modules.length}
                    upLabel={t("Move module “{{name}}” up", {
                      name: module.name || index + 1,
                    })}
                    downLabel={t("Move module “{{name}}” down", {
                      name: module.name || index + 1,
                    })}
                    onMove={(to) => setModules((list) => move(list, index, to))}
                  />
                  <button
                    type="button"
                    onClick={() => setModules((list) => list.filter((_, at) => at !== index))}
                    disabled={modules.length === 1}
                    aria-label={t("Remove module “{{name}}”", {
                      name: module.name || index + 1,
                    })}
                    className="rounded-lg p-2 text-[var(--muted-foreground)] hover:bg-[var(--destructive)]/10 hover:text-[var(--destructive)] disabled:opacity-30"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
                {blank && (
                  <p className="ml-8 mt-1 text-[11px] text-[var(--destructive)]">
                    {t("Module name cannot be blank.")}
                  </p>
                )}
                <div className="mt-1.5 sm:pl-8">
                  <input
                    aria-label={t("What module {{n}} lets you do", {
                      n: index + 1,
                    })}
                    placeholder={t("What you can do after this module")}
                    value={module.objective}
                    maxLength={300}
                    onChange={(event) => update(index, { objective: event.target.value })}
                    className={`${FIELD} h-8 w-full text-xs text-[var(--muted-foreground)]`}
                  />
                </div>
                <div className="mt-2 space-y-1.5 sm:pl-8">
                  {module.points.map((point, pointIndex) => {
                    const blankPoint = has("blank_point", index, pointIndex);
                    return (
                      <div
                        key={point.key}
                        className="flex flex-wrap items-center gap-1.5 sm:flex-nowrap sm:gap-2"
                      >
                        <span className="h-2 w-2 shrink-0 rounded-full border-2 border-[var(--primary)]/60" />
                        <input
                          aria-label={t("Knowledge point {{point}} name in module {{module}}", {
                            point: pointIndex + 1,
                            module: index + 1,
                          })}
                          aria-invalid={blankPoint}
                          value={point.name}
                          maxLength={200}
                          onChange={(event) =>
                            updatePoint(index, pointIndex, {
                              name: event.target.value,
                            })
                          }
                          className={`${FIELD} h-8 min-w-[12rem] flex-1 text-xs`}
                        />
                        <select
                          aria-label={t("Type for “{{name}}”", {
                            name: point.name || pointIndex + 1,
                          })}
                          value={point.type}
                          onChange={(event) =>
                            updatePoint(index, pointIndex, {
                              type: event.target.value as KnowledgeType,
                            })
                          }
                          className="h-8 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2 text-[11px] text-[var(--muted-foreground)] outline-none"
                        >
                          {TYPES.map((type) => (
                            <option key={type.value} value={type.value}>
                              {t(type.label)}
                            </option>
                          ))}
                        </select>
                        <OrderButtons
                          index={pointIndex}
                          count={module.points.length}
                          upLabel={t("Move “{{name}}” up", {
                            name: point.name || pointIndex + 1,
                          })}
                          downLabel={t("Move “{{name}}” down", {
                            name: point.name || pointIndex + 1,
                          })}
                          onMove={(to) =>
                            update(index, {
                              points: move(module.points, pointIndex, to),
                            })
                          }
                        />
                        <button
                          type="button"
                          onClick={() =>
                            update(index, {
                              points: module.points.filter((_, at) => at !== pointIndex),
                            })
                          }
                          disabled={module.points.length === 1}
                          aria-label={t("Remove “{{name}}”", {
                            name: point.name || pointIndex + 1,
                          })}
                          className="rounded-md p-1.5 text-[var(--muted-foreground)] hover:text-[var(--destructive)] disabled:opacity-25"
                        >
                          <X size={12} />
                        </button>
                        {blankPoint && (
                          <p className="w-full pl-4 text-[11px] text-[var(--destructive)]">
                            {t("A knowledge point name needs at least 2 characters.")}
                          </p>
                        )}
                      </div>
                    );
                  })}
                  {empty && (
                    <p role="alert" className="text-[11px] text-[var(--destructive)]">
                      {t("Every module needs at least one knowledge point.")}
                    </p>
                  )}
                  {module.points.length < MAX_POINTS ? (
                    <button
                      type="button"
                      onClick={() =>
                        update(index, {
                          points: [...module.points, newPoint()],
                        })
                      }
                      className="mt-1 inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-xs text-[var(--primary)] hover:bg-[var(--primary)]/[0.06]"
                    >
                      <Plus size={12} />
                      {t("Add knowledge point")}
                    </button>
                  ) : (
                    <p className="mt-1 px-2 text-[11px] text-[var(--muted-foreground)]">
                      {t("A module holds at most {{n}} knowledge points.", {
                        n: MAX_POINTS,
                      })}
                    </p>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        {modules.length < MAX_MODULES && (
          <button
            type="button"
            onClick={() =>
              setModules((list) => [
                ...list,
                {
                  key: draftKey(),
                  name: t("New module {{n}}", { n: list.length + 1 }),
                  objective: "",
                  points: [newPoint()],
                },
              ])
            }
            className="mt-3 inline-flex h-9 items-center gap-2 rounded-xl border border-dashed border-[var(--border)] px-3 text-xs text-[var(--muted-foreground)] hover:border-[var(--primary)]/50 hover:text-[var(--foreground)]"
          >
            <Plus size={14} />
            {t("Add module")}
          </button>
        )}
        {error && (
          <p role="alert" className="mt-4 text-xs text-[var(--destructive)]">
            {error}
          </p>
        )}
      </div>
    </Modal>
  );
}

function OrderButtons({
  index,
  count,
  upLabel,
  downLabel,
  onMove,
}: {
  index: number;
  count: number;
  upLabel: string;
  downLabel: string;
  onMove: (to: number) => void;
}) {
  return (
    <span className="inline-flex shrink-0 rounded-lg border border-[var(--border)] bg-[var(--card)]">
      <button
        type="button"
        onClick={() => onMove(index - 1)}
        disabled={index === 0}
        aria-label={upLabel}
        className="p-1.5 text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-25"
      >
        <ArrowUp size={12} />
      </button>
      <button
        type="button"
        onClick={() => onMove(index + 1)}
        disabled={index === count - 1}
        aria-label={downLabel}
        className="border-l border-[var(--border)] p-1.5 text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-25"
      >
        <ArrowDown size={12} />
      </button>
    </span>
  );
}
