"use client";

import { createContext, useContext } from "react";

import type { ChatMessage } from "./conversation";
import type { StudyAction, StudyGrade } from "./protocol";
import type { ToolStep } from "./steps";

/** What a conversation knows about its question cards, and how to act on one. */
export interface QuestionCards {
  /** The newest verdict on each question. */
  grades: Map<string, StudyGrade>;
  /** The step showing each question last: a question put again moves down there. */
  shownAt: Map<string, string>;
  /** The question waiting for an answer. */
  open?: string;
  /** False while a turn is running, offline, or the conversation is archived. */
  canSend: boolean;
  act: (study: StudyAction, content: string) => boolean;
}

export const QuestionCardsContext = createContext<QuestionCards | null>(null);

export function useQuestionCards(): QuestionCards | null {
  return useContext(QuestionCardsContext);
}

/** Leaving the question where it is and going to something else. */
const TURNS_AWAY = new Set(["later", "learn", "review"]);

/** What the messages and the running turn, oldest first, make of the question cards. */
export function readCards(
  messages: ChatMessage[],
  running: ToolStep[] = [],
): Pick<QuestionCards, "grades" | "shownAt" | "open"> {
  const grades = new Map<string, StudyGrade>();
  const shownAt = new Map<string, string>();
  let open: string | undefined;
  const read = (steps: ToolStep[]) => {
    for (const { id, question, grade } of steps) {
      if (grade) {
        grades.set(grade.question_id, grade);
        if (grade.question_id === open && grade.status !== "waiting") open = undefined;
      }
      if (question) {
        shownAt.set(question.question_id, id);
        open = question.question_id;
      }
    }
  };
  for (const message of messages) {
    if (message.study && TURNS_AWAY.has(message.study.action)) open = undefined;
    read(message.steps ?? []);
  }
  read(running);
  return { grades, shownAt, open };
}
