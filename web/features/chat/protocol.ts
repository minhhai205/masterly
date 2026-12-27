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
      /** Given (even null), the question starts a branch after that message. */
      parent_message_id?: number | null;
      attachments?: string[];
      /** Null for the group's default. */
      model: ModelChoice | null;
      /** The knowledge bases to search from now on; left out keeps the conversation's. */
      knowledge_bases?: string[];
      /** On a learning path: what the learner did; left out, the message is for the tutor. */
      study?: StudyAction;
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
    study_question?: StudyQuestion;
    study_grade?: StudyGrade;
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

/** What the learner did on a learning path, other than write to the tutor. */
export interface StudyAction {
  action:
    | "continue"
    | "answer"
    | "unknown"
    | "hint"
    | "report"
    | "regrade"
    | "later"
    | "learn"
    | "review";
  question_id?: string;
  text?: string;
  concept_id?: string;
  part_id?: string;
  scope?: "due" | "all";
}

/** A question on a learning path, as its card shows it. */
export interface StudyQuestion {
  question_id: string;
  concept: { id: string; name: string };
  purpose: "practice" | "final" | "review" | "probe";
  type: "choice" | "short" | "open";
  prompt: string;
  options: string[];
  /** Which question of how many, at a part's end or in a review; 0 elsewhere. */
  number: number;
  total: number;
  /** The learner was helped with it: being right then does not count. */
  assisted: boolean;
  /** Ideas the answer was not clear on: the learner adds to it. */
  unclear: string[];
  /** It was put during a review, if only to learn again what was forgotten. */
  reviewing: boolean;
  can_defer: boolean;
}

export interface GradedIdea {
  text: string;
  verdict: "yes" | "missing" | "wrong";
  /** The learner's own words that decided it. */
  said: string;
  misconception: string;
}

/** What became of an answer. */
export interface StudyGrade {
  question_id: string;
  status: "done" | "waiting" | "void";
  result: "correct" | "partial" | "incorrect" | null;
  /** Null when the learner said they did not know. */
  response: string | null;
  assisted: boolean;
  /** Another question on the same concept comes first: nothing is told yet. */
  withheld?: boolean;
  /** Of a question that turned out to be faulty: what was wrong with it. */
  why?: string;
  answer?: string;
  explanation?: string;
  ideas?: GradedIdea[];
  misconceptions?: string[];
  quote?: string;
  page?: number | null;
  can_regrade?: boolean;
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
