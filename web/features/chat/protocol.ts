/** Messages exchanged with the backend on `/ws`. */

export const PROTOCOL_VERSION = "1.0";

export type Command =
  | {
      type: "start_turn";
      content: string;
      session_id?: string;
      /** Given (even null), the question starts a branch after that message. */
      parent_message_id?: number | null;
    }
  | { type: "regenerate"; session_id: string }
  | { type: "subscribe_turn"; turn_id: string; after_seq: number }
  | { type: "cancel_turn"; turn_id: string; command_id: string }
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
  /** On `tool_call` and `tool_result`. */
  tool_name?: string;
  args?: Record<string, unknown>;
  success?: boolean;
  /** Where in the answer, in characters, a tool call belongs. */
  assistant_content_offset?: number;
  tool_metadata?: { sources?: Source[]; unavailable?: string };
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
}

export type ServerMessage =
  | TurnEvent
  | ProtocolError
  | { type: "pong" }
  | { type: "command_ack"; accepted: boolean; turn_id: string };

export function isTurnEvent(message: ServerMessage): message is TurnEvent {
  return "seq" in message;
}
