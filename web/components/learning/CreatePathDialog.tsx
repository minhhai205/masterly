"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  Loader2,
  Sparkles,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import Modal from "@/components/common/Modal";
import { useAttachments } from "@/features/chat/useAttachments";
import {
  announcePathsChanged,
  createPath,
  MAX_SOURCES,
  newSessionRoute,
  type SourceChoice,
} from "@/features/learning/api";
import { EMBLEMS } from "./emblems";
import { knowledgeKey, SourcesStep, type KnowledgeChoice } from "./SourcesStep";

/**
 * A new path: a goal, then the materials. No name to fill in (the task model
 * names it) and no outline: creating it opens its first conversation, where the
 * tutor reads the materials and designs the outline with the learner.
 */
export function CreatePathDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const router = useRouter();
  const [step, setStep] = useState<1 | 2>(1);
  const [goal, setGoal] = useState("");
  const [emoji, setEmoji] = useState(EMBLEMS[0].value);
  const [chats, setChats] = useState<Map<string, string>>(new Map());
  const [knowledge, setKnowledge] = useState<Map<string, KnowledgeChoice>>(new Map());
  const files = useAttachments(MAX_SOURCES - chats.size - knowledge.size);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const uploading = files.items.some((item) => item.state === "uploading");
  const room = files.items.length + chats.size + knowledge.size < MAX_SOURCES;

  const close = () => {
    files.discardAll();
    onClose();
  };

  const toggleChat = (id: string, title: string) =>
    setChats((previous) => {
      const next = new Map(previous);
      if (next.has(id)) next.delete(id);
      else next.set(id, title);
      return next;
    });

  // A whole base takes the place of the documents chosen from it.
  const toggleKnowledge = (choice: KnowledgeChoice) =>
    setKnowledge((previous) => {
      const next = new Map(previous);
      const key = knowledgeKey(choice);
      if (next.has(key)) next.delete(key);
      else {
        if (!choice.document)
          for (const [other, item] of next)
            if (item.id === choice.id) next.delete(other);
        next.set(key, choice);
      }
      return next;
    });

  const create = async () => {
    if (!goal.trim() || busy || uploading) return;
    setBusy(true);
    setError("");
    const sources: SourceChoice[] = [
      ...files.items.flatMap((item) =>
        item.attachment
          ? [{ kind: "file" as const, id: item.attachment.id }]
          : [],
      ),
      ...knowledge.values(),
      ...[...chats.keys()].map((id) => ({ kind: "chat" as const, id })),
    ];
    try {
      const path = await createPath(goal.trim(), emoji, sources);
      // They belong to the path now.
      files.clear();
      announcePathsChanged();
      router.push(`${newSessionRoute(path.id)}?start=1`);
    } catch {
      setError(t("The learning path could not be created. Please try again."));
      setBusy(false);
    }
  };

  const primary =
    "inline-flex h-10 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] disabled:cursor-not-allowed disabled:opacity-40";
  return (
    <Modal
      isOpen
      onClose={busy ? () => {} : close}
      width="xl"
      title={t("New learning path")}
      titleIcon={<Sparkles size={16} className="text-[var(--primary)]" />}
      closeOnBackdrop={!busy}
      footer={
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={() => setStep(1)}
            disabled={step === 1 || busy}
            className="inline-flex h-10 items-center gap-2 rounded-xl px-3 text-sm text-[var(--muted-foreground)] hover:bg-[var(--accent)] disabled:invisible"
          >
            <ArrowLeft size={16} />
            {t("Back")}
          </button>
          {step === 1 ? (
            <button
              type="button"
              onClick={() => setStep(2)}
              disabled={!goal.trim()}
              className={primary}
            >
              {t("Choose materials")}
              <ArrowRight size={16} />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => void create()}
              disabled={busy || uploading}
              className={primary}
            >
              {busy || uploading ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <Sparkles size={16} />
              )}
              {busy
                ? t("Creating…")
                : uploading
                  ? t("Reading the files…")
                  : t("Design the outline with the tutor")}
            </button>
          )}
        </div>
      }
    >
      <div className="px-5 py-5 sm:px-7">
        <ol
          aria-label={t("Creation steps")}
          className="mb-5 grid grid-cols-2 gap-2"
        >
          {[t("Goal"), t("Materials")].map((label, index) => {
            const number = index + 1;
            const done = number < step;
            const lit = number <= step;
            return (
              <li key={label} className="flex items-center gap-2">
                <span
                  className={`flex h-6 w-6 items-center justify-center rounded-full text-[11px] font-semibold ${
                    lit
                      ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
                      : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                  }`}
                >
                  {done ? <Check size={12} /> : number}
                </span>
                <span
                  className={`text-xs ${
                    number === step
                      ? "font-medium text-[var(--foreground)]"
                      : "text-[var(--muted-foreground)]"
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
            <h3 className="text-lg font-semibold text-[var(--foreground)]">
              {t("What do you want to master?")}
            </h3>
            <p className="mt-1 text-sm leading-6 text-[var(--muted-foreground)]">
              {t(
                "Say what you want to be able to do. The tutor reads your materials, asks about you and designs the outline with you in the first conversation — you can change it there.",
              )}
            </p>
            <label className="mt-5 block text-xs font-medium text-[var(--foreground)]">
              {t("Learning goal")}
              <textarea
                data-autofocus
                value={goal}
                onChange={(event) => setGoal(event.target.value)}
                maxLength={2000}
                rows={5}
                placeholder={t(
                  "I want to understand derivatives well enough to solve the exercises in my calculus course on my own.",
                )}
                className="mt-2 w-full resize-none rounded-lg border border-[var(--input)] bg-[var(--background)] px-3.5 py-3 text-sm leading-6 outline-none transition focus:border-[var(--ring)] focus:ring-2 focus:ring-[var(--ring)]/15"
              />
            </label>
            <fieldset className="mt-4">
              <legend className="text-xs font-medium text-[var(--foreground)]">
                {t("Emblem")}
              </legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {EMBLEMS.map(({ value, Icon }) => (
                  <button
                    key={value}
                    type="button"
                    onClick={() => setEmoji(value)}
                    aria-pressed={emoji === value}
                    aria-label={t("Choose emblem {{emblem}}", {
                      emblem: value,
                    })}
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
            knowledge={knowledge}
            onToggleKnowledge={toggleKnowledge}
            files={files.items}
            full={files.full}
            // Images have no text to read; the tutor builds from text.
            onFiles={(list) =>
              files.addFiles(
                [...list].filter((file) => !file.type.startsWith("image/")),
              )
            }
            onRemoveFile={files.remove}
            chats={chats}
            onToggleChat={toggleChat}
            room={room}
            limit={MAX_SOURCES}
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
      </div>
    </Modal>
  );
}
