"use client";

import { useTranslation } from "react-i18next";

import type { BuildStage } from "@/features/learning/api";

/** What each stage of building does. */
const STAGES: Record<BuildStage, string> = {
  searching: "Finding material on the web",
  documents: "Processing the documents",
  concepts: "Finding the concepts",
  merging: "Merging repeated concepts",
  relating: "Finding what must be learned first",
  choosing: "Choosing the concepts for your goal",
  arranging: "Ordering and dividing into parts",
};

/** Why building stopped, by the server's code. */
const ERRORS: Record<string, string> = {
  documents_failed: "Some documents could not be processed.",
  concepts_failed: "The model did not answer for some sections of the documents.",
  no_concepts: "No concept to learn was found in the documents.",
  nothing_to_learn: "The documents have nothing left to learn for this goal. Change the goal or what you already know.",
  model_failed: "The model did not answer, or not in a usable form.",
  embedding_not_set: "No embedding model is set for your group.",
  embedding_failed: "The embedding model did not answer. Try again.",
  stopped: "You stopped building this path.",
};

/** Why a change was refused, by the server's code. */
const REFUSALS: Record<string, string> = {
  building: "The path is being built. Wait until it is done.",
  approved: "The outline has been approved and can no longer be edited.",
  changed: "The outline was changed elsewhere. The latest version has been loaded.",
  bad_outline: "The outline has changed. The latest version has been loaded.",
  empty: "The outline has no concept yet.",
  embedding_not_set: "No embedding model is set for your group.",
  document_not_found: "A chosen document no longer exists.",
  answering: "A conversation of this path is still being answered. Wait until it is done.",
};

export function usePathText() {
  const { t } = useTranslation();
  return {
    stage: (stage: BuildStage) => t(STAGES[stage]),
    error: (code: string) => t(ERRORS[code] ?? "The path could not be built. Try again."),
    refusal: (code: string) => t(REFUSALS[code] ?? "Something went wrong. Try again."),
  };
}
