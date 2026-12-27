"use client";

import { useState } from "react";
import { AlertTriangle, Loader2, RefreshCw } from "lucide-react";
import { useTranslation } from "react-i18next";

import Modal from "@/components/common/Modal";
import { buildPath, PathRefused, type PathDetail } from "@/features/learning/api";
import { GoalFields } from "./GoalFields";
import { usePathText } from "./path-text";

/** Build the path again, with another goal or other knowledge if the learner says so. */
export function RebuildDialog({
  path,
  onClose,
  onStarted,
}: {
  path: PathDetail;
  onClose: () => void;
  onStarted: (path: PathDetail) => void;
}) {
  const { t } = useTranslation();
  const text = usePathText();
  const [goal, setGoal] = useState(path.goal);
  const [prior, setPrior] = useState(path.prior_knowledge);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const start = async () => {
    setBusy(true);
    setError("");
    try {
      onStarted(await buildPath(path.id, { goal: goal.trim(), prior_knowledge: prior.trim() }));
    } catch (exc) {
      setError(text.refusal(exc instanceof PathRefused ? exc.code : ""));
      setBusy(false);
    }
  };

  return (
    <Modal
      isOpen
      onClose={busy ? () => {} : onClose}
      width="lg"
      title={t("Build the path again")}
      titleIcon={<RefreshCw size={15} className="text-[var(--primary)]" />}
      closeOnBackdrop={!busy}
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
            onClick={() => void start()}
            disabled={busy || !goal.trim()}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-[var(--primary)] px-4 text-sm font-medium text-[var(--primary-foreground)] disabled:opacity-40"
          >
            {busy && <Loader2 size={16} className="animate-spin" />}
            {t("Build again")}
          </button>
        </div>
      }
    >
      <div className="space-y-4 px-5 py-5 sm:px-6">
        <GoalFields goal={goal} onGoal={setGoal} prior={prior} onPrior={setPrior} />
        {path.concepts > 0 && (
          <p className="flex items-start gap-2 text-[12.5px] leading-5 text-[var(--muted-foreground)]">
            <AlertTriangle size={14} className="mt-0.5 shrink-0" />
            {path.status === "active"
              ? t("The outline there is now is replaced when the new one is done, and what you have learned on it, with its answers and reviews, is lost.")
              : t("The outline there is now, with your changes, is replaced when the new one is done.")}
          </p>
        )}
        {error && (
          <p role="alert" className="text-[12.5px] text-[var(--destructive)]">
            {error}
          </p>
        )}
      </div>
    </Modal>
  );
}
