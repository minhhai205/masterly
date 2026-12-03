"use client";

import { createContext, useContext } from "react";

import type { QuestionOutcome } from "./steps";

/** What a conversation knows about its question cards, and how to answer one. */
export interface QuestionCards {
  outcomes: Map<string, QuestionOutcome>;
  /** What the learner sent from each card, by question. */
  sent: Map<string, { answer?: string }>;
  /** The newest question card: the only one still open to an answer. */
  latest?: string;
  /** False while a turn is running, offline, or the conversation is archived. */
  canSend: boolean;
  answer: (questionId: string, text: string) => boolean;
  skip: (questionId: string) => boolean;
}

export const QuestionCardsContext = createContext<QuestionCards | null>(null);

export function useQuestionCards(): QuestionCards | null {
  return useContext(QuestionCardsContext);
}
