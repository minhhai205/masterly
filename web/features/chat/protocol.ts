/** Messages exchanged with the backend on `/ws`. */

import type { NoteEdit, NoteRef } from "@/features/notes/api";
import type { ModelChoice } from "./models";

export const PROTOCOL_VERSION = "1.0";

export type Command =
  | {
      type: "start_turn";
      content: string;
      session_id?: string;
      /** A new conversation on this learning path; never with `session_id`. */
      path_id?: string;
      /** What that new conversation opens to do. */
      learning_mode?: string;
      /** Given (even null), the question starts a branch after that message. */
      parent_message_id?: number | null;
      attachments?: string[];
      /** Null for the group's default. */
      model: ModelChoice | null;
      /** The knowledge bases to search from now on; left out keeps the conversation's. */
      knowledge_bases?: string[];
      /** The question card this message answers, or declines. */
      mastery_answer?: { question_id: string; text: string };
      mastery_skip?: { question_id: string };
      /** The note open beside the conversation. */
      note?: NoteRef;
    }
  | {
      type: "regenerate";
      session_id: string;
      model: ModelChoice | null;
      knowledge_bases?: string[];
      note?: NoteRef;
    }
  | { type: "subscribe_turn"; turn_id: string; after_seq: number }
  | { type: "cancel_turn"; turn_id: string; command_id: string }
  | {
      type: "submit_reply";
      turn_id: string;
      command_id: string;
      text?: string;
      answers?: { question_id: string; text: string }[];
    }
  | { type: "ping" };

export interface EventMetadata {
  call_id?: string;
  call_kind?: string;
  call_state?: string;
  trace_kind?: string;
  answer_visible?: boolean;
  turn_terminal?: boolean;
  status?: "completed" | "failed" | "cancelled";
  error_code?: string;
  retryable?: boolean;
  title?: string;
  user_message_id?: number;
  assistant_message_id?: number;
  error?: string;
  /** On `done`: the model that answered. */
  model?: string;
  /** On `session`: the chosen model is gone, the default answers. */
  model_reset?: boolean;
  /** On `session_meta`: the mode the tutor switched the conversation to. */
  learning_mode?: string;
  /** On `tool_call` and `tool_result`. */
  tool_name?: string;
  args?: Record<string, unknown>;
  success?: boolean;
  /** Where in the answer, in characters, a tool call belongs. */
  assistant_content_offset?: number;
  tool_call_id?: string;
  tool_metadata?: {
    sources?: Source[];
    unavailable?: string;
    ask_user?: AskCard;
    attachment?: string;
    /** On the knowledge tools: the base searched or listed. */
    knowledge_base?: string;
    mastery_question?: MasteryQuestion;
    mastery_grade?: { result?: GradeResult };
    mastery_skip_question?: { skipped?: boolean; question_id?: string };
    /** On `note_edit`: the change to the open note, or why it was not made. */
    note?: NoteEdit;
  };
  /** A card still being written, under the call it will be dispatched as. */
  ask_user_draft?: AskCard;
  draft_call_id?: string;
  /** The learner's answer to a card. */
  ask_user_resolved?: boolean;
  ask_user_tool_call_id?: string;
  answers?: { questionId: string; text: string }[];
  reply_preview?: string;
}

/** Questions the AI asks before it goes on. */
export interface AskCard {
  intro: string | null;
  questions: AskQuestion[];
}

export interface AskQuestion {
  id: string;
  prompt: string;
  header: string | null;
  multi_select: boolean;
  allow_free_text: boolean;
  placeholder: string | null;
  options: { label: string; description: string | null }[];
}

/** A question the tutor poses on a learning path, as its card shows it. */
export interface MasteryQuestion {
  question_id: string;
  prompt: string;
  question_type: string;
  objective: { id: string; name: string };
  difficulty: string;
  /** Which answer on this point the next one will be. */
  attempt: number;
  options: { label: string; body: string }[];
  allow_free_text: boolean;
}

/** The verdict on an answer to a question card, with the answer key. */
export interface GradeResult {
  question_id: string;
  is_correct: boolean;
  learner_answer: string;
  correct_label: string;
  correct_body: string;
  explanation: string;
}

/** A web page, or a page of the learner's document, an answer can cite as `[number]`. */
export interface Source {
  number: number;
  /** A web address, or a documents page of the app (`/documents/...`). */
  url: string;
  title: string;
  type?: "web" | "document";
  /** Of a document: where the passage is. */
  page?: number;
  page_end?: number;
  slide?: number;
  slide_end?: number;
}

/** One step of a turn, numbered by `seq` within it. */
export interface TurnEvent {
  type: string;
  content: string;
  metadata: EventMetadata;
  session_id: string;
  turn_id: string;
  seq: number;
}

export interface ProtocolError {
  type: "protocol_error";
  error_code: string;
  message: string;
  session_id?: string;
  turn_id?: string;
  /** On `path_busy`: the conversation of the path being answered. */
  busy_session_id?: string;
}

export type ServerMessage =
  | TurnEvent
  | ProtocolError
  | { type: "pong" }
  | {
      type: "command_ack";
      command_type: "cancel_turn" | "submit_reply";
      command_id: string;
      accepted: boolean;
      turn_id: string;
    };

export function isTurnEvent(message: ServerMessage): message is TurnEvent {
  return "seq" in message;
}
