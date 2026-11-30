"use client";

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useChat } from "@/features/chat/ChatProvider";

export function RestoreButton({ id, onDone }: { id: string; onDone?: () => void }) {
  const { t } = useTranslation();
  const { restore } = useChat();
  const [state, setState] = useState<"idle" | "busy" | "failed">("idle");
  return (
    <button
      type="button"
      disabled={state === "busy"}
      onClick={async () => {
        setState("busy");
        try {
          await restore(id);
          setState("idle");
          onDone?.();
        } catch {
          setState("failed");
        }
      }}
      className="shrink-0 rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-1.5 text-[13px] transition-colors hover:bg-[var(--accent)] disabled:opacity-50"
    >
      {state === "failed" ? t("Could not restore. Try again") : t("Restore")}
    </button>
  );
}
