/** Messages exchanged with the backend on `/ws`. */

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
    }
  | { type: "regenerate"; session_id: string; model: ModelChoice | null }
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
  tool_metadata?: { sources?: Source[]; unavailable?: string; ask_user?: AskCard; attachment?: string };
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

/** A web page an answer can cite as `[number]`. */
export interface Source {
  number: number;
  url: string;
  title: string;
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
