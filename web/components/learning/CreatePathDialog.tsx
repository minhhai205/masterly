"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowLeft, ArrowRight, Check, Loader2, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";

import Modal from "@/components/common/Modal";
import { useKnowledgeText } from "@/components/knowledge/DocumentStatus";
import { listBases, type KnowledgeBase } from "@/features/knowledge/api";
import {
  announcePathsChanged,
  buildPath,
  createPath,
  MAX_PATH_DOCUMENTS,
  PathRefused,
  pathRoute,
  uploadToPath,
} from "@/features/learning/api";
import { EMBLEMS } from "./emblems";
import { GoalFields } from "./GoalFields";
import { usePathText } from "./path-text";
import { chosenFile, SourcesStep, type ChosenFile } from "./SourcesStep";

/** A path made whose files are not all in: what was refused is shown before going on. */
interface Halfway {
  id: string;
  problems: string[];
}

/**
 * A new path: the goal, then the documents. No name to fill in: the task model
 * names it. Files are uploaded one by one once the path is there, then it is
 * told to build, and its page shows how far that is.
 */
export function CreatePathDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const router = useRouter();
  const knowledge = useKnowledgeText();
  const text = usePathText();
  const [step, setStep] = useState<1 | 2>(1);
  const [goal, setGoal] = useState("");
  const [prior, setPrior] = useState("");
  const [emoji, setEmoji] = useState(EMBLEMS[0].value);
  const [files, setFiles] = useState<ChosenFile[]>([]);
  const [documents, setDocuments] = useState<Set<string>>(new Set());
  const [bases, setBases] = useState<KnowledgeBase[] | null>(null);
  const [ready, setReady] = useState<boolean | null>(null);
  const [listFailed, setListFailed] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [halfway, setHalfway] = useState<Halfway | null>(null);

  useEffect(() => {
    let cancelled = false;
    listBases()
      .then((list) => {
        if (cancelled) return;
        setBases(list.bases);
        setReady(list.embedding_ready);
      })
      .catch(() => {
        if (!cancelled) setListFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const usable = files.filter((item) => !item.problem);
  const room = MAX_PATH_DOCUMENTS - usable.length - documents.size;

  const leaveFor = (id: string) => {
    announcePathsChanged();
    router.push(pathRoute(id));
    onClose();
  };

  const addFiles = (incoming: File[]) =>
    setFiles((current) => {
      const known = new Set(current.map((item) => item.key));
      const added = incoming.map(chosenFile).filter((item) => !known.has(item.key));
      return [...current, ...added.slice(0, Math.max(0, room))];
    });

  const chooseDocuments = (ids: string[], chosen: boolean) =>
    setDocuments((current) => {
      const next = new Set(current);
      for (const id of ids) {
        if (chosen) next.add(id);
        else next.delete(id);
      }
      return next;
    });

  const build = async (id: string) => {
    setBusy(t("Starting…"));
    await buildPath(id);
    leaveFor(id);
  };

  const create = async () => {
    if (!goal.trim() || busy) return;
    setBusy(t("Creating…"));
    setError("");
    let made = "";
    try {
      const path = await createPath({
        goal: goal.trim(),
        prior_knowledge: prior.trim(),
        emoji,
        documents: [...documents],
        build: usable.length === 0,
      });
      made = path.id;
      if (usable.length === 0) return leaveFor(path.id);
      const problems: string[] = [];
      let library = "";
      for (const [index, item] of usable.entries()) {
        setBusy(t("Uploading {{n}} of {{count}}…", { n: index + 1, count: usable.length }));
        try {
          const result = await uploadToPath(path.id, item.file, library);
          library = result.library_id;
          problems.push(...result.refused.map((file) => `${file.name}: ${knowledge.refusal(file.code)}`));
        } catch (exc) {
          problems.push(
            `${item.file.name}: ${knowledge.refusal(exc instanceof PathRefused ? exc.code : "")}`,
          );
        }
      }
      if (problems.length) {
        announcePathsChanged();
        setHalfway({ id: path.id, problems });
        setBusy("");
        return;
      }
      await build(path.id);
    } catch (exc) {
      // The path is there, only not being built: its page can start that.
      if (made) return leaveFor(made);
      setError(
        exc instanceof PathRefused
          ? text.refusal(exc.code)
          : t("The learning path could not be created. Please try again."),
      );
      setBusy("");
    }
  };

  const primary =
    "inline-flex h-10 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] disabled:cursor-not-allowed disabled:opacity-40";
  // Going on with nothing taken would send the path to the web unasked.
  const nothingTaken = halfway !== null && halfway.problems.length >= usable.length && documents.size === 0;
  return (
    <Modal
      isOpen
      onClose={busy ? () => {} : onClose}
      width="xl"
      title={t("New learning path")}
      titleIcon={<Sparkles size={16} className="text-[var(--primary)]" />}
      closeOnBackdrop={!busy}
      footer={
        halfway ? (
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => leaveFor(halfway.id)}
              disabled={Boolean(busy)}
              className="h-10 rounded-xl px-4 text-sm text-[var(--muted-foreground)] hover:bg-[var(--accent)]"
            >
              {t("Open the path")}
            </button>
            {!nothingTaken && (
              <button
                type="button"
                onClick={() => void build(halfway.id).catch(() => leaveFor(halfway.id))}
                disabled={Boolean(busy)}
                className={primary}
              >
                {busy && <Loader2 size={16} className="animate-spin" />}
                {t("Go on without them")}
              </button>
            )}
          </div>
        ) : (
          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setStep(1)}
              disabled={step === 1 || Boolean(busy)}
              className="inline-flex h-10 items-center gap-2 rounded-xl px-3 text-sm text-[var(--muted-foreground)] hover:bg-[var(--accent)] disabled:invisible"
            >
              <ArrowLeft size={16} />
              {t("Back")}
            </button>
            {step === 1 ? (
              <button type="button" onClick={() => setStep(2)} disabled={!goal.trim()} className={primary}>
                {t("Choose materials")}
                <ArrowRight size={16} />
              </button>
            ) : (
              <button type="button" onClick={() => void create()} disabled={Boolean(busy)} className={primary}>
                {busy ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}
                {busy || t("Build the path")}
              </button>
            )}
          </div>
        )
      }
    >
      <div className="px-5 py-5 sm:px-7">
        {halfway ? (
          <div role="alert" className="space-y-3">
            <h3 className="text-lg font-semibold">{t("Some files were not taken")}</h3>
            <ul className="list-disc space-y-1 pl-5 text-sm leading-6 text-[var(--destructive)]">
              {halfway.problems.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ul>
          </div>
        ) : (
          <>
            <ol aria-label={t("Creation steps")} className="mb-5 grid grid-cols-2 gap-2">
              {[t("Goal"), t("Materials")].map((label, index) => {
                const number = index + 1;
                return (
                  <li key={label} className="flex items-center gap-2">
                    <span
                      className={`flex h-6 w-6 items-center justify-center rounded-full text-[11px] font-semibold ${
                        number <= step
                          ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
                          : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                      }`}
                    >
                      {number < step ? <Check size={12} /> : number}
                    </span>
                    <span
                      className={`text-xs ${
                        number === step ? "font-medium text-[var(--foreground)]" : "text-[var(--muted-foreground)]"
                      }`}
                    >
                      {label}
                    </span>
                  </li>
                );
              })}
            </ol>
            {step === 1 ? (
              <>
                <h3 className="text-lg font-semibold">{t("What do you want to master?")}</h3>
                <p className="mt-1 mb-5 text-sm leading-6 text-[var(--muted-foreground)]">
                  {t(
                    "Say what you want to be able to do and what you already know. The path takes what the goal needs and leaves out what you know.",
                  )}
                </p>
                <GoalFields goal={goal} onGoal={setGoal} prior={prior} onPrior={setPrior} />
                <fieldset className="mt-4">
                  <legend className="text-xs font-medium">{t("Emblem")}</legend>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {EMBLEMS.map(({ value, Icon }) => (
                      <button
                        key={value}
                        type="button"
                        onClick={() => setEmoji(value)}
                        aria-pressed={emoji === value}
                        aria-label={t("Choose emblem {{emblem}}", { emblem: value })}
                        className={`flex h-10 w-10 items-center justify-center rounded-xl border transition ${
                          emoji === value
                            ? "border-[var(--primary)] bg-[var(--primary)]/10 text-[var(--primary)]"
                            : "border-[var(--border)] text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
                        }`}
                      >
                        <Icon size={18} strokeWidth={1.75} aria-hidden="true" />
                      </button>
                    ))}
                  </div>
                </fieldset>
              </>
            ) : (
              <SourcesStep
                ready={ready}
                bases={bases}
                failed={listFailed}
                files={files}
                onFiles={addFiles}
                onRemoveFile={(key) => setFiles((current) => current.filter((item) => item.key !== key))}
                documents={documents}
                onDocuments={chooseDocuments}
                room={room}
                limit={MAX_PATH_DOCUMENTS}
              />
            )}
            {error && (
              <div
                role="alert"
                className="mt-4 flex items-start gap-2 rounded-xl border border-[var(--destructive)]/20 bg-[var(--destructive)]/5 p-3 text-xs leading-5 text-[var(--destructive)]"
              >
                <AlertCircle size={14} className="mt-0.5 shrink-0" />
                {error}
              </div>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
