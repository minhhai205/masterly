"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, Loader2, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";

import Modal from "@/components/common/Modal";
import { announcePathsChanged, createPath, newSessionRoute } from "@/features/learning/api";
import { EMBLEMS } from "./emblems";

/**
 * A new path from a goal. No name to fill in (the tutor's task model names it)
 * and no outline: creating it opens its first conversation, where the tutor
 * designs the outline with the learner.
 */
export function CreatePathDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const router = useRouter();
  const [goal, setGoal] = useState("");
  const [emoji, setEmoji] = useState(EMBLEMS[0].value);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const create = async () => {
    if (!goal.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const path = await createPath(goal.trim(), emoji);
      announcePathsChanged();
      router.push(`${newSessionRoute(path.id)}?start=1`);
    } catch {
      setError(t("The learning path could not be created. Please try again."));
      setBusy(false);
    }
  };

  return (
    <Modal
      isOpen
      onClose={busy ? () => {} : onClose}
      width="lg"
      title={t("New learning path")}
      titleIcon={<Sparkles size={16} className="text-[var(--primary)]" />}
      closeOnBackdrop={!busy}
      footer={
        <div className="flex justify-end">
          <button
            type="button"
            onClick={() => void create()}
            disabled={!goal.trim() || busy}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {busy ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}
            {busy ? t("Creating…") : t("Design the outline with the tutor")}
          </button>
        </div>
      }
    >
      <h3 className="text-lg font-semibold text-[var(--foreground)]">
        {t("What do you want to master?")}
      </h3>
      <p className="mt-1 text-sm leading-6 text-[var(--muted-foreground)]">
        {t(
          "Say what you want to be able to do. The tutor asks about you and designs the outline with you in the first conversation — you can change it there.",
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
        <legend className="text-xs font-medium text-[var(--foreground)]">{t("Emblem")}</legend>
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
      {error && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-2 rounded-xl border border-[var(--destructive)]/20 bg-[var(--destructive)]/5 p-3 text-xs leading-5 text-[var(--destructive)]"
        >
          <AlertCircle size={14} className="mt-0.5 shrink-0" />
          {error}
        </div>
      )}
    </Modal>
  );
}
